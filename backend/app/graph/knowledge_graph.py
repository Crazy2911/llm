from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import networkx as nx

from app.config import STATE_DIR


NODE_COLORS: dict[str, str] = {
    "Grandparent": "#f59e0b",   # warm amber
    "Child": "#38bdf8",         # sky blue
    "Caregiver": "#10b981",     # emerald
    "Medication": "#a855f7",    # violet
    "Condition": "#fb7185",     # rose
    "MemoryEntity": "#f472b6",  # pink
    "Story": "#facc15",         # gold
    "SpeechSession": "#60a5fa", # blue
    "Scheme": "#34d399",        # teal
    "Environment": "#22d3ee",   # cyan
    "Alert": "#ef4444",         # crimson
    "Document": "#94a3b8",      # slate
}

EDGE_COLORS: dict[str, str] = {
    "SAME_SALT_AS": "#ef4444",
    "CONTRADICTS": "#ef4444",
    "INTERACTS_WITH": "#f97316",
    "REPEATS_VERBATIM": "#f59e0b",
    "TRIGGERED": "#ef4444",
    "EXPOSED_TO": "#f59e0b",
    "ELIGIBLE_FOR": "#10b981",
    "TAKES": "#a855f7",
    "HAS_CONDITION": "#fb7185",
    "CARES_FOR": "#10b981",
    "GRANDCHILD_OF": "#38bdf8",
    "MENTIONS": "#f472b6",
    "TOLD_STORY": "#facc15",
}


class FamilyKnowledgeGraph:
    """Living Family Knowledge Graph backed by NetworkX MultiDiGraph + JSON/DynamoDB persistence."""

    def __init__(self, state_path: Optional[Path] = None) -> None:
        self.graph: nx.MultiDiGraph = nx.MultiDiGraph()
        self.state_path: Path = state_path or (STATE_DIR / "graph.json")
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self._last_updated: str = datetime.now(timezone.utc).isoformat()

    def clear(self) -> None:
        self.graph.clear()
        self._last_updated = datetime.now(timezone.utc).isoformat()

    def upsert_node(
        self,
        node_id: str,
        node_type: str,
        label: str,
        **attrs: Any,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        existing = dict(self.graph.nodes[node_id]) if node_id in self.graph else {}
        data = {
            **existing,
            "id": node_id,
            "type": node_type,
            "label": label,
            "color": attrs.pop("color", NODE_COLORS.get(node_type, "#cbd5e1")),
            "updated_at": now,
            **attrs,
        }
        self.graph.add_node(node_id, **data)
        self._last_updated = now
        return data

    def add_edge(
        self,
        source: str,
        target: str,
        relation: str,
        **attrs: Any,
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        # Avoid exact duplicate (source, target, relation) edges; update instead
        if self.graph.has_edge(source, target):
            for key, edata in self.graph[source][target].items():
                if edata.get("relation") == relation:
                    edata.update(
                        {
                            "updated_at": now,
                            "color": attrs.get("color", EDGE_COLORS.get(relation, "#475569")),
                            **attrs,
                        }
                    )
                    self._last_updated = now
                    return dict(edata)

        edge_data = {
            "source": source,
            "target": target,
            "relation": relation,
            "color": attrs.pop("color", EDGE_COLORS.get(relation, "#475569")),
            "critical": relation in ("SAME_SALT_AS", "CONTRADICTS", "TRIGGERED"),
            "updated_at": now,
            **attrs,
        }
        self.graph.add_edge(source, target, **edge_data)
        self._last_updated = now
        return edge_data

    def get_node(self, node_id: str) -> Optional[dict[str, Any]]:
        if node_id not in self.graph:
            return None
        return dict(self.graph.nodes[node_id])

    def get_nodes_by_type(self, node_type: str) -> list[dict[str, Any]]:
        return [
            dict(data)
            for _, data in self.graph.nodes(data=True)
            if data.get("type") == node_type
        ]

    def get_edges_by_relation(self, relation: str) -> list[dict[str, Any]]:
        res: list[dict[str, Any]] = []
        for u, v, data in self.graph.edges(data=True):
            if data.get("relation") == relation:
                res.append({"source": u, "target": v, **data})
        return res

    def get_medications(self, person_id: str = "grandparent_savitri") -> list[dict[str, Any]]:
        meds: list[dict[str, Any]] = []
        if person_id not in self.graph:
            return meds
        for _, target, data in self.graph.out_edges(person_id, data=True):
            if data.get("relation") == "TAKES" and target in self.graph:
                meds.append(dict(self.graph.nodes[target]))
        return meds

    def get_conditions(self, person_id: str = "grandparent_savitri") -> list[dict[str, Any]]:
        conds: list[dict[str, Any]] = []
        if person_id not in self.graph:
            return conds
        for _, target, data in self.graph.out_edges(person_id, data=True):
            if data.get("relation") == "HAS_CONDITION" and target in self.graph:
                conds.append(dict(self.graph.nodes[target]))
        return conds

    def to_force_graph(self) -> dict[str, Any]:
        nodes = []
        for nid, data in self.graph.nodes(data=True):
            clean = {k: v for k, v in data.items() if not str(k).startswith("_")}
            nodes.append({"id": nid, **clean})
        links = []
        for idx, (u, v, data) in enumerate(self.graph.edges(data=True)):
            links.append(
                {
                    "id": f"edge_{idx}_{u}_{v}_{data.get('relation', 'REL')}",
                    **data,
                    "source": u,
                    "target": v,
                }
            )
        return {
            "nodes": nodes,
            "links": links,
            "stats": {
                "node_count": len(nodes),
                "edge_count": len(links),
                "critical_edges": sum(1 for l in links if l.get("critical")),
                "last_updated": self._last_updated,
            },
        }

    def save_local(self) -> None:
        payload = self.to_force_graph()
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def load_local(self) -> bool:
        if not self.state_path.exists():
            return False
        try:
            payload = json.loads(self.state_path.read_text(encoding="utf-8"))
            self.graph.clear()
            for n in payload.get("nodes", []):
                nid = n["id"]
                self.graph.add_node(nid, **n)
            for l in payload.get("links", []):
                self.graph.add_edge(l["source"], l["target"], **l)
            self._last_updated = payload.get("stats", {}).get(
                "last_updated", datetime.now(timezone.utc).isoformat()
            )
            return True
        except Exception:
            return False
