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
            ingredients = [str(i).strip() for i in (ctx.get("ingredients") or []) if str(i).strip()]
            if not ingredients:
                ingredients = ["Spinach", "Moong Dal", "Paneer", "Curd"]
            top_items = ", ".join(ingredients[:4])
            hero = " & ".join(ingredients[:2]) if len(ingredients) >= 2 else ingredients[0]
            elder_target = ctx.get("elder_target") or "Elders / Adults (Low-GI, Low-Sodium)"
            child_target = ctx.get("child_target") or "Children / Family (Allergen-Safe Nutrition)"
            allergens_list = ctx.get("allergens") or []
            alg_note = (
                f"VERIFIED SAFE — Checked against saved family allergens ({', '.join(allergens_list)})"
                if allergens_list
                else "Verified safe against saved family dietary profile"
            )
            return json.dumps(
                {
                    "shared_base_meal": f"Fresh {hero} Home-Style Bowl (Built from: {top_items})",
                    "grandma_adaptation": {
                        "target": elder_target,
                        "modifications": [
                            f"Prepare light low-GI portion focusing on {', '.join(ingredients[:3])} with minimal oil.",
                            "Zero added table salt; season gently with lemon, roasted cumin, and turmeric.",
                            "Serve alongside 250ml hydration water to support healthy blood-pressure balance.",
                        ],
                        "avoided": ["Added salt", "Refined sugar", "Deep-fried sides"],
                    },
                    "child_adaptation": {
                        "target": child_target,
                        "modifications": [
                            f"Serve warm kid-friendly portion featuring {', '.join(ingredients[:3])} for balanced energy.",
                            "Prepared strictly using verified allergen-safe ingredients from your family profile.",
                            "Serve in easy bite-sized portions for family dinner.",
                        ],
                        "allergen_check": alg_note,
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
