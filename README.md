# Krikbuzz Live

A real-time cricket match centre: a live scoreboard, ball-by-ball feed, AI commentary, over predictions with a leaderboard, fan chat with AI moderation, and "Ask the match".

- **Live app:** <https://krikbuzz-live-web-zyto.onrender.com>
- **API (Swagger docs):** https://krikbuzz-live-vzgw.onrender.com/docs
- The demo match (`demo`) is driven by a ball simulator that never stops (one ball every 2 seconds).
- The API runs on a free Render instance. If nobody has visited for a while, the first request can take up to a minute while it wakes up.

## Accounts

- **Fans:** sign up in the app (`POST /api/auth/signup`).
- **Admin (to try `POST /api/matches/demo/simulate`):** `admin@krikbuzz.test` / `admin123`. The role is stored in the database and checked on the server for every request.

## What is built

| Requirement | Where |
|---|---|
| M1 Auth and roles | `backend/auth.py` (PBKDF2 password hashing, JWT bearer tokens, `fan` / `admin`) |
| M2 Live feed and scoreboard | `backend/simulator.py`, `backend/scoreboard.py`, `backend/db.py` |
| M3 Realtime and reconnect replay | `backend/hub.py`, `/ws` in `backend/main.py` |
| M4 Predictions and leaderboard | `backend/predictions.py` |
| M5 Fan chat, rate limit, AI moderation | `backend/chat.py`, `backend/moderation.py` |
| M6a AI commentary for every ball | `backend/commentary.py` |
| M6b Ask the match | `backend/ask.py` |
| M7 Responsive UI, states, accessibility | `frontend/` (React + Vite) |
| Tests | `backend/tests/` (unit and contract tests) |

## API

| Endpoint | Notes |
|---|---|
| `GET /api/health` | `{"status": "ok"}` |
| `POST /api/auth/signup`, `POST /api/auth/login` | `{token, user}`; send `Authorization: Bearer <token>` afterwards |
| `GET /api/matches` | list of matches (`demo`) |
| `GET /api/matches/:id/balls?since=<seq>` | every ball after `seq`, in order |
| `GET /api/matches/:id/scoreboard` | runs, wickets, overs (legal balls only), run rate, target |
| `WS /ws?matchId=<id>&since=<seq>` | missed balls first (in order), then live balls: `{"type": "ball", "seq": ...}` |
| `POST /api/matches/:id/predictions` | `{innings, over, bucket}`; `201`, `403` locked, `409` duplicate |
| `GET /api/matches/:id/leaderboard` | ranked fans |
| `POST /api/matches/:id/chat`, `GET /api/matches/:id/chat` | `422` abusive, `429` more than 5 messages in 10 s |
| `WS /api/ws/chat?matchId=<id>` | live chat messages |
| `GET /api/matches/:id/commentary?since=<seq>`, `WS /api/ws/commentary` | one commentary line per ball |
| `POST /api/matches/:id/ask` | `{question}` returns `{answer}` |
| `POST /api/matches/:id/simulate?count=10` | admin only: generate balls immediately |

## Run locally

Backend (Python 3.12):

```
cd backend
python -m venv venv
.\venv\Scripts\python -m pip install -r requirements-dev.txt
.\venv\Scripts\python -m uvicorn main:app --reload
```

Frontend:

```
cd frontend
npm install
npm run dev
```

The frontend calls `http://localhost:8000` unless `VITE_API_URL` is set.

### Environment variables (`backend/.env`, never committed)

| Name | Purpose |
|---|---|
| `DATABASE_URL` | Postgres connection string (Supabase session pooler) |
| `JWT_SECRET` | secret used to sign tokens |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | the admin account is created or updated at startup |
| `LLM_API_KEY`, `LLM_URL`, `LLM_MODEL` | any OpenAI-compatible chat endpoint (Gemini is used in production) |
| `LLM_COMMENTARY_RPM` | optional cap on LLM calls per minute for commentary (default 10) |

Without `LLM_API_KEY` everything still works: commentary uses templates, moderation uses the blocklist, and Ask uses keyword matching.

## Tests

```
cd backend
.\venv\Scripts\python -m pytest -q tests\test_unit.py                 # logic only, no server needed
$env:BASE_URL="http://localhost:8000"                                # or the live API URL
.\venv\Scripts\python -m pytest -q tests\test_contract.py            # runs against a live server
```

## Deployment

- API: Render web service (root `backend`, `uvicorn main:app --host 0.0.0.0 --port $PORT`), database on Supabase. UptimeRobot calls `/api/health` every 5 minutes so the free instance does not sleep and the simulator keeps running.
- App: Render static site (root `frontend`, `npm install && npm run build`, publish `dist`).

## Known limitations and next steps

- Only the latest 5,000 balls are kept (free database limit), so a client that is more than about 2.8 hours behind gets only the recent balls.
- The WebSocket hub and the chat rate limiter live in one process. Scaling out needs Redis (see `ARCHITECTURE.md`).
- Next: Redis pub/sub across two instances, AI innings summary, wicket push notifications, offline PWA scorecard.