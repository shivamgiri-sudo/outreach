// Step 4: the interpreted filters (editable), matching companies with a fit score and reasons, a free map harvest for
// more, and adding the picked ones to a list or campaign.
import { useEffect, useRef, useState } from "react";
import { Button, Card, CardHeader, EmptyState, useToast } from "../../ui/index.js";
import { isLimitedLogin } from "../../api.js";
import { findApi } from "../../findClientsApi.js";
import { PlainBox } from "./StepCampaigns.jsx";

const locText = (f) => (f.locations || []).map((l) => l.text).join(", ");
const toLocs = (t) => t.split(",").map((x) => x.trim()).filter(Boolean).map((text) => ({ text }));
const num = (v) => (v === "" || v == null ? null : Number(v));

function Filters({ f, meta, onChange }) {
  const set = (patch) => onChange({ ...f, ...patch });
  const [places, setPlaces] = useState(locText(f));
  useEffect(() => setPlaces(locText(f)), [f.locations]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="fc-summary" data-testid="fc-filters">
      <div><span className="field-label">Industries</span>
        <div className="fc-tags" role="group" aria-label="Industries">
          {(meta?.industries || []).map((i) => {
            const on = f.industries.includes(i.key), off = f.exclude_industries.includes(i.key);
            return <button type="button" key={i.key} className={`fc-tag fc-tagbtn${on ? " on" : ""}`} aria-pressed={on} title={off ? "Left out" : ""}
              style={off ? { textDecoration: "line-through" } : undefined}
              onClick={() => set(on ? { industries: f.industries.filter((k) => k !== i.key) } : { industries: [...f.industries, i.key], exclude_industries: f.exclude_industries.filter((k) => k !== i.key) })}>{i.label}</button>;
          })}
        </div></div>
      <div className="fc-filters">
        <label className="field"><span className="field-label">Places (cities or PIN codes)</span>
          <input value={places} onChange={(e) => setPlaces(e.target.value)} onBlur={() => set({ locations: toLocs(places) })} placeholder="Noida, 411001" data-testid="fc-places" /></label>
        <label className="field"><span className="field-label">What they need</span>
          <select value={f.need} onChange={(e) => set({ need: e.target.value })}><option value="">Anything</option>
            {(meta?.needs || []).map((n) => <option key={n.key} value={n.key}>{n.label}</option>)}</select></label>
        <label className="field"><span className="field-label">Staff from</span><input type="number" min="0" value={f.size.min ?? ""} onChange={(e) => set({ size: { ...f.size, min: num(e.target.value) } })} /></label>
        <label className="field"><span className="field-label">Staff up to</span><input type="number" min="0" value={f.size.max ?? ""} onChange={(e) => set({ size: { ...f.size, max: num(e.target.value) } })} /></label>
        <label className="field"><span className="field-label">Extra words</span><input value={(f.keywords || []).join(", ")} onChange={(e) => set({ keywords: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })} /></label>
      </div>
      <div className="row u-gap-12">
        <label className="row u-gap-8"><input type="checkbox" checked={f.require.email} onChange={(e) => set({ require: { ...f.require, email: e.target.checked } })} /> Must have e-mail</label>
        <label className="row u-gap-8"><input type="checkbox" checked={f.require.phone} onChange={(e) => set({ require: { ...f.require, phone: e.target.checked } })} /> Must have phone</label>
      </div>
      {(f.notes || []).map((n) => <p key={n} className="fc-note info">{n}</p>)}
      <span className="fc-src">Read by {f.source === "ai" ? "the AI, checked against the built-in rules" : "the built-in rules"}.</span>
    </div>
  );
}

function Score({ v }) { return <span className={`fc-score ${v >= 70 ? "hi" : v >= 45 ? "mid" : ""}`}>{v}</span>; }

function Rows({ rows, picked, toggle, testid }) {
  return (
    <div className="fc-scroll"><table className="fc-table stack" data-testid={testid}>
      <thead><tr><th aria-label="Pick" /><th>Company</th><th>What they do</th><th>Location</th><th>Size</th><th>Fit</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.id} className={picked.includes(r.id) ? "sel" : ""} data-testid="fc-row">
          <td><input type="checkbox" aria-label={`Pick ${r.company}`} checked={picked.includes(r.id)} onChange={() => toggle(r.id)} /></td>
          <td data-wide><b>{r.company}</b>{r.contact && <div className="fc-why">{r.contact}{r.title ? `, ${r.title}` : ""}</div>}
            <div className="fc-why">{r.reasons.slice(0, 3).join(" · ")}</div></td>
          <td data-label="What they do">{r.sector || "—"}</td><td data-label="Location">{r.city || "—"}</td><td data-label="Size">{r.size || "unknown"}</td><td data-label="Fit"><Score v={r.score} /></td>
        </tr>))}</tbody></table></div>
  );
}

export default function StepCustomers({ state, update, setStep, work, busy, meta }) {
  const toast = useToast();
  const f = state.filters;
  const res = state.results;
  const picked = state.picked || [];
  const [text, setText] = useState(f?.text || "");
  const [listName, setListName] = useState(state.campaignTitle || "");
  const [campaignId, setCampaignId] = useState("");
  const [campaigns, setCampaigns] = useState([]);
  const [job, setJob] = useState(null);
  const poll = useRef(null);

  const search = async (filters = f) => {
    try { update({ results: await work("search", () => findApi.search(filters)), filters }); } catch (err) { toast(err.message, "err"); }
  };
  useEffect(() => { if (f && !res && !busy) search(f); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (meta?.campaigns_allowed) findApi.campaignList().then((r) => setCampaigns(Array.isArray(r) ? r : [])).catch(() => {}); }, [meta]);
  useEffect(() => () => clearInterval(poll.current), []);

  const read = async (value) => {
    try { const nf = await work("search", () => findApi.interpret(value)); update({ filters: nf, results: null, picked: [] }); search(nf); } catch (err) { toast(err.message, "err"); }
  };
  const toggle = (id) => update((s) => ({ picked: (s.picked || []).includes(id) ? s.picked.filter((x) => x !== id) : [...(s.picked || []), id] }));
  const harvest = async () => {
    try {
      const j = await findApi.harvest({ keywords: res.harvest.keywords.join("\n"), locations: res.harvest.locations.join("\n"), sources: ["osm"], name: (f.text || "Find clients").slice(0, 80), start: true });
      setJob(j);
      clearInterval(poll.current);
      poll.current = setInterval(async () => {
        try {
          const cur = await findApi.harvestJob(j.id);
          setJob(cur);
          if (!["queued", "running", "draft"].includes(cur.status)) { clearInterval(poll.current); search({ ...f }); }
        } catch { clearInterval(poll.current); }
      }, 3000);
    } catch (err) { toast(err.message, "err"); }
  };
  const add = async () => {
    const leadIds = picked.filter((id) => (res.leads || []).some((r) => r.id === id));
    const personIds = picked.filter((id) => (res.prospects || []).some((r) => r.id === id));
    try {
      let all = [...leadIds];
      if (personIds.length) {
        const out = await findApi.addProspects(personIds, listName || "Find clients");
        all = [...all, ...[...(out.added || []), ...(out.existing || [])].map((r) => r.lead_id)];
      }
      if (!all.length) return;
      const out = await findApi.add({ lead_ids: all, list_name: listName.trim() || "Find clients", campaign_id: campaignId });
      toast(`${out.leads} ${out.leads === 1 ? "company" : "companies"} added${out.list ? ` to the list "${out.list.name}"` : ""}${out.campaign ? `, ${out.campaign.added} tagged with the campaign` : ""}.`, "ok");
      update({ leadIds: all, need: f.need });
      setStep("people");
    } catch (err) { toast(err.message, "err"); }
  };

  if (!f) {
    return (
      <section className="fc-hero"><h3>Which companies should we find?</h3><p>Describe them in plain words, or pick a campaign idea in step 3.</p>
        <PlainBox value={text} onChange={setText} onSubmit={read} busy={busy === "search"} /></section>
    );
  }
  const total = (res?.leads || []).length + (res?.prospects || []).length;
  const pct = job?.progress?.pct || 0;
  return (
    <>
      <Card>
        <CardHeader title="Your request" description="Change the words or the filters, then search again." />
        <PlainBox value={text} onChange={setText} onSubmit={read} busy={busy === "search"} cta="Read again" />
        <div className="u-mt-12"><Filters f={f} meta={meta} onChange={(nf) => update({ filters: nf })} /></div>
        <div className="row u-gap-8 u-mt-12"><Button icon="search" onClick={() => search(f)} disabled={!!busy} data-testid="fc-search">{busy === "search" ? "Searching…" : "Search"}</Button></div>
      </Card>
      {res && (
        <Card data-testid="fc-results">
          <CardHeader title={`${total} matching ${total === 1 ? "company" : "companies"}`}
            description={`${res.counts.leads_matched} in your leads${res.counts.prospects_skipped ? "" : `, ${res.counts.prospects_matched} in the prospect database`} · ${res.counts.near_misses} more in other places · scanned ${res.counts.leads_scanned} leads`}
            actions={total ? <Button variant="secondary" size="sm" onClick={() => update({ picked: picked.length === total ? [] : [...res.leads, ...res.prospects].map((r) => r.id) })}>{picked.length === total ? "Clear" : "Pick all"}</Button> : null} />
          {res.counts.excluded.length > 0 && <p className="fc-src">Left out: {res.counts.excluded.map((e) => `${e.count} ${e.reason}`).join("; ")}</p>}
          {res.leads.length > 0 && <Rows rows={res.leads} picked={picked} toggle={toggle} testid="fc-leads" />}
          {res.prospects.length > 0 && <><h4 className="u-mt-12">From the prospect database</h4><Rows rows={res.prospects} picked={picked} toggle={toggle} testid="fc-prospects" /></>}
          {!total && <EmptyState icon="search" title="No matching companies yet">Search the map for them below, or widen the request (another city, fewer filters).</EmptyState>}
        </Card>
      )}
      {res && (
        <Card>
          <CardHeader title="Find more on the map" description="Searches OpenStreetMap (free) for the industry in each place and adds new companies as leads. Phone numbers on the do-not-call list are flagged." />
          {res.harvest.ready ? <p className="sub">Will search: {res.harvest.keywords.join(", ")} in {res.harvest.locations.join(", ")} ({res.harvest.pairs} searches).</p>
            : <p className="fc-note">{res.harvest.why}</p>}
          {job && <div className="fc-summary"><div className="fc-progress" aria-label="Harvest progress"><i style={{ width: `${["done", "failed", "cancelled"].includes(job.status) ? 100 : pct}%` }} /></div>
            <span className="fc-src">Harvest {job.status}{job.counts ? `: ${job.counts.new || 0} new, ${job.counts.duplicate || 0} already known` : ""}</span></div>}
          <Button variant="secondary" icon="layers" onClick={harvest} disabled={!res.harvest.ready || (job && ["queued", "running"].includes(job.status))} data-testid="fc-harvest">Search the map</Button>
        </Card>
      )}
      {picked.length > 0 && (
        <div className="fc-bar" data-testid="fc-addbar">
          <b>{picked.length} picked</b>
          <input className="grow" aria-label="List name" value={listName} onChange={(e) => setListName(e.target.value)} placeholder="List name" maxLength={80} />
          {!isLimitedLogin() && campaigns.length > 0 && (
            <select aria-label="Campaign" value={campaignId} onChange={(e) => setCampaignId(e.target.value)}>
              <option value="">No campaign</option>{campaigns.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>)}
          <Button icon="arrowRight" onClick={add} data-testid="fc-add">Add and find decision makers</Button>
        </div>
      )}
    </>
  );
}
