from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from app.rag.documents import read_document

if TYPE_CHECKING:
    from app.rag.index import PageCitation


def read_pdf_pages(
    path: Path,
    start: int,
    end: int,
    chapter: str,
    *,
    reviewed_excerpt: Path | None = None,
    ocr_threads: int = 4,
    ocr_scale: float = 2.5,
) -> Iterator[tuple[str, PageCitation]]:
    try:
        from pypdfium2 import PdfDocument, PdfiumError
        from rapidocr import RapidOCR
    except ImportError as exc:
        raise ValueError("PDF 导入需要先安装 requirements-ocr.txt。") from exc

    if path.suffix.lower() != ".pdf" or not chapter.strip():
        raise ValueError("请提供 PDF 文件和非空的章节名称。")
    if reviewed_excerpt is not None and start != end:
        raise ValueError("每份校对摘录必须对应一个 PDF 页码。")

    ocr = None
    try:
        with PdfDocument(path) as pdf:
            if not 1 <= start <= end <= len(pdf):
                raise ValueError(f"页码范围须在 1 到 {len(pdf)} 之间，起始页不能大于结束页。")

            for number in range(start, end + 1):
                citation: PageCitation = {"chapter": chapter.strip(), "pdf_page": number}
                label = pdf.get_page_label(number - 1)
                if label:
                    citation["page_label"] = label

                if reviewed_excerpt is not None:
                    citation["extraction"] = "reviewed_excerpt"
                    yield read_document(reviewed_excerpt), citation
                    continue

                page = pdf[number - 1]
                try:
                    text = page.get_textpage().get_text_bounded().strip()
                    citation["extraction"] = "text"
                    if not text:
                        if ocr is None:
                            ocr = RapidOCR(
                                params={
                                    "Global.log_level": "warning",
                                    "EngineConfig.onnxruntime.intra_op_num_threads": ocr_threads,
                                    "EngineConfig.onnxruntime.inter_op_num_threads": 1,
                                }
                            )
                        result = ocr(page.render(scale=ocr_scale).to_pil())
                        text = "\n".join(result.txts or ()).strip()
                        citation["extraction"] = "ocr"
                finally:
                    page.close()
                yield text, citation
    except PdfiumError as exc:
        raise ValueError(f"无法打开或读取 PDF：{exc}") from exc
