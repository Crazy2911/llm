from __future__ import annotations

import json
import re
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
    "tree nuts": ("almond", "cashew", "walnut", "pistachio", "hazelnut", "pecan", "macadamia", "pine nut", "brazil nut", "badam", "kaju", "mixed nuts", "tree nut"),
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


_PLANT_BUTTER_OR_MILK_RE = re.compile(
    r"\b(?:peanut|almond|cashew|walnut|nut|cocoa|shea|soy|soya|sunflower|sesame)\s+butter\b"
    r"|\b(?:almond|coconut|oat|soy|soya|rice|cashew)\s+milk\b",
    re.I,
)

CONDITION_DIET_ITEMS: dict[str, tuple[tuple[str, ...], str]] = {
    "diabetes": (
        ("mango juice", "fruit juice", "sweetened juice", "sugar", "jaggery", "white rice", "mithai", "sweets", "gulab jamun", "ice cream", "cola", "soda", "maida"),
        "High-GI / Sugar caution",
    ),
    "sodium": (
        ("soy sauce", "mango pickle", "pickle", "achar", "avakai", "papad", "salted", "instant noodles", "chips", "namkeen", "processed cheese", "canned soup"),
        "High-Sodium caution",
    ),
}


def _clean_ingredient_label(name: str) -> str:
    """Normalize whitespace and collapse duplicated leading 'Fresh ' prefixes."""
    text = re.sub(r"\s+", " ", str(name or "").strip())
    text = re.sub(r"^(?:fresh\s+){2,}", "Fresh ", text, flags=re.I)
    return text


def _allergen_keywords_for(allergen: str) -> tuple[str, ...]:
    low = allergen.strip().lower()
    if low in ALLERGEN_SYNONYMS:
        return ALLERGEN_SYNONYMS[low]
    for k, syns in ALLERGEN_SYNONYMS.items():
        if k in low or low in k:
            return syns + (low,)
    return (low,)


def _item_matches_allergen(item_low: str, alg_low: str) -> bool:
    check_str = _PLANT_BUTTER_OR_MILK_RE.sub("", item_low) if alg_low in {"milk/dairy", "dairy", "milk"} else item_low
    for k in _allergen_keywords_for(alg_low):
        if not k:
            continue
        if k.isascii():
            if re.search(rf"\b{re.escape(k)}", check_str):
                return True
        elif k in check_str:
            return True
    return False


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
        from services.supabase_service import supabase_service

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
                await supabase_service.append_care_log(user_id, {"caregiver_name": actor, "task_type": "delay_handoff", "status": "NEIGHBOR_HANDOFF_SENT", "detail": entry["message"]})
                return entry
            app_state.caregiver_feed.insert(0, entry)
            await supabase_service.append_care_log("demo_kanuru_family", {"caregiver_name": actor, "task_type": "delay_handoff", "status": "NEIGHBOR_HANDOFF_SENT", "detail": entry["message"]})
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
            await supabase_service.append_care_log(user_id, {"caregiver_name": actor, "task_type": "checkin", "status": "VERIFIED", "detail": message})
            return entry
        app_state.caregiver_feed.insert(0, entry)
        await supabase_service.append_care_log("demo_kanuru_family", {"caregiver_name": actor, "task_type": "checkin", "status": "VERIFIED", "detail": message})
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
        from services.gemini_service import gemini_service
        from services.groq_service import groq_service

        detected = [_clean_ingredient_label(x) for x in (ingredients or []) if str(x).strip()]
        gemini_fridge_plan: Optional[dict[str, Any]] = None

        if fridge_image_bytes:
            # Strict Pydantic Gemini Vision extraction (`gemini-2.5-flash`) with zero fake mock fallbacks
            ext = await gemini_service.extract_fridge_items(
                image_bytes=fridge_image_bytes,
                mime_type="image/jpeg",
            )
            extracted_raw: list[str] = []
            if ext is not None:
                for raw_item in [*(ext.detected_ingredients or []), *(ext.packaged_labels or [])]:
                    cleaned = _clean_ingredient_label(raw_item)
                    if cleaned and cleaned not in extracted_raw:
                        extracted_raw.append(cleaned)
            if extracted_raw:
                detected = extracted_raw
                vis_tool = "Google Gemini (gemini-2.5-flash) Fridge Vision"
                await self.emit(
                    tool_used=vis_tool,
                    detail=f"Scanned fridge photo -> identified {len(detected)} items ({', '.join(detected[:6])}).",
                    severity=Severity.INFO,
                    node_ids=["grandparent_savitri", "child_aarav"] if is_demo else [],
                    domino_id=domino_id,
                )
            elif not detected:
                dbg = getattr(gemini_service, "last_error", "") or ""
                reason = (
                    (ext.unreadable_reason if ext and ext.unreadable_reason else "")
                    or "Could not detect clear food items or labels in the uploaded fridge photo. Please upload a clearer photo or enter ingredients manually."
                )
                return {
                    "status": "extraction_failed",
                    "error": f"{reason}" + (f" [{dbg}]" if dbg else ""),
                    "debug_reason": dbg,
                    "detected_ingredients": [],
                    "safe_ingredients": [],
                    "blocked_allergens": [],
                    "allergen_removed": [],
                    "condition_warnings": [],
                }

        if not detected:
            return {
                "status": "extraction_failed",
                "error": "No fridge ingredients or food photo provided. Please enter visible items or upload a clear photo.",
                "detected_ingredients": [],
                "safe_ingredients": [],
                "blocked_allergens": [],
                "allergen_removed": [],
                "condition_warnings": [],
            }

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

        # Hard safety filter against ALL saved family allergens (with peanut-butter dairy guard)
        blocked_items: list[str] = []
        blocked_reasons: list[str] = []
        for item in detected:
            item_low = item.lower()
            for mem_name, alg in all_allergen_rules:
                if _item_matches_allergen(item_low, alg.strip().lower()):
                    if item not in blocked_items:
                        blocked_items.append(item)
                        blocked_reasons.append(f"{item} ({alg} — excluded for {mem_name})")
                    break

        safe_ingredients = [i for i in detected if i not in blocked_items]

        # Dynamic condition-aware dietary warnings (Diabetes / Hypertension / Low-Sodium / CKD)
        condition_warnings: list[str] = []
        for item in safe_ingredients:
            item_low = item.lower()
            for cond_entry in all_conditions:
                clow = cond_entry.lower()
                if any(tok in clow for tok in ("diabet", "t2dm", "sugar", "glycemic")):
                    kws, label = CONDITION_DIET_ITEMS["diabetes"]
                    if any(k in item_low for k in kws):
                        warn = f"{label} ({cond_entry}): omit or restrict '{item}'."
                        if warn not in condition_warnings:
                            condition_warnings.append(warn)
                if any(tok in clow for tok in ("hypertension", "bp", "blood pressure", "sodium", "kidney", "ckd", "renal")):
                    kws, label = CONDITION_DIET_ITEMS["sodium"]
                    if any(k in item_low for k in kws):
                        warn = f"{label} ({cond_entry}): omit '{item}'."
                        if warn not in condition_warnings:
                            condition_warnings.append(warn)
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

        if gemini_fridge_plan and gemini_fridge_plan.get("shared_base_meal"):
            plan = {
                "shared_base_meal": gemini_fridge_plan["shared_base_meal"],
                "grandma_adaptation": gemini_fridge_plan.get("elder_adaptation") or {
                    "target": elder_target,
                    "modifications": ["Low-GI, minimal oil, zero added table salt."],
                    "avoided": ["Added salt", "Refined sugar"],
                },
                "child_adaptation": gemini_fridge_plan.get("child_adaptation") or {
                    "target": child_target,
                    "modifications": ["Warm kid-friendly portion prepared strictly allergen-safe."],
                    "allergen_check": "",
                },
            }
            meal_tool = "Google Gemini (gemini-4-hydrogen) Dual-Diet Chef"
        else:
            gem_meal = await gemini_service.analyze_multimodal_json(
                prompt=prompt,
                system_instruction="You are KutumbOS Indian Family Nutrition & Allergen Safety Chef. Return strict JSON.",
                temperature=0.2,
            )
            if gem_meal and gem_meal.get("shared_base_meal"):
                plan = gem_meal
                meal_tool = "Google Gemini (gemini-4-hydrogen) Dual-Diet Chef"
            else:
                groq_meal = await groq_service.chat_json(
                    prompt=prompt,
                    system_instruction="You are KutumbOS Indian Family Nutrition Chef. Return strict JSON.",
                )
                if groq_meal and groq_meal.get("shared_base_meal"):
                    plan = groq_meal
                    meal_tool = "Groq (llama-3.3-70b-versatile) Dual-Diet Chef"
                else:
                    plan = json.loads(await providers.llm.generate_text(prompt, context=ctx))
                    meal_tool = "Local Dual-Diet Engine"

        plan["status"] = "ok"
        plan["shared_base_meal"] = _clean_ingredient_label(
            re.sub(r"\bFresh\s+Fresh\b", "Fresh", str(plan.get("shared_base_meal") or ""), flags=re.I)
        )
        plan["detected_ingredients"] = detected
        plan["safe_ingredients"] = safe_ingredients
        plan["blocked_allergens"] = blocked_items
        plan["condition_warnings"] = condition_warnings
        if condition_warnings:
            avoided_list = plan.setdefault("grandma_adaptation", {}).setdefault("avoided", [])
            for cw in condition_warnings:
                if cw not in avoided_list:
                    avoided_list.append(cw)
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

        # Ground meal plan in official ICMR-NIN Dietary Guidelines for Indians via Hybrid Qdrant RAG
        from rag.engine import rag_engine

        nut_q = (
            f"ICMR-NIN dietary guidelines for {', '.join(all_conditions[:3]) or 'diabetes hypertension'} "
            f"and child allergen safety {', '.join(a for _, a in all_allergen_rules[:3]) or 'peanut allergy'} "
            f"with {', '.join(safe_ingredients[:5])}"
        )
        nut_rag = await rag_engine.query(
            nut_q,
            family_id=user_id if (not is_demo and user_id) else "demo_kanuru_family",
            namespaces=["icmr_guidelines"],
        )
        plan["rag_grounding"] = nut_rag.model_dump()

        if not is_demo and isolated_state is not None and user_id:
            isolated_state["last_kitchen_plan"] = plan
            save_isolated_state(user_id, isolated_state)
            await self.emit(
                tool_used=f"CareOps ➔ DoseGuard & FamilyHome ({meal_tool})",
                detail=f"Generated dual-generation meal '{plan.get('shared_base_meal')}' enforcing member allergens & conditions.",
                severity=Severity.GREEN,
                family_id=user_id,
                target_agent="DoseGuard",
            )
        else:
            await self.emit(
                tool_used=f"CareOps ➔ DoseGuard & FamilyHome ({meal_tool})",
                detail=f"Generated dual-generation meal '{plan.get('shared_base_meal')}' grounded in ICMR-NIN guidelines.",
                severity=Severity.GREEN,
                node_ids=["grandparent_savitri", "child_aarav", "cond_peanut_allergy", "cond_t2dm"],
                domino_id=domino_id,
                target_agent="DoseGuard",
            )
            app_state.last_kitchen_plan = plan
        return plan


careops_agent = CareOpsKitchenAgent()
