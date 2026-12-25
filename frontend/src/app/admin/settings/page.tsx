"use client";
import { useState } from "react";
import { Check, Field, Load, Message, values } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";

type Settings = { platform_name: string; registration_open: boolean; email_verification_required: boolean; maintenance_mode: boolean; email_enabled: boolean; storage: string };
const places: Record<string, string> = { database: "in the database", local: "on the server's own disk. Many hosts empty it at each restart", s3: "in the storage bucket" };

export default function SettingsPage() {
  const { reloadSite } = useSession();
  const now = useApi<Settings>("/admin/settings");
  const { busy, error, run } = useAction();
  const [saved, setSaved] = useState(false);
  useTitle("Settings");
  return <>
    <h1>Settings</h1>
    <Load from={now}>{(s) => (
      <form className="stack loose" onChange={() => setSaved(false)} onSubmit={(e) => { e.preventDefault(); const f = values(e.currentTarget); run(async () => {
        await api("/admin/settings", { method: "PATCH", body: { platform_name: f.platform_name, registration_open: !!f.registration_open, maintenance_mode: !!f.maintenance_mode, ...(s.email_enabled && { email_verification_required: !!f.email_verification_required }) } });
        await reloadSite(); setSaved(true); }); }}>
        <Field label="Name of the site" note="Its first letter picks the flag at the top"><input name="platform_name" defaultValue={s.platform_name} required maxLength={60} style={{ maxWidth: "24rem" }} /></Field>
        <div className="stack">
          <Check name="registration_open" label="People can create accounts" defaultChecked={s.registration_open} />
          <Check name="email_verification_required" label="Players confirm their email before they register for an event" note={s.email_enabled ? undefined : "Needs email. Set RESEND_API_KEY on the server first"} disabled={!s.email_enabled} defaultChecked={s.email_verification_required} />
          <Check name="maintenance_mode" label="Close the site for maintenance" note="Organisers can still use it" defaultChecked={s.maintenance_mode} />
        </div>
        <dl className="facts" style={{ maxWidth: "36rem" }}><div><dt>Email</dt><dd>{s.email_enabled ? "On" : "Off. Password resets do not work without it"}</dd></div><div><dt>Challenge files</dt><dd>Kept {places[s.storage] ?? s.storage}</dd></div></dl>
        <div className="stack"><Message kind="bad">{error}</Message><Message kind="good">{saved && "The settings are saved"}</Message><div><button className="btn" disabled={busy}>Save the settings</button></div></div>
      </form>)}</Load>
  </>;
}
