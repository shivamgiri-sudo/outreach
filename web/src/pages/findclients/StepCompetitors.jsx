// Step 2: your offer in bullets, how buyers search for it, and competitors from lawful sources (or an honest "none found").
import { useEffect, useState } from "react";
import { Button, Card, CardHeader, EmptyState, useToast } from "../../ui/index.js";
import { findApi } from "../../findClientsApi.js";

export default function StepCompetitors({ state, update, setStep, work, busy }) {
  const toast = useToast();
  const [extra, setExtra] = useState("");
  const p = state.profile;
  const comp = state.comp;

  const run = async () => {
    try { update({ comp: await work("competitors", () => findApi.competitors(p)) }); } catch (err) { toast(err.message, "err"); }
  };
  useEffect(() => { if (p && !comp && !busy) run(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  if (!p) return <Card><EmptyState icon="building" title="Start with your company" action={<Button onClick={() => setStep("company")}>Go to step 1</Button>}>We need to know what you sell first.</EmptyState></Card>;

  const mine = state.myCompetitors || [];
  const addMine = (e) => {
    e.preventDefault();
    const v = extra.trim().replace(/^https?:\/\//, "").replace(/\/.*$/, "");
    if (v) update({ myCompetitors: [...new Set([...mine, v])] });
    setExtra("");
  };
  return (
    <>
      <div className="fc-grid2">
        <Card><CardHeader title="What you sell" description="From your profile" />
          {(p.offerings || []).length ? <ul className="fc-list">{p.offerings.slice(0, 6).map((o) => <li key={o.value}>{o.value}</li>)}</ul>
            : <p className="sub">{(p.summary || [])[0]?.value || "No products listed yet."}</p>}</Card>
        <Card><CardHeader title="How buyers search" description="Phrases a buyer might type to find a business like yours" />
          {comp ? (comp.buyer_phrases.length ? <div className="fc-tags">{comp.buyer_phrases.map((q) => <span className="fc-tag" key={q}>{q}</span>)}</div>
            : <p className="sub">Add your kind of work or products in step 1 to see these.</p>) : <p className="sub">Working…</p>}</Card>
      </div>
      <Card data-testid="fc-competitors">
        <CardHeader title="Competitors" description={comp?.source ? `Found with ${comp.source}` : "Companies that sell what you sell"}
          actions={<Button variant="secondary" size="sm" onClick={run} disabled={!!busy}>{busy === "competitors" ? "Looking…" : "Look again"}</Button>} />
        {comp?.note && <p className="fc-note info" role="status">{comp.note}</p>}
        {(comp?.errors || []).map((e) => <p key={e} className="fc-note">{e}</p>)}
        {comp && comp.competitors.length > 0 && (
          <div className="fc-scroll"><table className="fc-table"><thead><tr><th>Company</th><th>Website</th><th>What the result says</th><th>Found by</th></tr></thead>
            <tbody>{comp.competitors.map((c) => (
              <tr key={c.domain || c.cin || c.name}><td><b>{c.name}</b></td><td>{c.url ? <a href={c.url} target="_blank" rel="noreferrer noopener">{c.domain}</a> : <span className="sub">not in the register</span>}</td>
                <td className="fc-why">{c.snippet || "—"}</td><td className="fc-why">{c.source}{c.query ? ` · "${c.query}"` : ""}</td></tr>))}</tbody></table></div>
        )}
        <form className="row u-gap-8 u-mt-12" onSubmit={addMine}>
          <input aria-label="Add a competitor you know" placeholder="Add one you know: rival.com" value={extra} onChange={(e) => setExtra(e.target.value)} maxLength={120} />
          <Button type="submit" variant="secondary" size="sm">Add</Button>
        </form>
        {mine.length > 0 && <div className="fc-tags u-mt-8">{mine.map((m) => <span className="fc-tag" key={m}>{m}
          <button type="button" aria-label={`Remove ${m}`} onClick={() => update({ myCompetitors: mine.filter((x) => x !== m) })}>×</button></span>)}</div>}
      </Card>
      <div className="row u-gap-8"><Button icon="arrowRight" onClick={() => setStep("campaigns")} data-testid="fc-next-campaigns">Next: campaign ideas</Button></div>
    </>
  );
}
