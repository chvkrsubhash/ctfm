"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useApi, useNow, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { atTime, left, num } from "@/lib/text";
import type { Announcement, EventFull, Place } from "@/lib/types";
import { inTeams } from "../event-list";
import { Signal } from "../signal";
import { Load, Tabs, Tag, Text } from "../ui";
import { Challenges } from "./challenges";
import { Join } from "./join";
import { Scoreboard } from "./scoreboard";
import { TeamPanel } from "./team";

const tabs: [string, string][] = [["overview", "Overview"], ["challenges", "Challenges"], ["scoreboard", "Scoreboard"], ["team", "Team"], ["announcements", "News"]];

export function EventView({ slug }: { slug: string }) {
  const { me, ready, can } = useSession();
  const event = useApi<EventFull>(ready ? `/events/${encodeURIComponent(slug)}` : null, 30);
  const place = useApi<Place>(me && event.data ? `/events/${event.data.id}/me` : null, 30);
  const asked = useSearchParams().get("tab");
  useTitle(event.data?.name);

  return (
    <div className="wrap" style={{ paddingBottom: "5rem" }}>
      <Load from={event}>{(e) => {
        const shown = tabs.filter(([key]) => key !== "team" || e.team_size > 1);
        const tab = shown.some(([key]) => key === asked) ? asked! : "overview";
        const reload = () => { event.reload(); place.reload(); };
        return <>
          <div className="event-head">
            <Signal of={e.name} raised={e.phase === "live"} />
            <div className="stack" style={{ gap: ".5rem" }}><h1>{e.name}</h1><div className="row"><Tag of={e.phase} /><span className="soft">{inTeams(e.team_size)}</span>
              {can("event_admin", "challenge_author") && <Link href={`/admin/events/${e.slug}`}>Organise</Link>}</div></div>
            <Clock event={e} />
          </div>
          <Tabs items={shown} now={tab} label="Parts of the event" />
          <div style={{ paddingTop: "2rem" }}>
            {tab === "overview" && <Overview event={e} place={place.data} reload={reload} />}
            {tab === "challenges" && <Challenges event={e} place={place.data} reload={reload} />}
            {tab === "scoreboard" && <Scoreboard event={e} isAdmin={!!place.data?.is_admin} />}
            {tab === "team" && <TeamPanel event={e} place={place} reload={reload} />}
            {tab === "announcements" && <News event={e} />}
          </div>
        </>;
      }}</Load>
    </div>
  );
}

function Clock({ event: e }: { event: EventFull }) {
  const now = useNow();
  if (!now) return null;
  const target = e.phase === "live" ? e.end_date : ["registration_open", "upcoming", "draft"].includes(e.phase) ? e.start_date : null;
  const seconds = target ? new Date(target).getTime() / 1000 - now : 0;
  return seconds > 0 ? <div className="clock"><b>{left(seconds)}</b><span className="soft">{e.phase === "live" ? "left to play" : "until the start"}</span></div> : null;
}

function Overview({ event: e, place, reload }: { event: EventFull; place?: Place; reload: () => void }) {
  const facts: [string, React.ReactNode][] = [
    ["Starts", e.start_date ? atTime(e.start_date) : "To be announced"],
    ["Ends", e.end_date ? atTime(e.end_date) : "To be announced"],
    ...(e.registration_end && e.registration_is_open ? [["Registration closes", atTime(e.registration_end)] as [string, string]] : []),
    ["Scoring", e.scoring_type === "dynamic" ? `${num(e.dynamic_score_initial)} points, less with every solve, never below ${num(e.dynamic_score_minimum)}` : "Fixed points for each challenge"],
    ["Tries", `${e.submission_rate_limit} a minute for each challenge`],
    ["Challenges", num(e.counts.challenges)],
    ["Players", num(e.counts.participants) + (e.max_participants ? ` of ${num(e.max_participants)}` : "")],
    ...(e.team_size > 1 ? [["Teams", num(e.counts.teams) + (e.max_teams ? ` of ${num(e.max_teams)}` : "")] as [string, string]] : []),
  ];
  return (
    <div className="two">
      <div className="stack loose">
        <Join event={e} place={place} reload={reload} />
        {e.description && <section className="stack"><h2>About</h2><Text>{e.description}</Text></section>}
        {e.rules && <section className="stack"><h2>Rules</h2><Text>{e.rules}</Text></section>}
      </div>
      <dl className="facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    </div>
  );
}

export function News({ event, tools }: { event: { id: string }; tools?: (a: Announcement, reload: () => void) => React.ReactNode }) {
  const list = useApi<Announcement[]>(`/events/${event.id}/announcements`, 60);
  return <Load from={list}>{(rows) => rows.length === 0 ? <div className="empty"><p>No news yet. Announcements from the organisers appear here.</p></div> : (
    <ul className="lines">{rows.map((a) => (
      <li key={a.id} className="stack" style={{ gap: ".5rem", paddingBlock: "1.4rem" }}>
        <div className="row apart"><h3>{a.title}</h3>{tools?.(a, list.reload)}</div>
        <Text>{a.content}</Text>
        <p className="small soft">{atTime(a.created_at)}{a.is_pinned ? ", pinned" : ""}{a.visibility !== "public" ? ", players only" : ""}</p>
      </li>
    ))}</ul>
  )}</Load>;
}
