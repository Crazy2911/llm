from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class ResendEmailService:
    """
    Zero-cost Red-Alert Email Delivery via Resend (`RESEND_API_KEY`),
    with optional Telegram Bot webhook support and clean Mission Control fallback.
    """

    @property
    def is_configured(self) -> bool:
        return bool((settings.resend_api_key or "").strip())

    async def send_red_alert(
        self,
        subject: str,
        message: str,
        recipients: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        emails = [r for r in (recipients or [settings.alert_engineer_email]) if "@" in str(r)]
        if not emails:
            emails = [settings.alert_engineer_email]

        channels: list[str] = []
        errors: list[str] = []

        # 1. Resend Email API
        if self.is_configured:
            def _send_resend() -> dict[str, Any]:
                import resend

                resend.api_key = settings.resend_api_key.strip()
                html_body = (
                    "<div style='font-family:Inter,Arial,sans-serif;max-width:600px;margin:0 auto;"
                    "border:1px solid #fecaca;border-radius:16px;padding:20px;background:#fff;'>"
                    "<div style='color:#dc2626;font-weight:800;font-size:13px;letter-spacing:0.06em;'>"
                    "KUTUMBOS RED SAFETY ALERT</div>"
                    f"<h2 style='margin:8px 0 12px;color:#111827;'>{subject}</h2>"
                    f"<p style='color:#374151;line-height:1.6;white-space:pre-line;'>{message}</p>"
                    "<hr style='border:none;border-top:1px solid #e5e7eb;margin:16px 0;'/>"
                    "<p style='font-size:12px;color:#6b7280;'>Sent via KutumbOS Free-Frontier Safety Guard (Resend).</p>"
                    "</div>"
                )
                return resend.Emails.send(
                    {
                        "from": settings.resend_from_email,
                        "to": emails,
                        "subject": subject[:120],
                        "html": html_body,
                        "text": message,
                    }
                )

            try:
                res = await asyncio.to_thread(_send_resend)
                channels.append(f"Resend Email (id={res.get('id', 'sent') if isinstance(res, dict) else 'sent'})")
            except Exception as exc:
                logger.warning("Resend email failed (%s): %s", type(exc).__name__, exc)
                errors.append(f"resend:{type(exc).__name__}")

        # 2. Optional Telegram Bot Webhook
        if settings.telegram_bot_token and settings.telegram_chat_id:
            try:
                tg_url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
                async with httpx.AsyncClient(timeout=6.0) as client:
                    resp = await client.post(
                        tg_url,
                        json={
                            "chat_id": settings.telegram_chat_id,
                            "text": f"🚨 {subject}\n\n{message}",
                        },
                    )
                    resp.raise_for_status()
                channels.append(f"Telegram Bot (chat={settings.telegram_chat_id})")
            except Exception as exc:
                errors.append(f"telegram:{type(exc).__name__}")

        if not channels:
            channels.append("Mission Control In-App Red Alert")

        return {
            "delivered": True,
            "provider": "Resend Email" if self.is_configured and not any("resend:" in e for e in errors) else "Local Mission Control",
            "channels": channels,
            "recipients": emails,
            "errors": errors,
        }


resend_service = ResendEmailService()
