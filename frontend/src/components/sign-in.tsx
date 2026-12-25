"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, messageOf } from "@/lib/api";
import { useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { safeNext } from "@/lib/text";
import { Field, Message, Password, values } from "./ui";

export function SignIn() {
  const { me, ready, site, signIn } = useSession();
  const router = useRouter();
  const [needsCode, setNeedsCode] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useTitle("Sign in");

  useEffect(() => {
    if (ready && me) router.replace(safeNext(new URLSearchParams(location.search).get("next")));
  }, [ready, me, router]);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const { identifier, password, totp_code } = values(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await signIn({ identifier: identifier.trim(), password, ...(totp_code && { totp_code: totp_code.trim() }) });
    } catch (x) {
      if (x instanceof ApiError && x.needsCode && !needsCode) setNeedsCode(true);
      else setError(messageOf(x));
      setBusy(false);
    }
  }

  return (
    <div className="narrow page stack loose">
      <h1>Sign in</h1>
      <form className="stack" onSubmit={submit}>
        <Field label="Username or email"><input name="identifier" autoComplete="username" autoCapitalize="none" required maxLength={254} /></Field>
        <Password name="password" label="Password" autoComplete="current-password" />
        {needsCode && <Field label="Code from your authenticator app" note="No phone at hand? Use one of your backup codes"><input name="totp_code" autoComplete="one-time-code" autoFocus required maxLength={20} /></Field>}
        <Message kind="bad">{error}</Message>
        <button className="btn" disabled={busy}>{busy ? "Signing in" : "Sign in"}</button>
      </form>
      <div className="row apart">
        <Link href="/forgot-password">Forgot your password?</Link>
        {site?.registration_open !== false && <Link href="/register">Create an account</Link>}
      </div>
    </div>
  );
}
