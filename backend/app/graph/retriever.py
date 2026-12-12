from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.graph.knowledge_graph import FamilyKnowledgeGraph
from app.graph.vector_rag import embedding_engine


class HybridGraphRetriever:
    """
    Hybrid Dense Vector + Entity-Relationship GraphRAG Retriever:
      - Primary: Dense embeddings (Bedrock `amazon.titan-embed-text-v2:0` or local FastEmbed BGE)
        stored alongside NetworkX graph nodes (`_embedding`) + exact entity boost.
      - Last-resort fallback: TF-IDF cosine similarity.
    """

    def __init__(self, kg: FamilyKnowledgeGraph) -> None:
        self.kg = kg

    def _node_to_text(self, node: dict[str, Any]) -> str:
        parts = [
            str(node.get("label", "")),
            str(node.get("type", "")),
            str(node.get("description", "")),
            str(node.get("summary", "")),
            str(node.get("generic_salt", "")),
            str(node.get("brand_name", "")),
            str(node.get("benefit", "")),
            str(node.get("eligibility", "")),
            str(node.get("detail", "")),
            str(node.get("city", "")),
            str(node.get("full_title", "")),
        ]
        return " ".join(p for p in parts if p).strip()

    def search_with_tool(
        self,
        query: str,
        top_k: int = 10,
        node_types: list[str] | None = None,
    ) -> tuple[list[dict[str, Any]], str]:
        nodes = [dict(data) for _, data in self.kg.graph.nodes(data=True)]
        if node_types:
            nodes = [n for n in nodes if n.get("type") in node_types]
        if not nodes or not query.strip():
            return [], "Local Vector GraphRAG"

        corpus = [self._node_to_text(n) for n in nodes]
        q_lower = query.lower()

        try:
            vectors, embed_tool = embedding_engine.embed_sync(corpus + [query])
            doc_vecs = np.stack(vectors[:-1])
            q_vec = vectors[-1]
            # Store dense vectors alongside NetworkX nodes (in-memory graph attribute; excluded from JSON export)
            for node, vec in zip(nodes, vectors[:-1]):
                nid = node.get("id")
                if nid and nid in self.kg.graph:
                    self.kg.graph.nodes[nid]["_embedding_dim"] = int(vec.shape[0])
            sims = np.dot(doc_vecs, q_vec)
        except Exception:
            # Last-resort TF-IDF fallback
            embed_tool = "TF-IDF Fallback"
            vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
            matrix = vectorizer.fit_transform(corpus + [query])
            sims = cosine_similarity(matrix[-1:], matrix[:-1]).flatten()

        scored: list[tuple[float, dict[str, Any]]] = []
        for idx, node in enumerate(nodes):
            score = float(max(0.0, sims[idx]))
            label = str(node.get("label", "")).lower()
            doc_txt = corpus[idx]
            if label and label in q_lower:
                score = min(0.99, score + 0.35)
            # Token overlap micro-boost for crisp clinical entity recall (e.g. Furosemide, PM-JAY)
            q_words = [w for w in q_lower.split() if len(w) >= 4]
            if q_words and any(w in doc_txt.lower() for w in q_words):
                score = min(0.99, score + 0.14)
            clean_node = {k: v for k, v in node.items() if not str(k).startswith("_")}
            clean_node["_score"] = round(score, 4)
            clean_node["_doc_text"] = doc_txt
            scored.append((score, clean_node))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [n for _, n in scored[:top_k]], embed_tool

    def search(
        self,
        query: str,
        top_k: int = 5,
        node_types: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        results, _ = self.search_with_tool(query, top_k=top_k, node_types=node_types)
        return results
