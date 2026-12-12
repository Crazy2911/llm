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
    score_against_baseline,
)
from app.cognitive.brief import generate_neurologist_brief_pdf
from app.cognitive.metrics import compute_speech_metrics, synthesize_word_timestamps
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
        subtitles = {
            "en-IN": en_script,
            "hi-IN": hi_text if tr_tool == "AWS Translate" else hi_fallback,
            "te-IN": te_text if tr_tool == "AWS Translate" else te_fallback,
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
    ) -> dict[str, Any]:
        # 1. Privacy Firewall first
        redaction = await maskvault_agent.redact(transcript, domino_id=domino_id)

        # 2. Word-level timestamps preserved (never strip pauses/hesitations)
        if not words:
            t_kwargs = timing_overrides or {
                "base_gap_sec": 0.16,
                "pre_noun_pause_sec": 0.48,
                "long_pause_prob": 0.20,
                "long_pause_sec": 0.92,
                "seed": len(transcript) + month * 17,
            }
            words = synthesize_word_timestamps(transcript, **t_kwargs)
            # Scale word timestamps cleanly to actual recorded audio duration when provided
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

        # 3. Deterministic Cognitive Biomarker Engine (pure Python/NumPy)
        metrics = compute_speech_metrics(words)
        if audio_duration_sec and audio_duration_sec > metrics.total_duration_sec:
            metrics.total_duration_sec = round(float(audio_duration_sec), 2)
        prev_z = app_state.assessments[-1].z_composite if app_state.assessments else 0.0
        z_scores, z_comp, acute_cliff = score_against_baseline(
            metrics, app_state.baseline, prev_recent_z=prev_z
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
            transcript, now_iso, prior_dicts, self.kg
        )
        triage = classify_cognitive_triage(z_comp, acute_cliff, contradictions, repeats)

        sess_id = story_id_override or f"sess_m{month}_{uuid.uuid4().hex[:6]}"
        assessment = CognitiveAssessment(
            session_id=sess_id,
            month=month,
            date=now_iso,
            title=title,
            language=language,
            transcript=transcript,
            metrics=metrics,
            z_scores=z_scores,
            z_composite=z_comp,
            acute_cliff_triggered=acute_cliff,
            contradictions=contradictions,
            verbatim_repeats=repeats,
            triage=triage,
        )
        app_state.assessments.append(assessment)

        # 4. Update Living Family Knowledge Graph
        story_node_id = f"story_{sess_id}"
        self.kg.upsert_node(
            story_node_id,
            "Story",
            title[:30],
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
            tool_used="KathaPulse Biomarker Engine (NumPy RQA + Z-Score)",
            detail=(
                f"Month {month} speech biomarkers computed: Z={z_comp:+.2f}σ | "
                f"Pause={metrics.pause_to_speech_ratio:.2f} | Pre-Noun={metrics.mean_pre_noun_latency:.2f}s | "
                f"MATTR={metrics.mattr:.2f} | RQA={metrics.rqa_recurrence_rate:.3f}"
                + (" | ACUTE CLIFF >2.2σ!" if acute_cliff else "")
            ),
            severity=Severity.RED if triage == TriageLevel.RED else (Severity.AMBER if triage == TriageLevel.AMBER else Severity.GREEN),
            node_ids=flashed_nodes,
            domino_id=domino_id,
            metadata={"z_composite": z_comp, "acute_cliff": acute_cliff},
        )

        # 5. Generate 3-panel Bedtime Storybook for Aarav (Nova Canvas when USE_AWS=true; Local SVG fallback)
        sentences = [s.strip() for s in transcript.replace("...", ".").split(".") if len(s.strip()) > 12]
        panels: list[StorybookPanel] = []
        img_tool_used = "Local SVG-Storybook"
        for idx in range(3):
            cap = sentences[idx] if idx < len(sentences) else f"{title} — Grandma's story for Aarav"
            scene_prompt = (
                f"Warm illustrated children's bedtime storybook watercolor scene: {cap}. "
                f"Gentle golden evening lighting, Indian family nostalgia."
            )

            async def _aws_img(c: str = cap, sp: str = scene_prompt, i: int = idx + 1) -> tuple[bytes, str]:
                if providers.aws_image_gen:
                    return await providers.aws_image_gen.generate_panel(title, c, sp, i)
                raise RuntimeError("AWS Bedrock Stability Image Core not configured")

            async def _local_img(c: str = cap, sp: str = scene_prompt, i: int = idx + 1) -> tuple[bytes, str]:
                return await providers.image_gen.generate_panel(title, c, sp, i)

            raw_bytes, img_tool_used = await with_fallback(
                _aws_img,
                _local_img,
                agent_name=self.name,
                primary_tool="AWS Bedrock Stability Image Core",
                fallback_tool="Local SVG-Storybook",
                domino_id=domino_id,
            )
            img_data, ext = raw_bytes
            ctype = "image/png" if ext == "png" else "image/svg+xml"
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
            title=title,
            date=now_iso[:10],
            language=language,
            narration_text=transcript,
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
                tool_used="KathaPulse Real-Voice Storybook Sync",
                detail=f"Saved Amma's voice memory ({dur_lbl}) -> Synced to Aarav's Storybook '{title}'.",
                severity=Severity.GREEN,
                node_ids=["grandparent_savitri", "child_aarav", story_node_id],
                domino_id=domino_id,
                model_tier="real-voice-audio",
                metadata={"recorded_audio_url": recorded_audio_url, "duration_sec": audio_duration_sec},
            )
        else:
            await self.emit(
                tool_used=img_tool_used,
                detail=f"Published 3-panel illustrated bedtime storybook '{title}' to Aarav's Bedtime Stories shelf.",
                severity=Severity.GREEN,
                node_ids=["child_aarav", story_node_id],
                domino_id=domino_id,
            )

        # 6. Escalate if Acute Cliff or Contradiction -> Non-Diagnostic Neurologist Brief
        brief_url = "/api/kathapulse/brief.pdf"
        # Enforce Non-Diagnostic Policy Guardrail before publishing cognitive screening alerts
        if triage in (TriageLevel.RED, TriageLevel.AMBER):
            reason_parts = [f"Personal speech drift Z={z_comp:+.2f}σ"]
            if acute_cliff:
                reason_parts.append("ACUTE CLIFF (>2.2σ within 48h — rule out UTI/dehydration/drug reaction)")
            if contradictions:
                reason_parts.append(contradictions[0]["detail"])
            if repeats:
                reason_parts.append(repeats[0]["detail"])
            alert_detail = "; ".join(reason_parts) + ". Non-Diagnostic Longitudinal Screening Support — Share with Qualified Physician."
            g_verdict = await enforce_guardrail(
                alert_detail,
                agent_name=self.name,
                context_snippets=[transcript, "speech drift", "non-diagnostic", "physician"],
                domino_id=domino_id,
                model_tier="deterministic-math",
            )
            await register_alert(
                agent_name=self.name,
                severity=triage,
                title=f"KathaPulse Speech-Drift Screening Alert ({z_comp:+.2f}σ)",
                detail=g_verdict.sanitized_text,
                risk=0.84 if triage == TriageLevel.RED else 0.45,
                node_ids=flashed_nodes,
                domino_id=domino_id,
                action_url=brief_url,
                dispatch_sns=(triage == TriageLevel.RED),
            )

        return {
            "assessment": assessment.model_dump(),
            "storybook": storybook.model_dump(),
            "brief_url": brief_url,
            "redaction_masked_count": len(redaction.entities_masked),
            "slope_per_month": compute_slow_drift_slope(app_state.assessments),
        }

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

        # Feed to Amazon Transcribe when USE_AWS=true (preserving word-level pause timestamps)
        final_transcript = (transcript or "").strip()
        final_words = words
        if settings.use_aws and providers.aws_stt is not None:
            async def _aws_stt():
                return await providers.aws_stt.transcribe_with_timestamps(
                    audio_bytes, language=language, hint_transcript=final_transcript or None
                )

            async def _local_stt():
                return (
                    final_transcript
                    or "Tonight I want to tell Aarav about the warm golden Diwali lamps glowing along our Vijayawada courtyard.",
                    final_words or [],
                )

            (stt_text, stt_words), _ = await with_fallback(
                _aws_stt,
                _local_stt,
                agent_name=self.name,
                primary_tool="AWS Transcribe",
                fallback_tool="Browser WebSpeech",
                domino_id=domino_id,
            )
            if stt_text:
                final_transcript = stt_text
            if stt_words:
                final_words = stt_words

        if not final_transcript:
            final_transcript = (
                "Tonight I remember the warm monsoon evening in Kanuru by the Krishna river "
                "when golden lamps floated softly on the water. Goodnight little Aarav!"
            )

        result = await self.process_story_session(
            transcript=final_transcript,
            title=title or "Amma's Recorded Bedtime Story",
            language=language,
            month=6,
            words=final_words if final_words else None,
            domino_id=domino_id,
            recorded_audio_url=recorded_url,
            has_real_voice=True,
            audio_duration_sec=measured_dur,
            story_id_override=story_id,
        )
        result["story_id"] = story_id
        result["recorded_audio_url"] = recorded_url
        result["has_real_voice"] = True
        result["audio_duration_sec"] = measured_dur

        # Automatically build a local FFmpeg Hybrid Ken Burns MP4 synced with Amma's real voice ($0 AWS cost!)
        try:
            from app.media.movie_builder import build_storybook_movie

            book = next((b for b in app_state.storybooks if b.story_session_id == story_id), None)
            if book is not None:
                mv = await build_storybook_movie(
                    story_id=story_id,
                    title=book.title,
                    captions=[p.caption for p in book.panels],
                    audio_path=local_path,
                    mode="hybrid",
                    target_duration_sec=measured_dur,
                )
                book.movie_url = mv["movie_url"]
                book.movie_mode = mv["mode"]
                book.movie_duration_sec = mv["duration_sec"]
                result["movie_url"] = mv["movie_url"]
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
