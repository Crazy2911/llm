from __future__ import annotations

import io
import re
from pathlib import Path

from PIL import Image

from app.config import STORY_THEMES_DIR
from app.providers.base import ImageGenProvider

_STYLE_NOISE_RE = re.compile(
    r"\b(?:water\s*colou?r|pixar|storybook|illustration|painterly|lighting|golden\s+hour|warm\s+nostalgic|no\s+text|bedtime)\b",
    re.I,
)

THEME_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("jungle", ("jungle", "forest", "tiger", "lion", "elephant", "peacock", "bird", "monkey", "animal", "rabbit", "fox", "bear", "deer", "tree", "woods", "nature", "king", "princess", "mountain")),
    ("space", ("space", "rocket", "planet", "astronaut", "galaxy", "comet", "cosmos", "mars", "universe", "moon", "spaceship", "alien", "stars", "fly")),
    ("festival", ("diwali", "lamp", "diya", "festival", "rangoli", "firework", "temple", "celebration", "sweets", "lantern", "wedding", "holi", "pongal", "ugadi", "dasara")),
    ("courtyard", ("mango", "pickle", "avakai", "monsoon", "rain", "courtyard", "veranda", "home", "kitchen", "garden", "banyan", "village", "grandmother", "grandfather", "farm", "school")),
    ("night", ("night", "dream", "sleep", "lullaby", "twilight", "evening", "sky", "cloud", "fairy", "magic", "owl")),
    ("river", ("river", "boat", "ferry", "krishna", "bridge", "fisherman", "ocean", "sea", "lake", "stream", "pond", "ship", "sail")),
]

THEME_CYCLE = ["courtyard", "jungle", "festival", "night", "space", "river"]


def select_watercolor_theme(text: str, scene_index: int = 0) -> str:
    """
    Match the story's true visual theme using whole-word regex matching AFTER stripping
    art-style boilerplate (so 'water' inside 'watercolor' NEVER forces river.png!).
    """
    cleaned = _STYLE_NOISE_RE.sub(" ", (text or "").lower())
    matched_themes: list[str] = []
    for theme, kws in THEME_KEYWORDS:
        score = sum(1 for k in kws if re.search(rf"\b{re.escape(k)}\b", cleaned))
        if score > 0:
            matched_themes.append((score, theme))  # type: ignore[arg-type]

    if matched_themes:
        matched_themes.sort(key=lambda x: x[0], reverse=True)  # type: ignore[index]
        # Primary matched theme for panel 0; vary with secondary match or complementary backdrop on later panels
        ordered = [t for _, t in matched_themes]  # type: ignore[misc]
        if scene_index == 0 or len(ordered) == 1:
            return ordered[0]
        return ordered[scene_index % len(ordered)]

    # Deterministic hash over story text + scene_index so different stories get different art (never always river!)
    seed = sum(ord(ch) for ch in cleaned[:80])
    return THEME_CYCLE[(seed + scene_index) % len(THEME_CYCLE)]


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
