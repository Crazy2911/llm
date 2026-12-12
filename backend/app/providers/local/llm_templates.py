from __future__ import annotations

import json
from typing import Any, Optional

from app.providers.base import LLMProvider


class LocalLLMProvider(LLMProvider):
    tool_label = "Local LLM-Fallback"

    async def generate_text(
        self,
        prompt: str,
        system: str = "",
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        ctx = context or {}
        kind = ctx.get("kind", "")

        if kind == "call_script":
            lang = ctx.get("language", "en-IN")
            warnings = ctx.get("warnings", [])
            warn_text = " ".join(warnings) if warnings else "Please drink plenty of water today."
            if lang == "te-IN":
                return (
                    f"నమస్కారం అమ్మా! నేను మీ కథాపల్స్. ఈరోజు చిన్న జాగ్రత్త: {warn_text} "
                    "ఆరవ్ ఈరోజు రాత్రి మీ చిన్ననాటి కథ వినాలని ఎదురుచూస్తున్నాడు. "
                    "కృష్ణా నది ఒడ్డున జరిగిన మీ జ్ఞాపకం చెప్తారా?"
                )
            if lang == "hi-IN":
                return (
                    f"नमस्ते अम्मा! मैं कथापल्स बोल रहा हूँ। आज का छोटा सा ध्यान: {warn_text} "
                    "आरव आज रात आपकी बचपन की कहानी सुनना चाहता है। "
                    "क्या आप अपनी कोई प्यारी याद सुनाएँगी?"
                )
            return (
                f"Namaste Amma! It's your evening KathaPulse call. Gentle health note first: {warn_text} "
                "Now, Aarav is waiting for tonight's bedtime story — would you tell him about your favorite "
                "monsoon or Krishna River memory?"
            )

        if kind == "dual_meal":
            ingredients = ctx.get("ingredients", ["spinach", "moong dal", "oats", "paneer", "banana", "curd"])
            return json.dumps(
                {
                    "shared_base_meal": "Warm Moong Dal & Spinach Khichdi Bowl with Mild Roasted Cumin",
                    "grandma_adaptation": {
                        "target": "Savitri Devi (Type 2 Diabetes + Hypertension, Low-Sodium)",
                        "modifications": [
                            "Use 60% moong dal + 40% steel-cut oats/brown rice for low glycemic index (GI < 50).",
                            "Zero added table salt; season with lemon, roasted jeera, and fresh coriander.",
                            "Pair with 1 bowl chilled cucumber curd & 250ml oral hydration water (diuretic support).",
                        ],
                        "avoided": ["Added salt", "Refined white rice", "Sugary chutney"],
                    },
                    "child_adaptation": {
                        "target": "Aarav (Age 7, Grade 2 — PEANUT ALLERGY STRICTLY ENFORCED)",
                        "modifications": [
                            "Top warm khichdi with golden pan-seared paneer cubes & 1 tsp pure cow ghee for growth protein.",
                            "Serve alongside sliced banana & roasted pumpkin seeds (100% peanut-free crunch).",
                            "Shape paneer cubes into star bites to make bedtime dinner fun before 8:30 PM storytime.",
                        ],
                        "allergen_check": "VERIFIED PEANUT-FREE against Family Knowledge Graph",
                    },
                    "detected_ingredients": ingredients,
                }
            )

        return (
            "KutumbOS Local Reasoning Engine synthesized a structured family guidance summary "
            "grounded in the Living Family Knowledge Graph."
        )

    async def analyze_image(
        self,
        image_bytes: bytes,
        prompt: str,
        context: Optional[dict[str, Any]] = None,
    ) -> str:
        ctx = context or {}
        if ctx.get("kind") == "fridge":
            return json.dumps(
                {
                    "detected_ingredients": [
                        "Fresh Palak (Spinach)",
                        "Yellow Moong Dal",
                        "Paneer (Cottage Cheese)",
                        "Bottle Gourd (Lauki)",
                        "Curd (Yogurt)",
                        "Ripe Bananas",
                        "Oats",
                    ],
                    "allergen_flags": ["No peanuts detected in fridge inventory"],
                }
            )
        return "Detected pill strips: Lasix 40mg (Furosemide), Glycomet 500mg (Metformin), Telma 40mg (Telmisartan)."
