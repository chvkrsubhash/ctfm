"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { many, num } from "@/lib/text";
import type { EventFull, Place, Team } from "@/lib/types";
import { Signal } from "../signal";
import { Check, Confirm, Copy, Field, Load, Message, values } from "../ui";
import { Join } from "./join";

type Props = { event: EventFull; reload: () => void };

export function TeamPanel({ event, place, reload }: Props & { place: { data?: Place; error?: string; reload: () => void } }) {
  const { me } = useSession();
  const path = usePathname();
  return (
    <div className="stack loose">
      {!me ? <div className="empty"><p>Sign in to make a team or join one.</p><Link className="btn" href={`/login?next=${encodeURIComponent(`${path}?tab=team`)}`}>Sign in</Link></div>
        : <Load from={place}>{(p) => p.team ? <MyTeam event={event} team={p.team} reload={reload} />
          : p.registration !== "approved" || p.is_organiser ? <Join event={event} place={p} reload={reload} />
            : event.phase === "ended" || event.phase === "archived" ? <p>This event is over, and you were not on a team.</p>
              : <Choose event={event} place={p} reload={reload} />}</Load>}
      <Everyone event={event} />
    </div>
  );
}

function Choose({ event, place, reload }: Props & { place: Place }) {
  const make = useAction(), join = useAction();
  const [name, setName] = useState("");
  const letters = [...name.normalize("NFD").replace(/[^A-Za-z]/g, "")].slice(0, 12);
  return (
    <div className="stack loose">
      {place.invitations.length > 0 && <section className="stack"><h2>You are invited</h2><ul className="lines">{place.invitations.map((i) => <li key={i.token} className="row apart"><span className="team"><Signal of={i.team} />{i.team}</span><Link className="btn tight" href={`/teams/invite/${i.token}`}>Open the invitation</Link></li>)}</ul></section>}
      <div className="grid2" style={{ gap: "2.5rem", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 20rem), 1fr))" }}>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); const f = values(e.currentTarget); make.run(async () => { await api(`/events/${event.id}/teams`, { body: { name: f.name, is_private: !!f.is_private } }); reload(); }); }}>
          <h2>Start a team</h2>
          <Field label="Team name"><input name="name" required minLength={2} maxLength={60} value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" /></Field>
          {letters.length > 0 && <div className="row" style={{ gap: ".35rem" }} aria-hidden="true">{letters.map((l, i) => <Signal key={i} of={l} />)}</div>}
          <Check name="is_private" label="Hide the team from the list" note="It still appears on the scoreboard" />
          <Message kind="bad">{make.error}</Message>
          <button className="btn" disabled={make.busy}>Start the team</button>
        </form>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); const body = values(e.currentTarget); join.run(async () => { await api(`/events/${event.id}/teams/join`, { body }); reload(); }); }}>
          <h2>Join with a code</h2>
          <Field label="Team code" note="Ask your captain. It is on their team page"><input name="code" className="code" required minLength={6} maxLength={40} autoComplete="off" autoCapitalize="none" spellCheck={false} /></Field>
          <Message kind="bad">{join.error}</Message>
          <button className="btn plain" disabled={join.busy}>Join the team</button>
        </form>
      </div>
    </div>
  );
}

function MyTeam({ event, team, reload }: Props & { team: Team }) {
  const { me } = useSession();
  const { busy, error, run } = useAction();
  const [said, setSaid] = useState("");
  const base = `/events/${event.id}/teams/mine`;
  const act = (path: string, options: { method?: string; body?: unknown }, message = "") => run(async () => { setSaid(""); await api(base + path, options); setSaid(message); reload(); });
  const over = event.phase === "ended" || event.phase === "archived";
  const fixed = over || team.solves > 0;      // players cannot take solved flags to another team
  const room = team.members.length < event.team_size && !over && !team.is_disqualified;
  return (
    <div className="stack loose">
      <div className="row" style={{ gap: "1.2rem" }}><Signal of={team.name} raised={team.points > 0} /><div><h2 className="break">{team.name}</h2><p className="soft">{team.rank ? `Place ${team.rank}, ` : ""}{many(team.points, "point")}, {many(team.solves, "solve")}</p></div></div>
      {team.is_disqualified && <Message kind="bad">Your team was disqualified{team.disqualification_reason ? `: ${team.disqualification_reason}` : ""}. Talk to an organiser if you think this is a mistake.</Message>}
      <Message kind="bad">{error}</Message>
      <Message kind="good">{said}</Message>
      <div className="two">
        <section className="stack">
          <h3>{team.members.length} of {many(event.team_size, "player")}</h3>
          <ul className="lines">{team.members.map((m) => (
            <li key={m.id} className="row apart">
              <span className="break">{m.display_name} <span className="soft">{m.username !== m.display_name && `@${m.username}`}{m.role === "owner" && " captain"}</span></span>
              {team.is_owner && m.id !== me!.id && !fixed && <span className="row">
                <Confirm className="btn plain tight" busy={busy} question={`Make ${m.display_name} captain?`} yes="Make captain" onYes={() => act("/transfer", { body: { user_id: m.id } })}>Make captain</Confirm>
                <Confirm busy={busy} question={`Remove ${m.display_name} from the team?`} yes="Remove" onYes={() => act(`/members/${m.id}`, { method: "DELETE" })}>Remove</Confirm></span>}
            </li>
          ))}</ul>
          {!fixed && <div><Confirm busy={busy} question={team.members.length === 1 ? "Leave? You are the last player, so the team is deleted." : "Leave this team?"} yes="Leave the team" onYes={() => act(`/members/${me!.id}`, { method: "DELETE" })}>Leave the team</Confirm></div>}
        </section>
        {room && <section className="stack">
          <h3>Bring in a player</h3>
          <Field label="Team code" note="Anyone with this code who is registered can join"><input readOnly className="code" value={team.join_code} onFocus={(e) => e.target.select()} /></Field>
          <div className="row"><Copy text={team.join_code!}>Copy the code</Copy>{team.is_owner && <Confirm className="btn plain tight" busy={busy} question="Make a new code? The old one stops working." yes="Make a new code" onYes={() => act("/code", { method: "POST" })}>New code</Confirm>}</div>
          {team.is_owner && <form className="stack" onSubmit={(e) => { e.preventDefault(); const form = e.currentTarget, body = values(form); act("/invite", { body }, `Invited ${body.username}. The invitation lasts two days`).then((ok) => ok && form.reset()); }}>
            <Field label="Or invite by username"><input name="username" required autoComplete="off" autoCapitalize="none" /></Field><button className="btn plain" disabled={busy}>Invite</button></form>}
        </section>}
      </div>
    </div>
  );
}

type Listed = { id: string; name: string; members: number; points: number; rank: number | null; is_disqualified: boolean };
function Everyone({ event }: { event: EventFull }) {
  const teams = useApi<Listed[]>(`/events/${event.id}/teams`);
  if (!teams.data?.length) return null;
  return (
    <section className="stack"><h2>All teams</h2><div className="scroll"><table>
      <thead><tr><th>Team</th><th className="r">Players</th><th className="r">Points</th></tr></thead>
      <tbody>{teams.data.map((t) => <tr key={t.id}><td><span className="team"><Signal of={t.name} raised={t.points > 0} /><span className="break">{t.name}{t.is_disqualified && <span className="soft"> (disqualified)</span>}</span></span></td><td className="r">{t.members} of {event.team_size}</td><td className="r">{num(t.points)}</td></tr>)}</tbody>
    </table></div></section>
  );
}
