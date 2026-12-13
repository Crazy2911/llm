from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from app.config import STORY_THEMES_DIR
from app.providers.base import ImageGenProvider


THEME_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("river", ("river", "boat", "ferry", "krishna", "water", "bridge", "fisherman", "ocean", "sea", "lake", "stream")),
    ("courtyard", ("mango", "pickle", "monsoon", "rain", "courtyard", "veranda", "home", "kitchen", "garden", "banyan", "village")),
    ("jungle", ("jungle", "forest", "tiger", "elephant", "peacock", "bird", "monkey", "animal", "tree", "woods", "nature")),
    ("space", ("space", "rocket", "planet", "astronaut", "galaxy", "comet", "cosmos", "mars", "universe", "fly")),
    ("festival", ("diwali", "lamp", "diya", "festival", "rangoli", "firework", "temple", "celebration", "sweets", "lantern", "wedding")),
    ("night", ("night", "moon", "star", "dream", "sleep", "bedtime", "lullaby", "twilight", "evening", "sky")),
]

THEME_CYCLE = ["courtyard", "river", "festival", "jungle", "space", "night"]


def select_watercolor_theme(text: str, scene_index: int = 0) -> str:
    low = (text or "").lower()
    for theme, kws in THEME_KEYWORDS:
        if any(k in low for k in kws):
            return theme
    return THEME_CYCLE[scene_index % len(THEME_CYCLE)]


def load_theme_watercolor_bytes(theme: str, scene_index: int = 0) -> bytes:
    """
    Load a bundled high-resolution watercolor PNG backdrop from `backend/assets/story_themes/`.
    Uses distinct theme variations across panels when multiple scenes are requested.
    """
    STORY_THEMES_DIR.mkdir(parents=True, exist_ok=True)
    candidates = [
        STORY_THEMES_DIR / f"{theme}.png",
        STORY_THEMES_DIR / f"{theme}.jpg",
        STORY_THEMES_DIR / f"{THEME_CYCLE[scene_index % len(THEME_CYCLE)]}.png",
        STORY_THEMES_DIR / "night.png",
    ]
    for path in candidates:
        if path.exists() and path.stat().st_size > 1024:
            return path.read_bytes()

    # Safety fallback if assets were somehow deleted at runtime
    img = Image.new("RGB", (854, 480), (26, 36, 62))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class WatercolorStorybookProvider(ImageGenProvider):
    """
    Zero-SVG High-Res Watercolor Storybook Provider:
    Selects bundled painterly watercolor backdrops from `backend/assets/story_themes/`
    (never draws primitive geometric SVG shapes).
    """

    tool_label = "Bundled Watercolor Art Theme"

    async def generate_panel(
        self,
        title: str,
        caption: str,
        scene_prompt: str,
        panel_index: int,
    ) -> tuple[bytes, str]:
        theme = select_watercolor_theme(f"{title} {caption} {scene_prompt}", scene_index=panel_index - 1)
        return load_theme_watercolor_bytes(theme, scene_index=panel_index - 1), "png"
