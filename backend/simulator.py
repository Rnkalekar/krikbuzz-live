import asyncio
import random
from db import init_db, load_balls, save_ball
import hub
from predictions import settle
import commentary

balls = []  # in-memory cache of recent balls
state = {"fast": 0}  # balls the admin asked to generate without delay

OUTCOMES = [0, 1, 2, 3, 4, 6, "W", "WD"]
WEIGHTS = [35, 30, 8, 1, 12, 5, 5, 4]  # relative probability of each outcome


async def run_simulator():
    await asyncio.to_thread(init_db)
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
                    ball["extra"] = 1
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
                    striker, non_striker = non_striker, striker

                score += ball["runs"] + ball["extra"]
                balls.append(ball)
                hub.publish(ball)          # push to connected fans first
                commentary.on_ball(ball)   # instant template line, LLM upgrade in the background
                del balls[:-5000]          # keep only the latest 5000 in memory
                try:
                    await asyncio.to_thread(save_ball, ball)
                except Exception as e:     # a DB failure must not stop the simulator
                    print("save_ball failed:", e)
                    key = (ball["match_no"], ball["innings"], ball["over"])
                if last_key is not None and key != last_key:  # a new over has started
                    try:
                        await asyncio.to_thread(settle, key, list(balls))
                    except Exception as e:  # scoring problems must not stop the simulator
                        print("settle failed:", e)
                last_key = key
                if state["fast"] > 0:
                    state["fast"] -= 1
                else:
                    await asyncio.sleep(2)

            target = score + 1
        match_no += 1