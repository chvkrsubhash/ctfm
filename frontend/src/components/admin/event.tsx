"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction, useApi, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { atTime, fromField, many, num, toField, word } from "@/lib/text";
import type { EventFull, Person } from "@/lib/types";
import { News } from "../event/view";
import { Signal } from "../signal";
import { Check, Confirm, Dialog, Field, Load, Message, Tabs, Tag, values } from "../ui";
import { ManageChallenges } from "./challenges";

export function ManageEvent({ slug }: { slug: string }) {
  const { can } = useSession();
  const event = useApi<EventFull>(`/events/${encodeURIComponent(slug)}`);
  const asked = useSearchParams().get("tab");
  useTitle(event.data?.name);
  const all: [string, string][] = can("event_admin")
    ? [["settings", "Settings"], ["challenges", "Challenges"], ["players", "Players"], ["teams", "Teams"], ["news", "News"], ["certificates", "Certificates"]] : [["challenges", "Challenges"]];
  return <Load from={event}>{(e) => {
    const items = all.filter(([key]) => key !== "teams" || e.team_size > 1);
    const tab = items.some(([key]) => key === asked) ? asked! : items[0][0];
    return <>
      <div className="stack"><p><Link href="/admin/events">All events</Link></p><h1 className="break">{e.name}</h1><div className="row"><Tag of={e.phase} />{e.leaderboard_status === "frozen" && <span className="tag on">Scoreboard frozen</span>}<Link href={`/events/${e.slug}`}>See the event page</Link></div></div>
      <Tabs items={items} now={tab} label="Parts of the event" />
      {tab === "settings" && <><State event={e} reload={event.reload} /><Settings key={e.id} event={e} reload={event.reload} /></>}
      {tab === "challenges" && <ManageChallenges event={e} />}
      {tab === "players" && <Players event={e} />}
      {tab === "teams" && <Teams event={e} />}
      {tab === "news" && <WriteNews event={e} />}
      {tab === "certificates" && <Certificates event={e} />}
    </>;
  }}</Load>;
}

type Props = { event: EventFull; reload: () => void };

function State({ event: e, reload }: Props) {
  const { busy, error, run } = useAction();
  const set = (body: object) => run(async () => { await api(`/events/${e.id}`, { method: "PATCH", body }); reload(); });
  const frozen = e.leaderboard_status === "frozen";
  const notes: Record<string, string> = {
    draft: "Only organisers can see this event.",
    registration_open: e.start_date ? `Players can register. The event starts by itself ${atTime(e.start_date)}.` : "Players can register. Without a start date you have to start the event yourself.",
    upcoming: e.start_date ? `Announced, with registration closed. It starts by itself ${atTime(e.start_date)}.` : "Announced, with registration closed.",
    live: e.end_date ? `Running until ${atTime(e.end_date)}.` : "Running. Without an end date you have to end the event yourself.",
    ended: "Over. Flags no longer count, and everyone can read the challenges.", archived: "Over and put away.",
  };
  return (
    <section className="stack">
      <h2>{word(e.phase)}</h2>
      <p>{notes[e.phase]}</p>
      <div className="row">
        {e.phase === "draft" && <button className="btn" disabled={busy} onClick={() => set({ status: "registration_open" })}>Open registration</button>}
        {(e.phase === "registration_open" || e.phase === "upcoming") && <Confirm className="btn" busy={busy} question="Start now? The challenges open for every registered player." yes="Start the event" onYes={() => set({ status: "live", ...(e.start_date && new Date(e.start_date) > new Date() && { start_date: new Date().toISOString() }) })}>Start now</Confirm>}
        {e.phase === "live" && <button className="btn plain" disabled={busy} onClick={() => set({ leaderboard_status: frozen ? "live" : "frozen" })}>{frozen ? "Open the scoreboard again" : "Freeze the scoreboard"}</button>}
        {e.phase === "live" && <Confirm className="btn danger" busy={busy} question="End the event now? Flags stop counting for everyone." yes="End the event" onYes={() => set({ status: "ended" })}>End now</Confirm>}
        {e.phase !== "live" && frozen && <button className="btn" disabled={busy} onClick={() => set({ leaderboard_status: "live" })}>Show the final scoreboard</button>}
        {["registration_open", "upcoming"].includes(e.phase) && <button className="btn plain" disabled={busy} onClick={() => set({ status: "draft" })}>Back to draft</button>}
      </div>
      <Message kind="bad">{error}</Message>
    </section>
  );
}

const dates = ["registration_start", "registration_end", "start_date", "end_date"] as const;

function Settings({ event: e, reload }: Props) {
  const { can } = useSession();
  const { busy, error, setError, run } = useAction();
  const router = useRouter();
  const [saved, setSaved] = useState(false);
  const [dynamic, setDynamic] = useState(e.scoring_type === "dynamic");
  const save = (form: HTMLFormElement) => {
    const f = values(form);
    const n = (key: string) => (f[key] ? Number(f[key]) : null);
    run(async () => {
      await api(`/events/${e.id}`, { method: "PATCH", body: {
        name: f.name, description: f.description || null, rules: f.rules || null, status: f.status, visibility: f.visibility, team_size: n("team_size"),
        max_teams: n("max_teams"), max_participants: n("max_participants"), submission_rate_limit: n("submission_rate_limit"), require_approval: !!f.require_approval,
        scoring_type: f.scoring_type, ...(f.scoring_type === "dynamic" && { dynamic_score_initial: n("dynamic_score_initial"), dynamic_score_minimum: n("dynamic_score_minimum") ?? 0, dynamic_score_decay: Number(f.dynamic_score_decay) }),
        ...Object.fromEntries(dates.map((d) => [d, fromField(f[d])])) } });
      setSaved(true);
      reload();
    });
  };
  return (
    <form className="stack loose" key={`${e.status}-${e.start_date}`} onChange={() => { setSaved(false); setError(""); }} onSubmit={(ev) => { ev.preventDefault(); save(ev.currentTarget); }}>
      <fieldset><legend>What it is</legend><div className="stack">
        <Field label="Name"><input name="name" defaultValue={e.name} required minLength={3} maxLength={120} /></Field>
        <Field label="Description"><textarea name="description" defaultValue={e.description ?? ""} maxLength={10000} /></Field>
        <Field label="Rules"><textarea name="rules" defaultValue={e.rules ?? ""} maxLength={20000} /></Field>
      </div></fieldset>
      <fieldset><legend>When</legend><div className="stack">
        <p className="soft">In your own time zone. Players see the dates in theirs.</p>
        <div className="grid2">{dates.map((d, i) => <Field key={d} label={["Registration opens", "Registration closes", "Event starts", "Event ends"][i]}><input name={d} type="datetime-local" defaultValue={toField(e[d])} /></Field>)}</div>
        <Field label="State you set" note={`It is now: ${word(e.phase).toLowerCase()}. Events start and end by themselves when their date arrives`}><select name="status" defaultValue={e.status}>{["draft", "upcoming", "registration_open", "live", "ended", "archived"].map((s) => <option key={s} value={s}>{word(s)}</option>)}</select></Field>
      </div></fieldset>
      <fieldset><legend>Who</legend><div className="stack">
        <Field label="Who can see it"><select name="visibility" defaultValue={e.visibility}><option value="public">Everyone</option><option value="invite_only">Everyone with the link. You approve each player</option><option value="private">Only organisers and registered players</option></select></Field>
        <div className="grid2">
          <Field label="Players in a team"><input name="team_size" type="number" min={1} max={20} defaultValue={e.team_size} required /></Field>
          <Field label="Most teams" note="Empty for no limit"><input name="max_teams" type="number" min={1} defaultValue={e.max_teams ?? ""} /></Field>
          <Field label="Most players" note="Empty for no limit"><input name="max_participants" type="number" min={1} defaultValue={e.max_participants ?? ""} /></Field>
        </div>
        <Check name="require_approval" label="Approve each player" note="Nobody plays before you accept them on the Players tab" defaultChecked={e.needs_approval_setting} />
      </div></fieldset>
      <fieldset><legend>Scoring</legend><div className="stack">
        <Field label="Points"><select name="scoring_type" defaultValue={e.scoring_type} onChange={(x) => setDynamic(x.target.value === "dynamic")}><option value="static">Fixed: each challenge has its own points</option><option value="dynamic">Falling: worth less with every solve</option></select></Field>
        {dynamic && <div className="grid2">
          <Field label="Points at first"><input name="dynamic_score_initial" type="number" min={1} defaultValue={e.dynamic_score_initial} required /></Field>
          <Field label="Never below"><input name="dynamic_score_minimum" type="number" min={0} defaultValue={e.dynamic_score_minimum} required /></Field>
          <Field label="Speed of the fall" note="0.1 loses about a tenth with each solve"><input name="dynamic_score_decay" type="number" min={0} max={5} step="any" defaultValue={e.dynamic_score_decay} required /></Field>
        </div>}
        <Field label="Tries a minute" note="For each team and challenge"><input name="submission_rate_limit" type="number" min={1} max={100} defaultValue={e.submission_rate_limit} required /></Field>
      </div></fieldset>
      <div className="stack">
        <Message kind="bad">{error}</Message>
        <Message kind="good">{saved && "The event is saved"}</Message>
        <div className="row apart"><button className="btn" disabled={busy}>Save the event</button>
          {can("super_admin") && <Confirm className="btn danger" busy={busy} question={`Delete ${e.name} with its challenges, teams and scores? This cannot be undone.`} yes="Delete the event" onYes={() => run(async () => { await api(`/events/${e.id}`, { method: "DELETE" }); router.push("/admin/events"); })}>Delete the event</Confirm>}</div>
      </div>
    </form>
  );
}

type Registration = { id: string; user: Person; status: string; registered_at: string };
function Players({ event }: { event: EventFull }) {
  const list = useApi<Registration[]>(`/events/${event.id}/registrations`);
  const { busy, error, run } = useAction();
  const decide = (id: string, approve: boolean) => run(async () => { await api(`/events/${event.id}/registrations/${id}`, { method: "PATCH", body: { approve } }); await list.reload(); });
  return <Load from={list}>{(rows) => rows.length === 0 ? <div className="empty"><p>Nobody has registered yet.</p></div> : <div className="stack">
    <p>{many(rows.length, "player")}{rows.some((r) => r.status === "pending") && `, ${rows.filter((r) => r.status === "pending").length} waiting for you`}</p>
    <Message kind="bad">{error}</Message>
    <div className="scroll"><table><thead><tr><th>Player</th><th>State</th><th className="hide-small">Registered</th><th><span className="vh">Decide</span></th></tr></thead><tbody>
      {[...rows].sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending")).map((r) => <tr key={r.id}><td className="break">{r.user.display_name} <span className="soft">{r.user.display_name !== r.user.username && `@${r.user.username}`}</span></td><td><Tag of={r.status} /></td><td className="hide-small soft">{atTime(r.registered_at)}</td>
        <td><div className="row" style={{ justifyContent: "flex-end" }}>{r.status !== "approved" && <button className="btn plain tight" disabled={busy} onClick={() => decide(r.id, true)}>Accept</button>}{r.status !== "rejected" && <button className="btn danger tight" disabled={busy} onClick={() => decide(r.id, false)}>{r.status === "approved" ? "Remove" : "Refuse"}</button>}</div></td></tr>)}
    </tbody></table></div></div>}</Load>;
}

type Listed = { id: string; name: string; members: number; points: number; is_disqualified: boolean; is_private: boolean; disqualification_reason: string | null };
function Teams({ event }: { event: EventFull }) {
  const list = useApi<Listed[]>(`/events/${event.id}/teams`);
  const { busy, error, run } = useAction();
  const [out, setOut] = useState<Listed | null>(null);
  const set = (t: Listed, disqualified: boolean, reason = "") => run(async () => { await api(`/events/${event.id}/teams/${t.id}/disqualify`, { method: "PATCH", body: { disqualified, reason } }); setOut(null); await list.reload(); });
  return <Load from={list}>{(rows) => rows.length === 0 ? <div className="empty"><p>No teams yet.</p></div> : <div className="stack">
    <Message kind="bad">{error}</Message>
    <div className="scroll"><table><thead><tr><th>Team</th><th className="r">Players</th><th className="r">Points</th><th><span className="vh">Change</span></th></tr></thead><tbody>
      {rows.map((t) => <tr key={t.id}><td><span className="team"><Signal of={t.name} /><span className="break">{t.name}{t.is_private && <span className="soft"> (hidden)</span>}{t.is_disqualified && <span className="small soft" style={{ display: "block", fontWeight: 400 }}>Disqualified{t.disqualification_reason && `: ${t.disqualification_reason}`}</span>}</span></span></td><td className="r">{t.members} of {event.team_size}</td><td className="r">{num(t.points)}</td>
        <td className="r">{t.is_disqualified ? <button className="btn plain tight" disabled={busy} onClick={() => set(t, false)}>Let back in</button> : <button className="btn danger tight" disabled={busy} onClick={() => setOut(t)}>Disqualify</button>}</td></tr>)}
    </tbody></table></div>
    {out && <Dialog title={`Disqualify ${out.name}?`} onClose={() => setOut(null)}><form className="stack" onSubmit={(e) => { e.preventDefault(); set(out, true, values(e.currentTarget).reason); }}>
      <p>The team leaves the scoreboard and can no longer hand in flags. You can let it back in later, with its points.</p>
      <Field label="Reason" note="The team sees this"><input name="reason" maxLength={300} /></Field><div><button className="btn danger" disabled={busy}>Disqualify the team</button></div></form></Dialog>}
  </div>}</Load>;
}

function WriteNews({ event }: { event: EventFull }) {
  const { busy, error, run } = useAction();
  const [turn, setTurn] = useState(0);
  return <div className="stack loose">
    <form className="stack" onSubmit={(e) => { e.preventDefault(); const form = e.currentTarget, f = values(form); run(async () => { await api(`/events/${event.id}/announcements`, { body: { title: f.title, content: f.content, is_pinned: !!f.is_pinned, visibility: f.players ? "event_only" : "public" } }); form.reset(); setTurn(turn + 1); }); }}>
      <Field label="Title"><input name="title" required maxLength={160} /></Field>
      <Field label="Message" note="Every registered player also gets a notification"><textarea name="content" required maxLength={5000} /></Field>
      <div className="row"><Check name="is_pinned" label="Keep it at the top" /><Check name="players" label="Only for registered players" /></div>
      <Message kind="bad">{error}</Message><div><button className="btn" disabled={busy}>Publish</button></div>
    </form>
    <News key={turn} event={event} tools={(a, reload) => <Confirm question={`Delete "${a.title}"?`} yes="Delete" busy={busy} onYes={() => run(async () => { await api(`/events/${event.id}/announcements/${a.id}`, { method: "DELETE" }); reload(); })}>Delete</Confirm>} />
  </div>;
}

function Certificates({ event }: { event: EventFull }) {
  const { busy, error, run } = useAction();
  const [made, setMade] = useState<number | null>(null);
  const over = event.phase === "ended" || event.phase === "archived";
  return <section className="stack">
    <p className="prose">Every player on a team with at least one solve gets a certificate with their place and points. It has its own page that anyone with the link can check.</p>
    {!over && <Message>You can make them when the event has ended.</Message>}
    <Message kind="bad">{error}</Message>
    <Message kind="good">{made !== null && (made ? `${many(made, "certificate")} made. The players got a notification` : "Everyone already has their certificate")}</Message>
    <div><button className="btn" disabled={busy || !over} onClick={() => run(async () => setMade((await api<{ made: number }>(`/certificates/events/${event.id}/generate`, { method: "POST" })).made))}>Make the certificates</button></div>
  </section>;
}
