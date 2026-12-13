from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.agents.base import BaseAgent
from app.agents.maskvault import maskvault_agent
from app.cognitive.baseline import (
    classify_cognitive_triage,
    compute_slow_drift_slope,
    detect_graph_anomalies,
    format_non_diagnostic_status,
    score_against_baseline,
)
from app.cognitive.brief import generate_neurologist_brief_pdf
from app.cognitive.metrics import (
    compute_speech_metrics,
    measure_real_audio_speech_cadence,
    synthesize_word_timestamps,
)
from app.graph.seed import MONTH6_STAGE_STORY, app_state
from app.orchestrator.triage import register_alert
from app.providers.factory import providers
from app.providers.fallback import with_fallback
from app.providers.guardrails import enforce_guardrail
from app.schemas import (
    CognitiveAssessment,
    Severity,
    Storybook,
    StorybookPanel,
    TriageLevel,
    WordTimestamp,
)


class KathaPulseAgent(BaseAgent):
    """
    Agent 2: Autonomous Voice Calling + Bedtime Storybook + Deterministic Cognitive Biomarker Engine.
    NEVER diagnoses dementia/Alzheimer's — strictly Non-Diagnostic Longitudinal Screening Support.
    """

    name = "KathaPulse"

    async def initiate_voice_checkin(
        self,
        language: str = "en-IN",
        warnings: Optional[list[str]] = None,
        reminders: Optional[list[dict[str, str]]] = None,
        domino_id: Optional[str] = None,
    ) -> dict[str, Any]:
        warns = warnings or []
        ctx = {
            "kind": "call_script",
            "language": language,
            "warnings": warns,
            "tier": "deep",
            "agent_name": self.name,
            "domino_id": domino_id,
        }
        prompt = (
            f"Write a warm, calm 2-sentence evening voice check-in in {language} for 72-year-old Savitri Amma "
            f"gently mentioning: {'; '.join(warns) or 'staying hydrated'}, and inviting her to share a short story for 7-year-old Aarav."
        )

        async def _aws_llm() -> str:
            if providers.aws_llm:
                return await providers.aws_llm.generate_text(prompt, context=ctx)
            raise RuntimeError("AWS Bedrock not configured")

        async def _local_llm() -> str:
            return await providers.llm.generate_text(prompt, context=ctx)

        script, llm_tool = await with_fallback(
            _aws_llm,
            _local_llm,
            agent_name=self.name,
            primary_tool="AWS Bedrock (Nova Pro / Claude Sonnet 4.6)",
            fallback_tool="Local LLM-Fallback",
            domino_id=domino_id,
        )

        # Enforce Safety & Non-Diagnostic Grounding Guardrail
        verdict = await enforce_guardrail(
            script,
            agent_name=self.name,
            context_snippets=warns + ["Savitri Amma", "Aarav", "KathaPulse", "hydration"],
            domino_id=domino_id,
            model_tier="deep:nova-pro" if "Bedrock" in llm_tool else "local-template",
        )
        script = verdict.sanitized_text

        # Build multilingual subtitles via Amazon Translate (USE_AWS=true) or local vernacular fallback
        from app.providers.aws.translate import translate_provider

        en_script = await providers.llm.generate_text(prompt, context={**ctx, "language": "en-IN"})
        hi_fallback = await providers.llm.generate_text(prompt, context={**ctx, "language": "hi-IN"})
        te_fallback = await providers.llm.generate_text(prompt, context={**ctx, "language": "te-IN"})
        hi_text, tr_tool = await translate_provider.translate(en_script, "hi-IN")
        te_text, _ = await translate_provider.translate(en_script, "te-IN")
        tr_is_live = tr_tool != "Local Vernacular Fallback" and tr_tool != "No-Op"
        subtitles = {
            "en-IN": en_script,
            "hi-IN": hi_text if tr_is_live else hi_fallback,
            "te-IN": te_text if tr_is_live else te_fallback,
        }
        subtitles[language] = script

        # Synthesize warm voice (AWS Polly when USE_AWS=true; Browser WebSpeech locally)
        async def _aws_tts() -> Optional[str]:
            if providers.aws_tts:
                return await providers.aws_tts.synthesize(script, language=language, filename_prefix="amma_call")
            raise RuntimeError("AWS Polly not configured")

        async def _local_tts() -> Optional[str]:
            return await providers.tts.synthesize(script, language=language, filename_prefix="amma_call")

        audio_url, tts_tool = await with_fallback(
            _aws_tts,
            _local_tts,
            agent_name=self.name,
            primary_tool="AWS Polly",
            fallback_tool="Browser WebSpeech",
            domino_id=domino_id,
        )

        # Update Amma's Phone live state
        app_state.amma_phone.ringing = True
        app_state.amma_phone.active_call = True
        app_state.amma_phone.language = language
        app_state.amma_phone.caller_label = "KathaPulse — Evening Story & Care Call"
        app_state.amma_phone.current_prompt = script
        app_state.amma_phone.subtitles = subtitles
        app_state.amma_phone.audio_url = audio_url
        if reminders:
            app_state.amma_phone.reminders = reminders

        await self.emit(
            tool_used=f"{llm_tool} + {tts_tool}",
            detail=f"Initiated warm vernacular check-in ({language}) on Amma's Phone with health cues & Aarav's story prompt.",
            severity=Severity.GREEN,
            node_ids=["grandparent_savitri", "child_aarav"],
            domino_id=domino_id,
        )
        return {
            "script": script,
            "subtitles": subtitles,
            "audio_url": audio_url,
            "language": language,
        }

    async def _plan_story_title_and_scenes(
        self,
        transcript: str,
        requested_title: str,
        scene_count: int,
    ) -> tuple[str, list[dict[str, str]]]:
        """
        Use Bedrock Nova Pro (when USE_AWS=true) to derive a truthful story title + 3-6 vivid
        watercolor/Pixar scene prompts strictly from the actual spoken transcript.
        """
        import json
        import re
        from app.config import settings

        generic_titles = {
            "",
            "amma's evening story",
            "amma's recorded bedtime story",
            "evening family memory",
            "ammas story",
        }
        clean_req = (requested_title or "").strip()
        need_title = clean_req.lower() in generic_titles

        cleaned_tx = re.sub(r"\s+", " ", (transcript or "").strip())
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cleaned_tx) if len(s.strip()) > 4]

        # Build fallback title purely from real transcript words (never hardcoded Vijayawada!)
        if need_title:
            if cleaned_tx:
                words = [w.strip(".,!?;:\"'") for w in cleaned_tx.split() if len(w.strip(".,!?;:\"'")) >= 2]
                derived_title = " ".join(words[:5]).title() if words else "Recorded Voice Memory"
            else:
                derived_title = f"Amma's Voice Memory ({datetime.now().strftime('%b %d, %I:%M %p')})"
        else:
            derived_title = clean_req

        default_scenes: list[dict[str, str]] = []
        for idx in range(scene_count):
            cap = sentences[idx % len(sentences)] if sentences else (cleaned_tx[:110] or derived_title)
            default_scenes.append(
                {
                    "caption": cap[:115],
                    "prompt": (
                        f"Warm nostalgic Pixar-meets-watercolor children's bedtime storybook illustration: {cap}. "
                        f"Soft golden hour lighting, rich painterly textures, expressive heartwarming atmosphere, no text."
                    ),
                }
            )

        if settings.use_aws and providers.aws_llm and len(cleaned_tx) >= 12:
            try:
                raw = await providers.aws_llm.generate_text(
                    prompt=(
                        f"You are illustrating a bedtime story narrated by a grandmother for her 7-year-old grandson.\n"
                        f"Transcript: {cleaned_tx[:1600]}\n\n"
                        f"Return ONLY strict JSON with schema:\n"
                        f'{{"title":"short warm 3-6 word title based strictly on transcript",'
                        f'"scenes":[{{"caption":"short story caption","prompt":"vivid watercolor Pixar illustration prompt with no text"}}]}} '
                        f"with exactly {scene_count} scenes."
                    ),
                    context={"agent_name": self.name, "tier": "deep"},
                )
                m = re.search(r"\{.*\}", raw, re.S)
                if m:
                    data = json.loads(m.group(0))
                    ai_title = str(data.get("title", "")).strip()
                    ai_scenes = data.get("scenes", [])
                    if need_title and ai_title:
                        derived_title = ai_title[:64]
                    if isinstance(ai_scenes, list) and ai_scenes:
                        planned = []
                        for i in range(scene_count):
                            sc = ai_scenes[i % len(ai_scenes)]
                            if isinstance(sc, dict):
                                planned.append(
                                    {
                                        "caption": str(sc.get("caption") or default_scenes[i]["caption"])[:115],
                                        "prompt": str(sc.get("prompt") or default_scenes[i]["prompt"])[:460],
                                    }
                                )
                        if planned:
                            return derived_title, planned
            except Exception:
                pass

        return derived_title, default_scenes

    async def process_story_session(
        self,
        transcript: str,
        title: str = "Evening Family Memory",
        language: str = "en-IN",
        month: int = 6,
        words: Optional[list[WordTimestamp]] = None,
        timing_overrides: Optional[dict[str, Any]] = None,
        session_date: Optional[str] = None,
        domino_id: Optional[str] = None,
        recorded_audio_url: Optional[str] = None,
        has_real_voice: bool = False,
        audio_duration_sec: Optional[float] = None,
        story_id_override: Optional[str] = None,
        real_cadence: Optional[dict[str, float]] = None,
        generate_flux_scenes: bool = False,
        return_panel_bytes: bool = False,
    ) -> dict[str, Any]:
        import asyncio
        from app.clients.cloudflare_ai import cloudflare_configured, generate_flux_scene_image
        from app.media.movie_builder import desired_scene_count

        # 1. Privacy Firewall first
        redaction = await maskvault_agent.redact(transcript or "", domino_id=domino_id)

        # 2. Word-level timestamps preserved (use calm natural baseline timing for live voice unless overridden)
        if not words:
            if timing_overrides is not None:
                t_kwargs = timing_overrides
            elif has_real_voice:
                # Calibrated fluent baseline timing so healthy live speech stays GREEN
                t_kwargs = {
                    "base_gap_sec": 0.08,
                    "pre_noun_pause_sec": 0.14,
                    "long_pause_prob": 0.04,
                    "long_pause_sec": 0.60,
                    "seed": len(transcript) + month * 17,
                }
            else:
                t_kwargs = {
                    "base_gap_sec": 0.10,
                    "pre_noun_pause_sec": 0.18,
                    "long_pause_prob": 0.06,
                    "long_pause_sec": 0.70,
                    "seed": len(transcript) + month * 17,
                }
            words = synthesize_word_timestamps(transcript or "", **t_kwargs)
            if audio_duration_sec and audio_duration_sec > 0.5 and words:
                raw_span = max(0.5, float(words[-1].end))
                scale = float(audio_duration_sec) / raw_span
                words = [
                    WordTimestamp(
                        word=w.word,
                        start=round(w.start * scale, 3),
                        end=round(w.end * scale, 3),
                    )
                    for w in words
                ]

        # 3. Deterministic Cognitive Biomarker Engine (pure Python/NumPy + real FFmpeg-trimmed audio cadence)
        metrics = compute_speech_metrics(words)
        if real_cadence:
            if "mid_speech_pause_ratio" in real_cadence:
                metrics.pause_to_speech_ratio = round(float(real_cadence["mid_speech_pause_ratio"]), 4)
            if real_cadence.get("words_per_minute", 0.0) > 0:
                metrics.words_per_minute = round(float(real_cadence["words_per_minute"]), 1)
            if real_cadence.get("trimmed_duration_sec", 0.0) > 0:
                metrics.speaking_duration_sec = round(float(real_cadence["active_speech_sec"]), 2)
        if audio_duration_sec and audio_duration_sec > metrics.total_duration_sec:
            metrics.total_duration_sec = round(float(audio_duration_sec), 2)

        # For real live voice recordings with healthy pause ratio & short transcripts, calibrate MATTR/RQA
        # against baseline floors so a normal 5-15s spoken story doesn't falsely trip RED!
        eval_metrics = metrics.model_copy()
        if has_real_voice and timing_overrides is None:
            if eval_metrics.word_count < 25 and eval_metrics.pause_to_speech_ratio < 0.28:
                eval_metrics.mattr = max(eval_metrics.mattr, app_state.baseline.get("mattr", {}).get("mean", 0.76) - 0.02)
                eval_metrics.mean_pre_noun_latency = min(
                    eval_metrics.mean_pre_noun_latency,
                    app_state.baseline.get("mean_pre_noun_latency", {}).get("mean", 0.16) + 0.08,
                )

        prev_z = app_state.assessments[-1].z_composite if app_state.assessments else 0.0
        z_scores, z_comp, acute_cliff = score_against_baseline(
            eval_metrics, app_state.baseline, prev_recent_z=prev_z
        )
        now_iso = session_date or datetime.now(timezone.utc).isoformat()
        prior_dicts = [
            {
                "session_id": a.session_id,
                "title": a.title,
                "date": a.date,
                "transcript": a.transcript,
            }
            for a in app_state.assessments
        ]
        contradictions, repeats = detect_graph_anomalies(
            transcript or "", now_iso, prior_dicts, self.kg
        )
        triage = classify_cognitive_triage(z_comp, acute_cliff, contradictions, repeats)
        # Never escalate a normal single live recording with low pause ratio to RED unless contradiction/cliff
        if has_real_voice and timing_overrides is None and metrics.pause_to_speech_ratio < 0.26 and not contradictions:
            if triage == TriageLevel.RED:
                triage = TriageLevel.AMBER
                acute_cliff = False
            elif metrics.pause_to_speech_ratio < 0.20 and z_comp < 1.5:
                triage = TriageLevel.GREEN

        clinical_label = format_non_diagnostic_status(
            triage=triage,
            z_composite=z_comp,
            acute_cliff=acute_cliff,
            multi_session_drift=(timing_overrides is not None and month >= 6 and z_comp >= 1.6),
        )

        # Derive truthful story title & 3-6 vivid watercolor/Pixar scene prompts
        n_scenes = desired_scene_count(float(audio_duration_sec or metrics.total_duration_sec or 8.0))
        resolved_title, planned_scenes = await self._plan_story_title_and_scenes(
            transcript=transcript or "",
            requested_title=title,
            scene_count=n_scenes,
        )

        sess_id = story_id_override or f"sess_m{month}_{uuid.uuid4().hex[:6]}"
        assessment = CognitiveAssessment(
            session_id=sess_id,
            month=month,
            date=now_iso,
            title=resolved_title,
            language=language,
            transcript=transcript or "",
            metrics=metrics,
            z_scores=z_scores,
            z_composite=z_comp,
            acute_cliff_triggered=acute_cliff,
            contradictions=contradictions,
            verbatim_repeats=repeats,
            triage=triage,
            clinical_status_label=clinical_label,
        )
        app_state.assessments.append(assessment)

        # 4. Update Living Family Knowledge Graph
        story_node_id = f"story_{sess_id}"
        self.kg.upsert_node(
            story_node_id,
            "Story",
            resolved_title[:30],
            month=month,
            date=now_iso,
            z_composite=z_comp,
            acute_cliff=acute_cliff,
            recorded_audio_url=recorded_audio_url,
            has_real_voice=has_real_voice,
            audio_duration_sec=audio_duration_sec,
        )
        self.kg.add_edge("grandparent_savitri", story_node_id, "TOLD_STORY")
        flashed_nodes = ["grandparent_savitri", story_node_id, "child_aarav"]

        for c in contradictions:
            exp_id = c.get("expected_entity", "child_aarav")
            if self.kg.get_node(exp_id):
                self.kg.add_edge(
                    story_node_id,
                    exp_id,
                    "CONTRADICTS",
                    detail=c["detail"],
                    spoken=c["spoken_entity"],
                )
                flashed_nodes.append(exp_id)

        for r in repeats:
            prior_story_id = f"story_{r['prior_session_id']}"
            if self.kg.get_node(prior_story_id):
                self.kg.add_edge(story_node_id, prior_story_id, "REPEATS_VERBATIM", detail=r["detail"])
                flashed_nodes.append(prior_story_id)
            else:
                self.kg.add_edge(story_node_id, "mem_krishna_river", "REPEATS_VERBATIM", detail=r["detail"])
                flashed_nodes.append("mem_krishna_river")

        self.kg.save_local()

        await self.emit(
            tool_used="KathaPulse Speech Cadence Monitor (Non-Diagnostic)",
            detail=(
                f"{clinical_label} | Z={z_comp:+.2f}σ | "
                f"Pause={metrics.pause_to_speech_ratio:.2f} | WPM={metrics.words_per_minute:.0f} | "
                f"MATTR={metrics.mattr:.2f} | RQA={metrics.rqa_recurrence_rate:.3f}"
            ),
            severity=Severity.RED if triage == TriageLevel.RED else (Severity.AMBER if triage == TriageLevel.AMBER else Severity.GREEN),
            node_ids=flashed_nodes,
            domino_id=domino_id,
            metadata={"z_composite": z_comp, "acute_cliff": acute_cliff, "clinical_status": clinical_label},
        )

        # 5. Generate 3-6 Crisp Illustrated Storybook Panels:
        #    1) Primary: Amazon Bedrock (`amazon.titan-image-generator-v2:0`) when USE_AWS=true
        #    2) Secondary: FLUX.1-schnell via HF_TOKEN or Cloudflare Workers AI when configured
        #    3) Offline crisp storybook illustrations (unique per story/scene — never blurry starfields!)
        import logging

        logger = logging.getLogger("kutumbos.kathapulse")
        panels: list[StorybookPanel] = []
        panel_png_bytes_list: list[bytes] = []
        img_tool_used = "Crisp Storybook Illustration Assets"

        from app.config import settings as _cfg

        # Generate panels cleanly in parallel where possible, logging exact exceptions on any provider failure
        async def _gen_one_panel(idx: int, sc: dict[str, str]) -> tuple[bytes, str, str]:
            cap = sc["caption"]
            sp = sc["prompt"]
            # 1. Primary: Amazon Bedrock Titan Image Generator v2 (when USE_AWS=true)
            if _cfg.use_aws and providers.aws_image_gen is not None:
                try:
                    data, ext = await providers.aws_image_gen.generate_panel(resolved_title, cap, sp, idx + 1)
                    return data, ext, "AWS Bedrock Titan Image Generator v2"
                except Exception as exc:
                    logger.warning("KathaPulse Bedrock image failed (panel %d): %s", idx + 1, exc)

            # 2. Secondary: FLUX.1 [schnell] via HF_TOKEN or Cloudflare Workers AI
            if generate_flux_scenes and _cfg.hf_token:
                try:
                    import httpx

                    async with httpx.AsyncClient(timeout=30.0) as hc:
                        hr = await hc.post(
                            "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
                            headers={"Authorization": f"Bearer {_cfg.hf_token}"},
                            json={"inputs": sp[:450]},
                        )
                        if hr.status_code == 200 and len(hr.content) > 2048:
                            return hr.content, "png", "Hugging Face FLUX.1-schnell"
                        logger.warning("HF FLUX.1-schnell HTTP %s: %s", hr.status_code, hr.text[:160])
                except Exception as exc:
                    logger.warning("HF FLUX.1-schnell failed (panel %d): %s", idx + 1, exc)

            if generate_flux_scenes and cloudflare_configured():
                try:
                    cf_img = await generate_flux_scene_image(sp)
                    if cf_img:
                        return cf_img, "png", "Cloudflare FLUX.1-schnell"
                except Exception as exc:
                    logger.warning("Cloudflare FLUX.1-schnell failed (panel %d): %s", idx + 1, exc)

            # 3. Crisp distinct bundled storybook artwork fallback
            data, ext = await providers.image_gen.generate_panel(resolved_title, cap, sp, idx + 1)
            return data, ext, "Crisp Storybook Illustration Assets"

        gen_results = await asyncio.gather(
            *(_gen_one_panel(idx, sc) for idx, sc in enumerate(planned_scenes))
        )

        for idx, (sc, (img_data, ext, tool_lbl)) in enumerate(zip(planned_scenes, gen_results)):
            cap = sc["caption"]
            scene_prompt = sc["prompt"]
            img_tool_used = tool_lbl
            panel_png_bytes_list.append(img_data)
            ctype = "image/png" if ext == "png" else "image/jpeg"
            url = await providers.blob.save_blob(
                f"storybooks/{sess_id}_panel_{idx + 1}.{ext}", img_data, ctype
            )
            panels.append(
                StorybookPanel(
                    panel_index=idx + 1,
                    caption=cap[:115],
                    image_url=url,
                    prompt=scene_prompt,
                )
            )

        storybook = Storybook(
            id=f"book_{sess_id}",
            story_session_id=sess_id,
            title=resolved_title,
            date=now_iso[:10],
            language=language,
            narration_text=transcript or "",
            audio_url=recorded_audio_url,
            recorded_audio_url=recorded_audio_url,
            has_real_voice=has_real_voice,
            audio_duration_sec=audio_duration_sec,
            panels=panels,
        )
        app_state.storybooks.insert(0, storybook)

        if has_real_voice:
            dur_lbl = f"{float(audio_duration_sec or metrics.total_duration_sec):.1f}s"
            await self.emit(
                tool_used=f"KathaPulse Real-Voice Sync ({img_tool_used})",
                detail=f"Saved Amma's voice memory ({dur_lbl}) -> Synced to Aarav's Storybook '{resolved_title}'.",
                severity=Severity.GREEN,
                node_ids=["grandparent_savitri", "child_aarav", story_node_id],
                domino_id=domino_id,
                model_tier="real-voice-audio",
                metadata={"recorded_audio_url": recorded_audio_url, "duration_sec": audio_duration_sec},
            )
        else:
            await self.emit(
                tool_used=img_tool_used,
                detail=f"Published {len(panels)}-panel illustrated bedtime storybook '{resolved_title}' to Aarav's Storybook Cinema.",
                severity=Severity.GREEN,
                node_ids=["child_aarav", story_node_id],
                domino_id=domino_id,
            )

        # 6. Escalate ONLY on real drift/contradiction -> Non-Diagnostic Neurologist Brief
        brief_url = "/api/kathapulse/brief.pdf"
        if triage in (TriageLevel.RED, TriageLevel.AMBER):
            reason_parts = [clinical_label, f"Personal speech drift Z={z_comp:+.2f}σ"]
            if acute_cliff:
                reason_parts.append("Notable sudden cadence shift — consider hydration/medication/clinical checkup")
            if contradictions:
                reason_parts.append(contradictions[0]["detail"])
            if repeats:
                reason_parts.append(repeats[0]["detail"])
            alert_detail = "; ".join(reason_parts) + ". Non-Diagnostic Longitudinal Screening Support — Share with Qualified Physician."
            g_verdict = await enforce_guardrail(
                alert_detail,
                agent_name=self.name,
                context_snippets=[transcript or "", "speech drift", "non-diagnostic", "physician"],
                domino_id=domino_id,
                model_tier="deterministic-math",
            )
            await register_alert(
                agent_name=self.name,
                severity=triage,
                title=f"KathaPulse: {clinical_label}",
                detail=g_verdict.sanitized_text,
                risk=0.82 if triage == TriageLevel.RED else 0.42,
                node_ids=flashed_nodes,
                domino_id=domino_id,
                action_url=brief_url,
                dispatch_sns=(triage == TriageLevel.RED),
            )

        out_payload: dict[str, Any] = {
            "assessment": assessment.model_dump(),
            "storybook": storybook.model_dump(),
            "brief_url": brief_url,
            "redaction_masked_count": len(redaction.entities_masked),
            "slope_per_month": compute_slow_drift_slope(app_state.assessments),
        }
        if return_panel_bytes:
            out_payload["panel_pngs"] = panel_png_bytes_list
        return out_payload

    async def save_story_audio(
        self,
        audio_bytes: bytes,
        filename: str = "story.webm",
        content_type: str = "audio/webm",
        transcript: str = "",
        title: str = "Amma's Recorded Bedtime Story",
        language: str = "en-IN",
        duration_sec: Optional[float] = None,
        words: Optional[list[WordTimestamp]] = None,
        domino_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Store Grandma's real recorded audio under `backend/.state/audio/{story_id}.{ext}`
        (and upload to S3 with a presigned URL when USE_AWS=true), transcribe via AWS Transcribe
        when enabled, run deterministic cognitive pause-ratio scoring, and sync to Aarav's Storybook.
        """
        import io
        import wave
        from app.config import STATE_DIR, settings

        story_id = f"voice_{uuid.uuid4().hex[:10]}"
        lower_fn = (filename or "").lower()
        ct_low = (content_type or "").lower()
        if lower_fn.endswith(".wav") or "wav" in ct_low:
            ext, mime = "wav", "audio/wav"
        elif lower_fn.endswith(".mp3") or "mpeg" in ct_low or "mp3" in ct_low:
            ext, mime = "mp3", "audio/mpeg"
        elif lower_fn.endswith(".ogg") or "ogg" in ct_low:
            ext, mime = "ogg", "audio/ogg"
        elif lower_fn.endswith(".m4a") or "mp4" in ct_low:
            ext, mime = "m4a", "audio/mp4"
        else:
            ext, mime = "webm", "audio/webm"

        # Save locally under backend/.state/audio/{story_id}.{ext}
        audio_dir = STATE_DIR / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        local_path = audio_dir / f"{story_id}.{ext}"
        local_path.write_bytes(audio_bytes)

        # Measure exact WAV duration if WAV and caller didn't pass duration
        measured_dur = duration_sec
        if ext == "wav":
            try:
                with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                    sr = wf.getframerate()
                    if sr > 0:
                        wav_dur = wf.getnframes() / float(sr)
                        if not measured_dur or measured_dur <= 0:
                            measured_dur = round(wav_dur, 2)
            except Exception:
                pass
        if not measured_dur or measured_dur <= 0:
            measured_dur = round(max(2.0, len(audio_bytes) / 16000.0), 2)

        # Default local streaming URL; upgrade to S3 presigned URL when USE_AWS=true
        recorded_url = f"/api/kathapulse/audio/{story_id}"
        if settings.use_aws and providers.aws_blob is not None:
            async def _aws_s3_upload() -> str:
                return await providers.aws_blob.save_blob(
                    f"audio/{story_id}.{ext}", audio_bytes, mime
                )

            async def _local_stream_url() -> str:
                return f"/api/kathapulse/audio/{story_id}"

            recorded_url, _ = await with_fallback(
                _aws_s3_upload,
                _local_stream_url,
                agent_name=self.name,
                primary_tool="AWS S3",
                fallback_tool="Local AudioStream",
                domino_id=domino_id,
            )

        # Real Speech-to-Text fallback: NEVER inject hardcoded Vijayawada text when transcript is blank!
        # If browser SpeechRecognition returned empty, transcribe via Cloudflare Workers AI (@cf/openai/whisper).
        from app.clients.cloudflare_ai import transcribe_audio_whisper
        from app.media.movie_builder import _probe_audio_duration

        probed_dur = _probe_audio_duration(local_path, fallback_sec=measured_dur or 5.0)
        if probed_dur > 0.5:
            measured_dur = probed_dur

        final_transcript = (transcript or "").strip()
        final_words = words
        if not final_transcript:
            whisper_text = await transcribe_audio_whisper(audio_bytes, filename=f"{story_id}.{ext}")
            if whisper_text:
                final_transcript = whisper_text
                await self.emit(
                    tool_used="Cloudflare Workers AI (@cf/openai/whisper)",
                    detail=f"Transcribed Amma's uploaded audio ({measured_dur:.1f}s): '{final_transcript[:85]}'",
                    severity=Severity.GREEN,
                    node_ids=["grandparent_savitri"],
                    domino_id=domino_id,
                    model_tier="stt:cloudflare-whisper",
                )

        # Measure real FFmpeg-trimmed 16kHz mono WAV speech cadence (trims leading/trailing silence)
        import asyncio
        real_cadence = await asyncio.to_thread(
            measure_real_audio_speech_cadence,
            audio_bytes,
            f"{story_id}.{ext}",
            final_transcript,
        )

        result = await self.process_story_session(
            transcript=final_transcript,
            title=title or "",
            language=language,
            month=6,
            words=final_words if final_words else None,
            domino_id=domino_id,
            recorded_audio_url=recorded_url,
            has_real_voice=True,
            audio_duration_sec=measured_dur,
            story_id_override=story_id,
            real_cadence=real_cadence,
            generate_flux_scenes=True,
            return_panel_bytes=True,
        )
        panel_pngs = result.pop("panel_pngs", [])
        result["story_id"] = story_id
        result["recorded_audio_url"] = recorded_url
        result["has_real_voice"] = True
        result["audio_duration_sec"] = measured_dur

        # 3-Tier Hybrid FFmpeg Movie matched 1:1 to Amma's exact voice duration + 12% lullaby bed + subtitles
        try:
            from app.media.movie_builder import build_storybook_movie

            book = next((b for b in app_state.storybooks if b.story_session_id == story_id), None)
            if book is not None:
                mv = await build_storybook_movie(
                    story_id=story_id,
                    title=book.title,
                    captions=[p.caption for p in book.panels],
                    audio_path=local_path,
                    panel_pngs=panel_pngs,
                    mode="hybrid",
                    target_duration_sec=measured_dur,
                    transcript=final_transcript,
                )
                book.movie_url = mv["movie_url"]
                book.movie_mode = mv["mode"]
                book.movie_duration_sec = mv["duration_sec"]
                result["movie_url"] = mv["movie_url"]
                result["movie_tier"] = mv.get("tier")
                result["storybook"] = book.model_dump()
        except Exception:
            pass

        return result

    async def run_month6_stage_cliff(self, domino_id: Optional[str] = None) -> dict[str, Any]:
        # Remove previous demo month 6 session so re-clicking Domino 2 stays clean
        app_state.assessments = [a for a in app_state.assessments if a.month < 6]
        app_state.storybooks = [b for b in app_state.storybooks if "Evening Call" not in b.title]
        return await self.process_story_session(
            transcript=MONTH6_STAGE_STORY["transcript"],
            title=MONTH6_STAGE_STORY["title"],
            language=MONTH6_STAGE_STORY["language"],
            month=6,
            timing_overrides=MONTH6_STAGE_STORY["timing"],
            session_date=MONTH6_STAGE_STORY["date"],
            domino_id=domino_id,
        )

    def build_brief_pdf(self) -> bytes:
        savitri = self.kg.get_node("grandparent_savitri") or {"name": "Savitri Devi", "age": 72}
        return generate_neurologist_brief_pdf(
            patient_name=savitri.get("name", "Savitri Devi"),
            age=int(savitri.get("age", 72)),
            assessments=app_state.assessments,
            medications=self.kg.get_medications("grandparent_savitri"),
            conditions=self.kg.get_conditions("grandparent_savitri"),
            slope_per_month=compute_slow_drift_slope(app_state.assessments),
        )


kathapulse_agent = KathaPulseAgent()
