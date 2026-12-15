from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class AnswerSentence(BaseModel):
    text: str
    citation_ids: list[int] = Field(default_factory=list)
    grounding: Literal["high", "synthesized", "refused"] = "high"


class SourceCitation(BaseModel):
    id: int
    doc_name: str
    page: int = 1
    section: str = "General"
    snippet: str
    dense_score: float = 0.0
    bm25_score: float = 0.0
    rerank_score: float = 0.0
    corpus_type: str = "general"
    effective_date: str = ""
    family_id: str = "public"


class PipelineTrace(BaseModel):
    pii_scrubbed: int = 0
    chunks_searched: int = 0
    rewritten_queries: list[str] = Field(default_factory=list)
    latency_ms: int = 0
    refused: bool = False
    stages: list[dict[str, Any]] = Field(default_factory=list)


class GroundedRAGResponse(BaseModel):
    answer_markdown: str = ""
    answer_sentences: list[AnswerSentence] = Field(default_factory=list)
    sources: list[SourceCitation] = Field(default_factory=list)
    pipeline_trace: PipelineTrace = Field(default_factory=PipelineTrace)
    answer_text: str = ""
    model_used: str = ""
    rewritten_english_query: Optional[str] = None
