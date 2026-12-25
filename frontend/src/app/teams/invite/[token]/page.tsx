"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { Signal } from "@/components/signal";
import { Load, Message } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi, useTitle } from "@/lib/hooks";
import { many } from "@/lib/text";

type Invitation = { team: string; members: number; team_size: number; event: string; slug: string; registered: boolean };

export default function Invite() {
  const { token } = useParams<{ token: string }>();
  const path = `/invitations/${encodeURIComponent(token)}`;
  const invite = useApi<Invitation>(path);
  const { busy, error, run } = useAction();
  const router = useRouter();
  useTitle("Team invitation");
  return (
    <div className="narrow page stack loose">
      <h1>Team invitation</h1>
      <Load from={invite}>{(i) => <>
        <div className="row"><Signal of={i.team} className="big" /><div><h2>{i.team}</h2><p className="soft">{i.event}, {many(i.members, "player")} of {i.team_size}</p></div></div>
        <Message kind="bad">{error}</Message>
        {i.registered ? (
          <div className="row">
            <button className="btn" disabled={busy} onClick={() => run(async () => router.push(`/events/${(await api<{ slug: string }>(`${path}/accept`, { method: "POST" })).slug}?tab=team`))}>Join the team</button>
            <button className="btn plain" disabled={busy} onClick={() => run(async () => { await api(`${path}/decline`, { method: "POST" }); router.push("/dashboard"); })}>No thanks</button>
          </div>
        ) : <><p>Register for the event first. Then come back here, or find the invitation on the event&apos;s team page.</p><Link className="btn" href={`/events/${i.slug}`}>Go to {i.event}</Link></>}
      </>}</Load>
    </div>
  );
}
