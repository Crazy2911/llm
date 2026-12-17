from __future__ import annotations

import math
from pathlib import Path
from typing import Iterable, Optional

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

REPO_ROOT = Path("/home/dell/llm")
OUT_PPTX = REPO_ROOT / "KutumbOS_Presentation.pptx"
ASSET_DIR = Path("/home/dell/.gemini/antigravity/brain/9af1cc83-4df7-416b-82f1-f3d314eba730/scratch/ppt_assets")
ASSET_DIR.mkdir(parents=True, exist_ok=True)
KG_PNG = ASSET_DIR / "knowledge_graph.png"

# Palette — Warm Consumer + Dark X-Ray Dual Aesthetic
CREAM = RGBColor(0xFA, 0xF8, 0xF5)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
SOFT_SLATE = RGBColor(0xF1, 0xF5, 0xF9)
INK = RGBColor(0x0F, 0x17, 0x2A)
MUTED = RGBColor(0x47, 0x55, 0x69)
BORDER_LIGHT = RGBColor(0xE2, 0xE8, 0xF0)

DARK_BG = RGBColor(0x0B, 0x11, 0x20)
DARK_CARD = RGBColor(0x13, 0x1C, 0x31)
DARK_CARD_ALT = RGBColor(0x1B, 0x26, 0x40)
DARK_BORDER = RGBColor(0x2A, 0x39, 0x58)
DARK_TEXT = RGBColor(0xF8, 0xFA, 0xFC)
DARK_MUTED = RGBColor(0x94, 0xA3, 0xB8)

TEAL = RGBColor(0x0F, 0x76, 0x6E)
TEAL_SOFT = RGBColor(0xE6, 0xF4, 0xF1)
EMERALD = RGBColor(0x10, 0xB9, 0x81)
EMERALD_SOFT = RGBColor(0xEC, 0xFD, 0xF5)
CYAN = RGBColor(0x22, 0xD3, 0xEE)
SKY = RGBColor(0x38, 0xBD, 0xF8)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_BRIGHT = RGBColor(0xF5, 0x9E, 0x0B)
AMBER_SOFT = RGBColor(0xFE, 0xF3, 0xC7)
CRIMSON = RGBColor(0xDC, 0x26, 0x26)
RED_BRIGHT = RGBColor(0xEF, 0x44, 0x44)
RED_SOFT = RGBColor(0xFE, 0xE2, 0xE2)
VIOLET = RGBColor(0xA8, 0x55, 0xF7)
VIOLET_SOFT = RGBColor(0xF3, 0xE8, 0xFF)
PINK = RGBColor(0xF4, 0x72, 0xB6)
GOLD = RGBColor(0xFA, 0xCC, 0x15)
INDIGO = RGBColor(0x4F, 0x46, 0xE5)

FONT_SANS = "Arial"
FONT_MONO = "DejaVu Sans Mono"


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf",
        ]
    )
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def generate_knowledge_graph_png(out_path: Path) -> Path:
    """Render a high-res (1560x1080) non-overlapping Living Family Knowledge Graph visual."""
    S = 2  # 2x supersampling for crisp anti-aliased lines & text
    W, H = 1560 * S, 1080 * S
    img = Image.new("RGBA", (W, H), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img)

    # Subtle radial-grid backdrop
    for gx in range(80 * S, W, 120 * S):
        draw.line([(gx, 0), (gx, H)], fill=(25, 36, 58, 255), width=1 * S)
    for gy in range(80 * S, H, 120 * S):
        draw.line([(0, gy), (W, gy)], fill=(25, 36, 58, 255), width=1 * S)

    f_title = _load_font(22 * S, bold=True)
    f_node = _load_font(17 * S, bold=True)
    f_sub = _load_font(14 * S, bold=False)
    f_edge = _load_font(13 * S, bold=True)

    # Coordinates in 1560x1080 logical space
    nodes = {
        "grandparent": (780, 500, 56, (245, 158, 11), "Savitri Devi", "Grandparent (72)"),
        "caregiver": (780, 145, 42, (16, 185, 129), "Rahul Sharma", "Caregiver"),
        "child": (1225, 210, 42, (56, 189, 248), "Aarav (7)", "Child"),
        "lasix": (305, 225, 40, (168, 85, 247), "Lasix 40mg", "Medication"),
        "frusenex": (235, 505, 40, (168, 85, 247), "Frusenex 40mg", "Medication"),
        "condition": (235, 795, 42, (251, 113, 133), "Hypertension", "Condition + T2DM"),
        "env": (880, 895, 42, (34, 211, 238), "Vijayawada", "Environment 41.2°C"),
        "memory": (1270, 500, 42, (244, 114, 182), "Krishna Boat", "MemoryEntity"),
        "speech": (1275, 785, 42, (96, 165, 250), "Month 6 Call", "SpeechSession Z=-2.2"),
        "story": (1015, 165, 34, (250, 204, 21), "Bedtime Movie", "Story"),
        "scheme": (540, 175, 36, (52, 211, 153), "PM-JAY 70+", "Scheme"),
        "alert": (565, 780, 38, (239, 68, 68), "RED Alert", "Alert (Risk 0.89)"),
    }

    edges = [
        ("caregiver", "grandparent", "CARES_FOR", (16, 185, 129), False, 0.50),
        ("child", "grandparent", "GRANDCHILD_OF", (56, 189, 248), False, 0.42),
        ("grandparent", "lasix", "TAKES", (168, 85, 247), False, 0.50),
        ("grandparent", "frusenex", "TAKES", (168, 85, 247), False, 0.50),
        ("lasix", "frusenex", "SAME_SALT_AS", (239, 68, 68), True, 0.52),
        ("grandparent", "condition", "HAS_CONDITION", (251, 113, 133), False, 0.55),
        ("grandparent", "env", "EXPOSED_TO", (245, 158, 11), False, 0.55),
        ("grandparent", "memory", "MENTIONS", (244, 114, 182), False, 0.52),
        ("grandparent", "speech", "RECORDED", (96, 165, 250), False, 0.52),
        ("speech", "memory", "CONTRADICTS", (239, 68, 68), True, 0.50),
        ("grandparent", "story", "TOLD_STORY", (250, 204, 21), False, 0.55),
        ("story", "child", "FOR_CHILD", (56, 189, 248), False, 0.45),
        ("grandparent", "scheme", "ELIGIBLE_FOR", (52, 211, 153), False, 0.52),
        ("grandparent", "alert", "TRIGGERED", (239, 68, 68), True, 0.52),
    ]

    def _arrow(x1: float, y1: float, x2: float, y2: float, col: tuple[int, int, int], r1: float, r2: float, thick: bool):
        dx, dy = x2 - x1, y2 - y1
        dist = math.hypot(dx, dy) or 1.0
        ux, uy = dx / dist, dy / dist
        sx, sy = x1 + ux * (r1 + 8), y1 + uy * (r1 + 8)
        ex, ey = x2 - ux * (r2 + 12), y2 - uy * (r2 + 12)
        w = (5 if thick else 3) * S
        draw.line([(sx * S, sy * S), (ex * S, ey * S)], fill=col + (220,), width=w)
        # Arrowhead
        ang = math.atan2(ey - sy, ex - sx)
        ah = 14 if thick else 11
        p1 = (ex * S, ey * S)
        p2 = ((ex - ah * math.cos(ang - 0.42)) * S, (ey - ah * math.sin(ang - 0.42)) * S)
        p3 = ((ex - ah * math.cos(ang + 0.42)) * S, (ey - ah * math.sin(ang + 0.42)) * S)
        draw.polygon([p1, p2, p3], fill=col + (245,))
        return sx, sy, ex, ey

    # Draw edges first
    edge_labels_to_draw = []
    for s_k, t_k, rel, col, alert_edge, t_pos in edges:
        x1, y1, r1, *_ = nodes[s_k]
        x2, y2, r2, *_ = nodes[t_k]
        sx, sy, ex, ey = _arrow(x1, y1, x2, y2, col, r1, r2, alert_edge)
        lx = sx + (ex - sx) * t_pos
        ly = sy + (ey - sy) * t_pos
        edge_labels_to_draw.append((lx, ly, rel, col, alert_edge))

    # Edge label pills
    for lx, ly, rel, col, alert_edge in edge_labels_to_draw:
        bbox = draw.textbbox((0, 0), rel, font=f_edge)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = 8 * S, 4 * S
        bx0 = lx * S - tw / 2 - pad_x
        by0 = ly * S - th / 2 - pad_y
        bx1 = lx * S + tw / 2 + pad_x
        by1 = ly * S + th / 2 + pad_y
        bg = (69, 10, 10, 240) if alert_edge else (15, 23, 42, 235)
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=8 * S, fill=bg, outline=col + (210,), width=2 * S)
        draw.text((lx * S - tw / 2, ly * S - th / 2 - 2 * S), rel, font=f_edge, fill=col + (255,))

    # Draw nodes
    for key, (nx_pos, ny_pos, rad, col, title, sub) in nodes.items():
        cx, cy, r = nx_pos * S, ny_pos * S, rad * S
        # Outer halo
        draw.ellipse([cx - r - 10 * S, cy - r - 10 * S, cx + r + 10 * S, cy + r + 10 * S], fill=col + (45,))
        # Main circle
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(22, 33, 56, 255), outline=col + (255,), width=4 * S)
        # Inner dot/badge
        draw.ellipse([cx - 10 * S, cy - 10 * S, cx + 10 * S, cy + 10 * S], fill=col + (255,))

        # Label below node inside dark pill
        t_box = draw.textbbox((0, 0), title, font=f_node)
        s_box = draw.textbbox((0, 0), sub, font=f_sub)
        tw = max(t_box[2] - t_box[0], s_box[2] - s_box[0])
        th1 = t_box[3] - t_box[1]
        th2 = s_box[3] - s_box[1]
        box_w = tw + 22 * S
        box_h = th1 + th2 + 18 * S
        top_y = cy + r + 8 * S
        if ny_pos > 840:
            top_y = cy - r - box_h - 8 * S
        draw.rounded_rectangle(
            [cx - box_w / 2, top_y, cx + box_w / 2, top_y + box_h],
            radius=10 * S,
            fill=(11, 17, 32, 240),
            outline=col + (180,),
            width=2 * S,
        )
        t_w = t_box[2] - t_box[0]
        s_w = s_box[2] - s_box[0]
        draw.text((cx - t_w / 2, top_y + 6 * S), title, font=f_node, fill=(248, 250, 252, 255))
        draw.text((cx - s_w / 2, top_y + 10 * S + th1), sub, font=f_sub, fill=col + (255,))

    # Header bar inside image
    draw.rounded_rectangle([24 * S, 18 * S, 610 * S, 66 * S], radius=12 * S, fill=(19, 28, 49, 235), outline=(42, 57, 88, 255), width=2 * S)
    draw.text((40 * S, 29 * S), "NetworkX MultiDiGraph  |  Live Risk & Contradiction Edges", font=f_title, fill=(34, 211, 238, 255))

    final_img = img.resize((1560, 1080), Image.Resampling.LANCZOS).convert("RGB")
    final_img.save(out_path, format="PNG", optimize=True)
    return out_path


# ---------------------------------------------------------------------------
# Slide Helper Primitives
# ---------------------------------------------------------------------------
def new_prs() -> Presentation:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    return prs


def blank_slide(prs: Presentation, bg: RGBColor):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    rect = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    rect.fill.solid()
    rect.fill.fore_color.rgb = bg
    rect.line.fill.background()
    return slide


def add_round_card(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill: RGBColor,
    border: Optional[RGBColor] = None,
    border_pt: float = 1.0,
    radius: float = 0.06,
    accent_top: Optional[RGBColor] = None,
    accent_left: Optional[RGBColor] = None,
):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border:
        shp.line.color.rgb = border
        shp.line.width = Pt(border_pt)
    else:
        shp.line.fill.background()

    if accent_top:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x + 0.06), Inches(y), Inches(w - 0.12), Inches(0.065))
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent_top
        bar.line.fill.background()

    if accent_left:
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y + 0.08), Inches(0.075), Inches(h - 0.16))
        bar.fill.solid()
        bar.fill.fore_color.rgb = accent_left
        bar.line.fill.background()
    return shp


def add_pill(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    fill: RGBColor,
    text_color: RGBColor,
    font_size: int = 10,
    bold: bool = True,
    border: Optional[RGBColor] = None,
    mono: bool = False,
):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.adjustments[0] = 0.5
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border:
        shp.line.color.rgb = border
        shp.line.width = Pt(1.0)
    else:
        shp.line.fill.background()
    tf = shp.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Inches(0.06)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.name = FONT_MONO if mono else FONT_SANS
    r.font.size = Pt(font_size)
    r.font.bold = bold
    r.font.color.rgb = text_color
    return shp


def add_text_box(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    size: int = 12,
    color: RGBColor = INK,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    mono: bool = False,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = FONT_MONO if mono else FONT_SANS
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    return tb


def add_bullets(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    items: Iterable[tuple[str, str]],
    size: int = 11,
    lead_color: RGBColor = INK,
    body_color: RGBColor = MUTED,
    space_after: int = 5,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.15
        if lead:
            r1 = p.add_run()
            r1.text = f"• {lead}: " if body else f"• {lead}"
            r1.font.name = FONT_SANS
            r1.font.size = Pt(size)
            r1.font.bold = True
            r1.font.color.rgb = lead_color
        if body:
            r2 = p.add_run()
            r2.text = body if lead else f"• {body}"
            r2.font.name = FONT_SANS
            r2.font.size = Pt(size)
            r2.font.bold = False
            r2.font.color.rgb = body_color
    return tb


def add_header(
    slide,
    kicker: str,
    title: str,
    subtitle: str,
    dark: bool = False,
    kicker_color: Optional[RGBColor] = None,
):
    kc = kicker_color or (CYAN if dark else TEAL)
    tc = DARK_TEXT if dark else INK
    sc = DARK_MUTED if dark else MUTED
    add_text_box(slide, 0.55, 0.28, 10.5, 0.24, kicker.upper(), size=10, color=kc, bold=True, mono=True)
    add_text_box(slide, 0.55, 0.50, 12.2, 0.44, title, size=24, color=tc, bold=True)
    add_text_box(slide, 0.55, 0.94, 12.2, 0.28, subtitle, size=12, color=sc)


def add_footer(slide, page_num: int, total: int = 16, dark: bool = False):
    c = DARK_MUTED if dark else MUTED
    line_col = DARK_BORDER if dark else BORDER_LIGHT
    sep = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(7.14), Inches(12.23), Inches(0.015))
    sep.fill.solid()
    sep.fill.fore_color.rgb = line_col
    sep.line.fill.background()
    add_text_box(
        slide,
        0.55,
        7.18,
        8.5,
        0.24,
        "KutumbOS  •  Privacy-First Multi-Agent AI Family Operating System",
        size=9,
        color=c,
    )
    add_text_box(
        slide,
        11.3,
        7.18,
        1.48,
        0.24,
        f"{page_num:02d} / {total:02d}",
        size=9,
        color=c,
        bold=True,
        align=PP_ALIGN.RIGHT,
        mono=True,
    )


def add_arrow_right(slide, x: float, y: float, w: float = 0.26, h: float = 0.24, color: RGBColor = CYAN):
    arr = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    arr.fill.solid()
    arr.fill.fore_color.rgb = color
    arr.line.fill.background()
    return arr


# ---------------------------------------------------------------------------
# Slide Builders (16 Slides)
# ---------------------------------------------------------------------------
def build_deck() -> Path:
    generate_knowledge_graph_png(KG_PNG)
    prs = new_prs()

    # =========================================================================
    # SLIDE 1 — TITLE HERO (DARK)
    # =========================================================================
    s1 = blank_slide(prs, DARK_BG)
    # Subtle top-right glow bar
    add_pill(s1, 0.70, 0.80, 3.85, 0.34, "PRIVACY-FIRST FAMILY AI OPERATING SYSTEM", DARK_CARD_ALT, CYAN, 10, border=CYAN, mono=True)
    add_text_box(s1, 0.70, 1.35, 11.8, 0.90, "KutumbOS", size=54, color=DARK_TEXT, bold=True)
    add_text_box(
        s1,
        0.70,
        2.28,
        11.8,
        0.48,
        "Unified Multi-Agent Family Operating System for India's Sandwich Generation",
        size=20,
        color=EMERALD,
        bold=True,
    )
    add_text_box(
        s1,
        0.70,
        2.92,
        11.4,
        0.85,
        "Caring simultaneously for aging parents & young children — powered by a Living Family Knowledge Graph, "
        "Zero-PII MaskVault Firewall, Citation-First Hybrid RAG, and Autonomous Cross-Agent Domino Pipelines.",
        size=14.5,
        color=DARK_MUTED,
    )

    # 3 Persona Bar
    personas = [
        ("/parent", "Working Parent Command Hub", "3-Tab Workspace, Document Dropzone & Live X-Ray", EMERALD),
        ("/amma", "Zero-Reading Elder Voice Kiosk", "Trilingual TE/HI/EN Voice OS + PIN Lock", AMBER_BRIGHT),
        ("/aarav", "Child Cinema & Study Tablet", "Grandma's Real Voice Movies + NCERT StudyBuddy", SKY),
    ]
    for i, (route, pname, pdesc, pcol) in enumerate(personas):
        px = 0.70 + i * 4.02
        add_round_card(s1, px, 4.10, 3.82, 1.32, DARK_CARD, border=DARK_BORDER, accent_left=pcol)
        add_pill(s1, px + 0.22, 4.25, 1.15, 0.26, route, DARK_CARD_ALT, pcol, 10, border=pcol, mono=True)
        add_text_box(s1, px + 0.22, 4.58, 3.45, 0.32, pname, size=14, color=DARK_TEXT, bold=True)
        add_text_box(s1, px + 0.22, 4.92, 3.45, 0.42, pdesc, size=11, color=DARK_MUTED)

    # 5 KPI Badges
    kpis = [
        ("15+ Agents", "Clinical, Voice, Safety, Vault", CYAN),
        ("Hybrid RAG", "Qdrant + BM25 + FlashRank", VIOLET),
        ("Zero-PII Graph", "NetworkX + Presidio Blur", EMERALD),
        ("$0 / Month", "Gemini + Groq + FLUX + SQLite", AMBER_BRIGHT),
        ("48 / 48 Tests", "Verified Pytest + 8/8 Next.js", GOLD),
    ]
    for i, (big, sub, col) in enumerate(kpis):
        kx = 0.70 + i * 2.41
        add_round_card(s1, kx, 5.75, 2.26, 1.05, DARK_CARD_ALT, border=DARK_BORDER, accent_top=col)
        add_text_box(s1, kx + 0.12, 5.88, 2.02, 0.36, big, size=16, color=col, bold=True, align=PP_ALIGN.CENTER)
        add_text_box(s1, kx + 0.12, 6.28, 2.02, 0.40, sub, size=10, color=DARK_MUTED, align=PP_ALIGN.CENTER)
    add_footer(s1, 1, dark=True)

    # =========================================================================
    # SLIDE 2 — THE PROBLEM (LIGHT)
    # =========================================================================
    s2 = blank_slide(prs, CREAM)
    add_header(
        s2,
        "01  |  Problem Statement",
        "India's 'Sandwich Generation' Care Crisis",
        "Working adults juggle remote elders and school-going kids across fragmented portals, WhatsApp chats, and unverified PDFs.",
    )
    problems = [
        (
            "Silent Drug Salt Duplication",
            CRIMSON,
            "SILENT TOXICITY",
            [
                ("Branded Confusion", "Hospital discharge swaps Lasix 40mg with Frusenex 40mg — both are Furosemide."),
                ("Compounding Risk", "Double loop-diuretic during 41°C summer heat causes acute dehydration & falls."),
                ("No Cross-Check", "Paper prescriptions and lab trends (eGFR, HbA1c) stay siloed from daily pills."),
            ],
        ),
        (
            "Unnoticed Cognitive & Dementia Drift",
            AMBER,
            "DELAYED CARE",
            [
                ("Clinical Blindspot", "Mild Cognitive Impairment shows up months earlier as subtle pause ratios & memory gaps."),
                ("Sundowning Loops", "Elders with dementia ask repetitive evening questions ('Who is Rahul? When is he calling?')."),
                ("No Longitudinal Record", "Doctors receive anecdotes instead of timestamped speech metrics."),
            ],
        ),
        (
            "Vernacular AI & 'Digital Arrest' Scams",
            VIOLET,
            "FINANCIAL LOSS",
            [
                ("Voice & Coercion Fraud", "Scammers spoof family voices or impersonate CBI/TRAI in Telugu & Hindi demanding UPI/OTP."),
                ("Literacy Barrier", "Complex mobile menus fail seniors who need spoken vernacular safety confirmation."),
                ("Zero Real-Time Shield", "Parents only learn about fraud hours after money is transferred."),
            ],
        ),
        (
            "Hospital Overbilling & Insurance Gaps",
            TEAL,
            "CLAIM REJECTION",
            [
                ("Hidden Non-Payables", "Hospital bills inflate totals with IRDAI List II gloves, masks & duplicate admin charges."),
                ("Nominee & Expiry Traps", "Missing nominees or lapsed 30-day renewals stall claims during emergencies."),
                ("Policy Silos", "Bills aren't cross-checked against policy disease coverage limits."),
            ],
        ),
        (
            "Remote Falls & Environmental Hazards",
            INDIGO,
            "GOLDEN HOUR RISK",
            [
                ("Delayed Fall Response", "Elders living alone wait hours after a fall before neighbors or parents notice."),
                ("Generic Weather Alerts", "Weather apps ignore whether a senior takes diuretics or asthma inhalers."),
                ("Missed Welfare Aid", "Families miss state/central schemes (PM-JAY 70+, NTR Bharosa, Kerala/TN aid)."),
            ],
        ),
        (
            "Raw PII Exposure & Alert Fatigue",
            MUTED,
            "PRIVACY & NOISE",
            [
                ("Unmasked Cloud Uploads", "Sending Aadhaar, phone numbers, and MRNs straight to external LLMs risks leakage."),
                ("Siloed Multi-Tab Apps", "Isolated trackers don't talk to each other; routine logs drown true emergencies."),
                ("Demo vs. Tenant Leaks", "Typical prototypes mix sample profiles into newly signed-up family accounts."),
            ],
        ),
    ]
    for i, (ptitle, pcol, ptag, pbullets) in enumerate(problems):
        col_i = i % 3
        row_i = i // 3
        cx = 0.55 + col_i * 4.14
        cy = 1.40 + row_i * 2.82
        add_round_card(s2, cx, cy, 3.94, 2.62, WHITE, border=BORDER_LIGHT, accent_top=pcol)
        add_pill(s2, cx + 0.18, cy + 0.16, 1.55, 0.24, ptag, SOFT_SLATE, pcol, 9, mono=True)
        add_text_box(s2, cx + 0.18, cy + 0.45, 3.58, 0.36, ptitle, size=13, color=INK, bold=True)
        add_bullets(s2, cx + 0.18, cy + 0.86, 3.58, 1.65, pbullets, size=10, lead_color=INK, body_color=MUTED, space_after=4)
    add_footer(s2, 2, dark=False)

    # =========================================================================
    # SLIDE 3 — OUR APPROACH (LIGHT)
    # =========================================================================
    s3 = blank_slide(prs, CREAM)
    add_header(
        s3,
        "02  |  Our Approach",
        "One Connected Family Operating System — Not Siloed Trackers",
        "Every upload, voice check-in, and sensor event passes through privacy redaction, Knowledge Graph reasoning, and cross-agent handoffs.",
    )
    pillars = [
        (
            "01",
            "Zero-PII Privacy Firewall First",
            TEAL,
            [
                ("MaskVault 2.0", "Scrubs Aadhaar, PAN, phone, MRN & addresses BEFORE any Vector DB or LLM call."),
                ("Clinical Preservation", "Allow-lists drug salts, HbA1c/eGFR numbers & bill line items so clinical accuracy stays 100%."),
                ("Strict Tenant Isolation", "Dedicated per-family SQLite/Qdrant/SSE scope (is_demo flag) eliminates demo data leakage."),
            ],
        ),
        (
            "02",
            "Living Knowledge Graph + Hybrid RAG",
            INDIGO,
            [
                ("NetworkX MultiDiGraph", "Connects Grandparents, Children, Caregivers, Pills, Conditions, Weather, Memories & Schemes."),
                ("Qdrant + BM25 + FlashRank", "Hybrid semantic + keyword RRF retrieval with CPU cross-encoder reranking."),
                ("CRAG Refusal Gate", "Refuses low-confidence queries (<0.25) instead of hallucinating medical/legal claims."),
            ],
        ),
        (
            "03",
            "Autonomous Agent-to-Agent Handoffs",
            AMBER,
            [
                ("Live Event-Driven Mesh", "Agents trigger downstream peers automatically via LangGraph, FastMCP & EventBus."),
                ("Clinical -> Daily Sync", "DoctorScribe stops/starts meds in SQLite -> updates DoseGuard, ICE Card & Elder Voice."),
                ("Bill -> Vault Linkage", "BillAudit queries KutumbVault to surface matching policy coverage & disease alignment."),
            ],
        ),
        (
            "04",
            "Zero-Noise 3-Tier Triage & Personas",
            EMERALD,
            [
                ("Compound Risk Engine", "Green (<0.35), Amber (0.35–0.70 silent log), Red (>=0.70 interrupts Parent via Resend/Telegram)."),
                ("3 Role-Locked Routes", "/parent (command hub), /amma (PIN-locked voice kiosk), /aarav (PIN-locked cinema & study)."),
                ("IST & Gender Aware", "Morning/Afternoon/Evening/Night IST greetings + localized Telugu/Hindi honorifics."),
            ],
        ),
    ]
    for i, (num, title, col, bullets) in enumerate(pillars):
        px = 0.55 + i * 3.10
        add_round_card(s3, px, 1.42, 2.95, 4.15, WHITE, border=BORDER_LIGHT, accent_top=col)
        add_pill(s3, px + 0.18, 1.60, 0.55, 0.28, num, SOFT_SLATE, col, 11, mono=True)
        add_text_box(s3, px + 0.18, 1.96, 2.60, 0.54, title, size=14, color=INK, bold=True)
        add_bullets(s3, px + 0.18, 2.55, 2.60, 2.85, bullets, size=10, lead_color=INK, body_color=MUTED, space_after=6)

    # Bottom Unified Flow Strip
    add_round_card(s3, 0.55, 5.78, 12.23, 1.15, DARK_BG, border=DARK_BORDER)
    add_text_box(s3, 0.78, 5.88, 11.8, 0.24, "UNIFIED EXECUTION PIPELINE (EVERY EVENT / UPLOAD)", size=9, color=CYAN, bold=True, mono=True)
    steps = [
        ("Upload / Mic / Cam", WHITE, INK),
        ("MaskVault Scrub", TEAL_SOFT, TEAL),
        ("Graph + Hybrid RAG", VIOLET_SOFT, INDIGO),
        ("Multi-Agent Handoff", AMBER_SOFT, AMBER),
        ("3-Tier Triage & Action", EMERALD_SOFT, TEAL),
    ]
    for idx, (stxt, sbg, stc) in enumerate(steps):
        sx = 0.78 + idx * 2.40
        add_pill(s3, sx, 6.24, 2.08, 0.48, stxt, sbg, stc, 11)
        if idx < len(steps) - 1:
            add_arrow_right(s3, sx + 2.13, 6.38, 0.22, 0.20, CYAN)
    add_footer(s3, 3, dark=False)

    # =========================================================================
    # SLIDE 4 — SYSTEM ARCHITECTURE (DARK)
    # =========================================================================
    s4 = blank_slide(prs, DARK_BG)
    add_header(
        s4,
        "03  |  System Architecture",
        "5-Layer Full-Stack Multi-Agent Architecture",
        "Next.js 14 role-locked clients connected to FastAPI, LangGraph/FastMCP orchestration, NetworkX + Qdrant RAG, and $0/mo frontier AI.",
        dark=True,
    )
    layers = [
        (
            "L1  PRESENTATION & EDGE CV",
            CYAN,
            [
                ("Next.js 14 App Router", "/parent (3-Tab Hub + X-Ray)"),
                ("/amma Voice Kiosk", "Zero-Reading TE/HI/EN + PIN"),
                ("/aarav Cinema & Study", "Storybook + KidsFit + PIN"),
                ("MediaPipe Pose WASM", "33-Landmark Fall & Rep AI"),
            ],
        ),
        (
            "L2  API, AUTH & TENANT ROUTER",
            EMERALD,
            [
                ("FastAPI + Pydantic v2", "HS256 Signed Family Tokens"),
                ("Strict is_demo Isolation", "Per-Family Onboarding Wizard"),
                ("Smart Dropzone Router", "Gemini Vision 6-Category"),
                ("IST + Persona Utils", "Gender Honorifics & Greetings"),
            ],
        ),
        (
            "L3  AGENT ORCHESTRATION & PROTOCOLS",
            AMBER_BRIGHT,
            [
                ("LangGraph StateGraph", "4 Parallel Domino Pipelines"),
                ("FastMCP Tool Server", "4 Standardized Clinical/RAG Tools"),
                ("A2A /.well-known/agent.json", "Structured Skill Discovery Card"),
                ("Tenant-Scoped SSE Bus", "agent ➔ target_agent Telemetry"),
            ],
        ),
        (
            "L4  15+ AGENTS & HYBRID RAG ENGINE",
            VIOLET,
            [
                ("Clinical & Safety Agents", "MaskVault, Discharge, Dose, Lab, ICE"),
                ("Cognitive & Fraud Agents", "KathaPulse, SmritiGuard, KavachScam"),
                ("Vault, Civic & CareOps", "BillAudit, KutumbVault, Sarkari, Diet"),
                ("Qdrant + BM25 + FlashRank", "RRF + CRAG Gate + 9 Corpora"),
            ],
        ),
        (
            "L5  $0/MO FREE-FRONTIER AI & DATA",
            SKY,
            [
                ("Google Gemini", "4-Hydrogen / 3.5-Flash + Embed-001"),
                ("Groq + Edge-TTS + FLUX", "Whisper v3 Turbo, Neural TE/HI, Art"),
                ("Presidio + SciPy + FFmpeg", "OCR Blur, Spoof DSP, Ken Burns MP4"),
                ("SQLite + Supabase + Resend", "13 Tables, pgvector, Red Alerts"),
            ],
        ),
    ]
    for idx, (ltitle, lcol, boxes) in enumerate(layers):
        ly = 1.36 + idx * 1.13
        add_round_card(s4, 0.55, ly, 12.23, 1.00, DARK_CARD, border=DARK_BORDER, accent_left=lcol)
        add_text_box(s4, 0.75, ly + 0.08, 3.05, 0.24, ltitle, size=10, color=lcol, bold=True, mono=True)
        for b_i, (bhead, bsub) in enumerate(boxes):
            bx = 0.75 + b_i * 2.98
            add_round_card(s4, bx, ly + 0.34, 2.86, 0.56, DARK_CARD_ALT, border=DARK_BORDER, radius=0.10)
            add_text_box(s4, bx + 0.10, ly + 0.37, 2.66, 0.22, bhead, size=10, color=DARK_TEXT, bold=True)
            add_text_box(s4, bx + 0.10, ly + 0.60, 2.66, 0.24, bsub, size=9, color=DARK_MUTED)
    add_footer(s4, 4, dark=True)

    # =========================================================================
    # SLIDE 5 — PRIVACY & TENANT ISOLATION (LIGHT)
    # =========================================================================
    s5 = blank_slide(prs, CREAM)
    add_header(
        s5,
        "04  |  Privacy & Tenant Isolation",
        "MaskVault 2.0 PII Firewall & Strict Per-Family State Isolation",
        "Sensitive identifiers never reach Qdrant or external LLMs, and new user signups never inherit demo Sharma/Kanuru data.",
    )
    # Left Column: MaskVault 2.0
    add_round_card(s5, 0.55, 1.40, 6.00, 5.52, WHITE, border=BORDER_LIGHT, accent_top=TEAL)
    add_pill(s5, 0.78, 1.58, 2.35, 0.26, "MASKVAULT 2.0 PIPELINE", TEAL_SOFT, TEAL, 9, mono=True)
    add_text_box(s5, 0.78, 1.90, 5.55, 0.36, "2-Stage Spatial Image & Text Redaction", size=16, color=INK, bold=True)
    mv_items = [
        ("Stage 1 — Local OCR + Indian Presidio", "Upscaled Tesseract adaptive thresholding + custom IN_AADHAAR, IN_PAN, IN_PHONE, IN_PIN, MED_REG_ID, CONTEXT_NAME & IN_ADDRESS."),
        ("Stage 2 — Gemini Vision Spatial Assist", "Normalizes handwritten names, clinic stamps & signatures ([0-1000] coords) with magic-byte MIME detection (JPEG/PNG/WebP)."),
        ("Same-Line Box Merging & Solid Fill", "Merges adjacent fragments (e.g. Dr. Manish V. Kulkarni) into one 100% opaque RGB(15,23,42) block with crisp [LABEL] tags."),
        ("Clinical Allow-List Protection", "Preserves Indian drug names (Telma, Lasix, Glycomet), HbA1c/eGFR labs, dates, age/gender & hospital bill line items."),
        ("Binary/C2PA Gate & Export", "Strips non-printable C2PA/binary noise before chunking; exports both Redacted PNG and PDF directly from the UI."),
    ]
    add_bullets(s5, 0.78, 2.35, 5.55, 4.40, mv_items, size=10.5, lead_color=INK, body_color=MUTED, space_after=8)

    # Right Column: Tenant Isolation & Context Sync
    add_round_card(s5, 6.78, 1.40, 6.00, 5.52, WHITE, border=BORDER_LIGHT, accent_top=INDIGO)
    add_pill(s5, 7.00, 1.58, 2.65, 0.26, "MULTI-TENANT ISOLATION", VIOLET_SOFT, INDIGO, 9, mono=True)
    add_text_box(s5, 7.00, 1.90, 5.55, 0.36, "Zero Demo Leakage & Context-Synced Profiles", size=16, color=INK, bold=True)
    iso_items = [
        ("is_demo Flag Across Full Stack", "Demo button loads Sharma Family (Savitri/Aarav); Sign Up initializes empty care_notes, meds, alerts, stories & isolated SQLite rows."),
        ("Co-Located vs. Remote Modes", "4-step onboarding captures Living Arrangement, Elders/Children (0-2 each), allergens, conditions & up to 3 caregivers."),
        ("Dynamic Gender & Honorifics", "Male elders (e.g. Raghav in Kerala) are greeted as 'Raghav / Raghav గారు / Raghav जी' — never hardcoded 'Amma'."),
        ("IST Clock-Synced Briefings", "Live Asia/Kolkata slot selector drives Good Morning / Afternoon / Evening / Night titles and speech scripts."),
        ("Isolated Qdrant & SSE Channels", "Vector queries filter by family_id & doc_id; EventBus ?token= streams show zero cross-family event leakage."),
    ]
    add_bullets(s5, 7.00, 2.35, 5.55, 4.40, iso_items, size=10.5, lead_color=INK, body_color=MUTED, space_after=8)
    add_footer(s5, 5, dark=False)

    # =========================================================================
    # SLIDE 6 — LIVING FAMILY KNOWLEDGE GRAPH (DARK)
    # =========================================================================
    s6 = blank_slide(prs, DARK_BG)
    add_header(
        s6,
        "05  |  Living Family Knowledge Graph",
        "NetworkX MultiDiGraph Connecting Clinical, Voice & Environmental Context",
        "A single shared family graph links medications, symptoms, weather hazards, memories, welfare schemes, and contradiction edges.",
        dark=True,
    )
    # Left: Crisp rendered Knowledge Graph PNG
    add_round_card(s6, 0.55, 1.38, 7.35, 5.56, DARK_CARD, border=DARK_BORDER)
    s6.shapes.add_picture(str(KG_PNG), Inches(0.67), Inches(1.48), width=Inches(7.11))

    # Right: Technical breakdown
    add_round_card(s6, 8.10, 1.38, 4.68, 2.65, DARK_CARD, border=DARK_BORDER, accent_top=CYAN)
    add_text_box(s6, 8.30, 1.54, 4.30, 0.30, "12 Typed Node Classes", size=14, color=CYAN, bold=True)
    node_pills = [
        ("Grandparent", AMBER_BRIGHT), ("Child", SKY), ("Caregiver", EMERALD),
        ("Medication", VIOLET), ("Condition", CRIMSON), ("MemoryEntity", PINK),
        ("SpeechSession", SKY), ("Story", GOLD), ("Scheme", EMERALD),
        ("Environment", CYAN), ("Alert", RED_BRIGHT), ("Document", DARK_MUTED),
    ]
    for i, (nname, ncol) in enumerate(node_pills):
        col_i = i % 3
        row_i = i // 3
        add_pill(s6, 8.30 + col_i * 1.44, 1.94 + row_i * 0.46, 1.36, 0.34, nname, DARK_CARD_ALT, ncol, 9, border=ncol)

    add_round_card(s6, 8.10, 4.18, 4.68, 2.76, DARK_CARD, border=DARK_BORDER, accent_top=RED_BRIGHT)
    add_text_box(s6, 8.30, 4.34, 4.30, 0.30, "Graph Reasoning & Temporal Drift", size=14, color=RED_BRIGHT, bold=True)
    kg_bullets = [
        ("Red Risk Edges", "SAME_SALT_AS, CONTRADICTS, INTERACTS_WITH & TRIGGERED highlight hidden multi-agent collisions."),
        ("5-Month Longitudinal Seed", "Stores Month 1-6 SpeechSession Z-scores & RQA determinism for personal-baseline drift detection."),
        ("Month 1-6 Graph Scrubber", "Interactive X-Ray slider replays episodic contradictions emerging against grounded childhood memories."),
        ("Per-Family Medical Graph", "Links Member ➔ Condition ➔ Prescription ➔ Drug ➔ Conflict in SQLite + NetworkX."),
    ]
    add_bullets(s6, 8.30, 4.70, 4.30, 2.15, kg_bullets, size=9.8, lead_color=DARK_TEXT, body_color=DARK_MUTED, space_after=5)
    add_footer(s6, 6, dark=True)

    # =========================================================================
    # SLIDE 7 — AGENT-TO-AGENT COMMUNICATION & PROTOCOLS (DARK)
    # =========================================================================
    s7 = blank_slide(prs, DARK_BG)
    add_header(
        s7,
        "06  |  Agent Communication & Protocols",
        "How Agents Communicate Internally: LangGraph + FastMCP + A2A + SSE",
        "Every cross-agent collaboration emits tenant-scoped telemetry (agent ➔ target_agent, trace_id, latency_ms, model_tier) to Live X-Ray.",
        dark=True,
    )
    protos = [
        ("LangGraph StateGraph", "Parallel & staged multi-agent DAG routing with shared DominoState & CRAG pre-grade node.", CYAN),
        ("FastMCP (mcp_server.py)", "4 standardized tools: check_drug_interaction, get_weather_hazard, query_family_graph, match_govt_schemes.", EMERALD),
        ("A2A /.well-known/agent.json", "Protocol v0.2.6 Agent Card advertising all 8 core autonomous skills, modes & handoff endpoints.", VIOLET),
        ("Tenant-Isolated EventBus SSE", "Streaming /api/events?token=... with replay, heartbeats & per-family filtering of agent_name ➔ target_agent.", AMBER_BRIGHT),
    ]
    for i, (ptitle, pdesc, pcol) in enumerate(protos):
        px = 0.55 + i * 3.10
        add_round_card(s7, px, 1.38, 2.95, 1.48, DARK_CARD, border=DARK_BORDER, accent_top=pcol)
        add_text_box(s7, px + 0.16, 1.54, 2.63, 0.30, ptitle, size=12, color=pcol, bold=True)
        add_text_box(s7, px + 0.16, 1.88, 2.63, 0.88, pdesc, size=9.8, color=DARK_MUTED)

    # Bottom: 4 Live Inter-Agent Communication Pipelines
    add_round_card(s7, 0.55, 3.04, 12.23, 3.92, DARK_CARD, border=DARK_BORDER)
    add_text_box(s7, 0.78, 3.18, 11.8, 0.28, "LIVE INTER-AGENT HANDOFF CHAINS (SURFACED IN DEVELOPER X-RAY MODE)", size=10.5, color=CYAN, bold=True, mono=True)

    chains = [
        (
            "RX & SAFETY SYNC",
            ["MaskVault\n(Scrub PII)", "DischargeShield\n(Salt Conflict)", "DoseGuard\n(SQLite Schedule)", "ElderVoice & ICE\n(Spoken Readout)"],
            "Catches Furosemide salt collision & updates active pills + ICE",
            CRIMSON,
        ),
        (
            "CLINICAL SCRIBE CHAIN",
            ["DoctorScribe\n(Groq + Gemini)", "DoseGuard\n(Deactivate/Upsert)", "LabPulse\n(Trend Correlation)", "Pre-Doctor PDF\n(Deduplicated Brief)"],
            "'Stop Frusenex, keep Telma' deactivates Frusenex & refreshes doctor brief",
            EMERALD,
        ),
        (
            "BILL & POLICY AUDIT",
            ["MaskVault\n(Redact Patient)", "BillAudit 2.0\n(IRDAI List II)", "KutumbVault\n(Policy & Nominee)", "Dispute Letter\n(Cited Refund Claim)"],
            "Matches Star Health coverage limit & active pill conditions against bill items",
            AMBER_BRIGHT,
        ),
        (
            "VOICE & MEMORY SYNC",
            ["KathaPulse\n(Capture Audio)", "Prosody Metrics\n(Z-Score & RQA)", "SmritiGuard\n(Contradiction Check)", "Aarav Cinema\n(FLUX + FFmpeg MP4)"],
            "Routes >=6-word stories to Cinema while flagging cognitive/memory drift",
            VIOLET,
        ),
    ]
    for r_idx, (cname, nodes_seq, cnote, ccol) in enumerate(chains):
        ry = 3.55 + r_idx * 0.84
        add_pill(s7, 0.78, ry + 0.14, 1.85, 0.40, cname, DARK_CARD_ALT, ccol, 9, border=ccol, mono=True)
        for n_i, nlabel in enumerate(nodes_seq):
            nx = 2.82 + n_i * 1.98
            add_round_card(s7, nx, ry + 0.04, 1.72, 0.62, DARK_CARD_ALT, border=ccol, radius=0.14)
            add_text_box(s7, nx + 0.06, ry + 0.08, 1.60, 0.54, nlabel, size=9.2, color=DARK_TEXT, bold=True, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
            if n_i < len(nodes_seq) - 1:
                add_arrow_right(s7, nx + 1.75, ry + 0.25, 0.19, 0.18, ccol)
        add_text_box(s7, 10.75, ry + 0.06, 1.85, 0.60, cnote, size=8.8, color=DARK_MUTED, valign=MSO_ANCHOR.MIDDLE)
    add_footer(s7, 7, dark=True)

    # =========================================================================
    # SLIDE 8 — 4 DOMINO CHAINS & ZERO-NOISE TRIAGE (DARK)
    # =========================================================================
    s8 = blank_slide(prs, DARK_BG)
    add_header(
        s8,
        "07  |  Autonomous Domino Effects & Triage",
        "4 Cross-Agent Domino Chains & Zero-Noise 3-Tier Triage",
        "Routine events never spam the working parent — only compounded clinical, scam, or fall risks override Focus Mode.",
        dark=True,
    )
    dominoes = [
        (
            "DOMINO 1",
            "Compound Life-Safety Chain",
            CRIMSON,
            "RED ALERT (0.89)",
            [
                ("Trigger", "Discharge PDF + Pill-strip photo uploaded."),
                ("Chain", "MaskVault ➔ DischargeShield + openFDA ➔ VayuDisaster heatwave (41.2°C) ➔ Triage."),
                ("Outcome", "Blocks double Furosemide + heat dehydration & dispatches RED alert."),
            ],
        ),
        (
            "DOMINO 2",
            "Silent Cognitive Cliff",
            VIOLET,
            "AMBER -> NEURO BRIEF",
            [
                ("Trigger", "6-month speech check-in shows 4.2x pause ratio."),
                ("Chain", "KathaPulse (Z=-2.2) ➔ Graph Contradiction vs. 2021 memory ➔ Neurologist PDF."),
                ("Outcome", "Syncs Grandma's real voice story to Aarav while alerting doctor cleanly."),
            ],
        ),
        (
            "DOMINO 3",
            "Deepfake Scam Intercept",
            AMBER_BRIGHT,
            "SHIELD LOCK + SOS",
            [
                ("Trigger", "Suspicious Telugu/Hindi/Tenglish call hits Elder phone."),
                ("Chain", "KavachScam SciPy DSP + Whisper ➔ MHA I4C RAG ➔ Amma Screen Lock ➔ Red Alert."),
                ("Outcome", "Locks UI with high-contrast SCAM BLOCKED shield & alerts parent + neighbor."),
            ],
        ),
        (
            "DOMINO 4",
            "Fall Escalation & Bill Audit",
            EMERALD,
            "10s SOS + SAVES ₹",
            [
                ("Trigger", "MediaPipe Pose detects hip-drop fall without 'I'm Fine' response."),
                ("Chain", "VisionGuard 10s Countdown ➔ Emergency ICE PDF ➔ SarkariHaq PM-JAY 70+ ➔ BillAudit."),
                ("Outcome", "Autonomously triggers ambulance ICE packet, govt schemes & bill dispute letter."),
            ],
        ),
    ]
    for i, (dtag, dtitle, dcol, dbadge, dbullets) in enumerate(dominoes):
        dx = 0.55 + (i % 2) * 6.22
        dy = 1.38 + (i // 2) * 2.15
        add_round_card(s8, dx, dy, 6.00, 1.98, DARK_CARD, border=DARK_BORDER, accent_left=dcol)
        add_pill(s8, dx + 0.22, dy + 0.14, 1.15, 0.26, dtag, DARK_CARD_ALT, dcol, 9, border=dcol, mono=True)
        add_pill(s8, dx + 3.95, dy + 0.14, 1.85, 0.26, dbadge, DARK_CARD_ALT, dcol, 9, border=dcol, mono=True)
        add_text_box(s8, dx + 0.22, dy + 0.44, 5.55, 0.32, dtitle, size=14, color=DARK_TEXT, bold=True)
        add_bullets(s8, dx + 0.22, dy + 0.80, 5.55, 1.10, dbullets, size=9.8, lead_color=DARK_TEXT, body_color=DARK_MUTED, space_after=3)

    # Bottom Triage Math Banner
    add_round_card(s8, 0.55, 5.75, 12.23, 1.22, DARK_CARD_ALT, border=DARK_BORDER)
    add_text_box(
        s8,
        0.78,
        5.84,
        11.8,
        0.28,
        "COMPOUND RISK SCORING:   risk = 1 - Π (1 - r_i · w_i)   |   ZERO-NOISE FOCUS MODE",
        size=11.5,
        color=CYAN,
        bold=True,
        mono=True,
    )
    tiers = [
        ("GREEN  (< 0.35)", "Normal routines & taken meds. Logged silently; dashboard stays calm.", EMERALD),
        ("AMBER  (0.35 – 0.69)", "Refills, van delays, mild drift. Handled autonomously; Focus Mode undisturbed.", AMBER_BRIGHT),
        ("RED  (>= 0.70)", "Falls, salt duplication, scams. Overrides Focus Mode -> Resend Email / Telegram.", RED_BRIGHT),
    ]
    for idx, (tlabel, tdesc, tcol) in enumerate(tiers):
        tx = 0.78 + idx * 4.00
        add_round_card(s8, tx, 6.20, 3.82, 0.64, DARK_BG, border=tcol, radius=0.14)
        add_text_box(s8, tx + 0.12, 6.24, 3.58, 0.22, tlabel, size=10, color=tcol, bold=True, mono=True)
        add_text_box(s8, tx + 0.12, 6.46, 3.58, 0.34, tdesc, size=8.8, color=DARK_MUTED)
    add_footer(s8, 8, dark=True)

    # =========================================================================
    # SLIDE 9 — HYBRID RAG & REFUSAL GATE (DARK)
    # =========================================================================
    s9 = blank_slide(prs, DARK_BG)
    add_header(
        s9,
        "08  |  Citation-First Hybrid RAG",
        "Zero-PII Hybrid RAG, Reranking & Hallucination Refusal Gate",
        "Every answer is traced end-to-end with clickable [1][2] source pills or explicitly refused when evidence falls below 0.25.",
        dark=True,
    )
    # Top 8-step Pipeline
    add_round_card(s9, 0.55, 1.38, 12.23, 1.68, DARK_CARD, border=DARK_BORDER)
    add_text_box(s9, 0.75, 1.48, 11.8, 0.24, "8-STAGE ZERO-PII RAG PIPELINE", size=10, color=CYAN, bold=True, mono=True)
    rag_steps = [
        ("1. Upload", "PDF / Image / Audio", CYAN),
        ("2. MaskVault", "PII Scrub + C2PA Gate", TEAL),
        ("3. Chunker", "Tables + Metadata", SKY),
        ("4. Dense+BM25", "Gemini/FastEmbed+BM25", VIOLET),
        ("5. RRF Fusion", "Top-20 Candidates", INDIGO),
        ("6. FlashRank", "CPU Rerank Top-5", AMBER_BRIGHT),
        ("7. CRAG Gate", "Score < 0.25 Refusal", CRIMSON),
        ("8. Grounded UI", "Citations [1][2] + Trace", EMERALD),
    ]
    for i, (st, ssub, scol) in enumerate(rag_steps):
        rx = 0.72 + i * 1.50
        add_round_card(s9, rx, 1.82, 1.34, 1.04, DARK_CARD_ALT, border=scol, radius=0.14)
        add_text_box(s9, rx + 0.06, 1.92, 1.22, 0.30, st, size=10, color=scol, bold=True, align=PP_ALIGN.CENTER)
        add_text_box(s9, rx + 0.06, 2.26, 1.22, 0.50, ssub, size=8.8, color=DARK_MUTED, align=PP_ALIGN.CENTER)
        if i < len(rag_steps) - 1:
            add_arrow_right(s9, rx + 1.36, 2.26, 0.12, 0.16, DARK_MUTED)

    # Bottom Left: 9 Pre-Indexed Domain Corpora
    add_round_card(s9, 0.55, 3.24, 7.30, 3.70, DARK_CARD, border=DARK_BORDER, accent_top=EMERALD)
    add_text_box(s9, 0.78, 3.40, 6.80, 0.30, "9 Curated Domain Corpora (Pre-Indexed at Startup)", size=14, color=EMERALD, bold=True)
    corpora = [
        ("CDSCO / openFDA Drug Monographs", "Furosemide, Metformin, Telmisartan rules", CYAN),
        ("CGHS / PM-JAY Rate Schedules", "IRDAI List II exclusions & capped room rates", AMBER_BRIGHT),
        ("All-India Welfare Schemes", "Central + AP, KA, KL, TN, TS, MH, UP, DL", EMERALD),
        ("MHA I4C & RBI Sachet Advisories", "Digital Arrest, CBI spoof & UPI coercion", CRIMSON),
        ("ICMR-NIN Nutrition Guidelines", "Diabetic glycemic load, sodium & peanut rules", TEAL),
        ("ICMR Lab Biomarker Ranges", "HbA1c, eGFR, Creatinine, Lipid & B12 targets", SKY),
        ("ICMR / Red Cross First Aid", "Post-fall, chest pain & stroke golden-hour steps", RED_BRIGHT),
        ("Dementia & Sundowning Care", "Validation therapy & repetitive-question scripts", VIOLET),
        ("NCERT & School Sample Corpus", "Child-friendly StudyBuddy Q&A & quizzes", GOLD),
    ]
    for i, (ct, cd, ccol) in enumerate(corpora):
        cx = 0.78 + (i % 3) * 2.34
        cy = 3.82 + (i // 3) * 0.98
        add_round_card(s9, cx, cy, 2.22, 0.86, DARK_CARD_ALT, border=DARK_BORDER, accent_left=ccol, radius=0.10)
        add_text_box(s9, cx + 0.14, cy + 0.08, 2.02, 0.34, ct, size=9.2, color=DARK_TEXT, bold=True)
        add_text_box(s9, cx + 0.14, cy + 0.44, 2.02, 0.36, cd, size=8.2, color=DARK_MUTED)

    # Bottom Right: Scoping & Safety Gates
    add_round_card(s9, 8.05, 3.24, 4.73, 3.70, DARK_CARD, border=DARK_BORDER, accent_top=VIOLET)
    add_text_box(s9, 8.25, 3.40, 4.35, 0.30, "Corrective RAG & Safety Guarantees", size=14, color=VIOLET, bold=True)
    rag_safeties = [
        ("Tenant & Namespace Isolation", "Strictly filters Qdrant/BM25 by family_id, member_id, state & corpus namespace."),
        ("Document-Scoped Boost", "Boosts active upload doc_id so unrelated global chunks never drown uploaded PDFs."),
        ("One-Retry Query Rewrite", "Borderline confidence triggers automatic query decomposition before generation."),
        ("Non-Diagnostic Guardrails", "Blocks autonomous diagnosis/prescribing; returns 'Not found in indexed documents' if < 0.25."),
    ]
    add_bullets(s9, 8.25, 3.80, 4.35, 3.00, rag_safeties, size=10, lead_color=DARK_TEXT, body_color=DARK_MUTED, space_after=8)
    add_footer(s9, 9, dark=True)

    # =========================================================================
    # SLIDE 10 — CLINICAL & PREVENTIVE CARE SUITE (LIGHT)
    # =========================================================================
    s10 = blank_slide(prs, CREAM)
    add_header(
        s10,
        "09  |  Core Modules — Clinical Care",
        "Clinical, Medication & Emergency Intelligence Modules",
        "Structured Pydantic Gemini Vision + SQLite persistence eliminate silent mock fallbacks and synchronize prescriptions end-to-end.",
    )
    mod_c = [
        (
            "Smart 6-Category Dropzone",
            TEAL,
            "AUTO-CLASSIFIER",
            [
                ("Gemini Vision Router", "Classifies unseen PDFs/images into Prescription, Lab Report, Hospital Bill, Fridge Photo, Policy Vault, or Textbook."),
                ("Strict Mode Enforcement", "Honors user-selected tabs without misrouting bills to Fridge Meal Planner."),
                ("Transparent Errors", "Zero mock fallbacks; logs tracebacks and surfaces clear debug_reason if unreadable."),
            ],
        ),
        (
            "DischargeShield, DoseGuard & Audio Scribe",
            CRIMSON,
            "RX & VOICE SCRIBE",
            [
                ("Generic Salt Duplication", "Cross-checks Indian brands against openFDA + CDSCO monographs (Lasix == Frusenex)."),
                ("Doctor-Visit Audio Scribe", "Transcribes EN/TE/HI clinic notes with timestamps; parses STOP vs. CONTINUE orders."),
                ("Auto SQLite Sync", "Deactivates stopped drugs, updates schedules & syncs DoseGuard + ICE + Elder Voice."),
            ],
        ),
        (
            "LabPulse & 1-Page Pre-Doctor Brief PDF",
            INDIGO,
            "LONGITUDINAL LABS",
            [
                ("Full Biomarker Table Vision", "Extracts HbA1c, Fasting Glucose, Hb, Lipids, Creatinine, eGFR & B12 without unit confusion (eGFR 68, never 3)."),
                ("Multi-Member Selector", "Generates trends & ReportLab PDFs scoped strictly to the chosen family member."),
                ("Deduplicated Med Table", "Normalizes brand root, generic salt & dosage so pills never appear twice."),
            ],
        ),
        (
            "Golden Hour Emergency ICE & First-Aid",
            AMBER,
            "CRISIS PACKET",
            [
                ("One-Tap ICE Card", "Displays Blood Group, Allergens, Active Medications & Anticoagulant/Aspirin bleeding warning."),
                ("TPA & Vault Integration", "Surfaces Health Insurance Policy ID & nominee right inside emergency view."),
                ("ICMR / Red Cross Triage", "Grounded step-by-step post-fall or cardiac first-aid checklist + Safe-Return QR."),
            ],
        ),
    ]
    for i, (mtitle, mcol, mtag, mbullets) in enumerate(mod_c):
        mx = 0.55 + (i % 2) * 6.22
        my = 1.40 + (i // 2) * 2.82
        add_round_card(s10, mx, my, 6.00, 2.62, WHITE, border=BORDER_LIGHT, accent_top=mcol)
        add_pill(s10, mx + 0.20, my + 0.16, 1.85, 0.25, mtag, SOFT_SLATE, mcol, 9, mono=True)
        add_text_box(s10, mx + 0.20, my + 0.46, 5.60, 0.34, mtitle, size=14.5, color=INK, bold=True)
        add_bullets(s10, mx + 0.20, my + 0.86, 5.60, 1.65, mbullets, size=10.2, lead_color=INK, body_color=MUTED, space_after=5)
    add_footer(s10, 10, dark=False)

    # =========================================================================
    # SLIDE 11 — ELDER COGNITIVE, DEMENTIA & VOICE SAFETY (LIGHT)
    # =========================================================================
    s11 = blank_slide(prs, CREAM)
    add_header(
        s11,
        "10  |  Core Modules — Elder Cognitive & Voice OS",
        "KathaPulse, SmritiGuard Dementia Care & KavachScam Defense",
        "Built for zero-reading elders in English, Hindi, and Telugu while detecting cognitive drift and blocking AI voice/arrest scams.",
    )
    mod_e = [
        (
            "KathaPulse Real-Voice & 3-Tier Cinema",
            GOLD,
            "COGNITIVE + STORIES",
            [
                ("Dual-Purpose Check-Ins", "MediaRecorder captures Grandma's real voice; Groq Whisper preserves word timestamps."),
                ("Deterministic Screening", "Computes pause ratio, speech rate, RQA determinism & personal-baseline Z-score."),
                ("3-Tier Movie Pipeline", "Matches seeded MP4s, generates FLUX scenes + Ken Burns FFmpeg MP4 synced 1:1 with real voice."),
            ],
        ),
        (
            "SmritiGuard Dementia & Sundowning Care",
            VIOLET,
            "MEMORY ANCHORS",
            [
                ("Memory Photo Cards", "Family members & caregivers indexed into Qdrant for instant, gentle orientation answers."),
                ("Grouped Repetitive Logs", "Collapses repeated questions ('Asked 10x today') into clean caregiver sundowning cards."),
                ("Validation Therapy RAG", "Provides grounded, non-argumentative de-escalation guidance synced to the Knowledge Graph."),
            ],
        ),
        (
            "KavachScam Deepfake & Fraud Shield",
            CRIMSON,
            "SCAM INTERCEPT",
            [
                ("SciPy Acoustic DSP", "Computes spectral flatness, pitch jitter, HF vocoder ratio, RMS energy & voiced ratio off-thread."),
                ("Multilingual Scam Intent", "Groq Whisper + LLM + MHA I4C RAG detects Digital Arrest, CBI/Police & OTP/UPI fraud in TE/HI/EN."),
                ("High-Contrast Siren Lock", "Risk > 75% automatically locks /amma screen with 'SCAM CALL BLOCKED' & alerts parent."),
            ],
        ),
        (
            "Trilingual Voice Intent & TTS Router",
            TEAL,
            "VOICE NAVIGATION",
            [
                ("Zero-Reading Actions", "Routes spoken commands to RECORD_STORY, READ_MEDICINES, CHECK_WEATHER, MEMORY_ANCHOR & SOS."),
                ("Story Dictation Fix", "Narratives >= 6 words route cleanly to story recording without triggering false RAG refusals."),
                ("Natural Indic Speech", "Localizes Indian cities in HI/TE scripts, simplifies medicine cadence & uses Edge-TTS (-8% rate)."),
            ],
        ),
    ]
    for i, (mtitle, mcol, mtag, mbullets) in enumerate(mod_e):
        mx = 0.55 + (i % 2) * 6.22
        my = 1.40 + (i // 2) * 2.82
        add_round_card(s11, mx, my, 6.00, 2.62, WHITE, border=BORDER_LIGHT, accent_top=mcol)
        add_pill(s11, mx + 0.20, my + 0.16, 1.95, 0.25, mtag, SOFT_SLATE, mcol, 9, mono=True)
        add_text_box(s11, mx + 0.20, my + 0.46, 5.60, 0.34, mtitle, size=14.5, color=INK, bold=True)
        add_bullets(s11, mx + 0.20, my + 0.86, 5.60, 1.65, mbullets, size=10.2, lead_color=INK, body_color=MUTED, space_after=5)
    add_footer(s11, 11, dark=False)

    # =========================================================================
    # SLIDE 12 — FINANCIAL PROTECTION, CAREOPS & CHILD SAFETY (LIGHT)
    # =========================================================================
    s12 = blank_slide(prs, CREAM)
    add_header(
        s12,
        "11  |  Core Modules — Financial, CareOps & Child Safety",
        "BillAudit, KutumbVault, All-India SarkariHaq, Fridge CareOps & VisionGuard",
        "Protecting household finances, automating dual-generation nutrition & school care, and running 30 FPS pose safety in the browser.",
    )
    mod_f = [
        (
            "BillAudit 2.0 & KutumbVault Radar",
            EMERALD,
            "INSURANCE & BILLING",
            [
                ("IRDAI List II Auditing", "Flags duplicate line items & non-payable consumables (gloves, admin charges) + builds Dispute Letter."),
                ("Real Policy Title & Nominee", "Extracts 'Star Health — Senior Citizens Red Carpet' (never browser filename) & clears missing-nominee alerts."),
                ("Cross-Agent Bill Coverage", "BillAudit calls KutumbVault to match active policy limits & pill-matched covered diseases."),
            ],
        ),
        (
            "All-India SarkariHaq Welfare Matcher",
            TEAL,
            "CIVIC SCHEMES",
            [
                ("Pan-India State Catalog", "Supports Central schemes + AP, KA, KL, TN, TS, MH, RJ, UP, DL, WB, GJ & all Indian states/UTs."),
                ("Dynamic Profile Matching", "Matches logged-in member age, state & gender automatically (e.g. Kerala senior schemes, widow pensions)."),
                ("Live Portal Refresh", "Fetches live public scheme pages via httpx + BeautifulSoup4, runs MaskVault & indexes into Qdrant."),
            ],
        ),
        (
            "CareOps Fridge Vision & Meal Planner",
            AMBER,
            "DUAL-DIET OPS",
            [
                ("Indian Culinary Vision", "Identifies paneer, curd/dahi, dal, millets & vegetables from fridge photos without mock ingredients."),
                ("Safety Constraint Engine", "Enforces elder T2DM/hypertension sodium caps AND child peanut/dairy allergies via ICMR-NIN RAG."),
                ("Caregiver Escalation", "Routine tasks stay silent; missed checks or van delays trigger Amber escalations cleanly."),
            ],
        ),
        (
            "VisionGuard Pose AI & StudyBuddy",
            INDIGO,
            "EDGE CV & STUDY",
            [
                ("Anti-Fake MediaPipe Pose", "Webcam + .mp4/.webm upload with EMA smoothing (0.35), joint visibility >= 0.55 & dwell hold >= 300ms."),
                ("10s Spoken Welfare Check", "Fall posture starts voice countdown ('Are you okay?'); expiry fires RED alert + Emergency ICE PDF."),
                ("KidsFit & StudyBuddy", "Real Squat/Arm-Raise/Bicep-Curl form scoring + NCERT RAG explanations & quizzes for children."),
            ],
        ),
    ]
    for i, (mtitle, mcol, mtag, mbullets) in enumerate(mod_f):
        mx = 0.55 + (i % 2) * 6.22
        my = 1.40 + (i // 2) * 2.82
        add_round_card(s12, mx, my, 6.00, 2.62, WHITE, border=BORDER_LIGHT, accent_top=mcol)
        add_pill(s12, mx + 0.20, my + 0.16, 1.95, 0.25, mtag, SOFT_SLATE, mcol, 9, mono=True)
        add_text_box(s12, mx + 0.20, my + 0.46, 5.60, 0.34, mtitle, size=14.5, color=INK, bold=True)
        add_bullets(s12, mx + 0.20, my + 0.86, 5.60, 1.65, mbullets, size=10.2, lead_color=INK, body_color=MUTED, space_after=5)
    add_footer(s12, 12, dark=False)

    # =========================================================================
    # SLIDE 13 — UX: 3 ROLE-LOCKED EXPERIENCES + X-RAY (LIGHT)
    # =========================================================================
    s13 = blank_slide(prs, CREAM)
    add_header(
        s13,
        "12  |  Consumer UX & Developer X-Ray Mode",
        "Bright Consumer Interfaces by Default — Full Technical X-Ray on Demand",
        "Zero technical jargon for families; one-click X-Ray mode exposes live agent communication, graphs, models, and RAGAS scores.",
    )
    views = [
        (
            "/parent",
            "Working Parent Hub",
            TEAL,
            WHITE,
            INK,
            MUTED,
            [
                ("Calm 3-Tab Layout", "Today (Briefing TL;DR + Dose + Timeline), Health & Safety (Dropzone + Labs + Pose), Family Hub (Vault + Schemes + CareOps)."),
                ("Clean Hierarchy", "Red Emergency ICE button isolated top-right; Export PDF, QR Pairing & X-Ray tucked cleanly."),
                ("Collapsed Citations", "'Grounded in N sources' collapsed by default to keep cards scannable."),
            ],
        ),
        (
            "/amma",
            "Elder Voice Kiosk",
            AMBER,
            WHITE,
            INK,
            MUTED,
            [
                ("Zero-Reading Design", "Giant pulsing Tap & Speak orb + 4 high-contrast (>7:1) Story, Medicine, Weather & SOS buttons."),
                ("Auto-Spoken Guidance", "Speaks warm IST greeting & available voice actions cleanly in TE/HI/EN."),
                ("PIN-Locked & Token QR", "QR pairing appends signed family ?token=; 4-digit Parent PIN protects exit."),
            ],
        ),
        (
            "/aarav",
            "Child Cinema & Study",
            SKY,
            WHITE,
            INK,
            MUTED,
            [
                ("Child-Safe Sandbox", "Completely hides adult vitals, hospital bills, dementia logs & scam alerts."),
                ("Storybook Cinema", "Big watercolor story cards play AI movies synced with Grandma's real recorded voice."),
                ("StudyBuddy & KidsFit", "Voice mic companion launches stories, NCERT homework help & MediaPipe exercise games."),
            ],
        ),
        (
            "X-RAY MODE",
            "Live Dev & Judge X-Ray",
            CYAN,
            DARK_BG,
            DARK_TEXT,
            DARK_MUTED,
            [
                ("Live A2A Handoffs", "Displays real-time internal agent_name ➔ target_agent messages, latency_ms & trace_id."),
                ("Interactive Graph + Scrubber", "Force-directed NetworkX graph with Month 1-6 temporal contradiction replay."),
                ("Model Matrix & RAGAS", "Shows live provider status, RAGAS scorecard & hides demo triggers on non-demo signups."),
            ],
        ),
    ]
    for i, (rbadge, rtitle, rcol, card_bg, t_col, b_col, rbullets) in enumerate(views):
        vx = 0.55 + i * 3.10
        add_round_card(s13, vx, 1.42, 2.95, 5.45, card_bg, border=rcol if card_bg == DARK_BG else BORDER_LIGHT, accent_top=rcol)
        add_pill(s13, vx + 0.18, 1.62, 1.35, 0.28, rbadge, DARK_CARD_ALT if card_bg == DARK_BG else SOFT_SLATE, rcol, 10, border=rcol if card_bg == DARK_BG else None, mono=True)
        add_text_box(s13, vx + 0.18, 2.00, 2.60, 0.36, rtitle, size=14.5, color=t_col, bold=True)
        add_bullets(s13, vx + 0.18, 2.48, 2.60, 4.20, rbullets, size=10, lead_color=t_col, body_color=b_col, space_after=8)
    add_footer(s13, 13, dark=False)

    # =========================================================================
    # SLIDE 14 — $0/MONTH FREE-FRONTIER TECH STACK (DARK)
    # =========================================================================
    s14 = blank_slide(prs, DARK_BG)
    add_header(
        s14,
        "13  |  Technology Stack & Resilience",
        "$0 / Month Free-Frontier Stack with Deterministic Offline Fallbacks",
        "Zero AWS cloud burn; every AI/storage capability has an automatic fallback so live demos and tests never crash.",
        dark=True,
    )
    rows = [
        ("Capability Layer", "Primary Model / Engine", "Resilience Fallback", "Cost", True),
        ("Multimodal Vision & JSON LLM", "Google Gemini (gemini-4-hydrogen / 3.5-flash-lite)", "Groq Llama 3.3 70B + Deterministic Parsers", "$0 Free Tier", False),
        ("Hybrid Vector & Keyword RAG", "Qdrant + gemini-embedding-001 + rank-bm25 + FlashRank", "Local Qdrant Disk + FastEmbed BGE-Small + Hash", "$0 Local/Free", False),
        ("Multilingual Speech (TE/HI/EN)", "Groq whisper-large-v3-turbo (word timestamps)", "Browser Web Speech API + WAV Metrics", "$0 Free Tier", False),
        ("Neural Vernacular Voice TTS", "Microsoft Edge-TTS (Shruti / Swara / Neerja) + Sarvam hook", "Browser speechSynthesis", "$0 Free", False),
        ("Storybook Art & Movie Stitch", "Cloudflare Workers AI (flux-1-schnell) + FFmpeg Ken Burns", "Bundled 1024x576 Watercolor Themes", "$0 Free Tier", False),
        ("Privacy Redaction & Edge CV", "Microsoft Presidio + Tesseract + MediaPipe Pose WASM", "Custom Indian Regex + Gemini Spatial Assist", "$0 Open Source", False),
        ("Acoustic Spoof & Brief PDFs", "SciPy FFT / Spectral / Jitter DSP + ReportLab PDF", "Pure NumPy / SciPy Local Compute", "$0 Open Source", False),
        ("Persistence, Auth & Alerts", "SQLite (13 tables) + Supabase pgvector + HS256 + Resend", "In-Memory + Local Audio Cache + In-App Alert", "$0 Free Tier", False),
    ]
    start_y = 1.38
    row_h = 0.60
    col_x = [0.55, 3.60, 7.65, 11.35]
    col_w = [2.98, 3.98, 3.63, 1.43]
    for r_i, (c1, c2, c3, c4, is_hdr) in enumerate(rows):
        ry = start_y + r_i * row_h
        bg = TEAL if is_hdr else (DARK_CARD if r_i % 2 == 1 else DARK_CARD_ALT)
        tc = WHITE if is_hdr else DARK_TEXT
        sc = WHITE if is_hdr else DARK_MUTED
        for cx_i, (txt, x_pos, w_pos) in enumerate(zip([c1, c2, c3, c4], col_x, col_w)):
            add_round_card(s14, x_pos, ry, w_pos, row_h - 0.05, bg, border=None if is_hdr else DARK_BORDER, radius=0.08)
            color_use = EMERALD if (cx_i == 3 and not is_hdr) else (CYAN if (cx_i == 0 and not is_hdr) else (tc if cx_i < 2 else sc))
            add_text_box(
                s14,
                x_pos + 0.10,
                ry + 0.04,
                w_pos - 0.20,
                row_h - 0.12,
                txt,
                size=10 if is_hdr else 9.5,
                color=color_use,
                bold=is_hdr or cx_i in (0, 3),
                align=PP_ALIGN.CENTER if cx_i == 3 else PP_ALIGN.LEFT,
                valign=MSO_ANCHOR.MIDDLE,
            )
    add_footer(s14, 14, dark=True)

    # =========================================================================
    # SLIDE 15 — VERIFICATION, RAGAS EVAL & PROOF POINTS (LIGHT)
    # =========================================================================
    s15 = blank_slide(prs, CREAM)
    add_header(
        s15,
        "14  |  Testing, RAGAS Evaluation & Proof Points",
        "Verified Across 48 Backend Tests & Production Frontend Build",
        "Every workflow — privacy redaction, RAG grounding, clinical deduplication, voice routing, and tenant isolation — is test-verified.",
    )
    metrics = [
        ("48 / 48", "Backend Pytest Tests Passing", "Full suite executed cleanly in 179.19s (0 failures)", EMERALD),
        ("8 / 8", "Next.js 14 Routes Built", "Zero TypeScript/lint errors across /parent, /amma, /aarav, /login", TEAL),
        ("9 Corpora", "5-Metric RAGAS Eval", "Faithfulness, Context Precision, Relevancy, Tool Accuracy, Guardrail", INDIGO),
        ("0 Leaks", "Zero Demo / PII Leaks", "Isolated family_id state + binary gate + strict Pydantic schemas", CRIMSON),
    ]
    for i, (mnum, mlabel, msub, mcol) in enumerate(metrics):
        mx = 0.55 + i * 3.10
        add_round_card(s15, mx, 1.40, 2.95, 1.68, WHITE, border=BORDER_LIGHT, accent_top=mcol)
        add_text_box(s15, mx + 0.16, 1.56, 2.63, 0.52, mnum, size=30, color=mcol, bold=True, align=PP_ALIGN.CENTER)
        add_text_box(s15, mx + 0.16, 2.12, 2.63, 0.30, mlabel, size=12, color=INK, bold=True, align=PP_ALIGN.CENTER)
        add_text_box(s15, mx + 0.16, 2.44, 2.63, 0.52, msub, size=9.5, color=MUTED, align=PP_ALIGN.CENTER)

    proof_cols = [
        (
            "Clinical & Privacy Verification",
            TEAL,
            [
                ("DischargeShield & Dominoes", "Catches duplicate Furosemide (Lasix + Frusenex) & executes all 4 Domino pipelines."),
                ("MaskVault 2.0 Tests", "Verifies Indian recognizers, box merging, opaque solid fill & Vision spatial union."),
                ("LabPulse & Brief PDF", "Verifies eGFR 68 mL/min/1.73m2 parsing & deduplicated single-member Doctor Brief PDFs."),
                ("PolicyVault & BillAudit", "Confirms real policy titles, Missing-Nominee clearing (1 ➔ 0) & policy coverage match."),
            ],
        ),
        (
            "RAG, Isolation & Voice Verification",
            INDIGO,
            [
                ("Hybrid RAG & CRAG Refusal", "Validates Qdrant+BM25+FlashRank citations across all modules & refusal on out-of-context queries."),
                ("Strict Tenant Isolation", "Confirms newly signed-up Kerala Male 'Raghav' receives zero Amma/Savitri/Aarav/Rahul leaks."),
                ("Voice & Cinema Pipeline", "Verifies TE/HI/EN voice intent routing, localized cities, story recording & FFmpeg movie muxing."),
                ("MCP & A2A Standards", "Tests 4 FastMCP tools, /.well-known/agent.json card & tenant-isolated EventBus SSE history."),
            ],
        ),
    ]
    for i, (ptitle, pcol, pbullets) in enumerate(proof_cols):
        px = 0.55 + i * 6.22
        add_round_card(s15, px, 3.28, 6.00, 3.65, WHITE, border=BORDER_LIGHT, accent_top=pcol)
        add_text_box(s15, px + 0.22, 3.46, 5.56, 0.34, ptitle, size=14.5, color=pcol, bold=True)
        add_bullets(s15, px + 0.22, 3.88, 5.56, 2.90, pbullets, size=10.3, lead_color=INK, body_color=MUTED, space_after=8)
    add_footer(s15, 15, dark=False)

    # =========================================================================
    # SLIDE 16 — WHY WE WIN & FUTURE ROADMAP (DARK)
    # =========================================================================
    s16 = blank_slide(prs, DARK_BG)
    add_header(
        s16,
        "15  |  Competitive Edge & Roadmap",
        "Why KutumbOS Stands Apart & Production Scale Roadmap",
        "Designed from first principles for privacy, inter-agent coordination, and real Indian multilingual households.",
        dark=True,
    )
    add_round_card(s16, 0.55, 1.40, 6.00, 4.10, DARK_CARD, border=DARK_BORDER, accent_top=EMERALD)
    add_text_box(s16, 0.78, 1.58, 5.55, 0.34, "5 Key Differentiators", size=16, color=EMERALD, bold=True)
    diffs = [
        ("True Multi-Agent Mesh", "Not a single-prompt wrapper — 15+ specialized agents coordinate via Knowledge Graph, FastMCP & EventBus."),
        ("Zero-PII + Strict Grounding", "Masks sensitive Aadhaar/MRNs locally first and refuses low-confidence RAG queries instead of guessing."),
        ("Built for Both Generations + Parent", "Role-locked PIN kiosks for non-reading elders & kids alongside a calm command hub for busy parents."),
        ("Zero-Cost Resilience", "Runs complete multimodal + RAG + FFmpeg cinema stack at $0/month with zero AWS lock-in."),
        ("Inspectable Glass Box", "1-click Developer X-Ray Mode proves real A2A handoffs, graph risk edges & RAGAS scores live."),
    ]
    add_bullets(s16, 0.78, 2.02, 5.55, 3.35, diffs, size=10.5, lead_color=DARK_TEXT, body_color=DARK_MUTED, space_after=8)

    add_round_card(s16, 6.78, 1.40, 6.00, 4.10, DARK_CARD, border=DARK_BORDER, accent_top=CYAN)
    add_text_box(s16, 7.00, 1.58, 5.55, 0.34, "4-Phase Production Roadmap", size=16, color=CYAN, bold=True)
    roadmap = [
        ("Phase 1 — ABDM / ABHA & DigiLocker Sync", "Direct consent-driven import of verified Indian health records, lab reports & TPA e-cards."),
        ("Phase 2 — Indic Telephony & WhatsApp Care", "PSTN/SIP senior check-in calls powered by Sarvam Bulbul V4 across 10+ regional Indian languages."),
        ("Phase 3 — Smart Wearable & BP/CGM Feeds", "Continuous BLE glucometer, pulse-ox & smartwatch fall webhooks feeding the Knowledge Graph."),
        ("Phase 4 — Verified Caregiver & Clinic Network", "1-click pre-doctor brief sharing with geriatricians & verified neighborhood emergency responders."),
    ]
    add_bullets(s16, 7.00, 2.02, 5.55, 3.35, roadmap, size=10.5, lead_color=DARK_TEXT, body_color=DARK_MUTED, space_after=10)

    # Bottom Live Demo Callout
    add_round_card(s16, 0.55, 5.72, 12.23, 1.22, DARK_CARD_ALT, border=EMERALD, accent_left=EMERALD)
    add_text_box(s16, 0.80, 5.84, 11.7, 0.26, "2-MINUTE LIVE DEMO FLOW", size=10.5, color=EMERALD, bold=True, mono=True)
    add_text_box(
        s16,
        0.80,
        6.14,
        11.7,
        0.68,
        "1. One-Click Judge Demo Access (or Sign Up a clean Kerala family)  ➔  2. Upload Lab/Bill/Policy in Smart Dropzone (MaskVault blur + Coverage match)  ➔  "
        "3. Open /amma Voice Kiosk to record a story & block a scam call  ➔  4. Open /aarav Cinema to play Grandma's real-voice movie  ➔  "
        "5. Toggle Developer X-Ray Mode to inspect live A2A Handoffs, Knowledge Graph & RAGAS Scorecard.",
        size=11,
        color=DARK_TEXT,
    )
    add_footer(s16, 16, dark=True)

    prs.save(str(OUT_PPTX))
    return OUT_PPTX


if __name__ == "__main__":
    out = build_deck()
    print(f"Generated presentation: {out} ({out.stat().st_size:,} bytes)")
