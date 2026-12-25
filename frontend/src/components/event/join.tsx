"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { atTime } from "@/lib/text";
import type { EventFull, Place } from "@/lib/types";
import { Confirm, Message } from "../ui";

/** The one thing to do next in this event. */
export function Join({ event: e, place, reload }: { event: EventFull; place?: Place; reload: () => void }) {
  const { me, ready } = useSession();
  const { busy, error, run } = useAction();
  const path = usePathname();
  const act = (method: string) => run(async () => { await api(`/events/${e.id}/register`, { method }); reload(); });
  const over = e.phase === "ended" || e.phase === "archived";

  let what: React.ReactNode;
  if (!ready || (me && !place)) return null;
  else if (place?.is_organiser) what = <p>You organise this site, so you can see everything here but cannot compete.</p>;
  else if (over) what = <><p>This event is over. The challenges stay open to read, but flags no longer count.</p><div className="row"><Link className="btn" href="?tab=scoreboard">See the final scoreboard</Link></div></>;
  else if (!me) what = e.registration_is_open
    ? <><p>Sign in to register for this event.</p><div className="row"><Link className="btn" href={`/login?next=${encodeURIComponent(path)}`}>Sign in</Link><Link className="btn plain" href={`/register?next=${encodeURIComponent(path)}`}>Create an account</Link></div></>
    : <p>Registration is closed{opens(e)}.</p>;
  else if (!place!.registration) what = e.registration_is_open
    ? <><p>{e.require_approval ? "An organiser approves each player for this event." : "You are not registered yet."}</p><div className="row"><button className="btn" disabled={busy} onClick={() => act("POST")}>{e.require_approval ? "Ask to join" : "Register"}</button></div></>
    : <p>Registration is closed{opens(e)}.</p>;
  else if (place!.registration === "pending") what = <><p>You asked to join. You will get a notification when an organiser has decided.</p>{e.phase !== "live" && <Leave busy={busy} act={act} />}</>;
  else if (place!.registration === "rejected") what = <p>The organisers did not accept your registration for this event.</p>;
  else if (!place!.team) what = <><p>You are registered. Now make a team or join one{e.phase === "live" ? ", so your flags count" : ""}.</p><div className="row"><Link className="btn" href="?tab=team">Choose a team</Link>{e.phase !== "live" && <Leave busy={busy} act={act} />}</div></>;
  else what = e.phase === "live"
    ? <><p>The event is running.{e.team_size > 1 && <> You play for <strong>{place!.team.name}</strong>.</>}</p><div className="row"><Link className="btn" href="?tab=challenges">Open the challenges</Link></div></>
    : <><p>You are ready.{e.team_size > 1 && <> You play for <strong>{place!.team.name}</strong>.</>} The challenges open when the event starts.</p>{e.team_size === 1 && <Leave busy={busy} act={act} />}</>;

  return <section className="stack">{what}<Message kind="bad">{error}</Message></section>;
}

const opens = (e: EventFull) => (e.registration_start && new Date(e.registration_start) > new Date() ? `. It opens ${atTime(e.registration_start)}` : "");

const Leave = ({ busy, act }: { busy: boolean; act: (m: string) => void }) => (
  <div><Confirm className="btn plain" busy={busy} question="Withdraw from this event?" yes="Withdraw" onYes={() => act("DELETE")}>Withdraw</Confirm></div>
);
