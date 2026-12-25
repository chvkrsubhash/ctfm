"use client";
import { useEffect, useRef, useState } from "react";
import { useNow } from "@/lib/hooks";
import { atClock, num } from "@/lib/text";
import type { Series } from "@/lib/types";

const H = 270, top = 12, bottom = 26, leftSpace = 44;

/** The points of the first five teams over time. Points change in steps, so the lines do too. */
export function Chart({ series, starts, ends }: { series: Series[]; starts: string | null; ends: string | null }) {
  const holder = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(900);
  const [at, setAt] = useState<number | null>(null);
  const now = useNow();
  useEffect(() => {
    const seen = new ResizeObserver(([entry]) => setW(Math.max(260, entry.contentRect.width)));
    seen.observe(holder.current!);
    return () => seen.disconnect();
  }, []);

  // A team keeps its colour when places change: colours follow the names, not the ranking
  const color = new Map([...series].sort((a, b) => a.team_id.localeCompare(b.team_id)).map((s, i) => [s.team_id, `var(--s${i + 1})`]));
  const lines = series.map((s) => ({ ...s, points: s.steps.map(([t, p]) => [new Date(t).getTime(), p] as const) }));
  const all = lines.flatMap((l) => l.points);
  const t0 = Math.min(starts ? new Date(starts).getTime() : Infinity, ...all.map((p) => p[0]));
  const t1 = Math.max(ends ? Math.min(new Date(ends).getTime(), now * 1000 || Infinity) : now * 1000, t0 + 60000, ...all.map((p) => p[0]));
  const most = Math.max(1, ...all.map((p) => p[1]));
  const unit = [1, 2, 5, 10].map((m) => m * 10 ** Math.floor(Math.log10(most / 4 || 1))).find((u) => most / u <= 4.5) ?? most;
  const max = Math.ceil(most / unit) * unit;
  const x = (t: number) => leftSpace + ((t - t0) / (t1 - t0)) * (w - leftSpace - 8);
  const y = (p: number) => top + (1 - Math.max(0, p) / max) * (H - top - bottom);
  const worth = (l: (typeof lines)[number], t: number) => l.points.findLast((p) => p[0] <= t)?.[1] ?? 0;
  const ticks = w < 520 ? 3 : 6;
  const days = t1 - t0 > 86400000 * 1.5;
  const label = (t: number) => (days ? new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : atClock(t));
  const time = at === null ? null : t0 + ((at - leftSpace) / (w - leftSpace - 8)) * (t1 - t0);
  const move = (e: React.PointerEvent) => { const box = holder.current!.getBoundingClientRect(); setAt(Math.min(w - 8, Math.max(leftSpace, e.clientX - box.left))); };

  return (
    <figure className="stack" style={{ gap: ".9rem" }}>
      <figcaption><h2>Points over time</h2></figcaption>
      <ul className="key">{lines.map((l) => <li key={l.team_id}><i style={{ background: color.get(l.team_id) }} />{l.team_name}</li>)}</ul>
      <div className="chart" ref={holder} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
        <svg viewBox={`0 0 ${w} ${H}`} role="img" aria-label="Points of the first five teams over time. The table below has the current points.">
          {Array.from({ length: Math.round(max / unit) + 1 }, (_, i) => i * unit).map((p) => <g key={p}><line className="grid" x1={leftSpace} x2={w - 8} y1={y(p)} y2={y(p)} /><text x={leftSpace - 8} y={y(p) + 4} textAnchor="end">{num(p)}</text></g>)}
          {Array.from({ length: ticks }, (_, i) => t0 + ((t1 - t0) * i) / (ticks - 1)).map((t, i) => <text key={i} x={x(t)} y={H - 6} textAnchor={i === 0 ? "start" : i === ticks - 1 ? "end" : "middle"}>{label(t)}</text>)}
          {lines.toReversed().map((l) => <path key={l.team_id} className="line" stroke={color.get(l.team_id)} d={`M${x(t0)} ${y(0)}${l.points.map(([t, p]) => `H${x(t).toFixed(1)}V${y(p).toFixed(1)}`).join("")}H${x(t1)}`} />)}
          {time !== null && <><line x1={at!} x2={at!} y1={top} y2={H - bottom} stroke="var(--strong)" />{lines.map((l) => <circle key={l.team_id} cx={at!} cy={y(worth(l, time))} r="4.5" fill={color.get(l.team_id)} stroke="var(--bg)" strokeWidth="2" />)}</>}
        </svg>
        {time !== null && <div className="tip" style={at! > w / 2 ? { right: w - at! + 12 } : { left: at! + 12 }}><strong>{days && `${label(time)} `}{atClock(time)}</strong><ul>{[...lines].sort((a, b) => worth(b, time) - worth(a, time)).map((l) => <li key={l.team_id}><i style={{ background: color.get(l.team_id), width: ".7rem", height: ".7rem" }} />{l.team_name}<b className="nums">{num(worth(l, time))}</b></li>)}</ul></div>}
      </div>
    </figure>
  );
}
