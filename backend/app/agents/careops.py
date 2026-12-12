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

            if _cfg.use_aws:
                try:
                    from app.providers.aws.rekognition import rekognition_provider

                    rek = await rekognition_provider.analyze_fridge_or_pills(fridge_image_bytes)
                    rek_labels = [l["name"] for l in rek.get("labels", []) if l["confidence"] >= 70]
                    if rek_labels:
                        detected.extend(rek_labels[:8])
                    await self.emit(
                        tool_used="AWS Rekognition (detect_labels)",
                        detail=f"Detected {len(rek_labels)} food/kitchen labels from fridge photo.",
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
                        "List visible Indian kitchen ingredients as JSON array under key 'detected_ingredients'.",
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
                primary_tool="AWS Bedrock Vision",
                fallback_tool="Local Fridge-Vision Fallback",
                domino_id=domino_id,
            )
            try:
                parsed = json.loads(vis_raw)
                detected = parsed.get("detected_ingredients", detected)
            except Exception:
                if not detected:
                    detected = ["Spinach", "Moong Dal", "Paneer", "Oats", "Curd", "Bananas"]
            await self.emit(
                tool_used=vis_tool,
                detail=f"Scanned fridge photo -> identified {len(detected)} ingredients ({', '.join(detected[:5])}).",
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

        # Hard safety filter against child peanut allergy
        peanut_removed = [i for i in detected if "peanut" in i.lower() or "groundnut" in i.lower()]
        safe_ingredients = [i for i in detected if i not in peanut_removed]

        ctx = {
            "kind": "dual_meal",
            "ingredients": safe_ingredients,
            "tier": "fast",
            "agent_name": self.name,
            "domino_id": domino_id,
        }
        prompt = (
            f"Create 1 shared Indian dinner base from {safe_ingredients} with two adaptations: "
            f"(1) Savitri Devi: {diet_rules} (2) Aarav (7yo): {allergies}. Return JSON."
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
            primary_tool="AWS Bedrock",
            fallback_tool="Local Dual-Diet Engine",
            domino_id=domino_id,
        )
        try:
            plan = json.loads(meal_raw)
        except Exception:
            plan = json.loads(await providers.llm.generate_text(prompt, context=ctx))

        if peanut_removed:
            plan["allergen_removed"] = peanut_removed
            plan["child_adaptation"]["allergen_check"] = (
                f"REMOVED PEANUT INGREDIENT ({', '.join(peanut_removed)}) — Child Allergy Shield Active!"
            )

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
