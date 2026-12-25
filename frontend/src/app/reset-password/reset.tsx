"use client";
import Link from "next/link";
import { useState } from "react";
import { Message, Password, values } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useTitle } from "@/lib/hooks";

export function Reset({ token }: { token: string }) {
  const { busy, error, run } = useAction();
  const [done, setDone] = useState(false);
  useTitle("Choose a new password");
  return (
    <div className="narrow page stack loose">
      <h1>Choose a new password</h1>
      {done ? <><Message kind="good">Your password is changed.</Message><Link className="btn" href="/login">Sign in</Link></>
        : !token ? <p>This link is not complete. Open it again from the email, or <Link href="/forgot-password">ask for a new one</Link>.</p> : (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); const body = { token, ...values(e.currentTarget) }; run(async () => { await api("/auth/reset-password", { body }); setDone(true); }); }}>
            <Password name="new_password" label="New password" autoComplete="new-password" minLength={8} maxLength={128} note="At least 8 characters, with a small letter, a capital letter and a number" />
            <Message kind="bad">{error}</Message>
            <button className="btn" disabled={busy}>Save the password</button>
          </form>
        )}
    </div>
  );
}
