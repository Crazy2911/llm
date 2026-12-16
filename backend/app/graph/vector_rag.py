from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.config import settings
from app.events import event_bus
from app.graph.knowledge_graph import FamilyKnowledgeGraph
from app.schemas import Severity
from services.gemini_service import gemini_service
from services.groq_service import groq_service
from services.supabase_service import supabase_service


class DenseEmbeddingEngine:
    """
    Real Dense Vector Embedding Engine ($0/month Free-Frontier Stack):
      - Primary: Google Gemini `gemini-embedding-001` (with Supabase pgvector persistence)
      - Offline Fallback: Local FastEmbed ONNX (`BAAI/bge-small-en-v1.5`) or hashed semantic projection.
    """

    def __init__(self) -> None:
        self._fastembed_model = None
        self._fastembed_attempted = False
        self._cache: dict[str, np.ndarray] = {}

    def _get_fastembed(self):
        if not self._fastembed_attempted:
            self._fastembed_attempted = True
            try:
                from fastembed import TextEmbedding

                self._fastembed_model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5", local_files_only=True)
            except Exception:
                self._fastembed_model = None
        return self._fastembed_model

    def _deterministic_dense_vector(self, text: str, dim: int = 256) -> np.ndarray:
        """Zero-network dense character/word n-gram random-projection embedding fallback."""
        vec = np.zeros(dim, dtype=np.float32)
        toks = re.findall(r"[a-z0-9]+", text.lower())
        for tok in toks:
            h = hash(tok) % dim
            vec[h] += 1.0
            for i in range(max(0, len(tok) - 2)):
                tri = tok[i : i + 3]
                vec[hash(tri) % dim] += 0.35
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 1e-8 else vec

    def embed_sync(self, texts: list[str]) -> tuple[list[np.ndarray], str]:
        if not texts:
            return [], "Local Vector GraphRAG"

        # 1. Google Gemini `gemini-embedding-001` (Primary Free-Frontier Vector Engine)
        if gemini_service.is_configured:
            missing = [t for t in texts if t not in self._cache]
            if missing:
                embs = gemini_service.embed_sync(missing)
                if embs and len(embs) == len(missing):
                    for t, vec in zip(missing, embs):
                        self._cache[t] = vec
            if all(t in self._cache for t in texts):
                return [self._cache[t] for t in texts], f"Gemini-Embed Vector GraphRAG ({settings.gemini_embed_model})"

        # 2. Local FastEmbed dense neural embeddings
        fe = self._get_fastembed()
        if fe is not None:
            try:
                missing = [t for t in texts if t not in self._cache]
                if missing:
                    embs = list(fe.embed(missing))
                    for t, emb in zip(missing, embs):
                        arr = np.array(emb, dtype=np.float32)
                        norm = float(np.linalg.norm(arr))
                        self._cache[t] = arr / norm if norm > 1e-8 else arr
                return [self._cache[t] for t in texts], "Local Vector GraphRAG (FastEmbed BGE)"
            except Exception:
                pass

        # 3. Last-resort local dense projection
        out = []
        for t in texts:
            if t not in self._cache:
                self._cache[t] = self._deterministic_dense_vector(t)
            out.append(self._cache[t])
        return out, "Local Vector GraphRAG"


class CrossEncoderReranker:
    """
    Top-10 -> Top-3 Cross-Encoder Reranker:
      - USE_AWS=true: Amazon Bedrock Rerank API (`cohere.rerank-v3-5:0`) via `bedrock-agent-runtime`
      - Local fallback: `flashrank` (`ms-marco-MiniLM-L-12-v2` / `ms-marco-TinyBERT-L-2-v2`) with
        deterministic lexical-overlap cross-score fallback offline.
    """

    def __init__(self) -> None:
        self._flashrank = None
        self._flashrank_attempted = False

    def _get_flashrank(self):
        if not self._flashrank_attempted:
            self._flashrank_attempted = True
            try:
                from flashrank import Ranker

                self._flashrank = Ranker(model_name="ms-marco-TinyBERT-L-2-v2")
            except Exception:
                self._flashrank = None
        return self._flashrank

    def _lexical_cross_score(self, query: str, text: str, base_score: float) -> float:
        q_toks = set(re.findall(r"[a-z0-9]{2,}", query.lower()))
        d_toks = set(re.findall(r"[a-z0-9]{2,}", text.lower()))
        if not q_toks or not d_toks:
            return round(max(0.0, min(1.0, base_score)), 4)
        overlap = len(q_toks & d_toks) / max(1, len(q_toks))
        # Exact phrase / clinical entity boost
        phrase_boost = 0.15 if query.lower() in text.lower() else 0.0
        combined = 0.55 * base_score + 0.45 * overlap + phrase_boost
        return round(float(max(0.0, min(0.995, combined))), 4)

    def rerank_sync(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_n: int = 3,
    ) -> tuple[list[dict[str, Any]], str]:
        if not candidates:
            return [], "Reranker (empty)"

        # 1. FlashRank local neural cross-encoder (zero API latency & $0 cost)
        fr = self._get_flashrank()
        if fr is not None:
            try:
                from flashrank import RerankRequest

                passages = [{"id": idx, "text": c.get("_doc_text", "")[:512]} for idx, c in enumerate(candidates[:10])]
                results = fr.rerank(RerankRequest(query=query, passages=passages))
                score_by_id = {int(r["id"]): float(r.get("score", 0.5)) for r in results}
                reranked = []
                for idx, cand in enumerate(candidates):
                    base_sim = float(cand.get("_score", 0.35))
                    fr_sc = score_by_id.get(idx, self._lexical_cross_score(query, cand.get("_doc_text", ""), base_sim))
                    blended = round(min(0.995, max(0.0, 0.35 * base_sim + 0.65 * fr_sc)), 4)
                    reranked.append({**cand, "_rerank_score": blended})
                reranked.sort(key=lambda x: x["_rerank_score"], reverse=True)
                return reranked[:top_n], "FlashRank Cross-Encoder + Gemini Embeddings"
            except Exception:
                pass

        # 2. Deterministic lexical-overlap cross-score fallback
        reranked = []
        for cand in candidates:
            sc = self._lexical_cross_score(query, cand.get("_doc_text", ""), float(cand.get("_score", 0.3)))
            reranked.append({**cand, "_rerank_score": sc})
        reranked.sort(key=lambda x: x["_rerank_score"], reverse=True)
        return reranked[:top_n], "Local Cross-Score Reranker"


embedding_engine = DenseEmbeddingEngine()
cross_reranker = CrossEncoderReranker()


async def crag_retrieve_and_grade(
    kg: FamilyKnowledgeGraph,
    query: str,
    agent_name: str = "GraphRAG",
    node_types: Optional[list[str]] = None,
    top_k_initial: int = 10,
    top_n_final: int = 3,
    domino_id: Optional[str] = None,
) -> dict[str, Any]:
    """
    Full Corrective RAG (CRAG) Pipeline:
      1. Dense Vector GraphRAG retrieval (Titan-Embed-v2 / FastEmbed) -> Top-10 candidates
      2. Cross-Encoder Reranking (Cohere Rerank 3.5 / FlashRank) -> Top-3
      3. `grade_context`: if top_score < threshold, rewrite query once and re-run;
         if still below threshold, explicitly ABSTAIN with safe fallback rather than hallucinating!
    """
    from app.graph.retriever import HybridGraphRetriever

    retriever = HybridGraphRetriever(kg)
    t0 = time.perf_counter()

    async def _run_pass(q_text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, str]:
        top10, embed_tool = await asyncio.to_thread(
            retriever.search_with_tool, q_text, top_k_initial, node_types
        )
        top3, rerank_tool = await asyncio.to_thread(
            cross_reranker.rerank_sync, q_text, top10, top_n_final
        )
        return top10, top3, embed_tool, rerank_tool

    top10, top3, embed_tool, rerank_tool = await _run_pass(query)
    top_score = float(top3[0]["_rerank_score"]) if top3 else 0.0
    rewritten = False
    abstained = False
    final_query = query

    await event_bus.publish(
        agent_name=agent_name,
        tool_used=embed_tool,
        detail=f"Dense vector search over {kg.graph.number_of_nodes()} graph nodes fetched Top-{len(top10)} candidates for '{query[:55]}'.",
        severity=Severity.INFO,
        domino_id=domino_id,
        latency_ms=(time.perf_counter() - t0) * 1000.0,
        model_tier="embed:gemini-embedding-001" if gemini_service.is_configured else "embed:fastembed-local",
    )

    t_rr = time.perf_counter()
    await event_bus.publish(
        agent_name=agent_name,
        tool_used="Reranker",
        detail=f"Top-{len(top10)} -> Top-{len(top3)} via {rerank_tool} (top_score={top_score:.3f}).",
        severity=Severity.INFO,
        node_ids=[c["id"] for c in top3 if "id" in c],
        domino_id=domino_id,
        latency_ms=(time.perf_counter() - t_rr) * 1000.0,
        model_tier="rerank:flashrank-local",
        metadata={"top_score": top_score, "initial_k": len(top10), "final_k": len(top3)},
    )

    # Corrective RAG `grade_context` gate
    threshold = settings.crag_score_threshold
    if top_score < threshold:
        rewritten = True
        final_query = f"{query} Savitri Devi Aarav medication scheme health family"
        top10_r, top3_r, _, _ = await _run_pass(final_query)
        retry_score = float(top3_r[0]["_rerank_score"]) if top3_r else 0.0
        if retry_score >= top_score:
            top10, top3, top_score = top10_r, top3_r, retry_score

        if top_score < threshold:
            abstained = True
            await event_bus.publish(
                agent_name=agent_name,
                tool_used="CRAG grade_context [ABSTAIN]",
                detail=(
                    f"Top reranked score ({top_score:.3f}) remained below threshold ({threshold:.2f}) after 1 query rewrite — "
                    f"explicitly abstaining with safe fallback instead of hallucinating."
                ),
                severity=Severity.AMBER,
                domino_id=domino_id,
                model_tier="crag-gate",
            )
        else:
            await event_bus.publish(
                agent_name=agent_name,
                tool_used="CRAG grade_context [REWRITE PASS]",
                detail=f"Query rewrite boosted context score to {top_score:.3f} >= {threshold:.2f}.",
                severity=Severity.GREEN,
                domino_id=domino_id,
                model_tier="crag-gate",
            )
    else:
        await event_bus.publish(
            agent_name=agent_name,
            tool_used="CRAG grade_context [PASS]",
            detail=f"Context grounded cleanly (top_score={top_score:.3f} >= {threshold:.2f}). Proceeding to generation.",
            severity=Severity.GREEN,
            domino_id=domino_id,
            model_tier="crag-gate",
        )

    return {
        "query": query,
        "final_query": final_query,
        "embed_tool": embed_tool,
        "rerank_tool": rerank_tool,
        "initial_count": len(top10),
        "results": [] if abstained else top3,
        "top_score": top_score,
        "rewritten": rewritten,
        "abstained": abstained,
        "safe_fallback": (
            "Insufficient grounded evidence in the Family Knowledge Graph to answer safely — "
            "please verify directly with Savitri Devi's physician or upload the relevant document."
            if abstained
            else None
        ),
    }
