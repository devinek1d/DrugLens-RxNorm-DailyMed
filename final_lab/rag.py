"""Chunk documents and query dense embeddings in a local Chroma collection."""
import json
import re
from pathlib import Path
import chromadb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).parent

def build_index():
    encoder = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    db = chromadb.EphemeralClient()
    collection = db.create_collection("druglens_final", metadata={"hnsw:space": "cosine"})
    chunks = []
    for doc in json.loads((ROOT / "corpus.json").read_text(encoding="utf-8")):
        for i, part in enumerate(doc["text"].split("\n\n"), 1):
            product = part.split()[0].rstrip(":")
            chunks.append((f"{product}-v{doc['version']}-{i}", part,
                           {k: doc[k] for k in ("source", "version", "active")}))
    collection.add(ids=[c[0] for c in chunks], documents=[c[1] for c in chunks],
                   metadatas=[c[2] for c in chunks],
                   embeddings=encoder.encode([c[1] for c in chunks]).tolist())
    return encoder, collection

def search(index, question, top_k):
    encoder, collection = index
    result = collection.query(query_embeddings=encoder.encode([question]).tolist(),
                              n_results=min(top_k, collection.count()))
    return [dict(id=i, text=t, score=1-d, **m) for i,t,d,m in
            zip(result["ids"][0], result["documents"][0], result["distances"][0], result["metadatas"][0])]

def check_citations(answer, found):
    cited = set(re.findall(r"\[([A-Za-z0-9_-]+)\]", answer))
    return bool(cited) and cited <= {f["id"] for f in found if f["active"]}
