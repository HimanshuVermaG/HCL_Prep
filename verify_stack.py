"""Offline smoke test with synthetic passages and a temporary Chroma database."""
import os
import multiprocessing
import tempfile
from typing import TypedDict

os.environ.update(HF_HUB_OFFLINE="1", ANONYMIZED_TELEMETRY="FALSE",
                  LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")

import chromadb
from langgraph.graph import END, START, StateGraph
from streamlit.testing.v1 import AppTest


class Search(TypedDict, total=False):
    vector: list[float]
    passage: str


def store(directory, docs, vectors):
    db = chromadb.PersistentClient(path=directory)
    collection = db.create_collection("smoke", embedding_function=None)
    collection.add(ids=["rules", "fees"], documents=docs, embeddings=vectors)


def verify(directory: str):
    from sentence_transformers import SentenceTransformer

    docs = ["Exam entry requires 75% attendance.", "Hostel fees are due in August."]
    model = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu", local_files_only=True)
    vectors = model.encode(docs + ["What attendance is required for exams?"],
                           normalize_embeddings=True)
    assert vectors.shape == (3, 384)
    # Exit the writer before opening a fresh client to check disk persistence.
    writer = multiprocessing.get_context("spawn").Process(
        target=store, args=(directory, docs, vectors[:2].tolist())
    )
    writer.start()
    writer.join()
    if writer.exitcode != 0:
        raise RuntimeError("ChromaDB writer failed")
    db = chromadb.PersistentClient(path=directory)
    collection = db.get_collection("smoke", embedding_function=None)
    assert collection.count() == 2
    print("BGE Small and ChromaDB passed. Reopened two records.")

    def retrieve(state: Search):
        hits = collection.query(query_embeddings=[state["vector"]], n_results=1)
        return {"passage": hits["documents"][0][0]}

    graph = StateGraph(Search)
    graph.add_node("retrieve", retrieve)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", END)
    result = graph.compile().invoke({"vector": vectors[2].tolist()})
    assert result["passage"] == docs[0]
    print("LangGraph retrieved the attendance passage.")

    def display(passage):
        import streamlit as st
        st.success(passage)

    ui = AppTest.from_function(display, args=(result["passage"],)).run(timeout=15)
    assert not ui.exception and ui.success[0].value == docs[0]
    print("Streamlit rendered the retrieved passage.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        verify(directory)
