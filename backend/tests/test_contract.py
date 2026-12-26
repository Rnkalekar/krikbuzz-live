import json
import os
import uuid

import httpx
import pytest
from websockets.sync.client import connect

BASE = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
PASSWORD = "TestPass123"


@pytest.fixture(scope="session")
def client():
    with httpx.Client(base_url=BASE, timeout=60) as c:
        c.get("/api/health")  # wakes a sleeping free server
        yield c


def signup(client):
    email = f"pytest_{uuid.uuid4().hex[:10]}@example.com"
    body = {"email": email, "password": PASSWORD, "name": "Pytest Fan"}
    r = client.post("/api/auth/signup", json=body)
    assert r.status_code == 200
    return body, r.json()["token"]


@pytest.fixture()
def fan(client):
    _, token = signup(client)
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_matches_lists_the_demo_match(client):
    r = client.get("/api/matches")
    assert r.status_code == 200
    assert "demo" in [m["id"] for m in r.json()["matches"]]


def test_unknown_match_is_404(client):
    assert client.get("/api/matches/nope/balls").status_code == 404


def test_balls_since_returns_only_newer_balls_in_order(client):
    last = client.get("/api/matches/demo/scoreboard").json()["last_seq"]
    balls = client.get(f"/api/matches/demo/balls?since={last - 3}").json()["balls"]
    seqs = [b["seq"] for b in balls]
    assert seqs and seqs == sorted(seqs) and min(seqs) > last - 3
    assert all(b["type"] == "ball" for b in balls)


def test_signup_login_and_me(client):
    body, token = signup(client)
    assert client.post("/api/auth/signup", json=body).status_code == 409          # duplicate email
    ok = client.post("/api/auth/login", json={"email": body["email"], "password": PASSWORD})
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "fan"
    bad = client.post("/api/auth/login", json={"email": body["email"], "password": "wrong-password"})
    assert bad.status_code == 401
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == body["email"]
    assert client.get("/api/me").status_code in (401, 403)                         # no token


def test_signup_validation(client):
    assert client.post("/api/auth/signup", json={"email": "nope", "password": PASSWORD, "name": "x"}).status_code == 422
    assert client.post("/api/auth/signup", json={"email": "a@b.co", "password": "123", "name": "x"}).status_code == 422


def test_simulate_is_admin_only(client, fan):
    path = "/api/matches/demo/simulate"
    assert client.post(path).status_code in (401, 403)
    assert client.post(path, headers=fan).status_code == 403


def test_prediction_rules(client, fan):
    path = "/api/matches/demo/predictions"
    assert client.post(path, json={"innings": 1, "over": 3, "bucket": "6-10"}).status_code in (401, 403)
    assert client.post(path, headers=fan, json={"innings": 1, "over": 3, "bucket": "bad"}).status_code == 422
    # over 0 of innings 1 has already started in the current match, so it is locked
    assert client.post(path, headers=fan, json={"innings": 1, "over": 0, "bucket": "6-10"}).status_code == 403

    created = None
    for innings, over in [(2, 19), (2, 18)]:
        r = client.post(path, headers=fan, json={"innings": innings, "over": over, "bucket": "6-10"})
        if r.status_code == 201:
            created = {"innings": innings, "over": over, "bucket": "6-10"}
            break
    if not created:
        pytest.skip("no open over available right now")
    assert client.post(path, headers=fan, json=created).status_code == 409         # one prediction per over

    board = client.get("/api/matches/demo/leaderboard")
    assert board.status_code == 200 and isinstance(board.json()["leaderboard"], list)


def test_chat_accepts_a_normal_message(client, fan):
    r = client.post("/api/matches/demo/chat", headers=fan, json={"text": "pytest: what a shot!"})
    assert r.status_code == 201 and r.json()["text"] == "pytest: what a shot!"
    history = client.get("/api/matches/demo/chat?limit=5")
    assert history.status_code == 200 and history.json()["messages"]


def test_chat_blocks_abuse_and_rate_limits(client, fan):
    path = "/api/matches/demo/chat"
    assert client.post(path, json={"text": "hi"}).status_code in (401, 403)
    codes = [client.post(path, headers=fan, json={"text": "you idiot"}).status_code for _ in range(6)]
    assert codes[:5] == [422] * 5      # abusive messages are blocked
    assert codes[5] == 429             # the 6th message inside 10 seconds is rate limited


def test_ask_answers_from_data_and_refuses_predictions(client):
    r = client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"})
    assert r.status_code == 200 and "top scorer" in r.json()["answer"]
    r = client.post("/api/matches/demo/ask", json={"question": "Who will win?"})
    assert "can't predict" in r.json()["answer"].lower()


def test_commentary_exists_for_recent_balls(client):
    last = client.get("/api/matches/demo/scoreboard").json()["last_seq"]
    items = client.get(f"/api/matches/demo/commentary?since={last - 10}").json()["commentary"]
    assert items and all(i["type"] == "commentary" and i["text"] for i in items)


def test_websocket_replays_missed_balls_in_order(client):
    last = client.get("/api/matches/demo/scoreboard").json()["last_seq"]
    since = max(last - 5, 0)
    url = BASE.replace("http", "ws", 1) + f"/ws?matchId=demo&since={since}"
    seqs = []
    with connect(url, open_timeout=60) as ws:
        for _ in range(5):
            message = json.loads(ws.recv(timeout=15))
            assert message["type"] == "ball"
            seqs.append(message["seq"])
    assert seqs == list(range(since + 1, since + 6))   # every missed ball, in order, no gaps