"use client";
import { EventList } from "@/components/event-list";
import { Load } from "@/components/ui";
import { useApi, useTitle } from "@/lib/hooks";
import type { EventSummary, Page } from "@/lib/types";

const groups: [string, string[]][] = [["Running now", ["live"]], ["Coming up", ["registration_open", "upcoming"]], ["Past events", ["ended", "archived"]]];

export default function Events() {
  useTitle("Events");
  const events = useApi<Page<EventSummary>>("/events?per_page=100", 60);
  return (
    <div className="wrap page stack loose">
      <h1>Events</h1>
      <Load from={events}>{(data) => data.items.length === 0 ? <div className="empty"><p>There are no events yet. Come back soon.</p></div>
        : groups.map(([title, phases]) => {
          const items = data.items.filter((e) => phases.includes(e.phase));
          return items.length > 0 && <section key={title} className="stack"><h2>{title}</h2><EventList events={items} /></section>;
        })}</Load>
    </div>
  );
}
