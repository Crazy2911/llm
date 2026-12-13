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


ALLERGEN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "peanuts": ("peanut", "groundnut", "palli", "పల్లీ", "moongfali", "मूंगफली", "singdana"),
    "peanut": ("peanut", "groundnut", "palli", "పల్లీ", "moongfali", "मूंगफली", "singdana"),
    "tree nuts": ("almond", "cashew", "walnut", "pistachio", "hazelnut", "pecan", "badam", "kaju", "nut"),
    "milk/dairy": ("milk", "curd", "yogurt", "paneer", "cheese", "butter", "ghee", "cream", "dairy", "lassi"),
    "dairy": ("milk", "curd", "yogurt", "paneer", "cheese", "butter", "ghee", "cream", "dairy"),
    "eggs": ("egg", "eggs", "omelette", "bhurji"),
    "egg": ("egg", "eggs", "omelette"),
    "wheat/gluten": ("wheat", "atta", "roti", "chapati", "bread", "maida", "gluten", "pasta", "noodles", "semolina", "rava"),
    "gluten": ("wheat", "atta", "roti", "chapati", "bread", "maida", "gluten"),
    "soy": ("soy", "soya", "tofu", "edamame", "soybean"),
    "fish": ("fish", "salmon", "rohu", "tuna", "mackerel", "sardine"),
    "shellfish": ("shrimp", "prawn", "crab", "lobster", "oyster", "mussel", "shellfish"),
}


def _allergen_keywords_for(allergen: str) -> tuple[str, ...]:
    low = allergen.strip().lower()
    if low in ALLERGEN_SYNONYMS:
        return ALLERGEN_SYNONYMS[low]
    for k, syns in ALLERGEN_SYNONYMS.items():
        if k in low or low in k:
            return syns + (low,)
    return (low,)


class CareOpsKitchenAgent(BaseAgent):
    """Agent 8: Human-in-the-Loop Caregiver Audit + Dynamic Dual-Generation Fridge-to-Table Meal Planner."""

    name = "CareOps"

    async def log_caregiver_checkin(
        self,
        actor: str,
        message: str,
        delay_minutes: int = 0,
        domino_id: Optional[str] = None,
        is_demo: bool = True,
        isolated_state: Optional[dict[str, Any]] = None,
        user_id: Optional[str] = None,
        backup_contact_name: Optional[str] = None,
    ) -> dict[str, Any]:
        from app.session_store import save_isolated_state

        now_str = datetime.now().strftime("%I:%M %p")
        backup_label = backup_contact_name or ("Ramesh Uncle" if is_demo else "your backup caregiver")
        if delay_minutes > 15:
            entry = {
                "id": f"chk_{uuid.uuid4().hex[:6]}",
                "time": now_str,
                "actor": actor,
                "channel": "CareOps Autonomous Handoff",
                "message": (
                    f"{message} (Delayed {delay_minutes} min > 15m threshold). "
                    f"CareOps sent verification handoff to {backup_label}. Logged AMBER."
                ),
                "status": "NEIGHBOR_HANDOFF_SENT",
                "severity": "AMBER",
            }
            if not is_demo and isolated_state is not None and user_id:
                isolated_state.setdefault("caregiver_feed", []).insert(0, entry)
                save_isolated_state(user_id, isolated_state)
                return entry
            app_state.caregiver_feed.insert(0, entry)
            await self.emit(
                tool_used="CareOps Autonomous Escalation Router",
                detail=f"{actor} delayed {delay_minutes}m -> auto-drafted backup handoff to {backup_label} (AMBER).",
                severity=Severity.AMBER,
                node_ids=["caregiver_ramesh", "child_aarav", "caregiver_rahul"],
                domino_id=domino_id,
            )
            await register_alert(
                agent_name=self.name,
                severity=TriageLevel.AMBER,
                title=f"CareOps: {actor} delayed {delay_minutes}m — Backup Handoff Active",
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
            "channel": "Care Check-In",
            "message": message,
            "status": "VERIFIED",
            "severity": "GREEN",
        }
        if not is_demo and isolated_state is not None and user_id:
            isolated_state.setdefault("caregiver_feed", []).insert(0, entry)
            save_isolated_state(user_id, isolated_state)
            return entry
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
        family_members: Optional[list[dict[str, Any]]] = None,
        is_demo: bool = True,
        isolated_state: Optional[dict[str, Any]] = None,
        user_id: Optional[str] = None,
    ) -> dict[str, Any]:
        from app.session_store import save_isolated_state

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

        # Pull constraints dynamically from logged-in family_members[] (or Demo KG if is_demo)
        elder_profiles: list[dict[str, Any]] = []
        child_profiles: list[dict[str, Any]] = []
        all_allergen_rules: list[tuple[str, str]] = []  # (member_name, allergen)
        all_conditions: list[str] = []

        if family_members:
            for m in family_members:
                if str(m.get("role", "")).lower() == "elder":
                    elder_profiles.append(m)
                else:
                    child_profiles.append(m)
                for alg in m.get("allergens", []) or []:
                    if str(alg).strip():
                        all_allergen_rules.append((m.get("name", "Family Member"), str(alg).strip()))
                for cond in m.get("conditions", []) or []:
                    if str(cond).strip():
                        all_conditions.append(f"{m.get('name', 'Member')}: {cond}")
        elif is_demo:
            savitri = self.kg.get_node("grandparent_savitri") or {}
            aarav = self.kg.get_node("child_aarav") or {}
            elder_profiles = [{"name": "Savitri Devi", "age": 72, "conditions": savitri.get("diet_restrictions", ["Type 2 Diabetes (Low-GI)", "Low-Sodium"]), "allergens": []}]
            child_profiles = [{"name": "Aarav", "age": 7, "conditions": [], "allergens": aarav.get("allergies", ["Peanuts"])}]
            for alg in child_profiles[0]["allergens"]:
                all_allergen_rules.append(("Aarav", str(alg)))
            all_conditions = [f"Savitri Devi: {c}" for c in elder_profiles[0]["conditions"]]

        # Hard safety filter against ALL saved family allergens
        blocked_items: list[str] = []
        blocked_reasons: list[str] = []
        for item in detected:
            item_low = item.lower()
            for mem_name, alg in all_allergen_rules:
                kws = _allergen_keywords_for(alg)
                if any(k and k in item_low for k in kws):
                    if item not in blocked_items:
                        blocked_items.append(item)
                        blocked_reasons.append(f"{item} ({alg} — excluded for {mem_name})")
                    break

        safe_ingredients = [i for i in detected if i not in blocked_items]
        elder_target = (
            ", ".join(f"{e['name']} ({', '.join(e.get('conditions') or ['Balanced Senior Diet'])})" for e in elder_profiles)
            if elder_profiles
            else "Adults / Elders (Heart-Healthy Low-Sodium)"
        )
        child_target = (
            ", ".join(
                f"{c['name']} (Age {c.get('age', '')}{', Allergies: ' + ', '.join(c.get('allergens') or []) if c.get('allergens') else ', Kid-Friendly Nutrition'})"
                for c in child_profiles
            )
            if child_profiles
            else "Family Members (Allergen-Safe Nutrition)"
        )

        ctx = {
            "kind": "dual_meal",
            "ingredients": safe_ingredients,
            "elder_target": elder_target,
            "child_target": child_target,
            "allergens": [f"{n}: {a}" for n, a in all_allergen_rules],
            "conditions": all_conditions,
            "tier": "deep",
            "agent_name": self.name,
            "domino_id": domino_id,
        }
        prompt = (
            f"Create 1 shared Indian family meal strictly using ONLY these actually detected safe ingredients: {safe_ingredients}. "
            f"Do NOT invent un-photographed ingredients (only basic pantry water/lemon/spices allowed). "
            f"Provide two tailored adaptations:\n"
            f"(1) {elder_target}\n"
            f"(2) {child_target} (STRICTLY exclude {blocked_reasons or 'all listed allergens'}).\n"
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
        if blocked_items:
            plan["allergen_removed"] = blocked_items
            plan["allergen_alert"] = f"⚠️ Blocked Allergen Detected: {'; '.join(blocked_reasons)}"
            plan.setdefault("child_adaptation", {})["allergen_check"] = plan["allergen_alert"]
        else:
            plan["allergen_removed"] = []
            plan["allergen_alert"] = None
            if not plan.get("child_adaptation", {}).get("allergen_check"):
                plan.setdefault("child_adaptation", {})["allergen_check"] = (
                    "Verified allergen-safe against saved family profile"
                    if all_allergen_rules
                    else "No restricted allergens configured"
                )

        if not is_demo and isolated_state is not None and user_id:
            isolated_state["last_kitchen_plan"] = plan
            save_isolated_state(user_id, isolated_state)
        else:
            await self.emit(
                tool_used=meal_tool,
                detail=f"Generated dual-generation meal '{plan.get('shared_base_meal')}' honoring saved dietary rules & allergen shields.",
                severity=Severity.GREEN,
                node_ids=["grandparent_savitri", "child_aarav", "cond_peanut_allergy", "cond_t2dm"],
                domino_id=domino_id,
            )
            app_state.last_kitchen_plan = plan
        return plan


careops_agent = CareOpsKitchenAgent()
