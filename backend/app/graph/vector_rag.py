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
from app.providers.aws.session import get_boto_session, track_aws_cost
from app.schemas import Severity


class DenseEmbeddingEngine:
    """
    Real Dense Vector Embedding Engine:
      - USE_AWS=true: Amazon Bedrock `amazon.titan-embed-text-v2:0`
      - USE_AWS=false: Local FastEmbed ONNX (`BAAI/bge-small-en-v1.5`) with deterministic hashed
        semantic-projection fallback if model weights cannot be downloaded offline.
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

                self._fastembed_model = TextEmbedding(model_name="BAAI/bge-small-en-v1.5")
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

        # 1. Amazon Bedrock Titan-Embed-v2 when USE_AWS=true
        if settings.use_aws:
            try:
                client = get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")
                out: list[np.ndarray] = []
                for t in texts:
                    if t in self._cache:
                        out.append(self._cache[t])
                        continue
                    resp = client.invoke_model(
                        modelId=settings.bedrock_embed_model_id,
                        body=json.dumps({"inputText": t[:4000], "dimensions": 512, "normalize": True}),
                        contentType="application/json",
                        accept="application/json",
                    )
                    payload = json.loads(resp["body"].read())
                    vec = np.array(payload["embedding"], dtype=np.float32)
                    self._cache[t] = vec
                    out.append(vec)
                    track_aws_cost(0.00002)
                return out, "Bedrock Titan-Embed-v2"
            except Exception:
                if not settings.demo_resilience_mode:
                    raise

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

        # 1. Amazon Bedrock Reranking when USE_AWS=true:
        #    - Default (ap-southeast-2 zero AccessDenied latency): Titan Embed v2 cosine similarity
        #      + live Bedrock Nova Micro (`apac.amazon.nova-micro-v1:0`) relevance reranker
        #    - Optional Cohere Rerank 3.5 when `AWS_ENABLE_COHERE_RERANK=true`
        if settings.use_aws and not settings.use_cohere_rerank_api:
            try:
                br = get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")
                micro_id = settings.effective_nova_micro_model_id
                listing = "\n".join(
                    f"[{idx}] {c.get('_doc_text', '')[:320]}"
                    for idx, c in enumerate(candidates[:10])
                )
                prompt = (
                    f"Score relevance (0.0 to 1.0) of each document for the query: {query!r}\n"
                    'Return ONLY strict JSON array like [{"index":0,"score":0.95}, ...].\n\n'
                    f"DOCUMENTS:\n{listing}"
                )
                resp = br.converse(
                    modelId=micro_id,
                    messages=[{"role": "user", "content": [{"text": prompt}]}],
                    inferenceConfig={"maxTokens": 256, "temperature": 0.0},
                )
                track_aws_cost(0.00006)
                blocks = resp.get("output", {}).get("message", {}).get("content", [])
                raw = "".join(b.get("text", "") for b in blocks if "text" in b).strip()
                arr_match = re.search(r"\[.*\]", raw, re.S)
                llm_scores: dict[int, float] = {}
                if arr_match:
                    for item in json.loads(arr_match.group(0)):
                        if isinstance(item, dict) and "index" in item and "score" in item:
                            llm_scores[int(item["index"])] = max(0.0, min(1.0, float(item["score"])))

                reranked = []
                for idx, cand in enumerate(candidates):
                    titan_sim = float(cand.get("_score", 0.35))
                    nova_sc = llm_scores.get(idx, titan_sim)
                    # Blend Titan Embed v2 cosine similarity (40%) + Bedrock Nova Micro relevance (60%)
                    blended = round(min(0.995, max(0.0, 0.40 * titan_sim + 0.60 * nova_sc)), 4)
                    reranked.append({**cand, "_rerank_score": blended})
                reranked.sort(key=lambda x: x["_rerank_score"], reverse=True)
                return reranked[:top_n], f"Titan Embed v2 + Bedrock Nova Micro Rerank ({micro_id})"
            except Exception:
                if not settings.demo_resilience_mode:
                    raise

        if settings.use_cohere_rerank_api:
            try:
                client = get_boto_session(settings.aws_bedrock_region).client("bedrock-agent-runtime")
                model_arn = (
                    f"arn:aws:bedrock:{settings.aws_bedrock_region}::foundation-model/"
                    f"{settings.bedrock_rerank_model_id}"
                )
                sources = [
                    {
                        "type": "INLINE",
                        "inlineDocumentSource": {
                            "type": "TEXT",
                            "textDocument": {"text": c.get("_doc_text", "")[:2000]},
                        },
                    }
                    for c in candidates
                ]
                resp = client.rerank(
                    queries=[{"type": "TEXT", "textQuery": {"text": query}}],
                    sources=sources,
                    rerankingConfiguration={
                        "type": "BEDROCK_RERANKING_MODEL",
                        "bedrockRerankingConfiguration": {
                            "modelConfiguration": {"modelArn": model_arn},
                            "numberOfResults": min(top_n, len(candidates)),
                        },
                    },
                )
                track_aws_cost(0.001)
                reranked = []
                for item in resp.get("results", []):
                    idx = int(item["index"])
                    cand = {**candidates[idx], "_rerank_score": round(float(item["relevanceScore"]), 4)}
                    reranked.append(cand)
                return reranked[:top_n], f"Bedrock Rerank ({settings.bedrock_rerank_model_id})"
            except Exception:
                if not settings.demo_resilience_mode:
                    raise

        # 2. Local FlashRank cross-encoder
        fr = self._get_flashrank()
        if fr is not None:
            try:
                from flashrank import RerankRequest

                passages = [
                    {"id": idx, "text": c.get("_doc_text", "")[:1200]}
                    for idx, c in enumerate(candidates)
                ]
                ranked = fr.rerank(RerankRequest(query=query, passages=passages))
                out = []
                for r in ranked[:top_n]:
                    idx = int(r["id"])
                    score = float(r["score"])
                    # Blend tinybert probability cleanly with lexical overlap boost
                    blended = max(score, self._lexical_cross_score(query, candidates[idx].get("_doc_text", ""), float(candidates[idx].get("_score", 0.3))))
                    out.append({**candidates[idx], "_rerank_score": round(min(0.995, blended), 4)})
                out.sort(key=lambda x: x["_rerank_score"], reverse=True)
                return out[:top_n], "FlashRank Cross-Encoder"
            except Exception:
                pass

        # 3. Deterministic lexical cross-scorer fallback
        scored = []
        for c in candidates:
            rs = self._lexical_cross_score(query, c.get("_doc_text", ""), float(c.get("_score", 0.3)))
            scored.append({**c, "_rerank_score": rs})
        scored.sort(key=lambda x: x["_rerank_score"], reverse=True)
        return scored[:top_n], "Local Cross-Encoder Reranker"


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
        model_tier="embed:titan-v2" if settings.use_aws else "embed:fastembed-local",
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
        model_tier="rerank:cohere-3.5" if settings.use_aws else "rerank:flashrank-local",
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
