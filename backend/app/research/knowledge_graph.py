from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class GraphNode:
    id: str
    label: str
    category: str
    confidence: float = 0.9
    x: float = 0.0
    y: float = 0.0


@dataclass
class GraphEdge:
    id: str
    source: str
    target: str
    label: str
    relation_type: Literal["VERIFIED", "HYPOTHESIS"]
    confidence: float
    citation: str = ""


@dataclass
class KnowledgeGraphData:
    nodes: list[dict[str, Any]] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)


class KnowledgeGraphBuilder:
    """Extracts React Flow knowledge graphs distinguishing Verified vs Hypothesis edges."""

    def build_from_findings(
        self,
        topic: str,
        verified_facts: list[dict[str, Any]],
        hypotheses: list[dict[str, Any]],
    ) -> KnowledgeGraphData:
        root_id = "node-root"
        nodes: list[dict[str, Any]] = [
            {
                "id": root_id,
                "position": {"x": 320, "y": 40},
                "data": {"label": topic, "category": "Primary Topic", "confidence": 1.0},
                "type": "default",
            }
        ]
        edges: list[dict[str, Any]] = []

        # Verified facts -> solid cyan edges (#00D9FF)
        for idx, fact in enumerate(verified_facts):
            nid = f"node-v-{idx + 1}"
            nodes.append(
                {
                    "id": nid,
                    "position": {"x": 80 + (idx % 3) * 240, "y": 190 + (idx // 3) * 130},
                    "data": {
                        "label": fact.get("entity", f"Verified Fact {idx + 1}"),
                        "category": fact.get("category", "Verified Source"),
                        "confidence": fact.get("confidence", 0.94),
                        "citation": fact.get("citation", "Direct Source"),
                    },
                }
            )
            edges.append(
                {
                    "id": f"edge-v-{uuid.uuid4().hex[:6]}",
                    "source": root_id,
                    "target": nid,
                    "label": fact.get("relation", "verified_by"),
                    "data": {
                        "relation_type": "VERIFIED",
                        "confidence": fact.get("confidence", 0.94),
                        "citation": fact.get("citation", "Direct Source"),
                    },
                    "animated": False,
                    "style": {"stroke": "#00D9FF", "strokeWidth": 2.2},
                }
            )

        # AI-Generated Hypotheses -> dashed amber edges (#FFB547)
        for idx, hyp in enumerate(hypotheses):
            nid = f"node-h-{idx + 1}"
            nodes.append(
                {
                    "id": nid,
                    "position": {"x": 140 + (idx % 3) * 240, "y": 360 + (idx // 3) * 130},
                    "data": {
                        "label": hyp.get("entity", f"Hypothesis {idx + 1}"),
                        "category": "AI Hypothesis",
                        "confidence": hyp.get("confidence", 0.62),
                        "citation": "Inferred by SYNAPSE Intelligence",
                    },
                }
            )
            source_node = hyp.get("source_node_id") or root_id
            edges.append(
                {
                    "id": f"edge-h-{uuid.uuid4().hex[:6]}",
                    "source": source_node,
                    "target": nid,
                    "label": hyp.get("relation", "hypothesis"),
                    "data": {
                        "relation_type": "HYPOTHESIS",
                        "confidence": hyp.get("confidence", 0.62),
                        "citation": "AI Inference (Unverified)",
                    },
                    "animated": True,
                    "style": {"stroke": "#FFB547", "strokeWidth": 2, "strokeDasharray": "6 4"},
                }
            )

        return KnowledgeGraphData(nodes=nodes, edges=edges)

    def extract_from_text(self, topic: str, text: str, source_citation: str = "Local Corpus") -> KnowledgeGraphData:
        """Heuristic entity/relation extraction plus hypothesis synthesis."""
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 12]
        verified = [
            {
                "entity": s[:48] + ("..." if len(s) > 48 else ""),
                "relation": "documented_fact",
                "confidence": 0.92,
                "citation": source_citation,
                "category": "Evidence",
            }
            for s in sentences[:3]
        ]
        hypotheses = [
            {
                "entity": f"Implication: {topic[:24]} Optimization",
                "relation": "inferred_impact",
                "confidence": 0.61,
            },
            {
                "entity": "Cross-domain correlation candidate",
                "relation": "suggested_link",
                "confidence": 0.54,
            },
        ]
        return self.build_from_findings(topic, verified, hypotheses)


knowledge_graph_builder = KnowledgeGraphBuilder()
