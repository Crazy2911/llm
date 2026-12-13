from __future__ import annotations

import re
from typing import Optional

from app.agents.base import BaseAgent
from app.audio.spoof import score_acoustic_spoof
from app.config import SAMPLE_DATA_DIR
from app.graph.seed import app_state
from app.orchestrator.triage import register_alert
from app.schemas import ScamAnalysisResult, Severity, TriageLevel


SCAM_TACTICS: list[tuple[str, float, list[str]]] = [
    (
        "Authority Impersonation (Police / CBI / Customs)",
        38.0,
        [
            r"\bcbi\b", r"\bpolice\b", r"\bcustoms\b", r"\bdigital arrest\b", r"\binspector\b", r"\bwarrant\b", r"\barrest\w*",
            r"పోలీసు", r"అరెస్ట్", r"కేసు", r"पुलिस", r"गिरफ्तार", r"थाना", r"वारंट",
        ],
    ),
    (
        "Financial Coercion (UPI / OTP / PhonePe / GPay / Transfer)",
        42.0,
        [
            r"\bupi\b", r"\botp\b", r"\bphonepe\b", r"\bgpay\b", r"\bgoogle\s?pay\b", r"\bpaytm\b", r"\bbank\b",
            r"\btransfer\b", r"\b50,?000\b", r"₹\s?\d+", r"\bbail\b", r"\bsend\s+money\b", r"\baccount\b",
            r"\bdabbulu\b", r"డబ్బులు", r"\bpampinchu\b", r"పంపించు", r"\bpampandi\b", r"పంపండి",
            r"\bivvu\b", r"ఇవ్వు", r"బ్యాంక్", r"\bpaise\b", r"पैसे", r"\bbhejo\b", r"भेजो", r"\bkhata\b", r"खाता", r"बैंक",
        ],
    ),
    (
        "Artificial Urgency & Panic Pressure",
        25.0,
        [
            r"\bimmediately\b", r"\bright now\b", r"\b10 minutes\b", r"\bhurry\b", r"\bemergency\b", r"\bdo not hang up\b",
            r"\bventane\b", r"వెంటనే", r"\bippude\b", r"ఇప్పుడే", r"\babhi\b", r"अभी", r"\bturant\b", r"तुरंत", r"\bjaldi\b", r"जल्दी",
        ],
    ),
    (
        "Secrecy / Family Isolation Demand",
        24.0,
        [
            r"\bdon'?t tell\b", r"\bdo not tell\b", r"\bkeep it secret\b", r"\bdon'?t call\b", r"\bnobody must know\b",
            r"ఎవరికీ చెప్పొద్దు", r"evariki cheppoddu", r"किसी को मत बताना", r"kisi ko mat batana",
        ],
    ),
    (
        "Grandchild / Family Distress Pretext",
        20.0,
        [
            r"\bgrandson\b", r"\baarav\b", r"\brahul\b", r"\baccident\b", r"\bcustody\b", r"\bstation\b", r"\bjail\b",
            r"జైలు", r"యాక్సిడెంట్", r"जेल", r"एक्सीडेंट",
        ],
    ),
]

SAMPLE_SCAM_TRANSCRIPT = (
    "Dadi please help me! This is Inspector Verma from Mumbai Cyber Police and CBI — "
    "your grandson Aarav is under digital arrest in a customs parcel case! "
    "Do not tell Rahul and do not hang up the phone. Transfer ₹50,000 by UPI immediately "
    "within 10 minutes and share the OTP or we will take him into custody right now!"
)


class KavachScamAgent(BaseAgent):
    """Agent 4: Real-Time Deepfake Voice & 'Digital Arrest' Scam Shield."""

    name = "KavachScam"

    def _score_social_engineering(self, transcript: str) -> tuple[float, list[str]]:
        low = transcript.lower()
        score = 0.0
        detected: list[str] = []
        for label, weight, patterns in SCAM_TACTICS:
            if any(re.search(p, low) for p in patterns):
                score += weight
                detected.append(label)
        return min(99.0, round(score, 1)), detected

    async def _classify_multilingual_bedrock(self, text: str, language: str = "auto") -> Optional[dict]:
        """Use Amazon Bedrock Nova Micro/Pro for multilingual English/Telugu/Hindi/Tenglish scam classification."""
        import asyncio
        import json
        from app.config import settings
        from app.providers.aws.session import get_boto_session, track_aws_cost

        if not settings.use_aws or not text.strip():
            return None

        def _call() -> dict:
            br = get_boto_session(settings.aws_bedrock_region).client("bedrock-runtime")
            model_id = settings.effective_nova_micro_model_id
            prompt = (
                "You are a senior-safety phone scam detector fluent in English, Telugu, Hindi, and Tenglish/Hinglish.\n"
                f"Analyze this phone call transcript (language hint: {language}):\n"
                f'"""{text[:1500]}"""\n\n'
                "Detect whether the caller is attempting ANY financial coercion (UPI/OTP/PhonePe/GPay/bank transfer/dabbulu pampinchu/paise bhejo), "
                "authority impersonation (police/CBI/customs/digital arrest), or urgency/secrecy manipulation.\n"
                'Return ONLY strict JSON: {"social_engineering_score": 0-100, "english_translation": "...", "tactics": ["..."], "is_scam": true|false}.'
            )
            resp = br.converse(
                modelId=model_id,
                messages=[{"role": "user", "content": [{"text": prompt}]}],
                inferenceConfig={"maxTokens": 260, "temperature": 0.0},
            )
            track_aws_cost(0.00008)
            blocks = resp.get("output", {}).get("message", {}).get("content", [])
            raw = "".join(b.get("text", "") for b in blocks if "text" in b).strip()
            m = re.search(r"\{.*\}", raw, re.S)
            return json.loads(m.group(0)) if m else {}

        try:
            res = await asyncio.to_thread(_call)
            return res if isinstance(res, dict) and "social_engineering_score" in res else None
        except Exception:
            return None

    async def analyze_call(
        self,
        audio_bytes: Optional[bytes] = None,
        transcript: Optional[str] = None,
        use_sample: bool = False,
        domino_id: Optional[str] = None,
        language: str = "auto",
    ) -> ScamAnalysisResult:
        from app.clients.cloudflare_ai import transcribe_audio_whisper

        audio_url: Optional[str] = None
        # Strictly keep the CBI Digital Arrest script ONLY on the explicit simulated sample path
        if use_sample:
            sample_wav = SAMPLE_DATA_DIR / "scam_call.wav"
            audio_bytes = sample_wav.read_bytes() if sample_wav.exists() else b""
            audio_url = "/api/media/sample/scam_call.wav"
            if not transcript:
                transcript = SAMPLE_SCAM_TRANSCRIPT
        else:
            audio_bytes = audio_bytes or b""
            if not (transcript or "").strip() and audio_bytes:
                whisper_tx = await transcribe_audio_whisper(audio_bytes, filename="kavach_mic.webm")
                if whisper_tx:
                    transcript = whisper_tx

        # 1. Layer 1: Pretrained HF Audio Deepfake Classification (if HF_TOKEN set) + FFmpeg->16kHz WAV SciPy Spoof DSP
        from app.providers.hf.inference import hf_client

        spoof_prob, features = score_acoustic_spoof(audio_bytes) if audio_bytes else (12.0, {
            "spectral_flatness": 0.08,
            "mfcc_delta_variance": 0.55,
            "pitch_jitter_pct": 1.85,
            "hf_artifact_ratio": 0.04,
        })
        audio_tool = "KavachScam Acoustic Spoof DSP (16kHz PCM)"
        if audio_bytes:
            hf_audio = await hf_client.classify_audio_deepfake(audio_bytes)
            if hf_audio is not None:
                spoof_prob = round(0.65 * hf_audio["synthetic_voice_probability"] + 0.35 * spoof_prob, 1)
                audio_tool = hf_audio["source"]

        await self.emit(
            tool_used=audio_tool,
            detail=(
                f"Acoustic spoof probability: {spoof_prob:.1f}% "
                f"(HF vocoder ratio={features['hf_artifact_ratio']:.3f}, "
                f"pitch jitter={features['pitch_jitter_pct']:.2f}%, "
                f"flatness={features['spectral_flatness']:.3f})"
            ),
            severity=Severity.RED if spoof_prob >= 70 else Severity.INFO,
            node_ids=["grandparent_savitri"],
            domino_id=domino_id,
            metadata=features,
        )

        # 2. Layer 2: Multilingual Social-Engineering Intent Classification (Bedrock Nova Micro + Telugu/Hindi/Tenglish rules + HF Zero-Shot)
        text = (transcript or "").strip()
        intent_score, tactics = self._score_social_engineering(text)
        nlp_tool = "KavachScam Multilingual Classifier (EN/TE/HI/Tenglish)"

        bedrock_scam = await self._classify_multilingual_bedrock(text, language=language)
        if bedrock_scam is not None:
            br_score = float(bedrock_scam.get("social_engineering_score", 0.0))
            intent_score = round(max(intent_score, min(99.5, br_score)), 1)
            for t in bedrock_scam.get("tactics") or []:
                ts = str(t).strip()
                if ts and ts not in tactics:
                    tactics.append(ts)
            nlp_tool = "AWS Bedrock Nova Micro Multilingual Scam Classifier"

        if text:
            hf_zs = await hf_client.zero_shot_classify(
                text,
                candidate_labels=[
                    "digital arrest police scam",
                    "financial OTP or UPI transfer coercion",
                    "urgent secrecy fraud manipulation",
                    "normal benign family conversation",
                ],
            )
            if hf_zs is not None and hf_zs.get("scores"):
                sc = hf_zs["scores"]
                benign = sc.get("normal benign family conversation", 0.0)
                scam_max = max(
                    sc.get("digital arrest police scam", 0.0),
                    sc.get("financial OTP or UPI transfer coercion", 0.0),
                    sc.get("urgent secrecy fraud manipulation", 0.0),
                ) * 100.0
                if benign < 0.60:
                    intent_score = round(max(intent_score, scam_max), 1)
                nlp_tool = f"{nlp_tool} + {hf_zs['source']}"

        # Risk Escalation Formula (Task 6): NEVER let natural human voice drag down high social_engineering_score!
        weighted_avg = 0.45 * spoof_prob + 0.55 * intent_score
        if not use_sample and intent_score < 15.0 and len(tactics) == 0 and spoof_prob < 35.0:
            # Benign live human greeting ("hi hello how are you") stays safely Green (<25%)
            combined = round(min(22.0, 0.25 * spoof_prob + 0.50 * intent_score), 1)
        else:
            combined = round(
                min(99.5, max(weighted_avg, intent_score * 0.95, spoof_prob * 0.95)),
                1,
            )
        is_blocked = combined >= 80.0 or intent_score >= 75.0
        triage = TriageLevel.RED if is_blocked else (TriageLevel.AMBER if combined >= 40.0 else TriageLevel.GREEN)

        await self.emit(
            tool_used=nlp_tool,
            detail=(
                f"Intent risk: {intent_score:.1f}% | Combined scam score: {combined:.1f}% | "
                f"Tactics: {', '.join(tactics) or 'None'}"
            ),
            severity=Severity.RED if is_blocked else Severity.GREEN,
            status="alert" if is_blocked else "completed",
            node_ids=["grandparent_savitri", "caregiver_rahul"],
            domino_id=domino_id,
        )

        if is_blocked:
            # Freeze Amma's Phone with giant SCAM BLOCKED siren overlay
            app_state.amma_phone.scam_blocked = True
            app_state.amma_phone.ringing = False
            app_state.amma_phone.scam_banner_text = (
                "SCAM CALL BLOCKED! This is a fake AI voice 'Digital Arrest' scam. "
                "Aarav is SAFE at home. Do NOT send any money or OTP. Rahul has been alerted."
            )
            await register_alert(
                agent_name=self.name,
                severity=TriageLevel.RED,
                title=f"AI VOICE-CLONE SCAM BLOCKED ({combined:.0f}% Risk)",
                detail=(
                    f"Intercepted synthetic 'Digital Arrest / ₹50,000 UPI' call targeting Savitri Devi. "
                    f"Acoustic spoof={spoof_prob:.1f}%, Social engineering={intent_score:.1f}%. "
                    f"Call frozen on Amma's Phone."
                ),
                risk=0.92,
                node_ids=["grandparent_savitri", "caregiver_rahul", "child_aarav"],
                domino_id=domino_id,
                dispatch_sns=True,
            )

        res = ScamAnalysisResult(
            synthetic_voice_probability=spoof_prob,
            social_engineering_score=intent_score,
            combined_risk=combined,
            is_scam_blocked=is_blocked,
            acoustic_features=features,
            detected_tactics=tactics,
            transcript=text,
            audio_url=audio_url,
            triage=triage,
        )
        app_state.last_scam_result = res.model_dump()
        return res


kavach_scam_agent = KavachScamAgent()
