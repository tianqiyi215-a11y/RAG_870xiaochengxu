import json
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field, TypeAdapter, model_validator

from app.rag.textbook import extract_book, pdf_sha256

if TYPE_CHECKING:
    from app.rag.index import PageCitation, StudyIndex

CATALOG = "reference-index.json"


class ReferenceDocument(BaseModel):
    file: str = Field(min_length=1)
    title: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    first_pdf_page: int = Field(ge=1)
    last_pdf_page: int = Field(ge=1)
    first_printed_page: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_file_and_pages(self) -> "ReferenceDocument":
        file = Path(self.file)
        if (
            file.anchor or ".." in file.parts or file.suffix.lower() != ".pdf"
            or self.last_pdf_page < self.first_pdf_page
        ):
            raise ValueError("补充资料须指定资料目录内的 PDF 和有效页码范围。")
        return self

    def printed_page(self, pdf_page: int) -> int | None:
        if self.first_printed_page is not None and self.first_pdf_page <= pdf_page <= self.last_pdf_page:
            return self.first_printed_page + pdf_page - self.first_pdf_page
        return None


def read_references(path: Path) -> dict[str, ReferenceDocument]:
    documents = TypeAdapter(list[ReferenceDocument]).validate_json(path.read_text(encoding="utf-8-sig"))
    by_filename = {Path(document.file).name: document for document in documents}
    if len(by_filename) != len(documents):
        raise ValueError("补充资料清单中的 PDF 文件名须唯一。")
    return by_filename


def build_reference(
    document: ReferenceDocument, source_dir: Path, cache_root: Path, index: "StudyIndex",
    workers: int,
) -> dict:
    from pypdfium2 import PdfDocument

    if index.textbook is not None:
        raise ValueError("补充资料须使用独立索引目录。")
    pdf = (source_dir / document.file).resolve()
    if not pdf.is_relative_to(source_dir.resolve()) or pdf_sha256(pdf) != document.sha256:
        raise ValueError(f"{document.title} 的 PDF 与清单不匹配。")
    with PdfDocument(pdf) as file:
        if len(file) < document.last_pdf_page:
            raise ValueError(f"{document.title} 的页码超出 PDF 范围。")

    cache = extract_book(pdf, cache_root, workers)
    marker = index.persist_dir / CATALOG
    catalog = read_references(marker) if marker.is_file() else {}
    if pdf.name in catalog and catalog[pdf.name] != document:
        raise ValueError("资料清单与已有索引不同，请使用新索引目录。")
    stored = index.collection.get(where={"source": pdf.name}, include=["metadatas"])["metadatas"] or []
    if any(
        meta.get("reference_sha256") != document.sha256
        or not document.first_pdf_page <= meta["pdf_page"] <= document.last_pdf_page
        or meta.get("page_label") != (
            str(printed) if (printed := document.printed_page(meta["pdf_page"])) is not None else None
        )
        for meta in stored
    ):
        raise ValueError("索引中存在同名的其他资料，请使用新索引目录。")

    present = {meta["pdf_page"] for meta in stored}
    blank = []
    pending: list[tuple[str, PageCitation]] = []
    for page in range(document.first_pdf_page, document.last_pdf_page + 1):
        if page in present:
            continue
        row = json.loads((cache / f"{page:04d}.json").read_text(encoding="utf-8"))
        citation = row["citation"]
        if citation["pdf_page"] != page:
            raise ValueError(f"{document.title} 的缓存页序不符。")
        printed_page = document.printed_page(page)
        lines = row["text"].strip().splitlines()
        if printed_page is not None and lines:
            if lines[0].strip() == str(printed_page):
                lines = lines[1:]
            if lines and lines[-1].strip() == str(printed_page):
                lines.pop()
        text = "\n".join(lines).strip()
        if not text:
            blank.append(page)
            continue
        citation.pop("page_label", None)
        if printed_page is not None:
            citation["page_label"] = str(printed_page)
        citation["chapter"] = document.title
        citation["reference_sha256"] = document.sha256
        pending.append((text, citation))
        if len(pending) == 16:
            index.index_new_pdf_pages(pdf, pending)
            present.update(metadata["pdf_page"] for _, metadata in pending)
            pending.clear()
            if len(present) % 80 == 0:
                print(f"{document.title} 已索引 {len(present)} 页。", flush=True)
    if pending:
        index.index_new_pdf_pages(pdf, pending)
        present.update(metadata["pdf_page"] for _, metadata in pending)
    if not present:
        raise ValueError(f"{document.title} 没有可索引的正文。")

    catalog[pdf.name] = document
    staging = marker.with_suffix(".tmp")
    staging.write_text(
        json.dumps([item.model_dump() for item in catalog.values()], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    staging.replace(marker)
    return {"title": document.title, "indexed_pages": len(present), "blank_pdf_pages": blank}
