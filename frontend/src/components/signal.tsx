/**
 * The International Code of Signals has a flag for every letter. A category, an event
 * and a team fly the flag of their first letter. A flag that is not raised is an outline;
 * capturing a challenge fills it with colour.
 */
const R = "#d3222a", B = "#0a47b8", Y = "#ffc61a", W = "#ffffff", K = "#14181f";
const box = (x: number, y: number, w: number, h: number, f: string) => ({ d: `M${x} ${y}h${w}v${h}h${-w}z`, f });
const shape = (d: string, f: string) => ({ d, f });
const quarters = (a: string, b: string) => [box(0, 0, 15, 12, a), box(15, 0, 15, 12, b), box(0, 12, 15, 12, b), box(15, 12, 15, 12, a)];
const saltire = "M0 0h5L15 8 25 0h5v4l-10 8 10 8v4h-5L15 16 5 24H0v-4l10-8L0 4z";
const cross = "M12 0h6v9h12v6H18v9h-6v-9H0V9h12z";

const flags: Record<string, { d: string; f: string }[]> = {
  a: [box(0, 0, 13, 24, W), shape("M13 0h17l-7 12 7 12H13z", B)],
  b: [shape("M0 0h30l-7 12 7 12H0z", R)],
  c: [box(0, 0, 30, 24, W), box(0, 0, 30, 5, B), box(0, 19, 30, 5, B), box(0, 9.5, 30, 5, R)],
  d: [box(0, 0, 30, 24, Y), box(0, 6, 30, 12, B)],
  e: [box(0, 0, 30, 12, B), box(0, 12, 30, 12, R)],
  f: [box(0, 0, 30, 24, W), shape("M15 0l15 12-15 12L0 12z", R)],
  g: [0, 1, 2, 3, 4, 5].map((i) => box(i * 5, 0, 5, 24, i % 2 ? B : Y)),
  h: [box(0, 0, 15, 24, W), box(15, 0, 15, 24, R)],
  i: [box(0, 0, 30, 24, Y), shape("M15 6a6 6 0 1 1 0 12a6 6 0 1 1 0-12z", K)],
  j: [box(0, 0, 30, 24, B), box(0, 8, 30, 8, W)],
  k: [box(0, 0, 15, 24, Y), box(15, 0, 15, 24, B)],
  l: quarters(Y, K),
  m: [box(0, 0, 30, 24, B), shape(saltire, W)],
  n: [0, 1, 2, 3].flatMap((r) => [0, 1, 2, 3].map((c) => box(c * 7.5, r * 6, 7.5, 6, (r + c) % 2 ? W : B))),
  o: [shape("M0 0h30v24z", R), shape("M0 0l30 24H0z", Y)],
  p: [box(0, 0, 30, 24, B), box(9, 7, 12, 10, W)],
  q: [box(0, 0, 30, 24, Y)],
  r: [box(0, 0, 30, 24, R), shape(cross, Y)],
  s: [box(0, 0, 30, 24, W), box(9, 7, 12, 10, B)],
  t: [box(0, 0, 10, 24, R), box(10, 0, 10, 24, W), box(20, 0, 10, 24, B)],
  u: quarters(R, W),
  v: [box(0, 0, 30, 24, W), shape(saltire, R)],
  w: [box(0, 0, 30, 24, B), box(5, 4, 20, 16, W), box(10, 8, 10, 8, R)],
  x: [box(0, 0, 30, 24, W), shape(cross, B)],
  y: [box(0, 0, 30, 24, Y), shape("M0 6V0h7.5z", R), shape("M15 0h7.5L0 18v-6z", R), shape("M30 0v6L7.5 24H0z", R), shape("M30 12v6l-7.5 6H15z", R)],
  z: [shape("M0 0h30L15 12z", Y), shape("M0 0l15 12L0 24z", K), shape("M30 0v24L15 12z", B), shape("M0 24l15-12 15 12z", R)],
};
const swallowtail = "M0 0h30l-7 12 7 12H0z";

export function Signal({ of, raised = true, className = "" }: { of: string; raised?: boolean; className?: string }) {
  const letter = of.normalize("NFD").toLowerCase().match(/[a-z]/)?.[0] ?? "";
  const edge = letter === "a" || letter === "b" ? swallowtail : "M0 0h30v24H0z";
  return (
    <svg className={`signal ${raised ? "raised" : "furled"} ${className}`} viewBox="-1 -1 32 26" aria-hidden="true">
      {(flags[letter] ?? [box(0, 0, 30, 24, W)]).map((s, i) => <path key={i} d={s.d} fill={s.f} />)}
      <path className="edge" d={edge} />
    </svg>
  );
}
