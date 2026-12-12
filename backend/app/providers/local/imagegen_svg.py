from __future__ import annotations

import html
from app.providers.base import ImageGenProvider


PALETTES = [
    ("#0f172a", "#1e3a5f", "#f59e0b", "#fde68a"),  # twilight amber / lamps
    ("#0c4a6e", "#0284c7", "#38bdf8", "#fef08a"),  # river sky / boat
    ("#14532d", "#15803d", "#fbbf24", "#fed7aa"),  # mango orchard / monsoon
]


def _pick_theme(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ("river", "boat", "ferry", "krishna", "water", "bridge")):
        return "river"
    if any(k in t for k in ("diwali", "lamp", "diya", "star", "night", "moon", "lantern")):
        return "lamps"
    if any(k in t for k in ("mango", "pickle", "monsoon", "rain", "tree", "banyan", "garden")):
        return "mango"
    return "lamps"


class LocalSvgStorybookProvider(ImageGenProvider):
    """Generates warm, whimsical hand-crafted illustrated SVG storybook panels locally."""

    tool_label = "Local SVG-Storybook"

    async def generate_panel(
        self,
        title: str,
        caption: str,
        scene_prompt: str,
        panel_index: int,
    ) -> tuple[bytes, str]:
        theme = _pick_theme(f"{title} {caption} {scene_prompt}")
        if theme == "river":
            bg1, bg2, accent, glow = PALETTES[1]
            scene_svg = """
              <circle cx="480" cy="88" r="36" fill="#fef08a" opacity="0.92"/>
              <path d="M0 245 Q150 225 300 245 T600 245 L600 360 L0 360 Z" fill="#0369a1" opacity="0.88"/>
              <path d="M0 275 Q160 258 320 275 T600 275 L600 360 L0 360 Z" fill="#075985" opacity="0.92"/>
              <path d="M180 252 Q290 295 415 252 L390 232 L205 232 Z" fill="#78350f"/>
              <line x1="295" y1="232" x2="295" y2="145" stroke="#fef3c7" stroke-width="4"/>
              <path d="M297 148 L372 215 L297 220 Z" fill="#fde68a" opacity="0.95"/>
              <circle cx="250" cy="222" r="10" fill="#fbbf24"/>
              <circle cx="332" cy="224" r="9" fill="#f472b6"/>
              <path d="M60 220 Q100 185 150 218" stroke="#bae6fd" stroke-width="2" fill="none" opacity="0.5"/>
              <path d="M430 295 Q490 285 550 298" stroke="#7dd3fc" stroke-width="2" fill="none" opacity="0.55"/>
            """
        elif theme == "mango":
            bg1, bg2, accent, glow = PALETTES[2]
            scene_svg = """
              <ellipse cx="145" cy="82" rx="68" ry="28" fill="#cbd5e1" opacity="0.75"/>
              <ellipse cx="205" cy="88" rx="54" ry="22" fill="#94a3b8" opacity="0.68"/>
              <line x1="120" y1="120" x2="108" y2="165" stroke="#bae6fd" stroke-width="2" opacity="0.7"/>
              <line x1="165" y1="120" x2="153" y2="170" stroke="#bae6fd" stroke-width="2" opacity="0.7"/>
              <line x1="210" y1="122" x2="198" y2="168" stroke="#bae6fd" stroke-width="2" opacity="0.7"/>
              <rect x="395" y="185" width="34" height="145" rx="8" fill="#713f12"/>
              <circle cx="412" cy="155" r="76" fill="#166534"/>
              <circle cx="360" cy="175" r="52" fill="#15803d"/>
              <circle cx="465" cy="175" r="50" fill="#15803d"/>
              <ellipse cx="378" cy="178" rx="11" ry="15" fill="#fbbf24"/>
              <ellipse cx="432" cy="164" rx="11" ry="15" fill="#f59e0b"/>
              <ellipse cx="452" cy="200" rx="10" ry="14" fill="#fbbf24"/>
              <rect x="0" y="295" width="600" height="65" fill="#3f6212"/>
              <rect x="145" y="248" width="52" height="58" rx="10" fill="#b45309"/>
              <rect x="139" y="242" width="64" height="12" rx="4" fill="#fef3c7"/>
            """
        else:
            bg1, bg2, accent, glow = PALETTES[0]
            scene_svg = """
              <circle cx="495" cy="78" r="32" fill="#fef08a"/>
              <circle cx="482" cy="72" r="28" fill="#0f172a"/>
              <circle cx="95" cy="65" r="2.5" fill="#fef08a"/>
              <circle cx="170" cy="48" r="2" fill="#fde68a"/>
              <circle cx="280" cy="75" r="2.8" fill="#fef08a"/>
              <circle cx="375" cy="52" r="2" fill="#fde68a"/>
              <rect x="0" y="265" width="600" height="95" fill="#1e293b"/>
              <path d="M130 278 Q165 304 200 278 Z" fill="#b45309"/>
              <path d="M165 248 Q176 266 165 276 Q154 266 165 248 Z" fill="#fbbf24"/>
              <circle cx="165" cy="264" r="26" fill="#f59e0b" opacity="0.22"/>
              <path d="M265 278 Q300 304 335 278 Z" fill="#b45309"/>
              <path d="M300 244 Q312 264 300 276 Q288 264 300 244 Z" fill="#fbbf24"/>
              <circle cx="300" cy="262" r="30" fill="#f59e0b" opacity="0.24"/>
              <path d="M400 278 Q435 304 470 278 Z" fill="#b45309"/>
              <path d="M435 248 Q446 266 435 276 Q424 266 435 248 Z" fill="#fbbf24"/>
              <circle cx="435" cy="264" r="26" fill="#f59e0b" opacity="0.22"/>
            """

        safe_title = html.escape(title[:46])
        safe_cap = html.escape(caption[:92])
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 360" width="600" height="360">
  <defs>
    <linearGradient id="sky_{panel_index}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{bg1}"/>
      <stop offset="100%" stop-color="{bg2}"/>
    </linearGradient>
  </defs>
  <rect width="600" height="360" rx="18" fill="url(#sky_{panel_index})"/>
  {scene_svg}
  <rect x="18" y="18" width="112" height="26" rx="13" fill="#090d16" opacity="0.65"/>
  <text x="74" y="35" text-anchor="middle" font-family="system-ui, sans-serif" font-size="12" font-weight="700" fill="{glow}">PANEL {panel_index} OF 3</text>
  <rect x="18" y="302" width="564" height="44" rx="12" fill="#090d16" opacity="0.78"/>
  <text x="34" y="321" font-family="system-ui, sans-serif" font-size="13" font-weight="700" fill="{accent}">{safe_title}</text>
  <text x="34" y="338" font-family="system-ui, sans-serif" font-size="11.5" fill="#f8fafc">{safe_cap}</text>
</svg>"""
        return svg.encode("utf-8"), "svg"
