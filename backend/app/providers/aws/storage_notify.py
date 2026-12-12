from __future__ import annotations

import asyncio
import json
from typing import Any

from app.config import settings
from app.providers.aws.session import get_boto_session, track_aws_cost
from app.providers.base import BlobProvider, NotifyProvider, StoreProvider


class AwsS3BlobProvider(BlobProvider):
    """Stores ONLY redacted documents, generated storybooks, voice clips, and clinical briefs in S3."""

    tool_label = "AWS S3"

    async def save_blob(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        def _call() -> str:
            s3 = get_boto_session(settings.aws_region).client("s3")
            clean_key = key.lstrip("/")
            s3.put_object(
                Bucket=settings.aws_s3_bucket,
                Key=clean_key,
                Body=data,
                ContentType=content_type,
            )
            url = s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": settings.aws_s3_bucket, "Key": clean_key},
                ExpiresIn=3600,
            )
            track_aws_cost(0.0001)
            return url

        return await asyncio.to_thread(_call)


class AwsDynamoDBStoreProvider(StoreProvider):
    """Persists family graph snapshots, longitudinal speech metrics, and alert logs in DynamoDB."""

    tool_label = "AWS DynamoDB"

    def _ensure_table(self, ddb: Any, table_name: str) -> None:
        existing = ddb.list_tables().get("TableNames", [])
        if table_name not in existing:
            ddb.create_table(
                TableName=table_name,
                KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
                AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}],
                BillingMode="PAY_PER_REQUEST",
            )

    async def put_record(self, table: str, key: str, item: dict[str, Any]) -> None:
        def _call() -> None:
            ddb = get_boto_session(settings.aws_region).client("dynamodb")
            tname = f"{settings.aws_dynamodb_prefix}{table}"
            self._ensure_table(ddb, tname)
            ddb.put_item(
                TableName=tname,
                Item={
                    "pk": {"S": key},
                    "payload_json": {"S": json.dumps(item, default=str)[:350000]},
                },
            )
            track_aws_cost(0.0001)

        await asyncio.to_thread(_call)


async def send_telegram_webhook(subject: str, message: str) -> dict[str, Any] | None:
    """Instant India-safe Red Alert delivery via Telegram Bot API (zero TRAI DLT friction)."""
    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return None
    import httpx

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": settings.telegram_chat_id,
        "text": f"🚨 {subject}\n\n{message}"[:3900],
        "disable_web_page_preview": True,
    }
    async with httpx.AsyncClient(timeout=settings.external_api_timeout_sec) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return {
            "channel": "telegram-webhook",
            "ok": bool(data.get("ok")),
            "message_id": data.get("result", {}).get("message_id"),
        }


class AwsSNSNotifyProvider(NotifyProvider):
    """
    India-Safe Red Alert Delivery (avoids +91 AWS SNS TRAI DLT SMS block):
      (a) Amazon SNS Topic Email (`SNS_TOPIC_ARN` / `AWS_SNS_TOPIC_ARN` — works immediately after email confirmation)
      (b) Optional instant Telegram Bot Webhook (`TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` via httpx)
    """

    tool_label = "AWS SNS Email / Telegram"

    async def send_red_alert(
        self, subject: str, message: str, recipients: list[str]
    ) -> dict[str, Any]:
        channels: list[str] = []
        results: dict[str, Any] = {"delivered": False, "recipients": recipients, "channels": channels}

        topic_arn = settings.effective_sns_topic_arn
        if topic_arn:
            def _publish_topic() -> dict[str, Any]:
                sns = get_boto_session(settings.aws_region).client("sns")
                resp = sns.publish(
                    TopicArn=topic_arn,
                    Subject=subject[:98],
                    Message=message,
                )
                track_aws_cost(0.0005)
                return {"message_id": resp.get("MessageId"), "topic_arn": topic_arn}

            sns_res = await asyncio.to_thread(_publish_topic)
            channels.append("aws-sns-email-topic")
            results["sns"] = sns_res
            results["delivered"] = True

        if settings.telegram_bot_token and settings.telegram_chat_id:
            try:
                tg_res = await send_telegram_webhook(subject, message)
                if tg_res:
                    channels.append("telegram-webhook")
                    results["telegram"] = tg_res
                    results["delivered"] = True
            except Exception as exc:
                results["telegram_error"] = str(exc)[:120]

        if not results["delivered"]:
            raise RuntimeError(
                "Neither SNS_TOPIC_ARN (Email Topic) nor TELEGRAM_BOT_TOKEN+TELEGRAM_CHAT_ID configured"
            )
        results["channel"] = "+".join(channels)
        return results
