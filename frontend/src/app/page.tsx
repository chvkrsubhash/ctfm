"use client";
import Link from "next/link";
import { EventList } from "@/components/event-list";
import { Signal } from "@/components/signal";
import { Load } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import type { EventSummary, Page } from "@/lib/types";

const order = { live: 0, registration_open: 1, upcoming: 2 } as Record<string, number>;

export default function Home() {
  const { me, site } = useSession();
  const events = useApi<Page<EventSummary>>("/events?per_page=100");
  return (
    <>
      <section className="wrap hero">
        <ul className="hoist" aria-label="Capture the flag, in signal flags">
          {[..."capture the flag"].map((c, i) => c === " " ? <li key={i} className="gap" aria-hidden="true" /> : <li key={i} aria-hidden="true"><Signal of={c} /><span>{c.toUpperCase()}</span></li>)}
        </ul>
        <div className="hero-text">
          <h1>Find the flag before they do</h1>
          <div className="stack">
            <p className="lead">Break a cipher, read a packet, look twice at a web page. Every puzzle hides a line of text called a flag. Hand it in and your team scores.</p>
            <div className="row">
              {!me && site?.registration_open !== false && <Link className="btn" href="/register">Create an account</Link>}
              {me ? <Link className="btn" href="/dashboard">Go to my events</Link> : <Link className="btn plain" href="/events">See the events</Link>}
            </div>
          </div>
        </div>
      </section>
      <section className="wrap stack" style={{ paddingBottom: "4rem" }}>
        <h2>On now and next</h2>
        <Load from={events}>{(data) => {
          const next = data.items.filter((e) => e.phase in order).sort((a, b) => order[a.phase] - order[b.phase]).slice(0, 4);
          return <>{next.length ? <EventList events={next} /> : <div className="empty"><p>Nothing is planned right now. Past events stay open to read and practise.</p></div>}
            <p><Link href="/events">All events</Link></p></>;
        }}</Load>
      </section>
      <section className="band">
        <div className="wrap stack loose">
          <h2>How an event works</h2>
          <ol className="steps">
            <li><h3>Register and form a team</h3><p>Start a team and share its code with friends, or join one with the code you were given.</p></li>
            <li><h3>Solve and hand in flags</h3><p>The challenges open when the event starts. A flag looks like <code>flag&#123;something&#125;</code>. Stuck? A hint costs a few points.</p></li>
            <li><h3>Watch the scoreboard</h3><p>Points count at once. When two teams are level, the one that got there first is ahead.</p></li>
          </ol>
        </div>
      </section>
    </>
  );
}
