// Step 3: up to six campaign ideas from the profile (counts only from real data), plus "describe your own" in plain words.
import { useEffect, useState } from "react";
import { Button, Card, CardHeader, useToast } from "../../ui/index.js";
import { findApi } from "../../findClientsApi.js";

export const EXAMPLES = [
  ["BFSI", "NBFCs in Noida that need telecalling"], ["Healthcare", "Pune ke hospitals jinko calling chahiye"],
  ["E-commerce", "D2C brands in Bangalore for customer support"], ["Education", "coaching institutes in Jaipur jinko leads chahiye"],
  ["Real estate", "real estate builders in Thane under 50 employees"], ["Logistics", "mid-size logistics companies in NCR with email"],
  ["Manufacturing", "factories near Ludhiana jinko collection ka kaam"], ["IT / SaaS", "software companies in Gurgaon 100+ employees"],
  ["Hospitality", "hotels and restaurants in Goa"], ["Retail", "jewellery showrooms in Jaipur"], ["Telecom", "broadband ISPs in Mumbai"],
  ["Local", "salons and gyms in Indore"],
];

export function PlainBox({ value, onChange, onSubmit, busy, label = "Describe the clients you want", cta = "Find them", testid = "fc-plain" }) {
  return (
    <form className="fc-bigbox" onSubmit={(e) => { e.preventDefault(); if (value.trim()) onSubmit(value.trim()); }}>
      <textarea aria-label={label} rows={2} placeholder="e.g. NBFCs in Noida that need telecalling" value={value} maxLength={500}
        onChange={(e) => onChange(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (value.trim()) onSubmit(value.trim()); } }} data-testid={testid} />
      <Button type="submit" icon="search" disabled={busy || !value.trim()}>{busy ? "Working…" : cta}</Button>
    </form>
  );
}

export default function StepCampaigns({ state, update, setStep, work, busy }) {
  const toast = useToast();
  const [text, setText] = useState("");
  const cards = state.cards || [];

  useEffect(() => {
    if (state.profile && !cards.length && !busy) {
      work("campaigns", () => findApi.campaigns(state.profile)).then((r) => update({ cards: r.cards || [] })).catch((e) => toast(e.message, "err"));
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const use = (filters, title) => { update({ filters: { ...filters }, campaignTitle: title, results: null, picked: [] }); setStep("customers"); };
  const describe = async (value) => {
    try {
      const f = await work("search", () => findApi.interpret(value));
      use(f, value);
    } catch (err) { toast(err.message, "err"); }
  };
  return (
    <>
      {cards.length > 0 && (
        <div className="fc-cards" data-testid="fc-cards">
          {cards.map((c) => (
            <article className="fc-card" key={c.key} data-testid="fc-card">
              <h4>{c.title}</h4>
              <div className="count">{c.count != null ? <><b>{c.count.toLocaleString("en-IN")}</b><span className="muted">matching {c.count === 1 ? "company" : "companies"}{c.share != null ? ` · ${c.share}% of your leads` : ""}</span></>
                : <span className="muted">Matching companies: unknown</span>}</div>
              <span className="muted">{c.count_note}</span>
              <p className="u-m-0">{c.pitch}</p>
              <div className="pain"><b>Likely pain:</b> {c.pain}</div>
              <ul>{c.criteria.map((x) => <li key={x}>{x}</li>)}</ul>
              {c.examples.length > 0 && <span className="muted">e.g. {c.examples.join(", ")}</span>}
              <span className="fc-src">{c.why}</span>
              <Button size="sm" icon="search" onClick={() => use(c.filters, c.title)}>Find these companies</Button>
            </article>
          ))}
          <article className="fc-card new">
            <h4>New campaign</h4>
            <p className="muted u-m-0">Describe any group of companies in plain words, in English or Hinglish.</p>
            <PlainBox value={text} onChange={setText} onSubmit={describe} busy={busy === "search"} cta="Use" testid="fc-new-campaign" />
          </article>
        </div>
      )}
      {!cards.length && (
        <section className="fc-hero">
          <h3>Describe the clients you want</h3>
          <p>{state.profile ? "Working out ideas from your profile…" : "Or start here without a website: type the kind of companies, the place and what they need."}</p>
          <PlainBox value={text} onChange={setText} onSubmit={describe} busy={busy === "search"} />
        </section>
      )}
      <Card><CardHeader title="Examples by industry" description="Click one to try it" />
        <div className="fc-examples">{EXAMPLES.map(([k, q]) => <button type="button" className="fc-example" key={q} onClick={() => describe(q)}><small>{k}</small>{q}</button>)}</div>
      </Card>
    </>
  );
}
