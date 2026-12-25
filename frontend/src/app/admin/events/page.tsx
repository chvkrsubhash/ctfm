"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Dialog, Field, Load, Message, Tag, values } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { atTime } from "@/lib/text";
import type { EventFull, EventSummary, Page } from "@/lib/types";

export default function AdminEvents() {
  const { can } = useSession();
  const events = useApi<Page<EventSummary>>("/events?everything=true&per_page=100");
  const [making, setMaking] = useState(false);
  useTitle("Events");
  return <>
    <div className="row apart"><h1>Events</h1>{can("event_admin") && <button className="btn" onClick={() => setMaking(true)}>New event</button>}</div>
    <Load from={events}>{(d) => d.items.length === 0 ? <div className="empty"><p>No events yet. A new event stays a draft until you open it.</p></div> : (
      <div className="scroll"><table>
        <thead><tr><th>Event</th><th>State</th><th className="hide-small">Starts</th></tr></thead>
        <tbody>{d.items.map((e) => <tr key={e.id}><td><Link href={`/admin/events/${e.slug}`}><strong className="break">{e.name}</strong></Link></td><td><Tag of={e.phase} /></td><td className="hide-small soft">{e.start_date ? atTime(e.start_date) : "Not set"}</td></tr>)}</tbody>
      </table></div>
    )}</Load>
    {making && <NewEvent onClose={() => setMaking(false)} />}
  </>;
}

function NewEvent({ onClose }: { onClose: () => void }) {
  const { busy, error, run } = useAction();
  const router = useRouter();
  return (
    <Dialog title="New event" onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); const f = values(e.currentTarget); run(async () => { const made = await api<EventFull>("/events", { body: { name: f.name, team_size: Number(f.team_size) } }); router.push(`/admin/events/${made.slug}`); }); }}>
        <Field label="Name"><input name="name" required minLength={3} maxLength={120} autoFocus /></Field>
        <Field label="Players in a team" note="1 means everyone plays alone"><input name="team_size" type="number" min={1} max={20} defaultValue={4} required /></Field>
        <Message kind="bad">{error}</Message>
        <div><button className="btn" disabled={busy}>Create the draft</button></div>
      </form>
    </Dialog>
  );
}
