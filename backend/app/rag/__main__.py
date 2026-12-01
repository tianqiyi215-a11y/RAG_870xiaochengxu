import argparse
import json
from pathlib import Path

from app.core.config import BACKEND_DIR, Settings


def main() -> None:
    parser = argparse.ArgumentParser(description="本地学习资料索引和检索")
    parser.add_argument("--persist-dir", type=Path)
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="将 UTF-8 文本资料写入索引")
    ingest.add_argument("files", nargs="+", type=Path)
    ingest_pdf = commands.add_parser("ingest-pdf", help="按章节导入指定范围的 PDF 页")
    ingest_pdf.add_argument("file", type=Path)
    ingest_pdf.add_argument("--pages", type=int, nargs=2, required=True, metavar=("START", "END"))
    ingest_pdf.add_argument("--chapter", required=True)
    ingest_pdf.add_argument(
        "--reviewed-excerpt", type=Path, help="补入单页校对摘录（UTF-8 文本）"
    )
    search = commands.add_parser("search", help="检索相关片段")
    search.add_argument("query")
    search.add_argument("--limit", default=3, type=int)
    textbook = commands.add_parser("extract-textbook", help="提取并逐页缓存整本教材")
    textbook.add_argument("file", type=Path)
    textbook.add_argument("--cache-dir", type=Path, default=BACKEND_DIR / "tmp/textbook-ocr")
    textbook.add_argument("--workers", type=int, default=4)
    build = commands.add_parser("build-textbook", help="从逐页缓存建立单教材向量索引")
    build.add_argument("file", type=Path)
    build.add_argument("--manifest", type=Path, default=BACKEND_DIR / "textbook.json")
    build.add_argument("--cache-dir", type=Path, default=BACKEND_DIR / "tmp/textbook-ocr")
    build.add_argument("--seed-index", type=Path, help="保留相同教材已有的 OCR 片段与校对摘录")
    build.add_argument("--available-only", action="store_true", help="索引已提取的正文页")
    references = commands.add_parser("build-references", help="将补充教材和讲义写入独立索引")
    references.add_argument("source_dir", type=Path)
    references.add_argument("--manifest", type=Path, default=BACKEND_DIR / "references.json")
    references.add_argument("--cache-dir", type=Path, default=BACKEND_DIR / "tmp/textbook-ocr")
    references.add_argument("--workers", type=int, default=4)
    references.add_argument("--document", action="append", help="只处理指定 PDF 文件名，可重复")

    args = parser.parse_args()
    try:
        if args.command == "extract-textbook":
            from app.rag.textbook import extract_book

            cache = extract_book(args.file.resolve(), args.cache_dir.resolve(), args.workers)
            print(cache)
            return
        from app.rag.index import StudyIndex
        from app.rag.references import CATALOG, build_reference, read_references

        settings = Settings()
        directory = args.persist_dir or (
            settings.reference_path if args.command == "build-references" else settings.chroma_path
        )
        index = StudyIndex((BACKEND_DIR / directory).resolve())
        marker = index.persist_dir / "textbook-index.json"
        if (index.persist_dir / CATALOG).is_file() and args.command in {"ingest", "ingest-pdf", "build-textbook"}:
            raise ValueError("补充资料索引请使用 build-references。")
        if marker.is_file() and args.command == "ingest":
            raise ValueError("整本教材索引只支持该教材，其他文本请用独立索引。")
        if marker.is_file() and args.command == "ingest-pdf":
            from app.rag.textbook import TextbookManifest, pdf_sha256

            manifest = TextbookManifest.model_validate_json(marker.read_text(encoding="utf-8"))
            if pdf_sha256(args.file) != manifest.sha256:
                raise ValueError("整本教材索引只支持该教材。")
            source = index.collection.get(limit=1, include=["metadatas"])["metadatas"] or []
            if source and source[0]["source"] != args.file.name:
                raise ValueError("请使用建立该索引时的 PDF 文件名。")
            start, end = args.pages
            if not manifest.pdf_page_offset < start <= end <= (
                manifest.pdf_page_offset + manifest.last_printed_page
            ):
                raise ValueError("请导入教材目录指定的正文页。")
        if args.command == "build-references":
            documents = read_references(args.manifest)
            names = args.document or list(documents)
            if unknown := set(names) - documents.keys():
                raise ValueError(f"资料清单中找不到：{'、'.join(sorted(unknown))}。")
            result = [
                build_reference(documents[name], args.source_dir, args.cache_dir.resolve(), index, args.workers)
                for name in dict.fromkeys(names)
            ]
        elif args.command == "build-textbook":
            from app.rag.textbook import build_book_index

            seed = None
            if args.seed_index:
                seed_path = (BACKEND_DIR / args.seed_index).resolve()
                if not (seed_path / "chroma.sqlite3").is_file():
                    raise ValueError("未找到要保留的已有索引。")
                seed = StudyIndex(seed_path)
            result = build_book_index(
                args.file.resolve(),
                args.manifest.resolve(),
                args.cache_dir.resolve(),
                index,
                seed=seed,
                available_only=args.available_only,
            )
        elif args.command == "ingest":
            result = [
                {"source": file.name, "chunks": index.index_file(file)}
                for file in args.files
            ]
        elif args.command == "ingest-pdf":
            from app.rag.pdf import read_pdf_pages

            start, end = args.pages
            result = [
                {
                    "source": args.file.name,
                    **citation,
                    "chunks": index.index_text(args.file, content, citation) if content else 0,
                }
                for content, citation in read_pdf_pages(
                    args.file,
                    start,
                    end,
                    args.chapter,
                    reviewed_excerpt=args.reviewed_excerpt,
                )
            ]
        else:
            result = index.search(args.query, args.limit)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"索引操作失败。{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
