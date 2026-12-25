"use client";
import Link from "next/link";
import { useNow } from "@/lib/hooks";
import { left, onDay } from "@/lib/text";
import type { EventSummary } from "@/lib/types";
import { Signal } from "./signal";
import { Tag } from "./ui";

export function EventList({ events, extra }: { events: EventSummary[]; extra?: (e: EventSummary) => React.ReactNode }) {
  return (
    <ul className="events">
      {events.map((e) => (
        <li key={e.id}>
          <Link className="event" href={`/events/${e.slug}`}>
            <Signal of={e.name} raised={e.phase === "live"} />
            <div className="stack" style={{ gap: ".35rem" }}>
              <h3>{e.name}</h3>
              {e.description && <p className="soft clamp">{e.description}</p>}
              {extra?.(e)}
            </div>
            <div className="event-side"><Tag of={e.phase} /><When event={e} /></div>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function When({ event: e }: { event: EventSummary }) {
  const now = useNow();
  if (!now) return null;
  const start = e.start_date && new Date(e.start_date).getTime() / 1000, end = e.end_date && new Date(e.end_date).getTime() / 1000;
  const text = e.phase === "live" && end ? `${left(end - now)} left`
    : start && start > now ? (start - now < 172800 ? `Starts in ${left(start - now)}` : `Starts ${onDay(e.start_date!)}`)
      : end && end < now ? onDay(e.end_date!) : null;
  return text ? <span className="small soft nums">{text}</span> : null;
}

export const inTeams = (size: number) => (size === 1 ? "Single players" : `Teams of up to ${size}`);
