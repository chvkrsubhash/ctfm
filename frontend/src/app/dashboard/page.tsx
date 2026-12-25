"use client";
import Link from "next/link";
import { EventList } from "@/components/event-list";
import { Load, Tag } from "@/components/ui";
import { useApi, useTitle } from "@/lib/hooks";
import { num } from "@/lib/text";
import type { EventSummary } from "@/lib/types";

type Mine = { event: EventSummary; registration: string; team: { name: string; rank: number | null; points: number } | null };

export default function Dashboard() {
  useTitle("My events");
  const mine = useApi<Mine[]>("/users/me/events", 60);
  return (
    <div className="wrap page stack loose">
      <h1>My events</h1>
      <Load from={mine}>{(rows) => rows.length === 0
        ? <div className="empty"><p>You have not registered for an event yet.</p><Link className="btn" href="/events">Find an event</Link></div>
        : <EventList events={rows.map((r) => r.event)} extra={(e) => {
          const r = rows.find((x) => x.event.id === e.id)!;
          if (r.registration !== "approved") return <Tag of={r.registration} />;
          if (!r.team) return <p>You have no team yet. Open the event to make or join one</p>;
          return <p><strong>{r.team.name}</strong>{r.team.rank && r.team.points > 0 ? `, place ${r.team.rank} with ${num(r.team.points)} points` : ", no points yet"}</p>;
        }} />}</Load>
    </div>
  );
}
