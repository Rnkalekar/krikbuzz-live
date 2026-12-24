from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import current_user
from db import run

router = APIRouter(prefix="/api")
BUCKETS = ["0-5", "6-10", "11+"]


class PredictionIn(BaseModel):
    innings: int = Field(ge=1, le=2)
    over: int = Field(ge=0, le=19)
    bucket: Literal["0-5", "6-10", "11+"]


def bucket_index(runs):
    return 0 if runs <= 5 else 1 if runs <= 10 else 2


def points_for(predicted, actual_index):
    diff = abs(BUCKETS.index(predicted) - actual_index)
    return 10 if diff == 0 else 3 if diff == 1 else 0  # exact bucket = 10, neighbouring bucket = 3


def settle(current_key, snapshot):
    """Score every open prediction for an over that started before current_key."""
    rows = run("SELECT id, match_no, innings, over_no, bucket FROM predictions "
               "WHERE points IS NULL AND (match_no, innings, over_no) < (%s, %s, %s)",
               current_key).fetchall()
    for pid, match_no, innings, over_no, bucket in rows:
        over_balls = [b for b in snapshot
                      if (b["match_no"], b["innings"], b["over"]) == (match_no, innings, over_no)]
        runs = sum(b["runs"] + b["extra"] for b in over_balls)  # wides count as runs
        points = points_for(bucket, bucket_index(runs)) if over_balls else 0  # over never happened
        run("UPDATE predictions SET points = %s WHERE id = %s", (points, pid))


@router.post("/matches/{match_id}/predictions", status_code=201)
def predict(match_id: str, data: PredictionIn, user=Depends(current_user)):
    import simulator  # imported here to avoid a circular import

    if match_id != "demo":
        raise HTTPException(404, "Match not found")
    latest = simulator.balls[-1] if simulator.balls else None
    current = (latest["match_no"], latest["innings"], latest["over"]) if latest else (1, 0, -1)
    target = (current[0], data.innings, data.over)
    if target <= current:  # that over has already started, so it is locked
        raise HTTPException(403, "Predictions for this over are locked")
    try:
        row = run("INSERT INTO predictions (user_id, match_no, innings, over_no, bucket) "
                  "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                  (user["id"], target[0], data.innings, data.over, data.bucket)).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "You already predicted this over")
    return {"id": row[0], "match_no": target[0], "innings": data.innings,
            "over": data.over, "bucket": data.bucket}


@router.get("/matches/{match_id}/leaderboard")
def leaderboard(match_id: str):
    if match_id != "demo":
        raise HTTPException(404, "Match not found")
    rows = run("""SELECT u.id, u.name, COALESCE(SUM(p.points), 0) AS points, COUNT(p.id)
                  FROM predictions p JOIN users u ON u.id = p.user_id
                  GROUP BY u.id, u.name ORDER BY points DESC, u.name LIMIT 50""").fetchall()
    return {"leaderboard": [{"rank": i + 1, "user_id": r[0], "name": r[1],
                             "points": int(r[2]), "predictions": r[3]}
                            for i, r in enumerate(rows)]}