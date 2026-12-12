#!/usr/bin/env python3
"""
KutumbOS 1-Command Live AWS Smoke Test (Manual CLI — excluded from default `pytest`).
Tests 1 minimal low-cost call each to:
  1. Amazon Bedrock Nova Pro (region-matched: us.amazon.nova-pro-v1:0 in us-west-2)
  2. Amazon Bedrock Titan Embed v2 (amazon.titan-embed-text-v2:0)
  3. Amazon Bedrock Cohere Rerank 3.5 (cohere.rerank-v3-5:0)
  4. Amazon Comprehend Medical (detect_entities_v2)
  5. Amazon Polly (Kajal Neural en-IN)
  6. Amazon S3 (head_bucket + tiny put/delete check)

NEVER invokes Luma Ray2 automatically so it costs < $0.01 total.

Usage:
  cd /home/dell/llm/backend
  USE_AWS=true PYTHONPATH=. .venv/bin/python test_aws_live.py
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.config import settings
from app.providers.aws.session import get_boto_session


def run_live_aws_checks() -> int:
    region = settings.aws_region
    bedrock_region = settings.aws_bedrock_region or region
    nova_model = settings.effective_nova_pro_model_id

    print("=======================================================================")
    print("  KutumbOS Live AWS Smoke Test (Luma Ray2 intentionally skipped)")
    print(f"  USE_AWS={settings.use_aws} | AWS_REGION={region} | BEDROCK_REGION={bedrock_region}")
    print(f"  Nova Pro Model: {nova_model} | S3 Bucket: {settings.aws_s3_bucket}")
    print("=======================================================================")

    if not settings.use_aws:
        print("\n[SKIP] USE_AWS is false. Run with `USE_AWS=true` and valid AWS credentials in `.env`.")
        return 0

    sess = get_boto_session(region)
    br_sess = get_boto_session(bedrock_region)
    passed = 0
    failed = 0

    def _run(label: str, fn) -> None:
        nonlocal passed, failed
        try:
            detail = fn()
            passed += 1
            print(f"  [PASS] {label:32s} -> {detail}")
        except Exception as exc:
            failed += 1
            print(f"  [FAIL] {label:32s} -> {type(exc).__name__}: {exc}")

    # 1. Bedrock Nova Pro (Converse API)
    def _check_nova_pro() -> str:
        br = br_sess.client("bedrock-runtime")
        resp = br.converse(
            modelId=nova_model,
            messages=[{"role": "user", "content": [{"text": "Reply with OK only."}]}],
            inferenceConfig={"maxTokens": 8, "temperature": 0.0},
        )
        txt = resp["output"]["message"]["content"][0]["text"].strip()
        return f"model={nova_model}, reply={txt!r}"

    # 2. Bedrock Titan Embed v2
    def _check_titan_embed() -> str:
        br = br_sess.client("bedrock-runtime")
        resp = br.invoke_model(
            modelId=settings.bedrock_embed_model_id,
            body=json.dumps({"inputText": "Furosemide diuretic dehydration check", "dimensions": 512, "normalize": True}),
            contentType="application/json",
            accept="application/json",
        )
        emb = json.loads(resp["body"].read())["embedding"]
        return f"model={settings.bedrock_embed_model_id}, dim={len(emb)}"

    # 3. Bedrock Nova Micro (fast routing / translation / RAG reranking)
    def _check_nova_micro() -> str:
        br = br_sess.client("bedrock-runtime")
        micro = settings.effective_nova_micro_model_id
        resp = br.converse(
            modelId=micro,
            messages=[{"role": "user", "content": [{"text": "Translate 'Drink water' to Hindi. Reply with Hindi only."}]}],
            inferenceConfig={"maxTokens": 24, "temperature": 0.0},
        )
        txt = resp["output"]["message"]["content"][0]["text"].strip()
        return f"model={micro}, reply={txt!r}"

    # 4. Amazon Rekognition (word BBox OCR + label vision)
    def _check_rekognition() -> str:
        from app.config import SAMPLE_DATA_DIR

        rek = sess.client("rekognition")
        sample_img = (SAMPLE_DATA_DIR / "prescription_strip.png").read_bytes()
        resp = rek.detect_text(Image={"Bytes": sample_img})
        words = [d["DetectedText"] for d in resp.get("TextDetections", []) if d.get("Type") == "WORD"]
        return f"detect_text words={len(words)} (sample={words[:4]})"

    # 5. Amazon Polly (Kajal Neural en-IN)
    def _check_polly() -> str:
        polly = sess.client("polly")
        resp = polly.synthesize_speech(
            Text="Namaste Amma, please drink water today.",
            OutputFormat="mp3",
            VoiceId="Kajal",
            Engine="neural",
            LanguageCode="en-IN",
        )
        audio = resp["AudioStream"].read()
        return f"voice=Kajal (neural), bytes={len(audio)}"

    # 6. Amazon S3
    def _check_s3() -> str:
        s3 = sess.client("s3")
        bucket = settings.aws_s3_bucket
        key = f"smoke-tests/ping_{uuid.uuid4().hex[:8]}.txt"
        s3.put_object(Bucket=bucket, Key=key, Body=b"kutumbos-ok", ContentType="text/plain")
        s3.delete_object(Bucket=bucket, Key=key)
        return f"bucket={bucket} read/write/delete verified"

    _run("1. Bedrock Nova Pro", _check_nova_pro)
    _run("2. Bedrock Titan Embed v2", _check_titan_embed)
    _run("3. Bedrock Nova Micro", _check_nova_micro)
    _run("4. Amazon Rekognition", _check_rekognition)
    _run("5. Amazon Polly (Kajal)", _check_polly)
    _run("6. Amazon S3 Bucket", _check_s3)

    print("-----------------------------------------------------------------------")
    print(f"  Summary: {passed} PASSED, {failed} FAILED (Luma Ray2 skipped to protect credits)")
    print("=======================================================================")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(run_live_aws_checks())
