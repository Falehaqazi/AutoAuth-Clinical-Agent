# backend/policy_store.py
# FAISS-backed retrieval over the SynthPA-60 payer policy corpus.

import json, os
from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POLICY_PATH = os.getenv("SYNTHPA_POLICIES", os.path.join(_REPO_ROOT, "synthpa60", "policies.jsonl"))


def _render(p: dict) -> str:
    """Flatten one policy record into the prose a reviewer would actually read."""
    L = [f"POLICY {p['policy_id']}: {p['title']} ({p['code_system']} {p['code']})",
         "Prior authorization required."]
    if p.get("required"):
        L.append("ALL of the following are required:")
        L += [f"  {k}. {v}" for k, v in p["required"].items()]
    if p.get("any_of"):
        L.append("AND AT LEAST ONE of the following:")
        L += [f"  {k}. {v}" for k, v in p["any_of"].items()]
    if p.get("exclusions"):
        L.append("Deny or exclude if ANY of the following apply:")
        L += [f"  {k}. {v}" for k, v in p["exclusions"].items()]
    return "\n".join(L)


_vectorstore = None
_policies = None


def load_policies():
    global _policies
    if _policies is None:
        with open(POLICY_PATH) as f:
            _policies = [json.loads(l) for l in f if l.strip()]
    return _policies


class _OnnxMiniLM(Embeddings):
    """ONNX export of all-MiniLM-L6-v2, for hosts too small for PyTorch."""

    def __init__(self):
        from fastembed import TextEmbedding
        self._model = TextEmbedding("sentence-transformers/all-MiniLM-L6-v2", threads=1)
        # Match the 256-token limit of the PyTorch build.
        self._model.model.tokenizer.enable_truncation(max_length=256)

    def embed_documents(self, texts):
        return [v.tolist() for v in self._model.embed(texts, batch_size=8)]

    def embed_query(self, text):
        return self.embed_documents([text])[0]


def _build_embeddings():
    """The evaluation uses the PyTorch build, which is the default. The hosted
    demo sets AUTOAUTH_EMBEDDINGS=onnx because PyTorch needs more than 512 MB."""
    if os.getenv("AUTOAUTH_EMBEDDINGS") == "onnx":
        return _OnnxMiniLM()
    return HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")


def get_vectorstore():
    """Build the FAISS index once and cache it."""
    global _vectorstore
    if _vectorstore is not None:
        return _vectorstore

    splitter = RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=50)
    texts, metas = [], []
    for p in load_policies():
        body = _render(p)
        header = f"POLICY {p['policy_id']}: {p['title']} ({p['code_system']} {p['code']})"
        for i, chunk in enumerate(splitter.split_text(body)):
            # Re-attach the header so a mid-policy chunk stays attributable.
            texts.append(chunk if chunk.startswith("POLICY ") else f"{header}\n{chunk}")
            metas.append({"policy_id": p["policy_id"], "code": p["code"],
                          "title": p["title"], "chunk_id": f"{p['policy_id']}_{i}"})

    _vectorstore = FAISS.from_texts(texts, _build_embeddings(), metadatas=metas)
    return _vectorstore


def retrieve_relevant_policy(query: str, k: int = 3) -> str:
    """Top-k policy chunks as a single prompt-ready string."""
    return "\n\n---\n\n".join(d.page_content for d in get_vectorstore().similarity_search(query, k=k))


def retrieve_with_scores(query: str, k: int = 3):
    """Same retrieval, but returns (text, chunk_ids, policy_ids, scores) for the eval harness."""
    hits = get_vectorstore().similarity_search_with_score(query, k=k)
    text = "\n\n---\n\n".join(d.page_content for d, _ in hits)
    return (text,
            [d.metadata["chunk_id"] for d, _ in hits],
            [d.metadata["policy_id"] for d, _ in hits],
            [float(s) for _, s in hits])
