"""Chunk documents and query dense embeddings in a local Chroma collection."""
import json
import re
from uuid import uuid4
from pathlib import Path
import chromadb
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).parent

def load_documents():
    return json.loads((ROOT / "corpus.json").read_text(encoding="utf-8"))

def build_index():
    encoder = SentenceTransformer("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    db = chromadb.EphemeralClient()
    collection = db.create_collection(f"druglens_{uuid4().hex}", metadata={"hnsw:space": "cosine"})
    chunks = []
    for doc in load_documents():
        for i, part in enumerate(doc["text"].split("\n\n"), 1):
            product = doc["product"]
            chunks.append((f"{product}-v{doc['version']}-{i}", part,
                           {**{k: doc[k] for k in ("source", "version", "active", "url")}, "product": product}))
    collection.add(ids=[c[0] for c in chunks], documents=[c[1] for c in chunks],
                   metadatas=[c[2] for c in chunks],
                   embeddings=encoder.encode([c[1] for c in chunks]).tolist())
    return encoder, collection

def add_fragments(index, fragments):
    """Index source excerpts in this session's corpus with source and revision."""
    if not fragments:
        return
    encoder, collection = index
    collection.upsert(ids=[f["id"] for f in fragments],
                      documents=[f["text"] for f in fragments],
                      metadatas=[{**{k: f[k] for k in ("source", "version", "active", "url")},
                                  "fragment_id": f["id"]} for f in fragments],
                      embeddings=encoder.encode([f["text"] for f in fragments]).tolist())

def search(index, question, top_k, fragment_ids=None, product=None):
    encoder, collection = index
    filters = {"where": {"fragment_id": {"$in": fragment_ids}}} if fragment_ids else {}
    if product and not fragment_ids:
        filters = {"where": {"product": product}}
    count = len(fragment_ids) if fragment_ids else collection.count()
    result = collection.query(query_embeddings=encoder.encode([question]).tolist(),
                              n_results=min(top_k, count), **filters)
    return [dict(id=i, text=t, score=1-d, **m) for i,t,d,m in
            zip(result["ids"][0], result["documents"][0], result["distances"][0], result["metadatas"][0])]

def check_citations(answer, found):
    cited = set(re.findall(r"\[([A-Za-z0-9_-]+)\]", answer))
    return bool(cited) and cited <= {f["id"] for f in found if f["active"]}
