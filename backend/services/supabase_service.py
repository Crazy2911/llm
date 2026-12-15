from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.config import STATE_DIR, settings

logger = logging.getLogger(__name__)


class SupabaseStoreService:
    """
    Unified persistence & media storage backed by Supabase (Postgres + pgvector + Storage).
    Tables:
      - families, members, caregivers, care_logs, alerts, stories, rag_documents
    Storage Buckets:
      - kutumbos-audio, kutumbos-media
    Automatically degrades to in-memory (+ local dev cache) when SUPABASE_URL / SUPABASE_SERVICE_KEY
    are omitted during local development or offline pytest runs.
    """

    def __init__(self) -> None:
        self._client = None
        # In-memory fallback stores keyed by family_id
        self._mem_families: dict[str, dict[str, Any]] = {}
        self._mem_members: dict[str, list[dict[str, Any]]] = {}
        self._mem_caregivers: dict[str, list[dict[str, Any]]] = {}
        self._mem_care_logs: dict[str, list[dict[str, Any]]] = {}
        self._mem_alerts: dict[str, list[dict[str, Any]]] = {}
        self._mem_stories: dict[str, list[dict[str, Any]]] = {}
        self._mem_rag_docs: list[dict[str, Any]] = []

    @property
    def is_configured(self) -> bool:
        return bool((settings.supabase_url or "").strip() and (settings.supabase_service_key or "").strip())

    def _get_client(self):
        if not self.is_configured:
            return None
        if self._client is None:
            from supabase import create_client

            self._client = create_client(
                settings.supabase_url.strip(),
                settings.supabase_service_key.strip(),
            )
        return self._client

    # ------------------------------------------------------------------
    # Family / Members / Caregivers CRUD
    # ------------------------------------------------------------------
    def upsert_family_sync(self, family_id: str, record: dict[str, Any]) -> None:
        self._mem_families[family_id] = dict(record)
        client = self._get_client()
        if client is None:
            return
        try:
            row = {
                "id": family_id,
                "parent_name": record.get("parent_name", ""),
                "family_name": record.get("family_name", ""),
                "city": record.get("city", ""),
                "state": record.get("state", ""),
                "email": record.get("email", ""),
                "living_arrangement": record.get("living_arrangement", "co_located"),
                "is_demo": bool(record.get("is_demo", False)),
                "payload": record,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            client.table("families").upsert(row, on_conflict="id").execute()
            if isinstance(record.get("members"), list):
                self.sync_members_sync(family_id, record["members"])
            if isinstance(record.get("caregivers"), list):
                self.sync_caregivers_sync(family_id, record["caregivers"])
        except Exception as exc:
            logger.warning("Supabase upsert_family failed (%s): %s", type(exc).__name__, exc)

    def sync_members_sync(self, family_id: str, members: list[dict[str, Any]]) -> None:
        self._mem_members[family_id] = [dict(m) for m in members]
        client = self._get_client()
        if client is None:
            return
        try:
            client.table("members").delete().eq("family_id", family_id).execute()
            rows = []
            for idx, m in enumerate(members):
                rows.append(
                    {
                        "id": str(m.get("id") or f"{family_id}_m{idx+1}"),
                        "family_id": family_id,
                        "role": m.get("role", "elder"),
                        "name": m.get("name", ""),
                        "age": int(m.get("age", 0) or 0),
                        "gender": m.get("gender", ""),
                        "city": m.get("city", ""),
                        "state": m.get("state", ""),
                        "allergens": m.get("allergens") or [],
                        "conditions": m.get("conditions") or [],
                        "medications": m.get("medications") or [],
                        "grade": m.get("grade"),
                    }
                )
            if rows:
                client.table("members").upsert(rows, on_conflict="id").execute()
        except Exception as exc:
            logger.warning("Supabase sync_members failed (%s): %s", type(exc).__name__, exc)

    def sync_caregivers_sync(self, family_id: str, caregivers: list[dict[str, Any]]) -> None:
        self._mem_caregivers[family_id] = [dict(c) for c in caregivers]
        client = self._get_client()
        if client is None:
            return
        try:
            client.table("caregivers").delete().eq("family_id", family_id).execute()
            rows = [
                {
                    "family_id": family_id,
                    "name": c.get("name", ""),
                    "role": c.get("role", "Home Attendant"),
                    "phone": c.get("phone", ""),
                }
                for c in caregivers
            ]
            if rows:
                client.table("caregivers").insert(rows).execute()
        except Exception as exc:
            logger.warning("Supabase sync_caregivers failed (%s): %s", type(exc).__name__, exc)

    async def append_alert(self, family_id: str, alert: dict[str, Any]) -> None:
        self._mem_alerts.setdefault(family_id, []).insert(0, dict(alert))
        client = self._get_client()
        if client is None:
            return

        def _call() -> None:
            client.table("alerts").upsert(
                {
                    "id": alert.get("id"),
                    "family_id": family_id,
                    "agent_name": alert.get("agent_name", ""),
                    "severity": str(alert.get("severity", "INFO")),
                    "title": alert.get("title", ""),
                    "detail": alert.get("detail", ""),
                    "payload": alert,
                    "created_at": alert.get("timestamp") or datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="id",
            ).execute()

        try:
            await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Supabase append_alert failed (%s): %s", type(exc).__name__, exc)

    async def append_care_log(self, family_id: str, entry: dict[str, Any]) -> None:
        self._mem_care_logs.setdefault(family_id, []).insert(0, dict(entry))
        client = self._get_client()
        if client is None:
            return

        def _call() -> None:
            client.table("care_logs").insert(
                {
                    "family_id": family_id,
                    "caregiver_name": entry.get("caregiver_name", ""),
                    "task_type": entry.get("task_type", ""),
                    "status": entry.get("status", ""),
                    "detail": entry.get("detail", ""),
                    "payload": entry,
                    "created_at": entry.get("timestamp") or datetime.now(timezone.utc).isoformat(),
                }
            ).execute()

        try:
            await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Supabase append_care_log failed (%s): %s", type(exc).__name__, exc)

    async def save_story(self, family_id: str, story: dict[str, Any]) -> None:
        self._mem_stories.setdefault(family_id, []).insert(0, dict(story))
        client = self._get_client()
        if client is None:
            return

        def _call() -> None:
            client.table("stories").upsert(
                {
                    "id": story.get("id"),
                    "family_id": family_id,
                    "title": story.get("title", ""),
                    "transcript": story.get("narration_text", ""),
                    "audio_url": story.get("recorded_audio_url"),
                    "movie_url": story.get("movie_url"),
                    "payload": story,
                    "created_at": story.get("created_at") or datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="id",
            ).execute()

        try:
            await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Supabase save_story failed (%s): %s", type(exc).__name__, exc)

    # ------------------------------------------------------------------
    # pgvector RAG Documents
    # ------------------------------------------------------------------
    async def upsert_rag_document(
        self,
        doc_id: str,
        family_id: str,
        content: str,
        embedding: Optional[list[float]] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> None:
        self._mem_rag_docs = [d for d in self._mem_rag_docs if d.get("id") != doc_id]
        self._mem_rag_docs.append(
            {
                "id": doc_id,
                "family_id": family_id,
                "content": content,
                "embedding": embedding,
                "metadata": metadata or {},
            }
        )
        client = self._get_client()
        if client is None or not embedding:
            return

        def _call() -> None:
            client.table("rag_documents").upsert(
                {
                    "id": doc_id,
                    "family_id": family_id,
                    "content": content[:8000],
                    "embedding": embedding,
                    "metadata": metadata or {},
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                },
                on_conflict="id",
            ).execute()

        try:
            await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Supabase upsert_rag_document failed (%s): %s", type(exc).__name__, exc)

    async def search_rag_vectors(
        self,
        family_id: str,
        query_embedding: list[float],
        match_count: int = 8,
    ) -> Optional[list[dict[str, Any]]]:
        client = self._get_client()
        if client is None or not query_embedding:
            return None

        def _call() -> list[dict[str, Any]]:
            resp = client.rpc(
                "match_rag_documents",
                {
                    "query_embedding": query_embedding,
                    "filter_family_id": family_id,
                    "match_count": match_count,
                },
            ).execute()
            return list(resp.data or [])

        try:
            return await asyncio.to_thread(_call)
        except Exception as exc:
            logger.warning("Supabase pgvector search failed (%s): %s", type(exc).__name__, exc)
            return None

    # ------------------------------------------------------------------
    # Supabase Storage Buckets (with seamless local cache fallback)
    # ------------------------------------------------------------------
    async def upload_media(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
        bucket: Optional[str] = None,
    ) -> str:
        """
        Upload recorded audio, storybook panels, or MP4 cinema files to Supabase Storage
        when configured, while keeping a local dev copy under STATE_DIR for instant serving.
        Returns either a Supabase public/signed URL or `/api/media/...` local path.
        """
        bucket_name = bucket or (
            settings.supabase_audio_bucket if content_type.startswith("audio/") else settings.supabase_media_bucket
        )
        # Always cache locally so FFmpeg / local streaming stays instant
        local_rel = key.lstrip("/")
        local_path = STATE_DIR / "blobs" / local_rel
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(data)

        client = self._get_client()
        if client is not None:
            def _upload() -> str:
                storage = client.storage.from_(bucket_name)
                storage.upload(
                    path=local_rel,
                    file=data,
                    file_options={"content-type": content_type, "upsert": "true"},
                )
                signed = storage.create_signed_url(local_rel, 86400)
                if isinstance(signed, dict) and signed.get("signedURL"):
                    return str(signed["signedURL"])
                return str(storage.get_public_url(local_rel))

            try:
                return await asyncio.to_thread(_upload)
            except Exception as exc:
                logger.warning("Supabase Storage upload failed (%s): %s", type(exc).__name__, exc)

        return f"/api/media/{local_rel}"


supabase_service = SupabaseStoreService()
