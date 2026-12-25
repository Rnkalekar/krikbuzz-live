import asyncio
import random

import commentary
import hub
from db import init_db, load_balls, save_ball
from predictions import settle

balls = []  # in-memory cache of recent balls
state = {"fast": 0}  # balls the admin asked to generate without delay

OUTCOMES = [0, 1, 2, 3, 4, 6, "W", "WD"]
WEIGHTS = [35, 30, 8, 1, 12, 5, 5, 4]  # relative probability of each outcome


async def run_simulator():
    await asyncio.to_thread(init_db)
    balls.clear()  # a restart must not duplicate balls already in memory
    balls.extend(await asyncio.to_thread(load_balls))
    commentary.backfill(balls)
    seq = balls[-1]["seq"] if balls else 0
    match_no = balls[-1]["match_no"] + 1 if balls else 1
    last_key = None  # (match, innings, over) of the previous ball
    if balls:
        last_key = (balls[-1]["match_no"], balls[-1]["innings"], balls[-1]["over"])

    while True:
        target = None
        for innings in (1, 2):
            score, wickets, legal = 0, 0, 0
            striker, non_striker, next_batter = 1, 2, 3

            while legal < 120 and wickets < 10 and (target is None or score < target):
                result = random.choices(OUTCOMES, WEIGHTS)[0]
                seq += 1
                ball = {
                    "type": "ball", "seq": seq, "match_no": match_no,
                    "innings": innings, "over": legal // 6, "ball": legal % 6 + 1,
                    "batter": f"Player {striker}",
                    "bowler": f"Bowler {legal // 6 % 5 + 1}",
                    "runs": 0, "extra": 0, "wicket": False,
                }

                if result == "WD":
                    ball["extra"] = 1  # a wide is an extra run, not a legal ball
                elif result == "W":
                    ball["wicket"] = True
                    wickets += 1
                    legal += 1
                    striker, next_batter = next_batter, next_batter + 1
                else:
                    ball["runs"] = result
                    legal += 1
                    if result % 2 == 1:
                        striker, non_striker = non_striker, striker

                if result != "WD" and legal % 6 == 0:
                    striker, non_striker = non_striker, striker  # batters swap at the end of an over

                score += ball["runs"] + ball["extra"]

                # 1. Fans get the ball first
                balls.append(ball)
                hub.publish(ball)
                del balls[:-5000]  # keep only the latest 5000 in memory

                # 2. Commentary: instant template line, LLM upgrade in the background
                try:
                    commentary.on_ball(ball)
                except Exception as e:  # a commentary bug must never stop the simulator
                    print("commentary failed:", e)

                # 3. Persist the ball
                try:
                    await asyncio.to_thread(save_ball, ball)
                except Exception as e:  # a DB failure must not stop the simulator
                    print("save_ball failed:", e)

                # 4. A new over has started: score the predictions of the finished overs
                key = (ball["match_no"], ball["innings"], ball["over"])
                if last_key is not None and key != last_key:
                    try:
                        await asyncio.to_thread(settle, key, list(balls))
                    except Exception as e:
                        print("settle failed:", e)
                last_key = key

                if state["fast"] > 0:
                    state["fast"] -= 1
                else:
                    await asyncio.sleep(2)

            target = score + 1
        match_no += 1