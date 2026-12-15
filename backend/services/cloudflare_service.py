from __future__ import annotations

import base64
import io
import logging
from pathlib import Path
from typing import Optional

import httpx
from PIL import Image

from app.config import STORY_THEMES_DIR, settings

logger = logging.getLogger(__name__)

FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"


class CloudflareImageService:
    """
    Free-tier Cloudflare Workers AI Image Generator (`@cf/black-forest-labs/flux-1-schnell`)
    producing crisp 1024x576 children's storybook watercolor illustrations, with guaranteed
    fallback to bundled high-res `backend/assets/story_themes/*.png`.
    """

    @property
    def is_configured(self) -> bool:
        return bool((settings.cloudflare_account_id or "").strip() and (settings.cloudflare_api_token or "").strip())

    async def generate_scene_png(
        self,
        prompt: str,
        width: int = 1024,
        height: int = 576,
        steps: int = 4,
    ) -> Optional[bytes]:
        if not self.is_configured:
            return None

        url = f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id.strip()}/ai/run/{FLUX_MODEL}"
        headers = {
            "Authorization": f"Bearer {settings.cloudflare_api_token.strip()}",
            "Content-Type": "application/json",
        }
        payload = {
            "prompt": (
                "Warm Indian children's picture-book watercolor illustration, studio Ghibli and Pixar lighting, "
                "rich textures, gentle expressive storytelling, crisp clean edges, no text watermark: "
                f"{prompt[:420]}"
            ),
            "width": width,
            "height": height,
            "num_steps": steps,
        }
        try:
            async with httpx.AsyncClient(timeout=28.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                ctype = (resp.headers.get("content-type") or "").lower()
                raw_img: Optional[bytes] = None
                if "application/json" in ctype:
                    data = resp.json()
                    b64 = (data.get("result") or {}).get("image") or data.get("image")
                    if b64:
                        raw_img = base64.b64decode(b64)
                elif resp.content and len(resp.content) > 1000:
                    raw_img = resp.content

                if not raw_img:
                    return None
                with Image.open(io.BytesIO(raw_img)) as im:
                    out = io.BytesIO()
                    im.convert("RGB").resize((width, height), Image.Resampling.LANCZOS).save(out, format="PNG")
                    return out.getvalue()
        except Exception as exc:
            logger.warning("Cloudflare FLUX.1-schnell failed (%s): %s", type(exc).__name__, exc)
            return None

    @staticmethod
    def pick_bundled_theme_png(text: str, panel_idx: int = 0) -> Optional[bytes]:
        lower = (text or "").lower()
        order = ["courtyard", "river", "festival", "jungle", "space", "night"]
        if any(k in lower for k in ("river", "boat", "krishna", "water", "lotus", "lake", "ocean")):
            order = ["river", "courtyard", "night", "festival", "jungle", "space"]
        elif any(k in lower for k in ("diwali", "lamp", "festival", "diya", "sparkler", "temple", "rangoli")):
            order = ["festival", "night", "courtyard", "river", "jungle", "space"]
        elif any(k in lower for k in ("forest", "jungle", "tiger", "elephant", "peacock", "bird", "monkey")):
            order = ["jungle", "courtyard", "river", "night", "festival", "space"]
        elif any(k in lower for k in ("moon", "star", "rocket", "space", "planet", "sky")):
            order = ["space", "night", "festival", "courtyard", "river", "jungle"]
        elif any(k in lower for k in ("mango", "pickle", "monsoon", "rain", "veranda", "courtyard", "grandma")):
            order = ["courtyard", "festival", "river", "night", "jungle", "space"]

        chosen = order[panel_idx % len(order)]
        path = Path(STORY_THEMES_DIR) / f"{chosen}.png"
        if path.exists():
            return path.read_bytes()
        for p in sorted(Path(STORY_THEMES_DIR).glob("*.png")):
            return p.read_bytes()
        return None


cloudflare_image_service = CloudflareImageService()
