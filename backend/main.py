import asyncio
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
import simulator
from auth import require_admin

from simulator import balls, run_simulator
from auth import router as auth_router
from scoreboard import scoreboard


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(run_simulator())  # server sobat simulator chalu
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)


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