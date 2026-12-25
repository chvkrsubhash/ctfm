"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { useSession } from "@/lib/session";
import { many, num, size, word } from "@/lib/text";
import type { Category, Challenge, EventFull } from "@/lib/types";
import { Signal } from "../signal";
import { Check, Confirm, Dialog, Field, Load, Message, Tag, values } from "../ui";

export function ManageChallenges({ event }: { event: EventFull }) {
  const { me, can } = useSession();
  const list = useApi<{ items: Challenge[] }>(`/events/${event.id}/challenges`);
  const categories = useApi<Category[]>(`/events/${event.id}/categories`);
  const { busy, error, run } = useAction();
  const [open, setOpen] = useState<string | null>(null);
  const chosen = list.data?.items.find((c) => c.id === open);
  return (
    <div className="stack loose">
      <section className="stack">
        <h2>Categories</h2>
        {!!categories.data?.length && <ul className="lines">{categories.data.map((c) => <li key={c.id} className="row apart"><span className="team"><Signal of={c.name} />{c.name}</span>{can("event_admin") && <Confirm busy={busy} question={`Delete the category ${c.name}? Its challenges stay, without a category.`} yes="Delete" onYes={() => run(async () => { await api(`/events/${event.id}/categories/${c.id}`, { method: "DELETE" }); await Promise.all([categories.reload(), list.reload()]); })}>Delete</Confirm>}</li>)}</ul>}
        <form className="answer" onSubmit={(e) => { e.preventDefault(); const form = e.currentTarget, body = values(form); run(async () => { await api(`/events/${event.id}/categories`, { body }); form.reset(); await categories.reload(); }); }}>
          <input name="name" aria-label="Name of a new category" placeholder="Web, Crypto, Forensics..." required minLength={2} maxLength={60} style={{ fontFamily: "inherit", maxWidth: "22rem" }} /><button className="btn plain" disabled={busy}>Add</button>
        </form>
        <Message kind="bad">{error}</Message>
      </section>
      <section className="stack">
        <div className="row apart"><h2>Challenges</h2><button className="btn" onClick={() => setOpen("new")}>New challenge</button></div>
        <Load from={list}>{(d) => d.items.length === 0 ? <div className="empty"><p>No challenges yet. A new one stays a draft until you publish it.</p></div> : (
          <div className="scroll"><table><thead><tr><th>Challenge</th><th>State</th><th className="r">Points</th><th className="r hide-small">Solves</th><th><span className="vh">Change</span></th></tr></thead><tbody>
            {d.items.map((c) => <tr key={c.id}><td><span className="team"><Signal of={c.category?.name ?? "Other"} /><span className="break">{c.name}<span className="soft small" style={{ display: "block", fontWeight: 400 }}>{c.category?.name ?? "No category"}, {word(c.difficulty).toLowerCase()}</span></span></span></td>
              <td><Tag of={c.status!} /></td><td className="r">{num(c.value)}</td><td className="r hide-small">{num(c.solve_count)}</td>
              <td className="r">{(can("event_admin") || c.author_id === me?.id) && <button className="btn plain tight" onClick={() => setOpen(c.id)} aria-label={`Edit ${c.name}`}>Edit</button>}</td></tr>)}
          </tbody></table></div>)}</Load>
      </section>
      {(open === "new" || chosen) && <Editor key={open} event={event} c={chosen} categories={categories.data ?? []} onClose={() => setOpen(null)} reload={list.reload} opened={setOpen} />}
    </div>
  );
}

function Editor({ event, c, categories, onClose, reload, opened }: { event: EventFull; c?: Challenge; categories: Category[]; onClose: () => void; reload: () => Promise<void>; opened: (id: string) => void }) {
  const { busy, error, run } = useAction();
  const [saved, setSaved] = useState("");
  const base = `/challenges/${c?.id}`;
  const act = (said: string, work: () => Promise<unknown>) => { setSaved(""); return run(async () => { await work(); await reload(); setSaved(said); }); };
  const save = (form: HTMLFormElement) => {
    const f = values(form);
    const body = { name: f.name, description: f.description || null, difficulty: f.difficulty, category_id: f.category_id || null, status: f.status, ...(f.points && { points: Number(f.points) }) };
    if (c) act("Saved", () => api(base, { method: "PATCH", body }));
    else run(async () => { const made = await api<Challenge>(`/events/${event.id}/challenges`, { body: { ...body, flag: f.flag || null, is_case_sensitive: !f.loose } }); await reload(); opened(made.id); });
  };
  return (
    <Dialog title={c ? c.name : "New challenge"} onClose={onClose}>
      <form className="stack" onChange={() => setSaved("")} onSubmit={(e) => { e.preventDefault(); save(e.currentTarget); }}>
        <Field label="Name"><input name="name" defaultValue={c?.name} required minLength={2} maxLength={120} /></Field>
        <Field label="Description" note="Put ``` around code, and ` around short pieces of it"><textarea name="description" rows={7} defaultValue={c?.description ?? ""} maxLength={20000} /></Field>
        <div className="grid2" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 11rem), 1fr))" }}>
          <Field label="Category"><select name="category_id" defaultValue={c?.category?.id ?? ""}><option value="">None</option>{categories.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>
          <Field label="Difficulty"><select name="difficulty" defaultValue={c?.difficulty ?? "medium"}>{["beginner", "easy", "medium", "hard", "insane"].map((d) => <option key={d} value={d}>{word(d)}</option>)}</select></Field>
          {event.scoring_type === "static" && <Field label="Points"><input name="points" type="number" min={0} max={100000} defaultValue={c?.points ?? 100} required /></Field>}
          <Field label="State"><select name="status" defaultValue={c?.status ?? "draft"}>{["draft", "published", "hidden", "archived"].map((s) => <option key={s} value={s}>{word(s)}</option>)}</select></Field>
        </div>
        {!c && <><Field label="Flag" note="Stored in a form that nobody can read back, so keep your own copy"><input name="flag" className="code" placeholder="flag{...}" maxLength={500} autoComplete="off" spellCheck={false} /></Field><Check name="loose" label="Ignore capital letters" /></>}
        <Message kind="bad">{error}</Message>
        <Message kind="good">{saved}</Message>
        <div className="row apart"><button className="btn" disabled={busy}>{c ? "Save the challenge" : "Create the challenge"}</button>
          {c && <Confirm className="btn danger" busy={busy} question={`Delete ${c.name}? Teams lose the points they earned with it.`} yes="Delete the challenge" onYes={() => run(async () => { await api(base, { method: "DELETE" }); await reload(); onClose(); })}>Delete</Confirm>}</div>
      </form>
      {c && <>
        <Part title="Flags" items={c.flags!.map((f, i) => ({ id: f.id, text: `Flag ${i + 1}${f.is_case_sensitive ? "" : ", capitals ignored"}` }))} busy={busy} remove={(id) => act("Flag deleted", () => api(`${base}/flags/${id}`, { method: "DELETE" }))}
          add={(f) => act("Flag added", () => api(`${base}/flags`, { body: { flag_value: f.flag, is_case_sensitive: !f.loose } }))}>
          <Field label="Another accepted flag"><input name="flag" className="code" required maxLength={500} autoComplete="off" spellCheck={false} /></Field><Check name="loose" label="Ignore capital letters" /></Part>
        <Part title="Hints" items={c.hints.map((h) => ({ id: h.id, text: `${h.content} (${h.cost ? many(h.cost, "point") : "free"})` }))} busy={busy} remove={(id) => act("Hint deleted", () => api(`${base}/hints/${id}`, { method: "DELETE" }))}
          add={(f) => act("Hint added", () => api(`${base}/hints`, { body: { content: f.content, cost: Number(f.cost) } }))}>
          <Field label="Hint"><textarea name="content" required maxLength={5000} style={{ minHeight: "4rem" }} /></Field><Field label="Cost in points"><input name="cost" type="number" min={0} defaultValue={0} required /></Field></Part>
        <section className="stack" style={{ gap: ".6rem" }}><h3>Files</h3>
          <ul className="lines">{c.files.map((f) => <li key={f.id} className="row apart"><span className="break"><a href={f.url} download>{f.name}</a> <span className="soft small">{size(f.size)}</span></span><Confirm busy={busy} question={`Delete ${f.name}?`} yes="Delete" onYes={() => act("File deleted", () => api(`${base}/files/${f.id}`, { method: "DELETE" }))}>Delete</Confirm></li>)}</ul>
          <Field label="Add a file" note="Players always download it. It is never opened in the browser"><input type="file" disabled={busy} onChange={(e) => { const input = e.target, file = input.files?.[0]; if (!file) return; const form = new FormData(); form.append("file", file); act(`${file.name} added`, () => api(`${base}/files`, { form })).then(() => { input.value = ""; }); }} /></Field></section>
      </>}
    </Dialog>
  );
}

function Part({ title, items, add, remove, busy, children }: { title: string; items: { id: string; text: string }[]; add: (f: Record<string, string>) => Promise<boolean>; remove: (id: string) => void; busy: boolean; children: React.ReactNode }) {
  const [adding, setAdding] = useState(false);
  return (
    <section className="stack" style={{ gap: ".6rem" }}>
      <div className="row apart"><h3>{title}</h3>{!adding && <button className="btn plain tight" onClick={() => setAdding(true)}>Add</button>}</div>
      <ul className="lines">{items.map((i) => <li key={i.id} className="row apart" style={{ flexWrap: "nowrap" }}><span className="break">{i.text}</span><button className="btn danger tight" disabled={busy} onClick={() => remove(i.id)}>Delete</button></li>)}</ul>
      {adding && <form className="stack" onSubmit={(e) => { e.preventDefault(); add(values(e.currentTarget)).then((ok) => ok && setAdding(false)); }}>{children}<div className="row"><button className="btn tight" disabled={busy}>Add</button><button type="button" className="btn plain tight" onClick={() => setAdding(false)}>Cancel</button></div></form>}
    </section>
  );
}
