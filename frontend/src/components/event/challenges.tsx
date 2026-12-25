"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction, useApi, useNow } from "@/lib/hooks";
import { ago, many, num, size, word } from "@/lib/text";
import type { Challenge, EventFull, Place } from "@/lib/types";
import { Signal } from "../signal";
import { CloseButton, Confirm, Dialog, Load, Message, Text } from "../ui";
import { Join } from "./join";

export function Challenges({ event, place, reload }: { event: EventFull; place?: Place; reload: () => void }) {
  const list = useApi<{ closed: string | null; items: Challenge[] }>(`/events/${event.id}/challenges`, 30);
  const [open, setOpen] = useState<string | null>(null);
  const [find, setFind] = useState("");
  const [show, setShow] = useState("all");

  return <Load from={list}>{({ closed, items }) => {
    if (closed) return <div className="stack"><h2>{closed}</h2><Join event={event} place={place} reload={() => { reload(); list.reload(); }} /></div>;
    if (!items.length) return <div className="empty"><p>No challenges have been published yet.</p></div>;
    const done = items.filter((c) => c.solved_for !== null);
    const seen = items.filter((c) => (show === "all" || (show === "done") === (c.solved_for !== null)) && c.name.toLowerCase().includes(find.trim().toLowerCase()));
    const names = [...new Set(seen.map((c) => c.category?.name ?? "Other"))].sort((a, b) => a.localeCompare(b));
    const chosen = items.find((c) => c.id === open);
    const canPlay = event.phase === "live" && !!place?.team && !place.team.is_disqualified && !place.is_organiser;
    return (
      <div className="stack loose">
        <div className="stack">
          {place?.team?.is_disqualified && <Message kind="bad">Your team was disqualified, so its flags no longer count.</Message>}
          {!canPlay && !place?.team?.is_disqualified && <Join event={event} place={place} reload={reload} />}
          <div className="row apart">
            {place?.team ? <p><strong className="nums">{done.length} of {items.length}</strong> captured by {place.team.name}</p> : <p>{many(items.length, "challenge")}</p>}
            <div className="row">
              <label><span className="vh">Find a challenge</span><input type="search" placeholder="Find by name" value={find} onChange={(e) => setFind(e.target.value)} /></label>
              {place?.team && <label><span className="vh">Show</span><select value={show} onChange={(e) => setShow(e.target.value)}><option value="all">All</option><option value="todo">Not captured</option><option value="done">Captured</option></select></label>}
            </div>
          </div>
        </div>
        {names.map((name) => (
          <section className="group" key={name}>
            <div className="row"><Signal of={name} /><h2>{name}</h2></div>
            <div className="board">{seen.filter((c) => (c.category?.name ?? "Other") === name).map((c) => (
              <button key={c.id} className={`chal ${c.solved_for !== null ? "done" : ""}`} onClick={() => setOpen(c.id)}>
                <strong className="break">{c.name}</strong>
                <Signal of={name} raised={c.solved_for !== null} />
                <span className="worth">{num(c.solved_for ?? c.value)}<span className="vh"> points</span></span>
                <span className="meta">{c.solved_for !== null ? "Captured" : word(c.difficulty)}<br />{c.solve_count ? many(c.solve_count, "solve") : "No solves"}{c.status && c.status !== "published" ? <><br />{word(c.status)}</> : null}</span>
              </button>
            ))}</div>
          </section>
        ))}
        {!names.length && <p className="soft">Nothing matches. Clear the search to see every challenge.</p>}
        {chosen && <Sheet c={chosen} canPlay={canPlay} onClose={() => setOpen(null)} changed={() => { list.reload(); reload(); }} />}
      </div>
    );
  }}</Load>;
}

type Reply = { result: string; message: string; points?: number; first?: boolean };

function Sheet({ c, canPlay, onClose, changed }: { c: Challenge; canPlay: boolean; onClose: () => void; changed: () => void }) {
  const { busy, error, run } = useAction();
  const [reply, setReply] = useState<Reply | null>(null);
  const [opened, setOpened] = useState<Record<string, string>>({});
  const solves = useApi<{ team: string; solved_at: string; points: number }[]>(`/challenges/${c.id}/solves`);
  const now = useNow();
  const right = reply?.result === "correct";
  const done = right || c.solved_for !== null;
  const category = c.category?.name ?? "Other";

  return (
    <Dialog title={c.name} onClose={onClose} bare>
      <div className={`sheet-head ${right ? "captured" : ""}`}>
        <Signal of={category} raised={done} />
        <div><h2 className="break">{c.name}</h2><p className="soft">{category}, {word(c.difficulty).toLowerCase()}, <strong>{many(c.solved_for ?? reply?.points ?? c.value, "point")}</strong></p></div>
        <CloseButton />
      </div>
      {c.description ? <Text>{c.description}</Text> : <p className="soft">This challenge has no description.</p>}
      {c.files.length > 0 && <section className="stack" style={{ gap: ".5rem" }}><h3>Files</h3><ul className="stack" style={{ gap: ".4rem" }}>{c.files.map((f) => <li key={f.id}><a className="break" href={f.url} download>{f.name}</a> <span className="soft small">{size(f.size)}</span></li>)}</ul></section>}
      {c.hints.length > 0 && <section className="stack" style={{ gap: ".5rem" }}><h3>Hints</h3><ul className="lines">{c.hints.map((h, i) => {
        const text = h.content ?? opened[h.id];
        const unlock = () => run(async () => { const r = await api<{ content: string }>(`/challenges/${c.id}/hints/${h.id}/unlock`, { method: "POST" }); setOpened((o) => ({ ...o, [h.id]: r.content })); changed(); });
        return <li key={h.id}>{text ? <Text>{text}</Text> : <div className="row apart"><span>Hint {i + 1}, {h.cost ? `costs ${many(h.cost, "point")}` : "free"}</span>
          {canPlay && !done && (h.cost ? <Confirm className="btn plain tight" busy={busy} question={`Spend ${many(h.cost, "point")} of your team's on this hint?`} yes="Show the hint" onYes={unlock}>Show</Confirm> : <button className="btn plain tight" disabled={busy} onClick={unlock}>Show</button>)}</div>}</li>;
      })}</ul></section>}
      {done ? <Message kind="good">{right ? <><strong>Captured.</strong> {num(reply!.points!)} points for your team{reply!.first ? ", and you are the first to solve it" : ""}.</> : `Your team captured this for ${many(c.solved_for!, "point")}.`}</Message>
        : canPlay && (
          <form className="stack" style={{ gap: ".6rem" }} onSubmit={(e) => {
            e.preventDefault();
            const flag = String(new FormData(e.currentTarget).get("flag")).trim();
            if (flag) run(async () => { setReply(null); const r = await api<Reply>(`/challenges/${c.id}/submit`, { body: { flag } }); setReply(r); if (r.result === "correct" || r.result === "already_solved") changed(); });
          }}>
            <label htmlFor="flag" style={{ fontWeight: 620 }}>Your flag</label>
            <div className="answer"><input id="flag" name="flag" placeholder="flag{...}" autoComplete="off" autoCapitalize="none" autoCorrect="off" spellCheck={false} maxLength={500} required /><button className="btn" disabled={busy}>Hand in</button></div>
          </form>
        )}
      {!right && reply && <Message kind="bad">{reply.message}</Message>}
      <Message kind="bad">{error}</Message>
      {!!solves.data?.length && <section className="stack" style={{ gap: ".5rem" }}><h3>Solved by</h3><ol className="stack" style={{ gap: ".3rem" }}>{solves.data.slice(0, 5).map((s) => <li key={s.team} className="row apart"><span className="team"><Signal of={s.team} />{s.team}</span><span className="soft small">{ago(s.solved_at, now)}</span></li>)}</ol></section>}
    </Dialog>
  );
}
