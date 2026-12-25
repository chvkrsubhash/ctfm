"use client";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api, ApiError, messageOf } from "./api";

type State<T> = { path: string | null; data?: T; error?: string; status?: number };

/** Loads a path, and again every `every` seconds while the page is in view. */
export function useApi<T>(path: string | null, every = 0) {
  const [state, setState] = useState<State<T>>({ path: null });
  const latest = useRef(0);

  const reload = useCallback(async () => {
    if (!path) return;
    const turn = ++latest.current;
    try {
      const data = await api<T>(path);
      if (turn === latest.current) setState({ path, data });
    } catch (e) {
      if (turn !== latest.current) return;
      // A failed update keeps what is on screen
      setState((old) => (old.path === path && old.data !== undefined ? old
        : { path, error: messageOf(e), status: e instanceof ApiError ? e.status : 0 }));
    }
  }, [path]);

  useEffect(() => {
    const first = setTimeout(reload, 0);
    const timer = every ? setInterval(() => { if (!document.hidden) reload(); }, every * 1000) : undefined;
    const back = () => { if (!document.hidden) reload(); };
    if (every) document.addEventListener("visibilitychange", back);
    const turns = latest;
    return () => {
      turns.current++;
      clearTimeout(first);
      clearInterval(timer);
      document.removeEventListener("visibilitychange", back);
    };
  }, [reload, every]);

  const current = state.path === path ? state : { path };
  return { data: current.data, error: current.error, status: current.status, loading: !!path && state.path !== path, reload };
}

/** Runs a change, keeping its busy state and error message. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = useCallback(async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await work();
      return true;
    } catch (e) {
      setError(messageOf(e));
      return false;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, error, setError, run };
}

const subscribe = (tick: () => void) => {
  const t = setInterval(tick, 1000);
  return () => clearInterval(t);
};
/** The time in whole seconds, or 0 while the page is still being prepared on the server. */
export const useNow = () => useSyncExternalStore(subscribe, () => Math.floor(Date.now() / 1000), () => 0);

export function useTitle(title?: string) {
  useEffect(() => { if (title) document.title = `${title} | Capture the Flag`; }, [title]);
}
