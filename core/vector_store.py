from functools import lru_cache
from uuid import uuid4


@lru_cache(maxsize=1)
def get_embeddings():
    from langchain_huggingface import HuggingFaceEmbeddings
    return HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        model_kwargs={"device": "cpu"},
    )


def build_vector_store(transcript):
    from langchain_chroma import Chroma
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    chunks = splitter.split_text(transcript)
    if not chunks:
        raise ValueError("Cannot index an empty transcript.")
    store = Chroma(collection_name="meeting_" + uuid4().hex,
                   embedding_function=get_embeddings())
    try:
        for start in range(0, len(chunks), 128):
            store.add_texts(chunks[start:start + 128])
    except Exception:
        store.delete_collection()
        raise
    return store


def get_retriever(vector_store, k=4):
    return vector_store.as_retriever(search_kwargs={"k": k})
