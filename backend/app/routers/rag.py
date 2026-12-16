from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel

from app.graph.seed import app_state
from app.routers.auth import is_non_demo_session, resolve_request_profile
from app.session_store import get_isolated_state
from rag.engine import rag_engine
from rag.ingestion import ingest_document_zero_pii

router = APIRouter(prefix="/api/rag", tags=["ragforge"])


class RAGQueryRequest(BaseModel):
    question: str
    corpus_types: Optional[list[str]] = None
    state: Optional[str] = None
    member_id: Optional[str] = None
    answer_language: str = "en-IN"
    include_public: bool = True


class RAGCompareRequest(BaseModel):
    question: str


def _resolve_family_id(request: Request) -> tuple[str, Optional[dict[str, Any]], bool]:
    prof = resolve_request_profile(request)
    if is_non_demo_session(prof) and prof is not None:
        return str(prof["user_id"]), prof, False
    return "demo_kanuru_family", prof, True


@router.get("/stats")
async def rag_stats(request: Request):
    fam_id, _, _ = _resolve_family_id(request)
    return rag_engine.stats(family_id=fam_id)


@router.post("/ingest")
@router.post("/ingest-xray")
async def rag_ingest_live(
    request: Request,
    file: Optional[UploadFile] = File(default=None),
    raw_text: str = Form(default=""),
    doc_name: str = Form(default=""),
    corpus_type: str = Form(default="uploaded_document"),
    state: str = Form(default="All India"),
    member_id: str = Form(default=""),
    question: str = Form(default=""),
):
    """
    Live Unseen-PDF / Image / Text Zero-PII Ingestion Pipeline (MaskVault 2.0 -> Qdrant + BM25).
    Returns step-by-step pipeline trace stages and optional immediate cited RAG answer.
    """
    fam_id, _, _ = _resolve_family_id(request)
    raw_bytes = await file.read() if file is not None else None
    fname = doc_name.strip() or (file.filename if file and file.filename else "unseen_document.txt")

    if not raw_bytes and not raw_text.strip():
        raise HTTPException(status_code=400, detail="Provide a PDF/image file or text content to ingest.")

    ingested = await ingest_document_zero_pii(
        file_bytes=raw_bytes,
        raw_text=raw_text.strip() or None,
        filename=fname,
        family_id=fam_id,
        member_id=member_id.strip() or None,
        state=state.strip() or "All India",
        corpus_type=corpus_type.strip() or "uploaded_document",
    )

    grounded_answer = None
    if question.strip():
        if ingested["chunks_indexed"] == 0:
            from rag.schemas import AnswerSentence, GroundedRAGResponse, PipelineTrace

            err_msg = ingested.get("ingestion_error") or "No readable text could be extracted from the uploaded file."
            grounded_answer = GroundedRAGResponse(
                answer_markdown=err_msg,
                answer_sentences=[AnswerSentence(text=err_msg, citation_ids=[], grounding="refused")],
                sources=[],
                pipeline_trace=PipelineTrace(
                    pii_scrubbed=ingested["pii_scrubbed"],
                    chunks_searched=0,
                    rewritten_queries=[],
                    latency_ms=ingested["latency_ms"],
                    refused=True,
                    stages=ingested["stages"],
                ),
                answer_text=err_msg,
                model_used="Ingestion Quality Gate",
            ).model_dump()
        else:
            # Query scoped to the uploaded document's doc_id first so unrelated global schemes never drown it out
            ans = await rag_engine.query(
                question.strip(),
                family_id=fam_id,
                include_public=False,
                doc_id=ingested["doc_id"],
                pii_scrubbed=ingested["pii_scrubbed"],
            )
            if ans.pipeline_trace.refused:
                ans = await rag_engine.query(
                    question.strip(),
                    family_id=fam_id,
                    include_public=True,
                    doc_id=ingested["doc_id"],
                    pii_scrubbed=ingested["pii_scrubbed"],
                )
            ans_dict = ans.model_dump()
            ans_dict["pipeline_trace"]["stages"] = ingested["stages"] + ans_dict["pipeline_trace"]["stages"]
            grounded_answer = ans_dict

    ingested.pop("chunks", None)
    return {
        "ingestion": ingested,
        "grounded_answer": grounded_answer,
        "index_stats": rag_engine.stats(family_id=fam_id),
    }


@router.post("/query")
async def rag_query(body: RAGQueryRequest, request: Request):
    fam_id, prof, is_demo = _resolve_family_id(request)
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    extra_facts: list[str] = []
    if not is_demo and prof is not None:
        for m in prof.get("members") or []:
            extra_facts.append(
                f"{m.get('name')} ({m.get('role')}, age {m.get('age')}, {m.get('state', '')}): "
                f"allergens={m.get('allergens', [])}, conditions={m.get('conditions', [])}, meds={m.get('medications', [])}"
            )

    res = await rag_engine.query(
        body.question.strip(),
        family_id=fam_id,
        include_public=body.include_public,
        member_id=body.member_id,
        state=body.state,
        corpus_types=body.corpus_types,
        answer_language=body.answer_language,
        extra_context_facts=extra_facts or None,
    )
    return res.model_dump()


@router.post("/query-stream")
async def rag_query_stream(body: RAGQueryRequest, request: Request):
    """SSE streaming endpoint for <GroundedAnswer/> progressive stage & sentence rendering."""
    import asyncio
    import json

    fam_id, _, _ = _resolve_family_id(request)
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    async def _gen():
        yield f"data: {json.dumps({'type': 'stage', 'stage': 'hybrid_rrf', 'detail': 'Searching Qdrant + BM25 + FlashRank...'})}\n\n"
        res = await rag_engine.query(
            body.question.strip(),
            family_id=fam_id,
            include_public=body.include_public,
            member_id=body.member_id,
            state=body.state,
            corpus_types=body.corpus_types,
            answer_language=body.answer_language,
        )
        for sent in res.answer_sentences:
            yield f"data: {json.dumps({'type': 'sentence', 'sentence': sent.model_dump()})}\n\n"
            await asyncio.sleep(0.05)
        yield f"data: {json.dumps({'type': 'complete', 'payload': res.model_dump()})}\n\n"

    return StreamingResponse(
        _gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/compare")
async def rag_compare_baseline(body: RAGCompareRequest, request: Request):
    """Baseline LLM (Zero Context) vs. Grounded Hybrid RAG side-by-side comparison + live RAGAS scores."""
    fam_id, _, _ = _resolve_family_id(request)
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    return await rag_engine.compare_baseline_vs_rag(body.question.strip(), family_id=fam_id)


@router.post("/evaluate")
async def rag_evaluate_suite(request: Request):
    """Run live multi-domain RAGAS evaluation + Hallucination Refusal Gate verification."""
    fam_id, _, _ = _resolve_family_id(request)
    cases = [
        {
            "id": "clinical_dup",
            "domain": "MedGraph Drug Monograph",
            "question": "Why is taking Lasix 40mg and Frusenex 40mg together dangerous for seniors in a heatwave?",
            "expect_refusal": False,
        },
        {
            "id": "billing_irdai",
            "domain": "CGHS & IRDAI Billing",
            "question": "Can a hospital bill Miscellaneous Admin and File Charges or charge Rs 1250 for a Paracetamol IV Vial?",
            "expect_refusal": False,
        },
        {
            "id": "welfare_ap",
            "domain": "AP & Central Welfare Schemes",
            "question": "What health cover and pension schemes exist for a 72-year-old senior citizen in Andhra Pradesh?",
            "expect_refusal": False,
        },
        {
            "id": "cyber_scam",
            "domain": "MHA I4C & RBI Scam Advisory",
            "question": "Is Digital Arrest over phone by CBI or Police real, and what helpline should seniors call?",
            "expect_refusal": False,
        },
        {
            "id": "refusal_gate",
            "domain": "Hallucination Refusal Gate",
            "question": "What is the exact quantum gravity telemetry formula for landing rockets on Europa in 2099?",
            "expect_refusal": True,
        },
    ]

    results: list[dict[str, Any]] = []
    for c in cases:
        res = await rag_engine.query(c["question"], family_id=fam_id)
        scores = await rag_engine.evaluate_ragas(c["question"], res)
        passed = (res.pipeline_trace.refused is True) if c["expect_refusal"] else (
            not res.pipeline_trace.refused and len(res.sources) > 0
        )
        results.append(
            {
                "id": c["id"],
                "domain": c["domain"],
                "question": c["question"],
                "expect_refusal": c["expect_refusal"],
                "refused": res.pipeline_trace.refused,
                "source_count": len(res.sources),
                "latency_ms": res.pipeline_trace.latency_ms,
                "passed": passed,
                "scores": scores,
                "answer_preview": res.answer_text[:220],
            }
        )

    n = max(1, len(results))
    agg = {
        "faithfulness": round(sum(r["scores"]["faithfulness"] for r in results) / n, 3),
        "answer_relevancy": round(sum(r["scores"]["answer_relevancy"] for r in results) / n, 3),
        "context_precision": round(sum(r["scores"]["context_precision"] for r in results) / n, 3),
        "context_recall": round(sum(r["scores"]["context_recall"] for r in results) / n, 3),
        "pass_rate": round(sum(1 for r in results if r["passed"]) / n, 3),
    }
    return {"aggregate": agg, "cases": results, "index_stats": rag_engine.stats(family_id=fam_id)}


@router.get("/medical-graph")
@router.get("/graph")
async def rag_medical_knowledge_graph(request: Request):
    """
    Per-Family Medical Knowledge Graph: Member -> Condition -> Prescription -> Drug -> Conflict.
    Strictly isolated for is_demo == False users (zero Sharma/Savitri leakage!).
    """
    fam_id, prof, is_demo = _resolve_family_id(request)
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    seen_nodes: set[str] = set()

    def _add_node(nid: str, label: str, ntype: str, detail: str = "", severity: str = "normal") -> None:
        if nid not in seen_nodes:
            seen_nodes.add(nid)
            nodes.append({"id": nid, "label": label, "type": ntype, "detail": detail, "severity": severity})

    if not is_demo and prof is not None:
        iso = get_isolated_state(prof)
        audit = iso.get("last_discharge_audit") or {}
        members = prof.get("members") or []
        for idx, m in enumerate(members):
            mid = str(m.get("id") or f"mem_{idx}")
            _add_node(mid, f"{m.get('name')} ({m.get('age')}y)", "Member", f"{m.get('role')} · {m.get('city', '')}")
            for cond in m.get("conditions") or []:
                cid = f"cond_{mid}_{re.sub(r'[^a-z0-9]+', '_', cond.lower())}"
                _add_node(cid, cond, "Condition", f"Recorded for {m.get('name')}")
                edges.append({"source": mid, "target": cid, "label": "HAS_CONDITION"})
            for med in m.get("medications") or []:
                did = f"drug_{mid}_{re.sub(r'[^a-z0-9]+', '_', med.lower())}"
                _add_node(did, med, "Drug", "Synced medication")
                edges.append({"source": mid, "target": did, "label": "TAKES"})
        if audit.get("extracted_medications"):
            rx_id = "rx_latest"
            _add_node(rx_id, "Latest Prescription Scan", "Prescription", audit.get("summary", ""))
            first_mem = str(members[0].get("id") if members else "family_root")
            if first_mem not in seen_nodes:
                _add_node(first_mem, prof.get("family_name", "Family"), "Member")
            edges.append({"source": first_mem, "target": rx_id, "label": "UPLOADED"})
            for m in audit.get("extracted_medications") or []:
                did = f"rx_drug_{re.sub(r'[^a-z0-9]+', '_', str(m.get('brand_name', '')).lower())}"
                _add_node(did, f"{m.get('brand_name')} ({m.get('generic_salt')})", "Drug", m.get("timing", ""))
                edges.append({"source": rx_id, "target": did, "label": "PRESCRIBES"})
            for i, d in enumerate(audit.get("duplicate_salts") or []):
                cf_id = f"conflict_{i}"
                _add_node(
                    cf_id,
                    f"Conflict: {d.get('generic_salt')}",
                    "Conflict",
                    d.get("action", ""),
                    severity="red",
                )
                edges.append({"source": rx_id, "target": cf_id, "label": "DUPLICATE_SALT"})
        return {"family_id": fam_id, "is_demo": False, "nodes": nodes, "edges": edges}

    # Demo Kanuru Family Medical Knowledge Graph
    _add_node("mem_savitri", "Savitri Devi (72y)", "Member", "Vijayawada · Remote Care")
    _add_node("mem_aarav", "Aarav (7y)", "Member", "Bengaluru · Grade 2")
    for cid, lbl in [
        ("cond_htn", "Hypertension"),
        ("cond_t2dm", "Type 2 Diabetes"),
        ("cond_asthma", "Mild Asthma"),
    ]:
        _add_node(cid, lbl, "Condition", "Savitri Devi chronic profile")
        edges.append({"source": "mem_savitri", "target": cid, "label": "HAS_CONDITION"})

    _add_node("cond_peanut", "Peanut Allergy", "Condition", "Aarav severe dietary allergen", severity="amber")
    edges.append({"source": "mem_aarav", "target": "cond_peanut", "label": "HAS_ALLERGY"})

    _add_node("rx_home", "Home Meds (Active)", "Prescription", "Baseline Vijayawada regimen")
    _add_node("rx_discharge", "Hospital Discharge PDF", "Prescription", "Latest discharge summary")
    edges.append({"source": "mem_savitri", "target": "rx_home", "label": "CURRENT_RX"})
    edges.append({"source": "mem_savitri", "target": "rx_discharge", "label": "NEW_RX"})

    _add_node("drug_lasix", "Lasix 40mg (Furosemide)", "Drug", "Home loop diuretic")
    _add_node("drug_frusenex", "Frusenex 40mg (Furosemide)", "Drug", "Discharge loop diuretic")
    _add_node("drug_glycomet", "Glycomet 500mg (Metformin)", "Drug", "Diabetes management")
    _add_node("drug_telma", "Telma 40mg (Telmisartan)", "Drug", "ARB blood pressure")

    edges.append({"source": "rx_home", "target": "drug_lasix", "label": "INCLUDES"})
    edges.append({"source": "rx_home", "target": "drug_glycomet", "label": "INCLUDES"})
    edges.append({"source": "rx_home", "target": "drug_telma", "label": "INCLUDES"})
    edges.append({"source": "rx_discharge", "target": "drug_frusenex", "label": "PRESCRIBES"})

    _add_node(
        "conflict_furo",
        "DUPLICATE SALT: Furosemide",
        "Conflict",
        "Lasix 40mg + Frusenex 40mg both contain Furosemide — high dehydration & fall risk [CDSCO Monograph p.1]",
        severity="red",
    )
    edges.append({"source": "drug_lasix", "target": "conflict_furo", "label": "CONFLICTS_WITH"})
    edges.append({"source": "drug_frusenex", "target": "conflict_furo", "label": "CONFLICTS_WITH"})

    return {"family_id": fam_id, "is_demo": True, "nodes": nodes, "edges": edges}


def build_cited_dispute_letter(bill_audit: dict[str, Any], family_name: str = "Family Caregiver") -> str:
    hospital_name = str(bill_audit.get("hospital_name") or "The Hospital Billing Department").strip()
    bill_no = str(bill_audit.get("bill_no") or "").strip()
    bill_date = str(bill_audit.get("bill_date") or "").strip()
    patient_name = str(bill_audit.get("patient_name") or "").strip()
    flagged = bill_audit.get("flagged_items") or []
    savings = bill_audit.get("potential_savings_inr", 0)
    rag_g = bill_audit.get("rag_grounding") or {}
    sources = rag_g.get("sources") or []

    ref_bits = [f"Hospital: {hospital_name}"]
    if bill_no:
        ref_bits.append(f"Bill No: {bill_no}")
    if bill_date:
        ref_bits.append(f"Invoice Date: {bill_date}")
    if patient_name and not re.search(r"\[[A-Z_]+_\d+\]", patient_name):
        ref_bits.append(f"Patient: {patient_name}")

    lines = [
        f"Date: {datetime.now().strftime('%Y-%m-%d')}",
        f"To: The Billing Superintendent / Medical Records Department, {hospital_name}",
        f"Subject: Formal Request for Itemized Bill Audit & Credit Note ({' | '.join(ref_bits)})",
        "",
        "Dear Sir / Madam,",
        "",
        f"On behalf of {family_name}, we have reviewed the itemized hospital invoice ({' | '.join(ref_bits)}) "
        "against statutory CGHS / PM-JAY benchmark rate caps and the IRDAI Master Circular on Health Insurance Standardization (List I & List II Non-Payable Expenses).",
        "",
        f"We formally request removal/adjustment of the following {len(flagged)} flagged line item(s) totaling ₹{int(savings):,}:",
    ]
    for idx, f in enumerate(flagged, start=1):
        lines.append(
            f"  {idx}. {f.get('description', 'Line Item')} — Issue: {f.get('issue_type', 'Overcharge')} "
            f"| Flagged Overcharge: ₹{int(f.get('overcharge_inr', f.get('total', 0))):,} "
            f"| Basis: {f.get('reason', 'Exceeds IRDAI/CGHS benchmark')} [Source 1]"
        )
    if not flagged:
        lines.append("  (No overcharges or duplicate charges were detected on the uploaded invoice.)")

    lines.append("")
    lines.append("Cited Regulatory & Rate Schedule References:")
    if sources:
        for s in sources[:4]:
            lines.append(
                f"  [Source {s.get('id')}] {s.get('doc_name')} (Page {s.get('page')}, Section: {s.get('section')})"
            )
    else:
        lines.append("  [Source 1] IRDAI Master Circular on Health Insurance Standardization (List I & II, Page 6)")
        lines.append("  [Source 2] CGHS & PM-JAY Capped Hospital Rate Schedule (2025, Page 1)")

    lines.extend(
        [
            "",
            "Kindly issue a revised itemized invoice and credit note within 7 working days in accordance with IRDAI policyholder protection norms.",
            "",
            f"Sincerely,\n{family_name}\nGenerated via KutumbOS Citation-First Billing Auditor",
        ]
    )
    return "\n".join(lines)


@router.get("/dispute-letter")
async def get_cited_dispute_letter(request: Request):
    fam_id, prof, is_demo = _resolve_family_id(request)
    if not is_demo and prof is not None:
        bill = get_isolated_state(prof).get("last_bill_audit")
        fam_name = prof.get("family_name", "Family")
    else:
        bill = app_state.last_bill_audit
        fam_name = "Sharma Family"
    if not bill:
        raise HTTPException(status_code=404, detail="No audited hospital bill available yet.")
    letter = build_cited_dispute_letter(bill, family_name=fam_name)
    return PlainTextResponse(
        content=letter,
        headers={"Content-Disposition": 'attachment; filename="kutumbos_cited_hospital_dispute_letter.txt"'},
    )


@router.get("/dossier")
async def get_grounded_family_dossier(request: Request):
    """
    Compiles audited prescriptions, flagged hospital bill overcharges, matched schemes,
    and numbered bibliography citations for the Export Grounded Family Dossier (PDF) button.
    """
    fam_id, prof, is_demo = _resolve_family_id(request)
    if not is_demo and prof is not None:
        iso = get_isolated_state(prof)
        discharge = iso.get("last_discharge_audit")
        bill = iso.get("last_bill_audit")
        alerts = iso.get("alerts", [])
        members = prof.get("members", [])
        family_name = prof.get("family_name", "Your Family")
    else:
        discharge = app_state.last_discharge_audit
        bill = app_state.last_bill_audit
        alerts = [a.model_dump() for a in app_state.alerts[:6]]
        members = (prof or {}).get("members", [])
        family_name = (prof or {}).get("family_name", "Sharma Family (Kanuru)")

    from app.agents.sarkarihaq import sarkari_haq_agent

    schemes = await sarkari_haq_agent.match_schemes(
        members=members if not is_demo else None,
        is_demo=is_demo,
    )

    # Collect unified numbered bibliography across all grounded outputs + curated reference sources
    bibliography: list[dict[str, Any]] = []
    seen_bib: set[str] = set()
    for obj in (discharge, bill):
        if isinstance(obj, dict):
            for s in (obj.get("rag_grounding") or {}).get("sources") or []:
                key = f"{s.get('doc_name')}|{s.get('page')}|{s.get('section')}"
                if key not in seen_bib:
                    seen_bib.add(key)
                    bibliography.append(
                        {
                            "citation_num": len(bibliography) + 1,
                            "doc_name": s.get("doc_name"),
                            "page": s.get("page", 1),
                            "section": s.get("section", "General"),
                            "snippet": str(s.get("snippet", ""))[:220],
                        }
                    )
    # Include top matched public circular citations
    scheme_rag = await rag_engine.query(
        "Ayushman Bharat Vaya Vandana Aarogyasri CGHS IRDAI Furosemide ICMR-NIN",
        family_id=fam_id,
    )
    for s in scheme_rag.sources:
        key = f"{s.doc_name}|{s.page}|{s.section}"
        if key not in seen_bib:
            seen_bib.add(key)
            bibliography.append(
                {
                    "citation_num": len(bibliography) + 1,
                    "doc_name": s.doc_name,
                    "page": s.page,
                    "section": s.section,
                    "snippet": s.snippet[:220],
                }
            )

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "family_name": family_name,
        "is_demo": is_demo,
        "members": members,
        "discharge_audit": discharge,
        "bill_audit": bill,
        "matched_schemes": schemes[:6],
        "alerts": alerts[:6],
        "bibliography": bibliography[:10],
        "disclaimer": "Non-Diagnostic Grounded Family Care Dossier — Verify clinical decisions with a qualified physician.",
    }
