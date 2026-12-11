from __future__ import annotations

import pytest
from httpx import AsyncClient

from backend.app.documents.comparator import document_comparator
from backend.app.documents.parser import document_parser
from backend.app.research.knowledge_graph import knowledge_graph_builder
from plugins.registry import plugin_registry


@pytest.mark.asyncio
async def test_memory_crud_and_unapproved_block(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    # Must block silent persistence without user approval
    denied = await client.post(
        "/api/memory",
        json={"layer": "long_term", "category": "preferences", "title": "Secret", "content": "Unapproved", "approved_by_user": False},
        headers=auth_headers,
    )
    assert denied.status_code == 403

    created = await client.post(
        "/api/memory",
        json={"layer": "long_term", "category": "projects", "title": "SYNAPSE Launch", "content": "Deploy hybrid HUD v1.0", "retention_days": 30, "approved_by_user": True},
        headers=auth_headers,
    )
    assert created.status_code == 200
    mem_id = created.json()["id"]

    listed = await client.get("/api/memory?q=SYNAPSE", headers=auth_headers)
    assert listed.status_code == 200
    assert any(r["id"] == mem_id for r in listed.json()["records"])

    deleted = await client.delete(f"/api/memory/{mem_id}", headers=auth_headers)
    assert deleted.status_code == 200


def test_document_parser_comparator_and_knowledge_graph() -> None:
    doc_a = document_parser.parse_bytes("plan_v1.txt", b"Budget: $1000\nTarget Launch: Dec 2026\nOwner: Alice")
    doc_b = document_parser.parse_bytes("plan_v2.txt", b"Budget: $1500\nTarget Launch: Dec 2026\nRegion: Global")
    diff = document_comparator.compare(doc_a, doc_b)
    assert len(diff.contradictions) == 1
    assert diff.contradictions[0]["topic"] == "budget"
    assert len(diff.additions) >= 1
    assert len(diff.removals) >= 1

    kg = knowledge_graph_builder.extract_from_text("SYNAPSE Architecture", "SYNAPSE integrates FastAPI. It uses LangGraph.", "spec.md")
    rel_types = {e["data"]["relation_type"] for e in kg.edges}
    assert "VERIFIED" in rel_types
    assert "HYPOTHESIS" in rel_types


@pytest.mark.asyncio
async def test_integrations_and_automations_lifecycle(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    # All 10 built-in plugins registered and gracefully report DISCONNECTED/NEEDS_AUTH
    assert len(plugin_registry.plugin_ids()) >= 10
    ints = await client.get("/api/integrations", headers=auth_headers)
    assert ints.status_code == 200
    assert ints.json()["count"] >= 10

    conn = await client.post(
        "/api/integrations/connect",
        json={"provider": "github", "access_token": "ghp_test_token_99999", "account_label": "test-dev"},
        headers=auth_headers,
    )
    assert conn.status_code == 200
    assert conn.json()["status"] == "CONNECTED"

    disc = await client.delete("/api/integrations/github", headers=auth_headers)
    assert disc.status_code == 200

    # Natural-language automation creation and execution
    wf = await client.post(
        "/api/automations",
        json={"name": "Daily System Check", "natural_language_spec": "Every morning run system diagnostics"},
        headers=auth_headers,
    )
    assert wf.status_code == 200
    wf_id = wf.json()["id"]

    run_res = await client.post(f"/api/automations/{wf_id}/run", headers=auth_headers)
    assert run_res.status_code == 200
    assert run_res.json()["status"] == "SUCCESS"
