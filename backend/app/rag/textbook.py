import json
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from os import getpid
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field, model_validator

from app.rag.pdf import read_pdf_pages

if TYPE_CHECKING:
    from app.rag.index import StudyIndex

EXTRACTION_VERSION = 1
BOOK_OCR_SCALE = 1.75


class TextbookManifest(BaseModel):
    title: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    pdf_pages: int = Field(gt=0)
    pdf_page_offset: int = Field(ge=0)
    last_printed_page: int = Field(gt=0)
    chapters: list[tuple[int, str]] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_pages(self) -> "TextbookManifest":
        starts = [page for page, _ in self.chapters]
        if (
            starts[0] != 1
            or starts != sorted(set(starts))
            or starts[-1] > self.last_printed_page
            or self.pdf_page_offset + self.last_printed_page > self.pdf_pages
            or any(not title.strip() for _, title in self.chapters)
        ):
            raise ValueError("教材目录的起始页、顺序或正文范围无效。")
        return self


def pdf_sha256(pdf: Path) -> str:
    digest = sha256()
    with pdf.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _cache_path(cache_root: Path, digest: str) -> Path:
    return cache_root / f"v{EXTRACTION_VERSION}-{digest}"


def _extract_range(pdf: Path, cache: Path, start: int, end: int) -> int:
    count = 0
    for text, citation in read_pdf_pages(
        pdf, start, end, "教材", ocr_threads=1, ocr_scale=BOOK_OCR_SCALE
    ):
        page = citation["pdf_page"]
        target = cache / f"{page:04d}.json"
        staging = target.with_suffix(f".{getpid()}.tmp")
        staging.write_text(
            json.dumps(
                {"text": text, "citation": citation, "ocr_scale": BOOK_OCR_SCALE},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        staging.replace(target)
        count += 1
    return count


def extract_book(pdf: Path, cache_root: Path, workers: int) -> Path:
    from pypdfium2 import PdfDocument

    if pdf.suffix.lower() != ".pdf" or workers < 1:
        raise ValueError("请提供 PDF 文件和至少一个 OCR 进程。")
    cache = _cache_path(cache_root, pdf_sha256(pdf))
    cache.mkdir(parents=True, exist_ok=True)
    with PdfDocument(pdf) as document:
        page_count = len(document)

    missing = [page for page in range(1, page_count + 1) if not (cache / f"{page:04d}.json").is_file()]
    print(f"PDF 共 {page_count} 页，已有 {page_count - len(missing)} 页缓存。", flush=True)
    if not missing:
        return cache

    ranges: list[tuple[int, int]] = []
    start = previous = missing[0]
    for page in missing[1:]:
        if page != previous + 1 or page - start >= 20:
            ranges.append((start, previous))
            start = page
        previous = page
    ranges.append((start, previous))

    count = page_count - len(missing)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        tasks = [pool.submit(_extract_range, pdf, cache, start, end) for start, end in ranges]
        for task in as_completed(tasks):
            count += task.result()
            print(f"已提取 {count}/{page_count} 页。", flush=True)
    return cache


def build_book_index(
    pdf: Path,
    manifest_path: Path,
    cache_root: Path,
    index: "StudyIndex",
    *,
    seed: "StudyIndex | None" = None,
    available_only: bool = False,
) -> dict:
    from pypdfium2 import PdfDocument

    manifest = TextbookManifest.model_validate_json(manifest_path.read_text(encoding="utf-8-sig"))
    digest = pdf_sha256(pdf)
    if digest != manifest.sha256:
        raise ValueError("PDF 的 SHA-256 与教材目录不匹配。")
    with PdfDocument(pdf) as document:
        if len(document) != manifest.pdf_pages:
            raise ValueError("PDF 的总页数与教材目录不匹配。")
    cache = _cache_path(cache_root, digest)
    offset = manifest.pdf_page_offset
    pages = range(offset + 1, offset + manifest.last_printed_page + 1)
    missing = [page for page in pages if not (cache / f"{page:04d}.json").is_file()]
    if missing and not available_only:
        raise ValueError(f"正文还有 {len(missing)} 页未提取，先运行 extract-textbook。")

    existing = index.collection.get(include=["metadatas"])
    metadatas = existing["metadatas"] or []
    marker = index.persist_dir / "textbook-index.json"
    if marker.exists():
        if json.loads(marker.read_text(encoding="utf-8")) != manifest.model_dump(mode="json"):
            raise ValueError("索引已绑定到另一份教材或目录，请使用新的索引目录。")
    elif metadatas:
        raise ValueError("已有索引未绑定教材，请使用新目录并通过 --seed-index 保留所需片段。")
    if any(meta.get("source") != pdf.name or meta.get("pdf_page") not in pages for meta in metadatas):
        raise ValueError("索引目录含有其他资料，请使用新的索引目录。")
    if seed is not None and seed.persist_dir.resolve() == index.persist_dir.resolve():
        raise ValueError("已有样本和整本索引必须使用不同目录。")
    if not marker.exists():
        staging = marker.with_suffix(".tmp")
        staging.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
        staging.replace(marker)

    if seed is not None:
        imported = seed.collection.get(
            where={"source": pdf.name},
            include=["metadatas", "documents", "embeddings"],
        )
        if any(meta.get("pdf_page") not in pages for meta in imported["metadatas"] or []):
            raise ValueError("已有片段的 PDF 页码超出教材范围。")
        existing_ids = set(existing["ids"])
        positions = [i for i, row_id in enumerate(imported["ids"]) if row_id not in existing_ids]
        if positions:
            assert imported["metadatas"] is not None
            assert imported["documents"] is not None
            assert imported["embeddings"] is not None
            for start in range(0, len(positions), 128):
                batch = positions[start:start + 128]
                index.collection.upsert(
                    ids=[imported["ids"][i] for i in batch],
                    metadatas=[imported["metadatas"][i] for i in batch],
                    documents=[imported["documents"][i] for i in batch],
                    embeddings=[imported["embeddings"][i].tolist() for i in batch],
                )
            metadatas += [imported["metadatas"][i] for i in positions]

    indexed = {
        meta["pdf_page"] for meta in metadatas if meta.get("extraction") != "reviewed_excerpt"
    }
    unindexed = set(missing)
    blank_pages = []
    chapter_starts = [page for page, _ in manifest.chapters]
    pending = []
    for page in pages:
        if page in indexed or page in unindexed:
            continue
        row = json.loads((cache / f"{page:04d}.json").read_text(encoding="utf-8"))
        citation = row["citation"]
        label = page - offset
        stored_label = citation.get("page_label", "")
        if citation["pdf_page"] != page or (stored_label.isdigit() and int(stored_label) != label):
            raise ValueError(f"PDF 第 {page} 页的缓存页码和教材目录不符。")
        text = row["text"].strip()
        if not text:
            blank_pages.append(page)
            continue
        citation["chapter"] = manifest.chapters[bisect_right(chapter_starts, label) - 1][1]
        citation["page_label"] = str(label)
        pending.append((text, citation))
        if len(pending) >= 12:
            index.index_new_pdf_pages(pdf, pending)
            indexed.update(meta["pdf_page"] for _, meta in pending)
            pending.clear()
            if len(indexed) % 60 < 12:
                print(f"已索引 {len(indexed)}/{len(pages)} 页正文。", flush=True)
    if pending:
        index.index_new_pdf_pages(pdf, pending)
        indexed.update(meta["pdf_page"] for _, meta in pending)

    return {
        "textbook": manifest.title,
        "pdf_pages": manifest.pdf_pages,
        "expected_content_pages": len(pages),
        "indexed_content_pages": len(indexed),
        "indexed_chunks": index.collection.count(),
        "missing_cache_pages": sorted(unindexed - indexed),
        "blank_pdf_pages": blank_pages,
    }
