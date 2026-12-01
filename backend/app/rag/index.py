import json
from hashlib import sha256
from pathlib import Path
from typing import Sequence, TypedDict

import chromadb
from chromadb.config import Settings as ChromaSettings
from fastembed import TextEmbedding

from app.core.config import BACKEND_DIR
from app.rag.documents import CHUNK_OVERLAP, read_document, split_document

MODEL_NAME = "BAAI/bge-small-zh-v1.5"
COLLECTION_NAME = "study_materials_bge_small_zh_v15"
HNSW_SYNC_THRESHOLD = 25000


class PageCitation(TypedDict, total=False):
    chapter: str
    pdf_page: int
    page_label: str
    extraction: str


class SearchHit(PageCitation):
    source: str
    chunk: int
    text: str
    distance: float


class StudyIndex:
    def __init__(self, persist_dir: Path) -> None:
        self.persist_dir = persist_dir
        self.client = chromadb.PersistentClient(
            path=str(persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            configuration={"hnsw": {"space": "cosine", "sync_threshold": HNSW_SYNC_THRESHOLD}},
            embedding_function=None,
        )
        marker = persist_dir / "textbook-index.json"
        self.textbook = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else None
        self.chapter_titles = [title for _, title in self.textbook["chapters"]] if self.textbook else []
        self._embedding: TextEmbedding | None = None

    @property
    def embedding(self) -> TextEmbedding:
        if self._embedding is None:
            self._embedding = TextEmbedding(
                model_name=MODEL_NAME,
                cache_dir=str(BACKEND_DIR / ".model-cache"),
                threads=2,
            )
        return self._embedding

    def index_file(self, path: Path) -> int:
        source_path = path.resolve()
        return self.index_text(source_path, read_document(source_path))

    def index_text(
        self, source_path: Path, text: str, citation: PageCitation | None = None
    ) -> int:
        source_id, ids, chunks, metadatas = self._records(source_path, text, citation or {})
        previous_ids = self.collection.get(
            where={"source_id": source_id}, include=[]
        )["ids"]

        batch_size = min(self.client.get_max_batch_size(), 128)
        for start in range(0, len(chunks), batch_size):
            end = start + batch_size
            self._upsert(ids[start:end], chunks[start:end], metadatas[start:end])

        stale_ids = sorted(set(previous_ids) - set(ids))
        for start in range(0, len(stale_ids), batch_size):
            self.collection.delete(ids=stale_ids[start:start + batch_size])
        return len(chunks)

    def index_new_pdf_pages(
        self, source_path: Path, pages: Sequence[tuple[str, PageCitation]]
    ) -> int:
        ids, chunks, metadatas = [], [], []
        for text, citation in pages:
            _, page_ids, page_chunks, page_metadatas = self._records(source_path, text, citation)
            ids.extend(page_ids)
            chunks.extend(page_chunks)
            metadatas.extend(page_metadatas)
        if ids:
            if len(ids) > self.client.get_max_batch_size():
                raise ValueError("PDF 页批次超过 ChromaDB 的写入上限。")
            self._upsert(ids, chunks, metadatas)
        return len(chunks)

    @staticmethod
    def _records(
        source_path: Path, text: str, citation: PageCitation
    ) -> tuple[str, list[str], list[str], list[dict]]:
        chunks = split_document(text)
        source_key = str(source_path.resolve())
        if "pdf_page" in citation:
            source_key += f"\0{citation['pdf_page']}"
            if citation.get("extraction") == "reviewed_excerpt":
                source_key += "\0reviewed_excerpt"
        source_id = sha256(source_key.encode("utf-8")).hexdigest()
        ids = [f"{source_id}:{number}" for number in range(1, len(chunks) + 1)]
        metadatas = [
            {"source_id": source_id, "source": source_path.name, "chunk": number, **citation}
            for number in range(1, len(chunks) + 1)
        ]
        return source_id, ids, chunks, metadatas

    def _upsert(self, ids: list[str], chunks: list[str], metadatas: list[dict]) -> None:
        self.collection.upsert(
            ids=ids,
            documents=chunks,
            embeddings=[
                vector.tolist() for vector in self.embedding.passage_embed(chunks, batch_size=16)
            ],
            metadatas=metadatas,
        )

    def search(
        self, query: str, limit: int = 3, *, where: dict | None = None
    ) -> list[SearchHit]:
        query = query.strip()
        if not query or limit < 1:
            raise ValueError("请输入查询文本，并将返回数量设为正整数。")

        count = self.collection.count()
        if count == 0:
            return []

        vector = next(self.embedding.query_embed(query)).tolist()
        results = self.collection.query(
            query_embeddings=[vector],
            n_results=min(limit, count),
            where=where,
            include=["documents", "metadatas", "distances"],
        )
        documents = results["documents"]
        metadatas = results["metadatas"]
        distances = results["distances"]
        assert documents is not None and metadatas is not None and distances is not None
        return [
            SearchHit(
                source=str(metadata["source"]),
                chunk=int(metadata["chunk"]),
                text=document,
                distance=distance,
                **{
                    name: metadata[name]
                    for name in PageCitation.__annotations__
                    if name in metadata
                },
            )
            for document, metadata, distance in zip(
                documents[0], metadatas[0], distances[0], strict=True
            )
        ]

    def adjacent_text(self, hit: SearchHit) -> str:
        if hit.get("pdf_page") is None or hit.get("extraction") not in {"ocr", "text"}:
            return hit["text"]
        return "\n".join(self._adjacent_chunks(hit)) or hit["text"]

    def printed_page(self, hit: SearchHit) -> int | None:
        if self.textbook is None or hit.get("pdf_page") is None:
            return None
        page = hit["pdf_page"] - self.textbook["pdf_page_offset"]
        if 1 <= page <= self.textbook["last_printed_page"] and hit.get("page_label") == str(page):
            return page
        return None

    def excerpt(self, hit: SearchHit) -> str:
        chunks = self._adjacent_chunks(hit)
        if not chunks:
            return hit["text"]
        text = chunks[0]
        for chunk in chunks[1:]:
            limit = min(CHUNK_OVERLAP, len(text), len(chunk))
            overlap = next(
                (size for size in range(limit, 11, -1) if text.endswith(chunk[:size])),
                0,
            )
            text += chunk[overlap:] if overlap else "\n" + chunk
        return text

    def _adjacent_chunks(self, hit: SearchHit) -> list[str]:
        result = self.collection.get(
            where={"$and": [
                {"source": hit["source"]},
                {"pdf_page": hit["pdf_page"]},
                {"extraction": hit["extraction"]},
                {"chunk": {"$gte": hit["chunk"] - 1}},
                {"chunk": {"$lte": hit["chunk"] + 1}},
            ]},
            include=["documents", "metadatas"],
        )
        passages = sorted(
            (meta["chunk"], text)
            for meta, text in zip(result["metadatas"] or [], result["documents"] or [])
        )
        return [text for _, text in passages]
