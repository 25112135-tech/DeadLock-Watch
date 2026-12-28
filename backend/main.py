from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.demo_runner import LiveDemoManager
from core.banker import Banker
from core.cmh import run_cmh_and
from monitor.pg_watcher import inspect_postgres
from monitor.static_analyzer import analyze_source

app = FastAPI(title="DeadlockWatch API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

demo_manager = LiveDemoManager()


class StaticAnalyzeReq(BaseModel):
    source: str = Field(..., min_length=1)


class BankerReq(BaseModel):
    available: list[int]
    max_need: list[list[int]]
    allocation: list[list[int]]
    pid: int
    request: list[int]


class CMHReq(BaseModel):
    wait_for: dict[int, list[int]]
    site_of: dict[int, int]
    initiator: int


class PGInspectReq(BaseModel):
    dsn: str = Field(..., min_length=5)


def _serialize_live_state() -> dict[str, Any]:
    rep = demo_manager.get_report()
    return {
        "scenario": demo_manager.active_scenario,
        "has_deadlock": rep.has_deadlock,
        "nodes": rep.nodes,
        "edges": [
            {"source": u, "target": v, "lock": lock_name}
            for u, v, lock_name in rep.edges
        ],
        "cycle": rep.cycle or [],
        "sccs": rep.sccs,
        "victim": asdict(rep.victim),
        "stack_traces": {str(k): v for k, v in rep.stack_traces.items()},
    }

@app.get("/")
def root() -> dict[str, str]:
    return {
        "message": "DeadlockWatch API is running",
        "docs": "/docs",
        "health": "/api/health",
    }

@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/wfg/snapshot")
def wfg_snapshot() -> dict[str, Any]:
    return _serialize_live_state()


@app.post("/api/demo/start/{scenario}")
def start_demo(scenario: str, duration: float = 8.0) -> dict[str, Any]:
    if not (0.1 <= duration <= 60.0):
        raise HTTPException(status_code=400, detail="duration phải nằm trong [0.1, 60.0]")
    try:
        started = demo_manager.start_scenario(scenario, duration=duration)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"started": started, "duration": duration}


@app.post("/api/demo/reset")
def reset_demo() -> dict[str, str]:
    demo_manager.reset()
    return {"status": "reset"}


@app.post("/api/static-analyze")
def static_analyze(payload: StaticAnalyzeReq) -> dict[str, Any]:
    try:
        res = analyze_source(payload.source)
    except SyntaxError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Lỗi cú pháp Python tại dòng {exc.lineno}: {exc.msg}",
        ) from exc
    return {
        "has_risk": res.has_risk,
        "locks": res.locks,
        "edges": [asdict(e) for e in res.edges],
        "cycles": res.cycles,
    }


@app.post("/api/banker/request")
def banker_request(payload: BankerReq) -> dict[str, Any]:
    try:
        banker = Banker(payload.available, payload.max_need, payload.allocation)
        init_safe, init_seq = banker.is_safe()
        granted, status, seq = banker.request(payload.pid, payload.request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "initial_safe": init_safe,
        "initial_safe_sequence": init_seq,
        "granted": granted,
        "status": status,
        "safe_sequence": seq,
        "resulting_available": banker.available,
    }


@app.post("/api/cmh/simulate")
async def cmh_simulate(payload: CMHReq) -> dict[str, Any]:
    if payload.initiator not in payload.site_of:
        raise HTTPException(status_code=400, detail="initiator phải nằm trong site_of")
    for src, targets in payload.wait_for.items():
        if src not in payload.site_of:
            raise HTTPException(status_code=400, detail=f"Tiến trình {src} chưa có trong site_of")
        for dst in targets:
            if dst not in payload.site_of:
                raise HTTPException(status_code=400, detail=f"Tiến trình {dst} chưa có trong site_of")

    res = await run_cmh_and(payload.wait_for, payload.site_of, payload.initiator)
    return {
        "deadlock_detected": res.deadlock_detected,
        "initiator": res.initiator,
        "probes_count": len(res.probes_log),
        "probes": [asdict(p) for p in res.probes_log],
    }


@app.post("/api/pg/inspect")
def pg_inspect(payload: PGInspectReq) -> dict[str, Any]:
    try:
        rep = inspect_postgres(payload.dsn)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Không thể truy vấn PostgreSQL: {exc}") from exc
    return {
        "has_deadlock": rep.has_deadlock,
        "edges": [{"source": u, "target": v, "resource": r} for u, v, r in rep.edges],
        "cycle": rep.cycle or [],
        "sccs": rep.sccs,
        "victim": asdict(rep.victim),
        "queries": {str(k): v for k, v in rep.queries.items()},
    }


@app.websocket("/ws/wfg")
async def ws_wfg(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(_serialize_live_state())
            await asyncio.sleep(0.15)
    except WebSocketDisconnect:
        return