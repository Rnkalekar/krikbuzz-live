import { useEffect, useRef, useState } from "react";
import { WS, connectSocket, request } from "./api";

const KEEP_BALLS = 60;      // balls kept in the browser
const REPLAY_ON_LOAD = 30;  // recent balls replayed when the page opens

export function useLiveMatch() {
  const [balls, setBalls] = useState([]);
  const [commentary, setCommentary] = useState({});
  const [board, setBoard] = useState(null);
  const [status, setStatus] = useState("connecting");
  const [error, setError] = useState("");
  const lastSeq = useRef(0);       // seq of the last ball this browser has seen
  const boardTimer = useRef(null);

  useEffect(() => {
    let cancelled = false;
    let closeBalls = () => {};
    let closeCommentary = () => {};

    const refreshBoard = async () => {
      try {
        const b = await request("/api/matches/demo/scoreboard");
        if (!cancelled) { setBoard(b); setError(""); }
      } catch (e) {
        if (!cancelled) setError(e.message);
      }
    };
    const scheduleRefresh = () => {
      if (boardTimer.current) return; // at most one scoreboard refresh per 400 ms
      boardTimer.current = setTimeout(() => { boardTimer.current = null; refreshBoard(); }, 400);
    };

    const start = async () => {
      try {
        const b = await request("/api/matches/demo/scoreboard");
        if (cancelled) return;
        setBoard(b);
        lastSeq.current = Math.max(0, b.last_seq - REPLAY_ON_LOAD);
        const c = await request(`/api/matches/demo/commentary?since=${lastSeq.current}`);
        if (cancelled) return;
        setCommentary(Object.fromEntries(c.commentary.map((x) => [x.seq, x])));
      } catch (e) {
        if (cancelled) return;
        setError(e.message); // keep going: the sockets retry on their own
      }
      if (cancelled) return;

      closeBalls = connectSocket(
        // every (re)connect resumes from the last seq we saw, so the server replays what we missed
        () => `${WS}/ws?matchId=demo&since=${lastSeq.current}`,
        (m) => {
          if (m.type !== "ball" || m.seq <= lastSeq.current) return; // ignore duplicates
          lastSeq.current = m.seq;
          setBalls((prev) => [...prev, m].slice(-KEEP_BALLS));
          scheduleRefresh();
        },
        (s) => { setStatus(s); if (s === "live") scheduleRefresh(); },
      );

      closeCommentary = connectSocket(
        () => `${WS}/api/ws/commentary?matchId=demo`,
        (m) => {
          if (m.type !== "commentary") return;
          setCommentary((prev) => {
            const next = { ...prev, [m.seq]: m };
            const keys = Object.keys(next).map(Number).sort((a, b) => a - b);
            keys.slice(0, -200).forEach((k) => delete next[k]); // keep memory bounded
            return next;
          });
        },
      );
    };

    start();
    return () => {
      cancelled = true;
      clearTimeout(boardTimer.current);
      closeBalls();
      closeCommentary();
    };
  }, []);

  return { balls, commentary, board, status, error };
}