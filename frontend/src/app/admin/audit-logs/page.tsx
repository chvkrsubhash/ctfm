"use client";
import { useState } from "react";
import { Load, Pager, values } from "@/components/ui";
import { useApi, useTitle } from "@/lib/hooks";
import { atTime } from "@/lib/text";
import type { Page } from "@/lib/types";

type Entry = { id: string; actor: string | null; action: string; kind: string | null; details: Record<string, unknown> | null; ip_address: string | null; created_at: string };
const plain = (action: string) => action.replace(/[._]/g, " ").replace(/^./, (c) => c.toUpperCase());

export default function History() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const list = useApi<Page<Entry>>(`/admin/audit-logs?page=${page}&search=${encodeURIComponent(search)}`);
  useTitle("History");
  return <>
    <div className="stack"><h1>History</h1><p className="soft">Who changed what, and every sign-in.</p></div>
    <form className="answer" role="search" onSubmit={(e) => { e.preventDefault(); setSearch(values(e.currentTarget).q); setPage(1); }}><input name="q" type="search" aria-label="Find by action" placeholder="event, team, user..." style={{ fontFamily: "inherit", maxWidth: "24rem" }} /><button className="btn plain">Find</button></form>
    <Load from={list}>{(d) => d.items.length === 0 ? <p>Nothing matches.</p> : <div className="stack">
      <div className="scroll"><table><thead><tr><th>What</th><th>Who</th><th className="hide-small">Address</th><th>When</th></tr></thead><tbody>
        {d.items.map((e) => <tr key={e.id}><td className="break">{plain(e.action)}{e.details && Object.keys(e.details).length > 0 && <span className="soft small" style={{ display: "block" }}>{Object.entries(e.details).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`).join("; ")}</span>}</td><td>{e.actor ?? "Nobody signed in"}</td><td className="hide-small soft small">{e.ip_address}</td><td className="soft small">{atTime(e.created_at)}</td></tr>)}
      </tbody></table></div><Pager page={d.page} pages={d.pages} go={setPage} /></div>}</Load>
  </>;
}
