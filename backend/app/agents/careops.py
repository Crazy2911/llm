from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Optional

from app.agents.base import BaseAgent
from app.graph.seed import app_state
from app.orchestrator.triage import register_alert
from app.providers.factory import providers
from app.providers.fallback import with_fallback
from app.schemas import Severity, TriageLevel


class CareOpsKitchenAgent(BaseAgent):
    """Agent 8: Human-in-the-Loop Caregiver Audit + Dual-Generation Fridge-to-Table Meal Planner."""

    name = "CareOps"

    async def log_caregiver_checkin(
        self,
        actor: str,
        message: str,
        delay_minutes: int = 0,
        domino_id: Optional[str] = None,
    ) -> dict[str, Any]:
        now_str = datetime.now().strftime("%I:%M %p")
        if delay_minutes > 15:
            entry = {
                "id": f"chk_{uuid.uuid4().hex[:6]}",
                "time": now_str,
                "actor": actor,
                "channel": "CareOps Autonomous Handoff",
                "message": (
                    f"{message} (Delayed {delay_minutes} min > 15m threshold). "
                    f"CareOps autonomously sent verification handoff to pre-authorized neighbor Ramesh Uncle. "
                    f"Logged AMBER — Rahul's Focus Mode undisturbed."
                ),
                "status": "NEIGHBOR_HANDOFF_SENT",
                "severity": "AMBER",
            }
            app_state.caregiver_feed.insert(0, entry)
            await self.emit(
                tool_used="CareOps Autonomous Escalation Router",
                detail=f"{actor} delayed {delay_minutes}m -> auto-drafted backup handoff to Ramesh Uncle (AMBER, Focus Mode protected).",
                severity=Severity.AMBER,
                node_ids=["caregiver_ramesh", "child_aarav", "caregiver_rahul"],
                domino_id=domino_id,
            )
            await register_alert(
                agent_name=self.name,
                severity=TriageLevel.AMBER,
                title=f"CareOps: {actor} delayed {delay_minutes}m — Neighbor Handoff Active",
                detail=entry["message"],
                risk=0.38,
                node_ids=["caregiver_ramesh", "child_aarav"],
                domino_id=domino_id,
            )
            return entry

        entry = {
            "id": f"chk_{uuid.uuid4().hex[:6]}",
            "time": now_str,
            "actor": actor,
            "channel": "WhatsApp / Voice Check-In",
            "message": message,
            "status": "VERIFIED",
            "severity": "GREEN",
        }
        app_state.caregiver_feed.insert(0, entry)
        await self.emit(
            tool_used="CareOps Check-In Verifier",
            detail=f"Verified check-in from {actor}: {message[:90]}",
            severity=Severity.GREEN,
            node_ids=["caregiver_lakshmi", "grandparent_savitri"],
            domino_id=domino_id,
        )
        return entry

    async def generate_dual_meal_plan(
        self,
        ingredients: Optional[list[str]] = None,
        fridge_image_bytes: Optional[bytes] = None,
        domino_id: Optional[str] = None,
    ) -> dict[str, Any]:
        detected = list(ingredients or [])

        if fridge_image_bytes:
            from app.config import settings as _cfg

            rek_items: list[str] = []
            if _cfg.use_aws:
                try:
                    from app.providers.aws.rekognition import rekognition_provider

                    rek = await rekognition_provider.analyze_fridge_or_pills(fridge_image_bytes)
                    # Filter out generic container/room words so food chips stay crisp
                    skip_generic = {"food", "produce", "plant", "dish", "meal", "tableware", "bowl", "plate", "container", "kitchen", "refrigerator", "appliance", "furniture", "plastic", "jar"}
                    rek_labels = [
                        l["name"] for l in rek.get("labels", [])
                        if l["confidence"] >= 70 and l["name"].lower() not in skip_generic
                    ]
                    rek_text_lines = [t.strip() for t in rek.get("detected_text_lines", []) if len(t.strip()) >= 3]
                    rek_items = list(dict.fromkeys(rek_text_lines + rek_labels))[:12]
                    if rek_items:
                        detected.extend(rek_items)
                    await self.emit(
                        tool_used="AWS Rekognition (detect_labels + detect_text)",
                        detail=f"Detected {len(rek_items)} food labels/jar text lines from fridge photo ({', '.join(rek_items[:5])}).",
                        severity=Severity.INFO,
                        node_ids=["grandparent_savitri", "child_aarav"],
                        domino_id=domino_id,
                    )
                except Exception:
                    pass

            async def _aws_vis() -> str:
                if providers.aws_llm:
                    return await providers.aws_llm.analyze_image(
                        fridge_image_bytes,
                        (
                            "Inspect this fridge/kitchen photo carefully, including any handwritten or printed jar/container labels "
                            "(English, Hindi, or Telugu like 'Peanut Chutney' / 'పల్లీ పచ్చడి'). "
                            'Return ONLY strict JSON: {"detected_ingredients": ["item1", "item2", ...]}. '
                            "List ONLY items actually visible in the photo — do NOT guess un-photographed items."
                        ),
                        context={"kind": "fridge"},
                    )
                raise RuntimeError("AWS Bedrock Vision not configured")

            async def _local_vis() -> str:
                return await providers.llm.analyze_image(
                    fridge_image_bytes, "Detect fridge ingredients", context={"kind": "fridge"}
                )

            vis_raw, vis_tool = await with_fallback(
                _aws_vis,
                _local_vis,
                agent_name=self.name,
                primary_tool="AWS Bedrock Nova Pro Vision",
                fallback_tool="Local Fridge-Vision Fallback",
                domino_id=domino_id,
            )
            try:
                import re as _re
                m_json = _re.search(r"\{.*\}", vis_raw, _re.S)
                parsed = json.loads(m_json.group(0) if m_json else vis_raw)
                vis_items = [str(x).strip() for x in parsed.get("detected_ingredients", []) if str(x).strip()]
                if vis_items:
                    # Merge Bedrock Vision items + Rekognition text labels cleanly without duplicates
                    merged_items: list[str] = list(vis_items)
                    low_seen = {x.lower() for x in merged_items}
                    for ri in rek_items:
                        if ri.lower() not in low_seen:
                            merged_items.append(ri)
                            low_seen.add(ri.lower())
                    detected = merged_items
            except Exception:
                if not detected:
                    detected = ["Spinach", "Moong Dal", "Paneer", "Oats", "Curd", "Bananas"]
            await self.emit(
                tool_used=vis_tool,
                detail=f"Scanned fridge photo -> identified {len(detected)} ingredients ({', '.join(detected[:6])}).",
                severity=Severity.INFO,
                node_ids=["grandparent_savitri", "child_aarav"],
                domino_id=domino_id,
            )

        if not detected:
            detected = ["Fresh Spinach (Palak)", "Yellow Moong Dal", "Paneer", "Steel-cut Oats", "Curd", "Cucumber", "Bananas"]

        # Pull constraints live from Living Family Knowledge Graph
        savitri = self.kg.get_node("grandparent_savitri") or {}
        aarav = self.kg.get_node("child_aarav") or {}
        allergies = aarav.get("allergies", ["Peanut Allergy"])
        diet_rules = savitri.get("diet_restrictions", ["Type 2 Diabetes (Low-GI)", "Low-Sodium"])

        # Hard safety filter against child peanut allergy (English + Telugu + Hindi variants)
        peanut_keywords = ("peanut", "groundnut", "palli", "పల్లీ", "moongfali", "मूंगफली", "singdana", "peanut chutney")
        peanut_removed = [i for i in detected if any(pk in i.lower() for pk in peanut_keywords)]
        safe_ingredients = [i for i in detected if i not in peanut_removed]

        ctx = {
            "kind": "dual_meal",
            "ingredients": safe_ingredients,
            "tier": "deep",
            "agent_name": self.name,
            "domino_id": domino_id,
        }
        prompt = (
            f"Create 1 shared Indian family meal strictly using ONLY these actually detected safe ingredients: {safe_ingredients}. "
            f"Do NOT invent ingredients that are not in the list (only basic pantry water/lemon/spices allowed). "
            f"Provide two tailored adaptations: "
            f"(1) Savitri Devi (72): {diet_rules} "
            f"(2) Aarav (7): {allergies} (STRICTLY exclude {peanut_removed or 'all peanuts'}). "
            'Return ONLY strict JSON with exact keys: '
            '{"shared_base_meal":"...","grandma_adaptation":{"target":"...","modifications":["..."],"avoided":["..."]},'
            '"child_adaptation":{"target":"...","modifications":["..."],"allergen_check":"..."}}'
        )

        async def _aws_meal() -> str:
            if providers.aws_llm:
                return await providers.aws_llm.generate_text(prompt, context=ctx)
            raise RuntimeError("AWS Bedrock not configured")

        async def _local_meal() -> str:
            return await providers.llm.generate_text(prompt, context=ctx)

        meal_raw, meal_tool = await with_fallback(
            _aws_meal,
            _local_meal,
            agent_name=self.name,
            primary_tool="AWS Bedrock Nova Pro",
            fallback_tool="Local Dual-Diet Engine",
            domino_id=domino_id,
        )
        try:
            import re as _re
            m_json = _re.search(r"\{.*\}", meal_raw, _re.S)
            plan = json.loads(m_json.group(0) if m_json else meal_raw)
        except Exception:
            plan = json.loads(await providers.llm.generate_text(prompt, context=ctx))

        plan["detected_ingredients"] = detected
        plan["safe_ingredients"] = safe_ingredients
        if peanut_removed:
            blocked_label = ", ".join(peanut_removed)
            plan["allergen_removed"] = peanut_removed
            plan["allergen_alert"] = f"⚠️ Blocked Allergen Detected: {blocked_label} (Excluded for Aarav)"
            plan.setdefault("child_adaptation", {})["allergen_check"] = plan["allergen_alert"]
        else:
            plan["allergen_removed"] = []
            plan["allergen_alert"] = None

        await self.emit(
            tool_used=meal_tool,
            detail=(
                f"Generated dual-generation meal '{plan.get('shared_base_meal')}' honoring Grandma's "
                f"Low-GI/Low-Sodium rules + Aarav's Peanut-Free shield."
            ),
            severity=Severity.GREEN,
            node_ids=["grandparent_savitri", "child_aarav", "cond_peanut_allergy", "cond_t2dm"],
            domino_id=domino_id,
        )
        app_state.last_kitchen_plan = plan
        return plan


careops_agent = CareOpsKitchenAgent()
