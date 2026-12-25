export const words: Record<string, string> = {
  draft: "Draft", upcoming: "Coming up", registration_open: "Registration open", live: "Running now", ended: "Ended", archived: "Archived",
  published: "Published", hidden: "Hidden", beginner: "Beginner", easy: "Easy", medium: "Medium", hard: "Hard", insane: "Insane",
  pending: "Waiting for approval", approved: "Approved", rejected: "Not accepted", correct: "Correct", incorrect: "Wrong",
  rate_limited: "Too many tries", already_solved: "Already solved", super_admin: "Administrator", event_admin: "Event organiser",
  challenge_author: "Challenge author", moderator: "Moderator", participant: "Player",
};
export const word = (key: string) => words[key] ?? key;

const day = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
const full = new Intl.DateTimeFormat(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" });
const clock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
export const onDay = (iso: string) => day.format(new Date(iso));
export const atTime = (iso: string) => full.format(new Date(iso));
export const atClock = (ms: number) => clock.format(ms);
export const num = (n: number) => n.toLocaleString();
export const many = (n: number, one: string, more = `${one}s`) => `${num(n)} ${n === 1 ? one : more}`;

export function ago(iso: string, now: number) {
  const s = Math.max(0, now - new Date(iso).getTime() / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return many(Math.floor(s / 60), "minute") + " ago";
  if (s < 86400) return many(Math.floor(s / 3600), "hour") + " ago";
  if (s < 86400 * 14) return many(Math.floor(s / 86400), "day") + " ago";
  return onDay(iso);
}

export function left(seconds: number) {
  const s = Math.max(0, Math.floor(seconds)), d = Math.floor(s / 86400), two = (n: number) => String(n).padStart(2, "0");
  const rest = `${two(Math.floor(s / 3600) % 24)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
  return d ? `${many(d, "day")} ${rest}` : rest;
}

export const size = (bytes: number) => bytes < 1024 ? `${bytes} bytes` : bytes < 1048576 ? `${(bytes / 1024).toFixed(1)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;

/** What a date field shows, in the visitor's own time, and back. */
export function toField(iso: string | null) {
  if (!iso) return "";
  const d = new Date(iso);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
export const fromField = (value: string) => (value ? new Date(value).toISOString() : null);

/** Only addresses on this site, so a link cannot send people elsewhere after signing in. */
export const safeNext = (next: string | null) => (next && /^\/(?![/\\])[^\s\\]*$/.test(next) ? next : "/dashboard");
