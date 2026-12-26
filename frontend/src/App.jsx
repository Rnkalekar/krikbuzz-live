import { useEffect, useRef, useState } from "react";
import { WS, connectSocket, request } from "./api";
import { useLiveMatch } from "./useLiveMatch";
import "./App.css";

const STATUS_TEXT = { connecting: "Connecting…", live: "Live", reconnecting: "Reconnecting…" };

function loadSession() {
  try { return JSON.parse(localStorage.getItem("session")) || null; } catch { return null; }
}
function saveSession(session) {
  try {
    if (session) localStorage.setItem("session", JSON.stringify(session));
    else localStorage.removeItem("session");
  } catch { /* storage may be blocked; the app still works for this visit */ }
}

function Panel({ title, children, className = "" }) {
  const id = "h-" + title.toLowerCase().replace(/\W+/g, "-");
  return (
    <section className={`panel ${className}`} aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  );
}

function Notice({ notice }) {
  if (!notice) return null;
  return (
    <p className={notice.ok ? "notice ok" : "notice error"} role={notice.ok ? "status" : "alert"}>
      {notice.text}
    </p>
  );
}

function AuthForm({ onLogin }) {
  const [mode, setMode] = useState("login");
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = mode === "signup" ? form : { email: form.email, password: form.password };
      const res = await request(`/api/auth/${mode}`, { method: "POST", body });
      onLogin({ token: res.token, user: res.user });
    } catch (err) {
      setError(err.status === 401 ? "Wrong email or password."
        : err.status === 409 ? "That email is already registered. Try logging in."
        : err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel title={mode === "login" ? "Log in to play" : "Create an account"} className="span-2">
      <form onSubmit={submit} className="form">
        {mode === "signup" && (
          <label>Name
            <input value={form.name} onChange={set("name")} required autoComplete="name" />
          </label>
        )}
        <label>Email
          <input type="email" value={form.email} onChange={set("email")} required autoComplete="email" />
        </label>
        <label>Password (min 6 characters)
          <input type="password" value={form.password} onChange={set("password")} required minLength={6}
                 autoComplete={mode === "login" ? "current-password" : "new-password"} />
        </label>
        <Notice notice={error ? { ok: false, text: error } : null} />
        <div className="row">
          <button type="submit" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Log in" : "Sign up"}</button>
          <button type="button" className="link" onClick={() => { setMode(mode === "login" ? "signup" : "login"); setError(""); }}>
            {mode === "login" ? "New here? Sign up" : "Have an account? Log in"}
          </button>
        </div>
      </form>
    </Panel>
  );
}

function Scoreboard({ board, error }) {
  if (!board) {
    return (
      <Panel title="Scoreboard" className="span-2">
        {error
          ? <Notice notice={{ ok: false, text: error }} />
          : <p className="muted">Loading the match… the free server can take up to a minute to wake up.</p>}
      </Panel>
    );
  }
  if (board.innings.length === 0) {
    return <Panel title="Scoreboard" className="span-2"><p className="muted">No balls bowled yet.</p></Panel>;
  }
  const current = board.innings[board.innings.length - 1];
  const first = board.innings[0];
  return (
    <Panel title="Scoreboard" className="span-2">
      <p className="score" aria-label={`${current.runs} runs for ${current.wickets} wickets`}>
        {current.runs}/{current.wickets}
      </p>
      <p>{current.overs} overs · run rate {current.run_rate} · innings {current.innings}</p>
      {board.target && <p className="target">Target {board.target} (innings 1: {first.runs}/{first.wickets})</p>}
      {error && <Notice notice={{ ok: false, text: `Could not refresh the score: ${error}` }} />}
    </Panel>
  );
}

function ballLabel(b) {
  return b.wicket ? "W" : b.extra ? "Wd" : String(b.runs);
}
function ballClass(b) {
  return b.wicket ? "wicket" : b.extra ? "wide" : b.runs === 6 ? "six" : b.runs === 4 ? "four" : "";
}

function Feed({ balls, commentary }) {
  const items = [...balls].reverse().slice(0, 30);
  return (
    <Panel title="Ball by ball">
      {items.length === 0 ? (
        <p className="muted">Waiting for the next ball…</p>
      ) : (
        <ol className="feed" aria-live="off">
          {items.map((b) => (
            <li key={b.seq}>
              <span className={`chip ${ballClass(b)}`} aria-label={b.wicket ? "wicket" : b.extra ? "wide" : `${b.runs} runs`}>
                {ballLabel(b)}
              </span>
              <span className="where">{b.over}.{b.ball}</span>
              <span>
                {commentary[b.seq] ? commentary[b.seq].text : `${b.batter} vs ${b.bowler}`}
                {commentary[b.seq] && commentary[b.seq].source === "llm" && <span className="ai" title="AI commentary"> ✦</span>}
              </span>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}

const PREDICTION_ERRORS = {
  401: "Please log in again.",
  403: "That over has already started. Pick a later over.",
  409: "You already predicted that over.",
};

function Predictions({ session, balls, onPredicted }) {
  const last = balls[balls.length - 1];
  const defaultInnings = last ? last.innings : 1;
  const defaultOver = last ? Math.min(last.over + 2, 19) : 1; // +2: the next over may start before you submit
  const [form, setForm] = useState({ innings: "", over: "", bucket: "6-10" });
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const innings = form.innings === "" ? defaultInnings : Number(form.innings);
  const over = form.over === "" ? defaultOver : Number(form.over);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      await request("/api/matches/demo/predictions", {
        method: "POST", token: session.token, body: { innings, over, bucket: form.bucket },
      });
      setNotice({ ok: true, text: `Saved: innings ${innings}, over ${over}, ${form.bucket} runs. Points arrive after the over.` });
      onPredicted();
    } catch (err) {
      setNotice({ ok: false, text: PREDICTION_ERRORS[err.status] || err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel title="Predict an over">
      {!session ? (
        <p className="muted">Log in to make predictions.</p>
      ) : (
        <form onSubmit={submit} className="form">
          <p className="muted">
            Exact bucket scores 10, the neighbouring bucket 3. {last ? `The match is at over ${last.over} now.` : ""}
          </p>
          <label>Innings
            <select value={form.innings} onChange={(e) => setForm({ ...form, innings: e.target.value })}>
              <option value="">Current ({defaultInnings})</option>
              <option value="1">1</option>
              <option value="2">2</option>
            </select>
          </label>
          <label>Over (0 to 19)
            <input type="number" min="0" max="19" placeholder={String(defaultOver)} value={form.over}
                   onChange={(e) => setForm({ ...form, over: e.target.value })} />
          </label>
          <label>Runs in that over
            <select value={form.bucket} onChange={(e) => setForm({ ...form, bucket: e.target.value })}>
              <option value="0-5">0-5</option>
              <option value="6-10">6-10</option>
              <option value="11+">11+</option>
            </select>
          </label>
          <button type="submit" disabled={busy}>{busy ? "Saving…" : "Lock in prediction"}</button>
          <Notice notice={notice} />
        </form>
      )}
    </Panel>
  );
}

function Leaderboard({ refreshKey }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const d = await request("/api/matches/demo/leaderboard");
        if (active) { setRows(d.leaderboard); setError(""); }
      } catch (e) {
        if (active) setError(e.message);
      }
    };
    load();
    const timer = setInterval(load, 10000);
    return () => { active = false; clearInterval(timer); };
  }, [refreshKey]);

  return (
    <Panel title="Leaderboard">
      {error && <Notice notice={{ ok: false, text: error }} />}
      {!rows && !error && <p className="muted">Loading…</p>}
      {rows && rows.length === 0 && <p className="muted">No predictions yet. Be the first!</p>}
      {rows && rows.length > 0 && (
        <table>
          <caption className="sr-only">Prediction leaderboard</caption>
          <thead><tr><th scope="col">#</th><th scope="col">Fan</th><th scope="col">Points</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.user_id}><td>{r.rank}</td><td>{r.name}</td><td>{r.points}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}

// merge chat messages by id, oldest first, keep the latest 100
const mergeMessages = (a, b) => {
  const map = new Map([...a, ...b].map((m) => [m.id, m]));
  return [...map.values()].sort((x, y) => x.id - y.id).slice(-100);
};

function Chat({ session }) {
  const [messages, setMessages] = useState(null);
  const [text, setText] = useState("");
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const listRef = useRef(null);

  useEffect(() => {
    let active = true;
    const loadHistory = async () => {
      try {
        const d = await request("/api/matches/demo/chat?limit=30");
        if (active) setMessages((prev) => mergeMessages(prev || [], d.messages));
      } catch (e) {
        if (active) { setMessages((prev) => prev || []); setNotice({ ok: false, text: e.message }); }
      }
    };
    loadHistory();
    const close = connectSocket(
      () => `${WS}/api/ws/chat?matchId=demo`,
      (m) => { if (m.type === "chat") setMessages((prev) => mergeMessages(prev || [], [m])); },
      (s) => { if (s === "live") loadHistory(); }, // after a reconnect, fetch what we missed
    );
    return () => { active = false; close(); };
  }, []);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages]);

  async function send(e) {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      const m = await request("/api/matches/demo/chat", { method: "POST", token: session.token, body: { text } });
      setMessages((prev) => mergeMessages(prev || [], [m]));
      setText("");
    } catch (err) {
      setNotice({
        ok: false,
        text: err.status === 422 ? "Message blocked: please keep the chat friendly."
          : err.status === 429 ? "You are sending messages too fast. Wait a few seconds."
          : err.status === 401 ? "Please log in again."
          : err.message,
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel title="Fan chat">
      <div className="chat" ref={listRef} role="log" aria-live="polite" aria-label="Chat messages" tabIndex={0}>
        {messages === null && <p className="muted">Loading chat…</p>}
        {messages && messages.length === 0 && <p className="muted">No messages yet. Say hello!</p>}
        {messages && messages.map((m) => (
          <p key={m.id}><strong>{m.name}:</strong> {m.text}</p>
        ))}
      </div>
      {session ? (
        <form onSubmit={send} className="row">
          <label className="grow">
            <span className="sr-only">Message</span>
            <input value={text} onChange={(e) => setText(e.target.value)} maxLength={300} placeholder="Say something about the match…" />
          </label>
          <button type="submit" disabled={busy || !text.trim()}>Send</button>
        </form>
      ) : (
        <p className="muted">Log in to join the chat.</p>
      )}
      <Notice notice={notice} />
    </Panel>
  );
}

const SUGGESTIONS = ["Who is the top scorer?", "What is the score?", "How many wickets?", "Who will win?"];

function Ask() {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function ask(q) {
    if (!q.trim()) return;
    setBusy(true);
    setError("");
    try {
      const res = await request("/api/matches/demo/ask", { method: "POST", body: { question: q } });
      setAnswer({ question: q, text: res.answer });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Panel title="Ask the match" className="span-2">
      <form onSubmit={(e) => { e.preventDefault(); ask(question); }} className="row">
        <label className="grow">
          <span className="sr-only">Your question</span>
          <input value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={300} placeholder="Ask about the score, top scorer, wickets…" />
        </label>
        <button type="submit" disabled={busy || !question.trim()}>{busy ? "Asking…" : "Ask"}</button>
      </form>
      <div className="chips">
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" className="link" onClick={() => { setQuestion(s); ask(s); }}>{s}</button>
        ))}
      </div>
      <div role="status" aria-live="polite">
        {answer && <p className="answer"><strong>{answer.question}</strong><br />{answer.text}</p>}
      </div>
      <Notice notice={error ? { ok: false, text: error } : null} />
    </Panel>
  );
}

export default function App() {
  const [session, setSession] = useState(loadSession);
  const [boardKey, setBoardKey] = useState(0);
  const live = useLiveMatch();

  const login = (s) => { saveSession(s); setSession(s); };
  const logout = () => { saveSession(null); setSession(null); };

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="top">
        <h1>Krikbuzz Live</h1>
        <span className={`pill ${live.status}`} role="status">{STATUS_TEXT[live.status]}</span>
        {session && (
          <span className="who">
            {session.user.name} ({session.user.role})
            <button type="button" className="link" onClick={logout}>Log out</button>
          </span>
        )}
      </header>
      <main id="main" className="layout">
        {!session && <AuthForm onLogin={login} />}
        <Scoreboard board={live.board} error={live.error} />
        <Feed balls={live.balls} commentary={live.commentary} />
        <Predictions session={session} balls={live.balls} onPredicted={() => setBoardKey((k) => k + 1)} />
        <Leaderboard refreshKey={boardKey} />
        <Chat session={session} />
        <Ask />
      </main>
    </>
  );
}