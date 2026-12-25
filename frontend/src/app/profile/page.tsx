"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Check, Copy, Field, Load, Message, Password, Waiting, values } from "@/components/ui";
import { api, setToken } from "@/lib/api";
import { useAction, useApi, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { num, onDay, word } from "@/lib/text";
import type { Me } from "@/lib/types";

const codes = "AD AE AF AG AL AM AO AR AT AU AZ BA BB BD BE BF BG BH BI BJ BN BO BR BS BT BW BY BZ CA CD CF CG CH CI CL CM CN CO CR CU CV CY CZ DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FM FR GA GB GD GE GH GM GN GQ GR GT GW GY HK HN HR HT HU ID IE IL IN IQ IR IS IT JM JO JP KE KG KH KI KM KN KP KR KW KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MG MH MK ML MM MN MO MR MT MU MV MW MX MY MZ NA NE NG NI NL NO NP NR NZ OM PA PE PG PH PK PL PS PT PW PY QA RO RS RU RW SA SB SC SD SE SG SI SK SL SM SN SO SR SS ST SV SY SZ TD TG TH TJ TL TM TN TO TR TT TV TW TZ UA UG US UY UZ VA VC VE VN VU WS XK YE ZA ZM ZW".split(" ");

export default function Profile() {
  const { me } = useSession();
  useTitle("Profile and security");
  if (!me) return <div className="wrap"><Waiting /></div>;
  return (
    <div className="wrap page stack loose">
      <div className="stack" style={{ gap: ".4rem" }}><h1 className="break">{me.display_name || me.username}</h1><p className="soft break">@{me.username}, {me.email}{me.is_verified ? "" : " (not confirmed yet)"}</p>
        {me.roles.some((r) => r !== "participant") && <p className="soft">{me.roles.filter((r) => r !== "participant").map(word).join(", ")}</p>}</div>
      <div className="two">
        <div className="stack loose"><About me={me} /><Certificates /></div>
        <div className="stack loose"><ChangePassword /><TwoFactor me={me} /></div>
      </div>
    </div>
  );
}

function About({ me }: { me: Me }) {
  const { busy, error, run } = useAction();
  const { reloadMe } = useSession();
  const [saved, setSaved] = useState(false);
  const countries = useMemo(() => {
    const names = new Intl.DisplayNames(undefined, { type: "region" });
    return codes.map((c) => [c, names.of(c) ?? c]).sort((a, b) => a[1].localeCompare(b[1]));
  }, []);
  return (
    <form className="stack" onChange={() => setSaved(false)} onSubmit={(e) => { e.preventDefault(); const body = values(e.currentTarget); run(async () => { await api("/users/me", { method: "PATCH", body }); await reloadMe(); setSaved(true); }); }}>
      <h2>About you</h2>
      <Field label="Name to show"><input name="display_name" defaultValue={me.display_name ?? ""} maxLength={60} autoComplete="nickname" /></Field>
      <Field label="Bio"><textarea name="bio" defaultValue={me.bio ?? ""} maxLength={500} /></Field>
      <div className="grid2">
        <Field label="Website"><input name="website" type="url" placeholder="https://" defaultValue={me.website ?? ""} maxLength={255} /></Field>
        <Field label="Country"><select name="country" defaultValue={me.country ?? ""}><option value="">Not set</option>{countries.map(([c, n]) => <option key={c} value={c}>{n}</option>)}</select></Field>
      </div>
      <Message kind="bad">{error}</Message>
      <Message kind="good">{saved && "Your profile is saved"}</Message>
      <div><button className="btn" disabled={busy}>Save profile</button></div>
    </form>
  );
}

function Certificates() {
  const list = useApi<{ uid: string; event: string; rank: number; score: number; generated_at: string }[]>("/users/me/certificates");
  return (
    <section className="stack"><h2>Certificates</h2>
      <Load from={list}>{(rows) => rows.length === 0 ? <p className="soft">None yet. You get one when an event you scored in has ended.</p>
        : <ul className="lines">{rows.map((c) => <li key={c.uid} className="row apart"><span><Link href={`/certificates/${c.uid}`}>{c.event}</Link> <span className="soft">place {c.rank}, {num(c.score)} points</span></span><span className="soft small">{onDay(c.generated_at)}</span></li>)}</ul>}</Load>
    </section>
  );
}

function ChangePassword() {
  const { busy, error, run } = useAction();
  const [saved, setSaved] = useState(false);
  return (
    <form className="stack" onSubmit={(e) => { e.preventDefault(); const form = e.currentTarget, body = values(form); setSaved(false); run(async () => { setToken((await api<{ access_token: string }>("/auth/change-password", { body })).access_token); form.reset(); setSaved(true); }); }}>
      <h2>Password</h2>
      <Password name="current_password" label="Current password" autoComplete="current-password" />
      <Password name="new_password" label="New password" autoComplete="new-password" minLength={8} maxLength={128} note="At least 8 characters, with a small letter, a capital letter and a number" />
      <Message kind="bad">{error}</Message>
      <Message kind="good">{saved && "Your password is changed, and every other device is signed out"}</Message>
      <div><button className="btn plain" disabled={busy}>Change password</button></div>
    </form>
  );
}

function TwoFactor({ me }: { me: Me }) {
  const { busy, error, run } = useAction();
  const { reloadMe } = useSession();
  const [setup, setSetup] = useState<{ secret: string; qr_code: string } | null>(null);
  const [backup, setBackup] = useState<string[] | null>(null);
  const [kept, setKept] = useState(false);

  let what: React.ReactNode;
  if (backup) what = <>
    <Message kind="warn">Save these backup codes now. Each works once when you do not have your phone, and they are not shown again.</Message>
    <pre>{backup.join("\n")}</pre><div><Copy text={backup.join("\n")}>Copy the codes</Copy></div>
    <Check label="I have saved the codes" checked={kept} onChange={(e) => setKept(e.target.checked)} />
    <div><button className="btn" disabled={!kept} onClick={() => { setBackup(null); reloadMe(); }}>Done</button></div></>;
  else if (me.totp_enabled) what = <form className="stack" onSubmit={(e) => { e.preventDefault(); const body = values(e.currentTarget); run(async () => { await api("/auth/2fa/disable", { body }); setSetup(null); await reloadMe(); }); }}>
    <p>It is on. You have {me.backup_codes_left} backup codes left.</p>
    <Password name="password" label="Password, to turn it off" autoComplete="current-password" />
    <div><button className="btn danger" disabled={busy}>Turn it off</button></div></form>;
  else if (setup) what = <form className="stack" onSubmit={(e) => { e.preventDefault(); const body = values(e.currentTarget); run(async () => setBackup((await api<{ backup_codes: string[] }>("/auth/2fa/confirm", { body })).backup_codes)); }}>
    <p>Scan this with an authenticator app, then enter the code it shows.</p>
    {/* eslint-disable-next-line @next/next/no-img-element -- made for this visit, never a file */}
    <img src={setup.qr_code} width={200} height={200} alt="QR code for your authenticator app" style={{ background: "#fff" }} />
    <p className="small">Cannot scan it? Enter this key: <code>{setup.secret}</code></p>
    <Field label="Six-digit code"><input name="code" inputMode="numeric" pattern="\d{6}" title="Six digits" maxLength={6} autoComplete="one-time-code" required /></Field>
    <div><button className="btn" disabled={busy}>Turn it on</button></div></form>;
  else what = <><p>Ask for a code from your phone at every sign-in, so a stolen password is not enough.</p>
    <div><button className="btn plain" disabled={busy} onClick={() => run(async () => setSetup(await api("/auth/2fa/setup", { method: "POST" })))}>Set it up</button></div></>;

  return <section className="stack"><h2>Two-factor sign-in</h2>{what}<Message kind="bad">{error}</Message></section>;
}
