import asyncio
import random

balls = []  # sadhya memory madhe, udya database

OUTCOMES = [0, 1, 2, 3, 4, 6, "W", "WD"]
WEIGHTS = [35, 30, 8, 1, 12, 5, 5, 4]  # konta result kiti vela yeil


async def run_simulator():
    seq = 0
    match_no = 1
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
                await asyncio.sleep(2)

            target = score + 1
        match_no += 1