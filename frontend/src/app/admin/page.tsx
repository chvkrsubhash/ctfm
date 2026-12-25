"use client";
import Link from "next/link";
import { Load } from "@/components/ui";
import { useApi, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { num } from "@/lib/text";

type Stats = Record<"events" | "live_events" | "users" | "teams" | "challenges" | "submissions" | "solves", number>;
const names: [keyof Stats, string][] = [["live_events", "running now"], ["events", "events"], ["challenges", "challenges"], ["users", "accounts"], ["teams", "teams"], ["submissions", "flags handed in"], ["solves", "correct flags"]];

export default function Overview() {
  const { can } = useSession();
  const allowed = can("event_admin", "moderator");
  const stats = useApi<Stats>(allowed ? "/admin/stats" : null, 60);
  useTitle("Organise");
  return <>
    <h1>Overview</h1>
    {allowed ? <Load from={stats}>{(s) => <dl className="figures">{names.map(([key, text]) => <div key={key}><dt>{text}</dt><dd>{num(s[key])}</dd></div>)}</dl>}</Load> : <p>Open <Link href="/admin/events">Events</Link> to write challenges.</p>}
    {allowed && <div className="row"><Link className="btn" href="/admin/events">Manage events</Link><Link className="btn plain" href="/admin/submissions">See the submissions</Link></div>}
  </>;
}
