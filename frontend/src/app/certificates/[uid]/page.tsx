"use client";
import { useParams } from "next/navigation";
import { Signal } from "@/components/signal";
import { Copy, Load } from "@/components/ui";
import { useApi, useTitle } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { many, num, onDay } from "@/lib/text";

type Certificate = { uid: string; participant: string; team: string | null; event: string; ended: string | null; rank: number; score: number; solve_count: number; generated_at: string };

export default function CertificatePage() {
  const { uid } = useParams<{ uid: string }>();
  const { site } = useSession();
  const cert = useApi<Certificate>(`/certificates/${encodeURIComponent(uid)}`);
  useTitle(cert.data ? `${cert.data.participant}, ${cert.data.event}` : "Certificate");
  return (
    <div className="wrap page stack">
      <Load from={cert}>{(c) => {
        const letters = [...(c.team ?? c.participant).normalize("NFD").replace(/[^A-Za-z]/g, "")].slice(0, 12);
        return <>
          <article className="cert">
            {letters.length > 0 && <ul className="hoist" aria-hidden="true">{letters.map((l, i) => <li key={i}><Signal of={l} /></li>)}</ul>}
            <div className="stack" style={{ gap: ".5rem" }}>
              <p className="lead">{site?.platform_name ?? "CTF Platform"} certifies that</p>
              <h1>{c.participant}</h1>
              <p className="lead" style={{ color: "inherit" }}>finished in place {num(c.rank)} at {c.event}{c.team && c.team !== c.participant ? ` with the team ${c.team}` : ""}, with {many(c.score, "point")} from {many(c.solve_count, "solved challenge")}.</p>
            </div>
            <div className="row apart small soft"><span>{onDay(c.ended ?? c.generated_at)}</span><span className="break">Certificate {c.uid}</span></div>
          </article>
          <div className="row no-print"><button className="btn" onClick={() => print()}>Print or save as PDF</button><Copy text={typeof location === "undefined" ? "" : location.href}>Copy the link</Copy>
            <span className="soft small">Anyone with the link can check this certificate here</span></div>
        </>;
      }}</Load>
    </div>
  );
}
