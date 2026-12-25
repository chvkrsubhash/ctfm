"use client";
import Link from "next/link";
import { useState } from "react";
import { Field, Message, values } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useTitle } from "@/lib/hooks";

export default function Forgot() {
  const { busy, error, run } = useAction();
  const [said, setSaid] = useState("");
  useTitle("Forgot your password");
  return (
    <div className="narrow page stack loose">
      <div className="stack"><h1>Forgot your password?</h1><p>Enter your email address and we will send you a link to choose a new one.</p></div>
      {said ? <Message kind="good">{said}. It works for one hour.</Message> : (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); const body = values(e.currentTarget); run(async () => setSaid((await api<{ message: string }>("/auth/forgot-password", { body })).message)); }}>
          <Field label="Email"><input name="email" type="email" autoComplete="email" required /></Field>
          <Message kind="bad">{error}</Message>
          <button className="btn" disabled={busy}>Send the link</button>
        </form>
      )}
      <p><Link href="/login">Back to sign in</Link></p>
    </div>
  );
}
