"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { word } from "@/lib/text";

export function Field({ label, note, children }: { label: string; note?: React.ReactNode; children: React.ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{note && <small>{note}</small>}</label>;
}

export function Check({ label, note, ...input }: { label: string; note?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return <label className="check"><input type="checkbox" {...input} /><span>{label}{note && <small>{note}</small>}</span></label>;
}

export function Password({ label, note, ...input }: { label: string; note?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  const [shown, setShown] = useState(false);
  return (
    <div className="field">
      <div className="row apart">
        <label htmlFor={input.name} style={{ fontWeight: 620 }}>{label}</label>
        <button type="button" className="textual small" onClick={() => setShown(!shown)} aria-pressed={shown}>{shown ? "Hide" : "Show"}</button>
      </div>
      <input id={input.name} type={shown ? "text" : "password"} required {...input} />
      {note && <small>{note}</small>}
    </div>
  );
}

export function Message({ kind = "", children }: { kind?: "" | "bad" | "good" | "warn"; children: React.ReactNode }) {
  return children ? <div className={`msg ${kind}`} role={kind === "bad" ? "alert" : "status"}>{children}</div> : null;
}

const tones: Record<string, string> = { live: "on", registration_open: "open", published: "good", approved: "good", correct: "good", pending: "on", rejected: "bad", incorrect: "bad", rate_limited: "bad" };
export const Tag = ({ of }: { of: string }) => <span className={`tag ${tones[of] ?? ""}`}>{word(of)}</span>;

/** While loading, after a failure, and then the content. */
export function Load<T>({ from, children, wait = "Loading" }: { from: { data?: T; error?: string; reload: () => void }; children: (data: T) => React.ReactNode; wait?: string }) {
  if (from.data !== undefined) return <>{children(from.data)}</>;
  if (from.error) return <div className="empty"><p>{from.error}</p><button className="btn plain" onClick={from.reload}>Try again</button></div>;
  return <Waiting text={wait} />;
}

/** The free server sleeps when nobody visits, so say so when it takes long. */
export function Waiting({ text = "Loading" }: { text?: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => { const t = setTimeout(() => setSlow(true), 6000); return () => clearTimeout(t); }, []);
  return <p className="wait" role="status">{slow ? "Still loading. The server may be waking up, which can take a minute" : text}</p>;
}

export function Dialog({ title, onClose, children, bare }: { title: string; onClose: () => void; children: React.ReactNode; bare?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    if (!d.open) d.showModal();
    document.documentElement.style.overflow = "hidden";
    return () => { document.documentElement.style.overflow = ""; };
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onClose={onClose} onMouseDown={(e) => { if (e.target === e.currentTarget) ref.current?.close(); }}>
      <div className="sheet">
        {!bare && <div className="sheet-head"><div><h2>{title}</h2></div><CloseButton /></div>}
        {children}
      </div>
    </dialog>
  );
}

export function CloseButton() {
  return (
    <button type="button" className="icon" aria-label="Close" onClick={(e) => e.currentTarget.closest("dialog")?.close()}>
      <svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18" /></svg>
    </button>
  );
}

/** A button that asks once more before it does something that cannot be undone. */
export function Confirm({ children, question, yes, onYes, busy, className = "btn danger tight" }: { children: React.ReactNode; question: string; yes: string; onYes: () => Promise<unknown> | void; busy?: boolean; className?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className={className} disabled={busy} onClick={() => setOpen(true)}>{children}</button>
      {open && (
        <Dialog title={question} onClose={() => setOpen(false)}>
          <div className="row">
            <button type="button" className="btn danger" onClick={() => { setOpen(false); onYes(); }}>{yes}</button>
            <button type="button" className="btn plain" onClick={() => setOpen(false)}>Cancel</button>
          </div>
        </Dialog>
      )}
    </>
  );
}

export function Copy({ text, children = "Copy" }: { text: string; children?: React.ReactNode }) {
  const [done, setDone] = useState(false);
  return <button type="button" className="btn plain tight" onClick={() => navigator.clipboard.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1800); }, () => {})}>{done ? "Copied" : children}</button>;
}

export function Pager({ page, pages, go }: { page: number; pages: number; go: (page: number) => void }) {
  if (pages < 2) return null;
  return (
    <nav className="row" aria-label="Pages">
      <button className="btn plain tight" disabled={page <= 1} onClick={() => go(page - 1)}>Previous</button>
      <span className="soft">Page {page} of {pages}</span>
      <button className="btn plain tight" disabled={page >= pages} onClick={() => go(page + 1)}>Next</button>
    </nav>
  );
}

/** Plain text with paragraphs, ``` blocks, `code` and web addresses. Never HTML. */
export function Text({ children }: { children: string }) {
  return (
    <div className="prose">
      {children.split(/```(?:\w*\n)?/).map((part, i) => i % 2 ? <pre key={i}>{part.replace(/\n$/, "")}</pre>
        : part.split(/\n{2,}/).filter((p) => p.trim()).map((p, j) => <p key={`${i}-${j}`} className="break" style={{ whiteSpace: "pre-wrap" }}>{inline(p.trim())}</p>))}
    </div>
  );
}
function inline(text: string) {
  return text.split(/(`[^`\n]+`|https?:\/\/[^\s<>"')]+)/).map((t, i) => i % 2 === 0 ? t
    : t[0] === "`" ? <code key={i}>{t.slice(1, -1)}</code> : <a key={i} href={t} target="_blank" rel="noopener noreferrer nofollow">{t}</a>);
}

export function Tabs({ items, now, label }: { items: [key: string, label: string][]; now: string; label: string }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {   // on a phone the chosen tab may be outside the view
    const row = ref.current, tab = row?.querySelector<HTMLElement>("[aria-current]");
    if (row && tab) row.scrollLeft = tab.offsetLeft - row.offsetLeft - (row.clientWidth - tab.offsetWidth) / 2;
  }, [now]);
  return <nav className="tabs" aria-label={label} ref={ref}>
    {items.map(([key, text]) => <Link key={key} href={`?tab=${key}`} scroll={false} aria-current={key === now ? "page" : undefined}>{text}</Link>)}
  </nav>;
}

/** The value of a form's fields by name. */
export function values(form: HTMLFormElement) {
  return Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, typeof v === "string" ? v : ""])) as Record<string, string>;
}
