from pathlib import Path

CHUNK_SIZE = 350
CHUNK_OVERLAP = 60


def read_document(path: Path) -> str:
    if path.suffix.lower() not in {".txt", ".md"}:
        raise ValueError("当前支持 UTF-8 编码的 .txt 和 .md 文件。")

    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise ValueError("文件没有可索引的文本。")
    return text


def split_document(text: str) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))
        if end < len(text):
            paragraph_end = text.rfind("\n", start + CHUNK_SIZE // 2, end)
            if paragraph_end != -1:
                end = paragraph_end + 1

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end == len(text):
            break
        start = end - CHUNK_OVERLAP
    return chunks
