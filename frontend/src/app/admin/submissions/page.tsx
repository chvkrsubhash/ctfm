"use client";
import { useState } from "react";
import { Load, Pager, Tag } from "@/components/ui";
import { useApi, useTitle } from "@/lib/hooks";
import { atTime, word } from "@/lib/text";
import type { Page } from "@/lib/types";

type Item = { id: string; challenge: string | null; team: string | null; user: string | null; text: string | null; result: string; ip_address: string | null; created_at: string };

export default function Submissions() {
  const [page, setPage] = useState(1);
  const [result, setResult] = useState("");
  const list = useApi<Page<Item>>(`/admin/submissions?page=${page}${result && `&result=${result}`}`, 20);
  useTitle("Submissions");
  return <>
    <div className="row apart"><h1>Submissions</h1><label><span className="vh">Show</span><select value={result} onChange={(e) => { setResult(e.target.value); setPage(1); }}><option value="">All results</option>{["correct", "incorrect", "rate_limited"].map((r) => <option key={r} value={r}>{word(r)}</option>)}</select></label></div>
    <Load from={list}>{(d) => d.items.length === 0 ? <div className="empty"><p>Nothing here yet.</p></div> : <div className="stack">
      <div className="scroll"><table><thead><tr><th>Result</th><th>Challenge</th><th>Player and team</th><th>What they sent</th><th className="hide-small">Address</th><th className="hide-small">When</th></tr></thead><tbody>
        {d.items.map((s) => <tr key={s.id}><td><Tag of={s.result} /></td><td>{s.challenge ?? "Deleted"}</td><td>{s.user ?? "Deleted"}<span className="soft small" style={{ display: "block" }}>{s.team}</span></td><td>{s.text ? <code>{s.text}</code> : <span className="soft">Not kept</span>}</td><td className="hide-small soft small">{s.ip_address}</td><td className="hide-small soft small">{atTime(s.created_at)}</td></tr>)}
      </tbody></table></div><Pager page={d.page} pages={d.pages} go={setPage} /></div>}</Load>
  </>;
}
