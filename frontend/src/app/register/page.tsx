"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Field, Message, Password, values } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { safeNext } from "@/lib/text";

export default function Register() {
  const { me, ready, site, signIn } = useSession();
  const { busy, error, run } = useAction();
  const router = useRouter();
  useTitle("Create an account");
  useEffect(() => {
    if (ready && me) router.replace(safeNext(new URLSearchParams(location.search).get("next") ?? "/events"));
  }, [ready, me, router]);

  if (site && !site.registration_open) {
    return <div className="narrow page stack"><h1>Sign-up is closed</h1><p>The organisers are not taking new accounts right now.</p><p><Link href="/login">Sign in</Link> if you already have one.</p></div>;
  }
  return (
    <div className="narrow page stack loose">
      <h1>Create an account</h1>
      <form className="stack" onSubmit={(e) => {
        e.preventDefault();
        const body = values(e.currentTarget);
        run(async () => {
          await api("/auth/register", { body: { ...body, email: body.email.trim(), username: body.username.trim(), display_name: body.display_name.trim() || null } });
          await signIn({ identifier: body.username.trim(), password: body.password });
        });
      }}>
        <Field label="Username" note="3 to 30 letters, numbers, - or _"><input name="username" autoComplete="username" autoCapitalize="none" pattern="[A-Za-z0-9_\-]{3,30}" title="3 to 30 letters, numbers, - or _" required /></Field>
        <Field label="Name to show (optional)"><input name="display_name" autoComplete="nickname" maxLength={60} /></Field>
        <Field label="Email"><input name="email" type="email" autoComplete="email" required /></Field>
        <Password name="password" label="Password" autoComplete="new-password" minLength={8} maxLength={128} note="At least 8 characters, with a small letter, a capital letter and a number" />
        <Message kind="bad">{error}</Message>
        <button className="btn" disabled={busy}>{busy ? "Creating your account" : "Create account"}</button>
      </form>
      <p>Already have an account? <Link href="/login">Sign in</Link></p>
    </div>
  );
}
