from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Configure isolated test environment before importing app modules
TEST_DB = (ROOT / ".pytest_synapse.db").as_posix()
os.environ["SYNAPSE_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB}"
os.environ["SYNC_DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-at-least-32-bytes-long"
os.environ["FERNET_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
os.environ["LOCAL_AGENT_TOKEN"] = "test-local-agent-token"
os.environ["BOOTSTRAP_ADMIN_USERNAME"] = "operator"
os.environ["BOOTSTRAP_ADMIN_PASSWORD"] = "test-operator-pass"

from backend.app.agents.orchestrator import AGENTS, orchestrator  # noqa: E402
from backend.app.core.config import reset_settings_cache  # noqa: E402
from backend.app.core.permissions import PermissionScope, permission_engine  # noqa: E402
from backend.app.database.repositories import SynapseRepository  # noqa: E402
from backend.app.database.session import get_session_factory, init_db, reset_db_engine  # noqa: E402
from backend.app.main import create_app  # noqa: E402


@pytest_asyncio.fixture(scope="function")
async def test_app():
    reset_settings_cache()
    await reset_db_engine()
    if Path(TEST_DB).exists():
        Path(TEST_DB).unlink()

    permission_engine.clear_halt()
    await init_db()
    orchestrator.ensure_bootstrapped()

    factory = get_session_factory()
    async with factory() as session:
        repo = SynapseRepository(session)
        await repo.ensure_bootstrap_user(
            username="operator",
            email="operator@synapse.local",
            password="test-operator-pass",
        )
        for ag in AGENTS.values():
            await ag.set_state("IDLE", None, session=session)

    # Restore finance_agent strictly read-only boundary before each test
    permission_engine.update_agent_scopes("finance_agent", {PermissionScope.READ}, read_only=True)
    AGENTS["finance_agent"].read_only = True
    AGENTS["finance_agent"].allowed_scopes = {PermissionScope.READ}

    app = create_app()
    yield app

    await reset_db_engine()
    if Path(TEST_DB).exists():
        Path(TEST_DB).unlink()


@pytest_asyncio.fixture
async def client(test_app):
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    resp = await client.post("/api/auth/login", json={"username": "operator", "password": "test-operator-pass"})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
