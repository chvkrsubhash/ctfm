"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api, messageOf } from "@/lib/api";
import { useApi, useNow } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { ago } from "@/lib/text";
import type { Notice } from "@/lib/types";
import { SignIn } from "./sign-in";
import { Signal } from "./signal";

export function Shell({ children }: { children: React.ReactNode }) {
  const { me, site, can, ready } = useSession();
  const name = site?.platform_name ?? "CTF Platform";
  const closed = site?.maintenance_mode && ready && !can("event_admin");
  const admin = usePathname().startsWith("/admin");
  return (
    <>
      <a className="skip" href="#main">Skip to the content</a>
      <Header name={name} />
      {me && !me.is_verified && site?.email_enabled && <VerifyNotice />}
      {site?.maintenance_mode && can("event_admin") && <div className="notice"><div className="wrap">Maintenance is on. Only organisers can use the site</div></div>}
      <main id="main" tabIndex={-1} style={{ outline: "none" }}>
        {closed && !admin ? <Maintenance /> : children}
      </main>
      <footer className="foot"><div className="wrap row apart"><span>{name}</span><Link href="/events">Events</Link></div></footer>
    </>
  );
}

/** Sign-in stays open, or an administrator could never turn maintenance off again. */
function Maintenance() {
  const signIn = usePathname() === "/login";
  const { me } = useSession();
  if (signIn) return <SignIn />;
  return <div className="narrow page stack"><h1>Back soon</h1><p>The site is closed for maintenance. Your account and points are safe.</p>{!me && <p><Link href="/login">Sign in as an organiser</Link></p>}</div>;
}

function VerifyNotice() {
  const [said, setSaid] = useState("");
  return (
    <div className="notice"><div className="wrap row">
      {said || <><span>Confirm your email address with the link we sent you.</span>
        <button onClick={() => api<{ message: string }>("/auth/resend-verification", { method: "POST" }).then((r) => setSaid(r.message), (e) => setSaid(messageOf(e)))}>Send it again</button></>}
    </div></div>
  );
}

function Header({ name }: { name: string }) {
  const { me, can, ready, site } = useSession();
  const path = usePathname();
  const links: [string, string][] = [["/events", "Events"]];
  if (me) links.push(["/dashboard", "My events"]);
  if (can("event_admin", "challenge_author", "moderator")) links.push(["/admin", "Organise"]);
  const at = (href: string) => (path === href || path.startsWith(href + "/") ? "page" as const : undefined);
  return (
    <header className="top">
      <div className="wrap">
        <Link href="/" className="brand"><Signal of={name} /><span>{name}</span></Link>
        <nav className="links" aria-label="Main">{links.map(([href, text]) => <Link key={href} href={href} aria-current={at(href)}>{text}</Link>)}</nav>
        <div className="tools">
          <Theme />
          {me && <Notices />}
          {me ? <Account /> : ready && <>
            <Link className="btn plain tight not-small" href="/login">Sign in</Link>
            {site?.registration_open !== false && <Link className="btn tight not-small" href="/register">Sign up</Link>}
          </>}
          <div className="only-small">
            <Menu label="Menu" button={<svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h16" /></svg>}>
              {links.map(([href, text]) => <Link key={href} href={href}>{text}</Link>)}
              {!me && <Link href="/login">Sign in</Link>}
              {!me && site?.registration_open !== false && <Link href="/register">Sign up</Link>}
            </Menu>
          </div>
        </div>
      </div>
    </header>
  );
}

function Menu({ label, button, badge, children, onOpen }: { label: string; button: React.ReactNode; badge?: React.ReactNode; children: React.ReactNode; onOpen?: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); ref.current?.querySelector("button")?.focus(); } };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <div className="menu" ref={ref}>
      <button type="button" className="icon" aria-label={label} aria-expanded={open} onClick={() => { setOpen(!open); if (!open) onOpen?.(); }}>{button}{badge}</button>
      {open && <div className="menu-panel" onClick={(e) => { if ((e.target as Element).closest("a, [data-close]")) setOpen(false); }}>{children}</div>}
    </div>
  );
}

const watchTheme = (tick: () => void) => {
  const seen = new MutationObserver(tick);
  seen.observe(document.documentElement, { attributeFilter: ["data-theme"] });
  return () => seen.disconnect();
};
function Theme() {
  const dark = useSyncExternalStore(watchTheme, () => document.documentElement.dataset.theme === "dark", () => false);
  const flip = () => {
    const next = dark ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch { /* private window: it lasts until the page closes */ }
  };
  return (
    <button type="button" className="icon" onClick={flip} aria-label={dark ? "Use the white theme" : "Use the dark theme"} title={dark ? "White theme" : "Dark theme"}>
      {dark ? <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4.2" /><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4" /></svg>
        : <svg viewBox="0 0 24 24"><path d="M20 14.2A8.3 8.3 0 0 1 9.8 4a8.3 8.3 0 1 0 10.2 10.2z" /></svg>}
    </button>
  );
}

function Notices() {
  const list = useApi<{ unread_count: number; notifications: Notice[] }>("/notifications", 60);
  const now = useNow();
  const unread = list.data?.unread_count ?? 0;
  const read = () => { if (unread) api("/notifications/read-all", { method: "POST" }).then(() => setTimeout(list.reload, 4000), () => {}); };
  return (
    <Menu label={unread ? `Notifications, ${unread} new` : "Notifications"} onOpen={read} badge={unread > 0 && <b>{unread > 9 ? "9+" : unread}</b>}
      button={<svg viewBox="0 0 24 24"><path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 21h4" /></svg>}>
      <div className="menu-head"><strong>Notifications</strong></div>
      {list.data?.notifications.length ? list.data.notifications.map((n) => {
        const inside = <><strong style={{ display: "block" }}>{n.title}</strong>{n.message && <span className="small">{n.message}</span>}<span className="small soft" style={{ display: "block" }}>{ago(n.created_at, now)}</span></>;
        const link = n.link?.startsWith("/") && !n.link.startsWith("//") ? n.link : null;
        return link ? <Link key={n.id} href={link} className={n.is_read ? "" : "unread"}>{inside}</Link> : <div key={n.id} className={`menu-head ${n.is_read ? "" : "unread"}`}>{inside}</div>;
      }) : <div className="menu-head soft">Nothing yet. News from your team and events appears here</div>}
    </Menu>
  );
}

function Account() {
  const { me, signOut } = useSession();
  const router = useRouter();
  return (
    <Menu label="Your account" button={<svg viewBox="0 0 24 24"><circle cx="12" cy="8" r="4" /><path d="M4 21c.8-4.4 4-6.5 8-6.5s7.2 2.1 8 6.5" /></svg>}>
      <div className="menu-head"><strong className="break">{me!.display_name || me!.username}</strong><div className="small soft break">{me!.email}</div></div>
      <Link href="/profile">Profile and security</Link>
      <button data-close onClick={async () => { await signOut(); router.push("/"); }}>Sign out</button>
    </Menu>
  );
}
