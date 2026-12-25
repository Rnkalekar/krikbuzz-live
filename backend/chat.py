import asyncio
import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

import hub
from auth import current_user
from db import run
from moderation import is_abusive

router = APIRouter(prefix="/api")
WINDOW_SECONDS = 10
MAX_MESSAGES = 5
recent = defaultdict(deque)  # user_id -> timestamps of their recent messages (in memory, one instance)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)


def check_rate_limit(user_id):
    now = time.monotonic()
    stamps = recent[user_id]
    while stamps and now - stamps[0] > WINDOW_SECONDS:
        stamps.popleft()
    if len(stamps) >= MAX_MESSAGES:
        wait = int(WINDOW_SECONDS - (now - stamps[0])) + 1
        raise HTTPException(429, "Too many messages, slow down", headers={"Retry-After": str(wait)})
    stamps.append(now)


def to_dict(row):
    return {"type": "chat", "id": row[0], "user_id": row[1], "name": row[2],
            "text": row[3], "created_at": row[4].isoformat()}


def insert_message(match_id, user, text):
    row = run("INSERT INTO chat_messages (match_id, user_id, name, text) VALUES (%s, %s, %s, %s) "
              "RETURNING id, user_id, name, text, created_at",
              (match_id, user["id"], user["name"], text)).fetchone()
    run("DELETE FROM chat_messages WHERE id <= %s", (row[0] - 2000,))  # keep the table small
    return to_dict(row)


@router.post("/matches/{match_id}/chat", status_code=201)
async def post_chat(match_id: str, data: ChatIn, user=Depends(current_user)):
    if match_id != "demo":
        raise HTTPException(404, "Match not found")
    check_rate_limit(user["id"])  # before moderation, so spam cannot burn LLM calls
    text = data.text.strip()
    if not text:
        raise HTTPException(422, "Message is empty")
    blocked, reason = await is_abusive(text)
    if blocked:
        raise HTTPException(422, f"Message blocked: {reason}")
    message = await asyncio.to_thread(insert_message, match_id, user, text)
    hub.chat_hub.publish(message)  # publish from the event loop thread
    return message


@router.get("/matches/{match_id}/chat")
def chat_history(match_id: str, limit: int = 50):
    rows = run("SELECT id, user_id, name, text, created_at FROM chat_messages "
               "WHERE match_id = %s ORDER BY id DESC LIMIT %s",
               (match_id, min(max(limit, 1), 100))).fetchall()
    return {"messages": [to_dict(r) for r in reversed(rows)]}


@router.websocket("/ws/chat")
async def chat_ws(websocket: WebSocket, matchId: str = "demo"):
    if matchId != "demo":
        await websocket.close(code=1008)
        return
    await websocket.accept()
    q = hub.chat_hub.subscribe()
    try:
        while True:
            try:
                message = await asyncio.wait_for(q.get(), timeout=25)
            except asyncio.TimeoutError:
                message = {"type": "ping"}  # lets us notice dead connections
            if message is None:
                break
            await websocket.send_json(message)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.chat_hub.unsubscribe(q)