"use client";
import { useState } from "react";
import { Check, Confirm, Dialog, Load, Message, Pager, values } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { onDay, word } from "@/lib/text";
import type { Page } from "@/lib/types";

type Account = { id: string; username: string; email: string; display_name: string | null; is_active: boolean; is_verified: boolean; totp_enabled: boolean; roles: string[]; created_at: string; last_login_at: string | null };
const roles: [string, string][] = [["super_admin", "Can do everything, including this page"], ["event_admin", "Runs events, players, teams and news"], ["challenge_author", "Writes challenges and changes their own"], ["moderator", "Reads the submissions"]];

export default function People() {
  const { me } = useSession();
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const list = useApi<Page<Account>>(`/admin/users?page=${page}&search=${encodeURIComponent(search)}`);
  const { busy, error, setError, run } = useAction();
  useTitle("People");
  const save = (id: string, body: object) => run(async () => { await api(`/admin/users/${id}`, { method: "PATCH", body }); await list.reload(); setOpen(null); });
  const u = list.data?.items.find((x) => x.id === open);
  return <>
    <h1>People</h1>
    <form className="answer" role="search" onSubmit={(e) => { e.preventDefault(); setSearch(values(e.currentTarget).q); setPage(1); }}><input name="q" type="search" aria-label="Find by username or email" placeholder="Username or email" style={{ fontFamily: "inherit", maxWidth: "24rem" }} /><button className="btn plain">Find</button></form>
    <Load from={list}>{(d) => d.items.length === 0 ? <p>Nobody matches.</p> : <div className="stack">
      <div className="scroll"><table><thead><tr><th>Account</th><th>Roles</th><th className="hide-small">Joined</th><th className="hide-small">Last sign-in</th><th><span className="vh">Change</span></th></tr></thead><tbody>
        {d.items.map((a) => <tr key={a.id}><td className="break"><strong>{a.username}</strong><span className="soft small" style={{ display: "block" }}>{a.email}{!a.is_verified && " (not confirmed)"}</span></td><td>{!a.is_active && <span className="tag bad">Suspended</span>} {a.roles.filter((r) => r !== "participant").map(word).join(", ") || (a.is_active && "Player")}</td><td className="hide-small soft">{onDay(a.created_at)}</td><td className="hide-small soft">{a.last_login_at ? onDay(a.last_login_at) : "Never"}</td>
          <td className="r"><button className="btn plain tight" aria-label={`Change ${a.username}`} onClick={() => { setError(""); setOpen(a.id); }}>Change</button></td></tr>)}
      </tbody></table></div><Pager page={d.page} pages={d.pages} go={setPage} /></div>}</Load>
    {u && <Dialog title={u.username} onClose={() => setOpen(null)}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); const f = values(e.currentTarget); save(u.id, { roles: roles.map(([r]) => r).filter((r) => f[r]) }); }}>
        {roles.map(([r, note]) => <Check key={r} name={r} label={word(r)} note={note} defaultChecked={u.roles.includes(r)} />)}
        <Message kind="bad">{error}</Message>
        <div className="row apart"><button className="btn" disabled={busy}>Save the roles</button>
          {u.id !== me!.id && (u.is_active ? <Confirm className="btn danger" busy={busy} question={`Suspend ${u.username}? They are signed out at once.`} yes="Suspend" onYes={() => save(u.id, { is_active: false })}>Suspend</Confirm> : <button type="button" className="btn plain" disabled={busy} onClick={() => save(u.id, { is_active: true })}>Let back in</button>)}</div>
      </form></Dialog>}
  </>;
}
