from __future__ import annotations

import asyncio
import contextlib
import os
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv

load_dotenv()

import httpx
from fastapi import Depends, FastAPI, File, UploadFile
from pydantic import BaseModel

from local_agent.application_manager import application_manager
from local_agent.command_runner import command_runner
from local_agent.file_manager import file_manager
from local_agent.permission_client import verify_agent_token
from local_agent.system_monitor import system_monitor
from local_agent.voice_pipeline import voice_pipeline


class FileSearchBody(BaseModel):
    query: str = ""
    directory: str | None = None
    limit: int = 30


class OrganizeBody(BaseModel):
    directory: str
    approved: bool = False


class LaunchAppBody(BaseModel):
    target: str
    workspace_path: str | None = None


class CommandBody(BaseModel):
    command: str
    approved: bool = False
    allow_medium_auto: bool = False


class VoiceSpeakBody(BaseModel):
    text: str
    speed: float = 1.0


async def _telemetry_push_loop() -> None:
    backend_url = os.getenv("SYNAPSE_BACKEND_URL", "http://127.0.0.1:8000")
    token = os.getenv("LOCAL_AGENT_TOKEN") or os.getenv("SYNAPSE_EPHEMERAL_AGENT_TOKEN", "")
    while True:
        try:
            snap = system_monitor.snapshot()
            snap["watchdog_events"] = file_manager.recent_watchdog_events()
            async with httpx.AsyncClient(timeout=2.0) as client:
                await client.post(
                    f"{backend_url}/api/system/agent-telemetry",
                    json=snap,
                    headers={"X-Synapse-Agent-Token": token},
                )
        except Exception:
            pass
        await asyncio.sleep(3.0)


@asynccontextmanager
async def lifespan(app: FastAPI) -> Any:
    watchdog_paths = [p.strip() for p in os.getenv("WATCHDOG_PATHS", "").split(",") if p.strip()]
    file_manager.start_watchdog(watchdog_paths or None)
    task = asyncio.create_task(_telemetry_push_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        file_manager.stop_watchdog()


app = FastAPI(title="SYNAPSE Windows Local Agent", version="1.0.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "OPERATIONAL", "service": "synapse_local_agent", "voice": voice_pipeline.status().__dict__}


@app.get("/metrics", dependencies=[Depends(verify_agent_token)])
async def metrics() -> dict[str, Any]:
    snap = system_monitor.snapshot()
    snap["watchdog_events"] = file_manager.recent_watchdog_events()
    return snap


@app.post("/files/search", dependencies=[Depends(verify_agent_token)])
async def search_files(body: FileSearchBody) -> dict[str, Any]:
    results = file_manager.search(query=body.query, directory=body.directory, limit=body.limit)
    return {"files": results, "count": len(results)}


@app.post("/files/extract", dependencies=[Depends(verify_agent_token)])
async def extract_file(path: str) -> dict[str, Any]:
    return file_manager.extract_text(path)


@app.post("/files/duplicates", dependencies=[Depends(verify_agent_token)])
async def duplicate_files(directory: str) -> dict[str, Any]:
    return {"duplicates": file_manager.find_duplicates(directory)}


@app.post("/files/organize", dependencies=[Depends(verify_agent_token)])
async def organize_files(body: OrganizeBody) -> dict[str, Any]:
    return file_manager.organize_directory(body.directory, approved=body.approved)


@app.get("/apps/running", dependencies=[Depends(verify_agent_token)])
async def running_apps() -> dict[str, Any]:
    return {"apps": application_manager.list_running_apps()}


@app.post("/apps/launch", dependencies=[Depends(verify_agent_token)])
async def launch_app(body: LaunchAppBody) -> dict[str, Any]:
    return application_manager.launch(body.target, body.workspace_path)


@app.post("/commands/classify", dependencies=[Depends(verify_agent_token)])
async def classify_command(body: CommandBody) -> dict[str, Any]:
    c = command_runner.classify(body.command)
    return {"tier": c.tier.value, "reason": c.reason, "requires_human_approval": c.requires_human_approval}


@app.post("/commands/run", dependencies=[Depends(verify_agent_token)])
async def run_command(body: CommandBody) -> dict[str, Any]:
    return command_runner.execute(body.command, approved=body.approved, allow_medium_auto=body.allow_medium_auto)


@app.get("/voice/status", dependencies=[Depends(verify_agent_token)])
async def voice_status() -> dict[str, Any]:
    return voice_pipeline.status().__dict__


@app.post("/voice/transcribe", dependencies=[Depends(verify_agent_token)])
async def voice_transcribe(file: UploadFile = File(...)) -> dict[str, Any]:
    data = await file.read()
    return voice_pipeline.transcribe_wav(data)


@app.post("/voice/synthesize", dependencies=[Depends(verify_agent_token)])
async def voice_synthesize(body: VoiceSpeakBody) -> dict[str, Any]:
    return voice_pipeline.synthesize_speech(body.text, speed=body.speed)


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("LOCAL_AGENT_HOST", "127.0.0.1")
    port = int(os.getenv("LOCAL_AGENT_PORT", "8765"))
    uvicorn.run(app, host=host, port=port)
