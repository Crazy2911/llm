from __future__ import annotations

from fastapi import APIRouter, Query

from app.graph.seed import app_state
from app.graph.vector_rag import crag_retrieve_and_grade

router = APIRouter(prefix="/api", tags=["graph"])


@router.get("/graph")
async def get_knowledge_graph():
    return app_state.kg.to_force_graph()


@router.get("/graph/search")
async def search_knowledge_graph(q: str = Query(..., min_length=1), top_k: int = 3):
    return await crag_retrieve_and_grade(
        app_state.kg,
        query=q,
        agent_name="GraphRAG API",
        top_k_initial=10,
        top_n_final=top_k,
    )
