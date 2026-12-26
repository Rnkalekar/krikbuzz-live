import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
import simulator
from auth import require_admin

from simulator import balls, run_simulator
from auth import router as auth_router
from scoreboard import scoreboard
from fastapi import WebSocket, WebSocketDisconnect
import hub
from fastapi.middleware.cors import CORSMiddleware
from predictions import router as predictions_router
from chat import router as chat_router

import commentary
import traceback

from auth import require_admin, seed_admin, router as auth_router
from db import init_db
from ask import router as ask_router

@asynccontextmanager
async def lifespan(app):
    try:
        await asyncio.to_thread(init_db)
        await asyncio.to_thread(seed_admin)  # make sure the admin account exists
    except Exception as e:  # the app should still start if the DB is briefly unreachable
        print("startup DB setup failed:", e)
    tasks = [asyncio.create_task(supervise("simulator", run_simulator)),
             asyncio.create_task(supervise("commentary worker", commentary.worker))]
    yield
    for t in tasks:
        t.cancel()

async def supervise(name, factory):
    """Run a background coroutine forever; log the error and restart it if it crashes."""
    while True:
        try:
            await factory()
        except asyncio.CancelledError:
            raise
        except Exception:
            print(f"{name} crashed:")
            traceback.print_exc()
            await asyncio.sleep(2)

app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(commentary.router)
app.include_router(ask_router)
app.include_router(predictions_router)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/matches")
def matches():
    return {"matches": [{"id": "demo", "name": "India vs Australia", "status": "live"}]}


@app.get("/api/matches/{match_id}/balls")
def get_balls(match_id: str, since: int = 0):
    if match_id != "demo":
        raise HTTPException(404, "Match not found")
    return {"balls": [b for b in balls if b["seq"] > since]}

@app.get("/api/matches/{match_id}/scoreboard")
def get_scoreboard(match_id: str):
    if match_id != "demo":
        raise HTTPException(404, "Match not found")
    return scoreboard(balls)

@app.post("/api/matches/{match_id}/simulate")
def simulate(match_id: str, count: int = 10, admin=Depends(require_admin)):
    if match_id != "demo":
        raise HTTPException(404, "Match not found")
    simulator.state["fast"] += min(max(count, 1), 60)
    return {"queued": min(max(count, 1), 60)}

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket, matchId: str = "demo", since: int = 0):
    if matchId != "demo":
        await websocket.close(code=1008)
        return
    await websocket.accept()
    q = hub.subscribe()                                  # 1. start listening for live balls first
    missed = [b for b in balls if b["seq"] > since]      # 2. then collect the balls the client missed
    try:
        last = since
        for b in missed:                                 # 3. send missed balls in order
            await websocket.send_json(b)
            last = b["seq"]
        while True:                                      # 4. then stream live balls
            b = await q.get()
            if b is None:
                break
            if b["seq"] <= last:                         # skip duplicates
                continue
            await websocket.send_json(b)
            last = b["seq"]
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.unsubscribe(q)