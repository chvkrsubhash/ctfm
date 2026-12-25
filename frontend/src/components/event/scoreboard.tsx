"use client";
import { useState } from "react";
import { useApi, useNow } from "@/lib/hooks";
import { ago, atTime, num } from "@/lib/text";
import type { Board, EventFull, Row } from "@/lib/types";
import { Signal } from "../signal";
import { Load, Message, Pager } from "../ui";
import { Chart } from "./chart";

export function Scoreboard({ event, isAdmin }: { event: EventFull; isAdmin: boolean }) {
  const [page, setPage] = useState(1);
  const [live, setLive] = useState(false);
  const board = useApi<Board>(`/events/${event.id}/leaderboard?page=${page}&live=${live}`, event.phase === "live" ? 15 : 0);
  const now = useNow();

  const line = (r: Row, mine: boolean) => (
    <tr key={r.team_id} className={mine ? "me" : ""}>
      <td className="rank">{r.rank}</td>
      <td><span className="team"><Signal of={r.team_name} raised={r.points > 0} /><span className="break">{r.team_name}{mine && <span className="soft"> (you)</span>}</span></span></td>
      <td className="r">{r.solves}</td>
      <td className="r hide-small soft">{r.last_solve_at ? ago(r.last_solve_at, now) : "None yet"}</td>
      <td className="r"><strong>{num(r.points)}</strong></td>
    </tr>
  );
  return <Load from={board}>{(b) => (
    <div className="stack loose">
      {b.is_frozen && <Message kind="warn">
        <div className="row apart"><span>{b.showing_live ? "Players see the scoreboard as it was when you froze it. This is the real one." : `The scoreboard was frozen${b.frozen_at ? ` on ${atTime(b.frozen_at)}` : ""}. Flags still count, and the result is shown when it opens again.`}</span>
          {isAdmin && <button className="btn plain tight" onClick={() => setLive(!live)}>{live ? "Show what players see" : "Show the real scores"}</button>}</div>
      </Message>}
      {b.total === 0 ? <div className="empty"><p>No teams yet. They appear here as soon as they are formed.</p></div> : <>
        {b.chart.length > 0 && page === 1 && <Chart series={b.chart} starts={b.starts} ends={event.phase === "live" && !(b.is_frozen && !b.showing_live) ? null : (b.is_frozen && !b.showing_live && b.frozen_at) || event.end_date} />}
        <div className="scroll"><table>
          <thead><tr><th className="rank">Place</th><th>Team</th><th className="r">Solves</th><th className="r hide-small">Last solve</th><th className="r">Points</th></tr></thead>
          <tbody>
            {b.items.map((r) => line(r, r.team_id === b.mine?.team_id))}
            {b.mine && !b.items.some((r) => r.team_id === b.mine!.team_id) && line(b.mine, true)}
          </tbody>
        </table></div>
        <Pager page={b.page} pages={b.pages} go={setPage} />
      </>}
    </div>
  )}</Load>;
}
