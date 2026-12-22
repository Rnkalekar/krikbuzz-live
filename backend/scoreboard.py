def innings_score(balls):
    runs = sum(b["runs"] + b["extra"] for b in balls)
    wickets = sum(1 for b in balls if b["wicket"])
    legal = sum(1 for b in balls if b["extra"] == 0)  # wide mojla jaat nahi
    run_rate = round(runs / (legal / 6), 2) if legal else 0.0
    return {"runs": runs, "wickets": wickets,
            "overs": f"{legal // 6}.{legal % 6}", "run_rate": run_rate}


def scoreboard(balls):
    if not balls:
        return {"match_no": None, "innings": [], "target": None, "last_seq": 0}
    match_no = balls[-1]["match_no"]
    current = [b for b in balls if b["match_no"] == match_no]
    innings = []
    for n in (1, 2):
        part = [b for b in current if b["innings"] == n]
        if part:
            innings.append({"innings": n, **innings_score(part)})
    return {
        "match_no": match_no,
        "current_innings": innings[-1]["innings"],
        "innings": innings,
        "target": innings[0]["runs"] + 1 if len(innings) == 2 else None,
        "last_seq": balls[-1]["seq"],
    }