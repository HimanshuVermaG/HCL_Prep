"""One local encoder and one persistent Chroma collection per application."""

MODEL = "BAAI/bge-small-en-v1.5"


class Index:
    def __init__(self, path):
        import chromadb
        from chromadb.config import Settings

        self.client = chromadb.PersistentClient(
            path=str(path), settings=Settings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(
            "university_bge_small_en_v15", embedding_function=None,
            metadata={"hnsw:space": "cosine", "model": MODEL},
        )
        self._encoder = None

    @property
    def encoder(self):
        if self._encoder is None:
            from sentence_transformers import SentenceTransformer
            self._encoder = SentenceTransformer(MODEL, device="cpu", local_files_only=True)
        return self._encoder

    @property
    def tokenizer(self):
        return self.encoder.tokenizer

    def encode(self, texts):
        return self.encoder.encode(texts, batch_size=8, normalize_embeddings=True,
                                   show_progress_bar=False).tolist()

    def publish(self, source, chunks):
        for i in range(0, len(chunks), 32):
            batch = chunks[i:i+32]
            texts = [c.search for c in batch]
            self.collection.upsert(
                ids=[c.chunk_id for c in batch], documents=texts, embeddings=self.encode(texts),
                metadatas=[dict(doc_id=source.doc_id, version=source.version, page=c.page,
                                section=c.section) for c in batch],
            )
        stored = self.collection.get(where={"doc_id": source.doc_id}, include=["documents"])
        if dict(zip(stored["ids"], stored["documents"], strict=True)) != {
            c.chunk_id: c.search for c in chunks
        }:
            raise RuntimeError("Incomplete Chroma write")

    def discard(self, doc_id):
        self.collection.delete(where={"doc_id": doc_id})

    def rank(self, question, allowed, limit):
        if not allowed:
            return []
        response = self.collection.query(
            query_embeddings=self.encode([question]), where={"doc_id": {"$in": sorted(allowed)}},
            n_results=limit, include=["distances"])
        return list(zip(response["ids"][0], response["distances"][0], strict=True))
