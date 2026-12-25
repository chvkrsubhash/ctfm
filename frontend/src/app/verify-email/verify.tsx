"use client";
import Link from "next/link";
import { useState } from "react";
import { Message } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";

/** Asks for a press, because mail scanners open every link and would use it up. */
export function Verify({ token }: { token: string }) {
  const { busy, error, run } = useAction();
  const { me, reloadMe } = useSession();
  const [done, setDone] = useState(false);
  useTitle("Confirm your email");
  return (
    <div className="narrow page stack loose">
      <h1>Confirm your email</h1>
      {done ? <><Message kind="good">Your email is confirmed.</Message><Link className="btn" href="/events">See the events</Link></> : <>
        <p>{token ? "Press the button to confirm that this address is yours." : "This link is not complete. Open it again from the email."}</p>
        <Message kind="bad">{error}</Message>
        {token && <button className="btn" disabled={busy} onClick={() => run(async () => { await api("/auth/verify-email", { body: { token } }); setDone(true); if (me) await reloadMe(); })}>Confirm my email</button>}
      </>}
    </div>
  );
}
