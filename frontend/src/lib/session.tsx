"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, refresh, setToken, whenSignedOut } from "./api";
import type { Me, Site } from "./types";

type Session = {
  me: Me | null; site: Site | null; ready: boolean;
  signIn: (body: { identifier: string; password: string; totp_code?: string }) => Promise<Me>;
  signOut: () => Promise<void>; reloadMe: () => Promise<void>; reloadSite: () => Promise<void>;
  can: (...roles: string[]) => boolean;
};
const Context = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [site, setSite] = useState<Site | null>(null);
  const [ready, setReady] = useState(false);

  const reloadMe = useCallback(async () => setMe(await api<Me>("/users/me")), []);
  const reloadSite = useCallback(async () => setSite(await api<Site>("/settings/public")), []);

  useEffect(() => {
    whenSignedOut(() => { setToken(null); setMe(null); });
    refresh().then((ok) => (ok ? reloadMe() : undefined)).catch(() => {}).finally(() => setReady(true));
    api<Site>("/settings/public").then(setSite).catch(() => {});
  }, [reloadMe]);

  const value = useMemo<Session>(() => ({
    me, site, ready, reloadMe, reloadSite,
    async signIn(body) {
      setToken((await api<{ access_token: string }>("/auth/login", { body })).access_token);
      const user = await api<Me>("/users/me");
      setMe(user);
      return user;
    },
    async signOut() {
      await api("/auth/logout", { method: "POST" }).catch(() => {});
      setToken(null);
      setMe(null);
    },
    can: (...roles) => !!me && (me.roles.includes("super_admin") || roles.some((r) => me.roles.includes(r))),
  }), [me, site, ready, reloadMe, reloadSite]);

  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useSession() {
  const s = useContext(Context);
  if (!s) throw new Error("useSession needs SessionProvider");
  return s;
}
