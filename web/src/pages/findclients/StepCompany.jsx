// Step 1: read the owner's website into a business profile (facts with the page they came from), or a short form.
import { useState } from "react";
import { Button, Card, CardHeader, useToast } from "../../ui/index.js";
import { canAdminister } from "../../api.js";
import { findApi } from "../../findClientsApi.js";

const lines = (items) => (items || []).map((i) => (typeof i === "string" ? i : i.value)).join("\n");
const items = (text, source) => text.split("\n").map((v) => v.trim()).filter(Boolean).map((value) => ({ value, source }));

function Source({ src }) {
  if (!src) return null;
  if (!/^https?:/.test(src)) return <span className="fc-src">({src})</span>;
  let label = "page";
  try { const u = new URL(src); label = u.pathname === "/" ? "home page" : u.pathname.replace(/\/$/, ""); } catch { /* keep "page" */ }
  return <span className="fc-src">(<a href={src} target="_blank" rel="noreferrer noopener" title={src}>{label}</a>)</span>;
}

function ProfileForm({ profile, meta, onSave, onCancel, saving }) {
  const [name, setName] = useState(profile.name || "");
  const [website, setWebsite] = useState(profile.website || "");
  const [summary, setSummary] = useState(lines(profile.summary).split("\n")[0] || "");
  const [offerings, setOfferings] = useState(lines(profile.offerings));
  const [proof, setProof] = useState(lines(profile.proof_points));
  const [city, setCity] = useState((profile.locations || []).map((l) => l.value).join(", "));
  const [need, setNeed] = useState((profile.needs || [])[0]?.key || "");
  const [inds, setInds] = useState((profile.industries || []).map((i) => i.key));
  const typed = "typed by you";
  const keep = (key, value) => (profile[key] || []).find((i) => i.value === value)?.source || typed;
  const submit = (e) => {
    e.preventDefault();
    onSave({
      ...profile, name, website, summary: summary.trim() ? [{ value: summary.trim(), source: keep("summary", summary.trim()) }] : [],
      offerings: items(offerings, typed).map((i) => ({ ...i, source: keep("offerings", i.value) })),
      proof_points: items(proof, typed).map((i) => ({ ...i, source: keep("proof_points", i.value) })),
      locations: city.split(",").map((c) => c.trim()).filter(Boolean).map((value) => ({ value, source: keep("locations", value) })),
      needs: need ? [{ key: need, source: (profile.needs || []).find((n) => n.key === need)?.source || typed }] : [],
      industries: inds.map((key) => (profile.industries || []).find((i) => i.key === key) || { key, source: typed }),
    });
  };
  return (
    <form className="fc-summary" onSubmit={submit} data-testid="fc-profile-form">
      <div className="fc-grid2">
        <label className="field"><span className="field-label">Company name</span><input value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} /></label>
        <label className="field"><span className="field-label">Website</span><input value={website} onChange={(e) => setWebsite(e.target.value)} maxLength={300} /></label>
      </div>
      <label className="field"><span className="field-label">What you sell, in one or two sentences</span>
        <textarea rows={2} value={summary} onChange={(e) => setSummary(e.target.value)} maxLength={300} required placeholder="We run outbound telecalling teams for lenders and online brands." /></label>
      <div className="fc-grid2">
        <label className="field"><span className="field-label">Kind of work</span>
          <select value={need} onChange={(e) => setNeed(e.target.value)}><option value="">Not sure</option>
            {(meta?.needs || []).map((n) => <option key={n.key} value={n.key}>{n.label}</option>)}</select></label>
        <label className="field"><span className="field-label">Where you work (cities, comma separated)</span><input value={city} onChange={(e) => setCity(e.target.value)} placeholder="Noida, Delhi" /></label>
      </div>
      <label className="field"><span className="field-label">Products or services (one per line)</span><textarea rows={3} value={offerings} onChange={(e) => setOfferings(e.target.value)} /></label>
      <label className="field"><span className="field-label">Proof points (one per line, only true facts)</span><textarea rows={2} value={proof} onChange={(e) => setProof(e.target.value)} placeholder="Since 2012, 120 clients" /></label>
      <div><span className="field-label">Industries you sell to</span>
        <div className="fc-tags" role="group" aria-label="Industries you sell to">
          {(meta?.industries || []).map((i) => (
            <button type="button" key={i.key} className={`fc-tag fc-tagbtn${inds.includes(i.key) ? " on" : ""}`} aria-pressed={inds.includes(i.key)}
              onClick={() => setInds((l) => (l.includes(i.key) ? l.filter((k) => k !== i.key) : [...l, i.key]))}>{i.label}</button>
          ))}
        </div></div>
      <div className="row u-gap-8"><Button type="submit" disabled={saving}>{saving ? "Saving…" : "Save and continue"}</Button>
        {onCancel && <Button variant="secondary" onClick={onCancel}>Cancel</Button>}</div>
    </form>
  );
}

export default function StepCompany({ state, update, setStep, work, busy, meta }) {
  const toast = useToast();
  const [url, setUrl] = useState(state.profile?.website || "");
  const [manual, setManual] = useState(null);       // {profile, notes} when the site could not be read
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const p = state.profile;

  const read = async (e) => {
    e?.preventDefault();
    if (!url.trim()) return;
    try {
      const r = await work("website", () => findApi.website(url.trim()));
      if (r.manual) { setManual(r); update({ profile: null, cards: [] }); return; }
      setManual(null);
      update({ profile: r.profile, cards: r.cards || [], comp: null, filters: null, notes: r.notes });
    } catch (err) { toast(err.message, "err"); }
  };
  const save = async (profile) => {
    setSaving(true);
    try {
      const r = canAdminister() ? await findApi.saveProfile(profile) : { profile, ...(await findApi.campaigns(profile)) };
      update({ profile: r.profile, cards: r.cards || [], comp: null });
      setManual(null); setEditing(false);
      setStep("competitors");
    } catch (err) { toast(err.message, "err"); } finally { setSaving(false); }
  };

  if (!p && !manual) {
    return (
      <>
        <section className="fc-hero" data-testid="fc-hero">
          <h3>Who are your best next clients?</h3>
          <p>Type your website. We read your own pages (what you sell, who you sell to, where), suggest groups of companies to win, find them and draft a first e-mail for each, built on real facts.</p>
          <form className="fc-bigbox" onSubmit={read}>
            <input aria-label="Your website" placeholder="yourcompany.com" value={url} onChange={(e) => setUrl(e.target.value)} inputMode="url" autoComplete="url" data-testid="fc-website" />
            <Button type="submit" icon="sparkles" disabled={!!busy || !url.trim()}>{busy === "website" ? "Reading your site…" : "Read my website"}</Button>
          </form>
          <div className="fc-alt">No website, or it is not public? <button type="button" onClick={() => setManual({ profile: { website: "" }, notes: [] })}>Describe your business instead</button></div>
        </section>
        <Card><CardHeader title="What you get" description="Every number comes from your data; anything we cannot find is shown as unknown." />
          <ol className="fc-list">
            <li>A short profile of your business, with the page each fact came from</li><li>How buyers search for what you sell, and competitors we can find lawfully</li>
            <li>Up to six campaign ideas: the pain, three criteria and how many matching companies you already have</li>
            <li>A scored list of companies, the decision makers you know there, and an editable first e-mail for each</li>
          </ol></Card>
      </>
    );
  }
  if (manual || editing) {
    return (
      <Card>
        <CardHeader title={editing ? "Edit your business profile" : "Tell us about your business"}
          description={editing ? "Change anything that is wrong; your e-mails will use it." : "We could not read the site, so fill in these few lines."} />
        {(manual?.notes || []).map((n) => <p key={n} className="fc-note" role="status">{n}</p>)}
        <ProfileForm profile={editing ? p : { ...(manual?.profile || {}), website: manual?.profile?.website || url }} meta={meta} onSave={save} saving={saving}
          onCancel={editing ? () => setEditing(false) : () => setManual(null)} />
      </Card>
    );
  }
  const place = (p.locations || [])[0]?.value;
  return (
    <>
      {(state.notes || []).map((n) => <p key={n} className="fc-note info" role="status">{n}</p>)}
      <Card>
        <CardHeader title={p.name || p.website} description={p.website}
          actions={<><Button variant="secondary" size="sm" icon="pencil" onClick={() => setEditing(true)}>Edit</Button></>} />
        <div className="fc-summary" data-testid="fc-profile">
          {(p.summary || []).slice(0, 2).map((s) => <p className="lead" key={s.value}>{s.value} <Source src={s.source} /></p>)}
          {!(p.summary || []).length && <p className="fc-note">No description found on the site. Press Edit and add one line about what you sell.</p>}
          <div className="fc-tags">
            <span className="fc-tag">Location: {place || "unknown"}</span>
            {(p.needs || []).slice(0, 2).map((n) => <span className="fc-tag" key={n.key}>{n.label}</span>)}
            {(p.industries || []).slice(0, 4).map((i) => <span className="fc-tag" key={i.key}>Sells to: {i.label}</span>)}
          </div>
          <p className="fc-src">Wrong company or city? <button type="button" className="fc-link" onClick={() => { update({ profile: null, cards: [] }); setManual(null); }}>Change website</button> or <button type="button" className="fc-link" onClick={() => setEditing(true)}>edit the profile</button>.</p>
        </div>
      </Card>
      <div className="fc-grid2">
        <Card><CardHeader title="Products and services" />
          {(p.offerings || []).length ? <ul className="fc-list">{p.offerings.map((o) => <li key={o.value}>{o.value} <Source src={o.source} /></li>)}</ul> : <p className="sub">None found. Add them with Edit.</p>}</Card>
        <Card><CardHeader title="Proof points and clients" />
          {(p.proof_points || []).length || (p.clients || []).length ? (
            <ul className="fc-list">{(p.proof_points || []).map((o) => <li key={o.value}>{o.value} <Source src={o.source} /></li>)}
              {(p.clients || []).length > 0 && <li>Clients named: {p.clients.map((c) => c.value).join(", ")} <Source src={p.clients[0].source} /></li>}</ul>
          ) : <p className="sub">None found on the pages read. Only true facts belong here.</p>}</Card>
      </div>
      {p.ai_note && <p className="fc-note info">{p.ai_note}</p>}
      <div className="row u-gap-8">
        {canAdminister() && p.source !== "edited" && <Button variant="secondary" onClick={() => save(p)} disabled={saving}>Save this profile</Button>}
        <Button icon="arrowRight" onClick={() => setStep("competitors")} data-testid="fc-next-competitors">Next: competitors</Button>
      </div>
    </>
  );
}
