// Cost per result: per lead, reply, meeting and client won for each campaign, from unit costs the owner types (app/campaign_costs.py).
import { useEffect, useState } from "react";
import { Button, Card, CardHeader, EmptyState, PageHeader, Stat, Stats, useToast } from "../ui/index.js";
import { isOwner } from "../api.js";
import { costApi } from "../findClientsApi.js";
import "../findclients.css";

export default function CampaignCosts() {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [units, setUnits] = useState({});
  const [fixed, setFixed] = useState({});
  const [saving, setSaving] = useState(false);
  const apply = (r) => { setData(r); setUnits(r.config.units); setFixed(r.config.fixed); };
  useEffect(() => { costApi.get().then(apply).catch((e) => toast(e.message, "err")); }, [toast]);
  const cur = data?.config.currency || "INR";
  const money = (v) => (v == null ? "no result yet" : new Intl.NumberFormat("en-IN", { style: "currency", currency: cur, maximumFractionDigits: v < 100 ? 2 : 0 }).format(v));
  const save = async (e) => {
    e.preventDefault();
    setSaving(true);
    try { apply(await costApi.save({ units, fixed })); toast("Saved.", "ok"); } catch (err) { toast(err.message, "err"); } finally { setSaving(false); }
  };
  if (!data) return <div className="page"><PageHeader title="Cost per result" /><p className="sub">Loading…</p></div>;
  const t = data.totals;
  return (
    <div className="page">
      <PageHeader title="Cost per result" description="What a lead, a reply, a meeting and a client won cost, per campaign. Counts come from what happened; costs from the unit prices below. Practice e-mails cost nothing." />
      <Stats><Stat label="Spend" value={money(t.spend)} icon="chart" tone="blue" /><Stat label="Per lead" value={money(t.per_lead)} icon="users" tone="green" />
        <Stat label="Per meeting" value={money(t.per_meeting)} icon="calendar" tone="amber" /><Stat label="Per client won" value={money(t.per_customer)} icon="trophy" tone="violet" /></Stats>
      {!data.configured && <p className="fc-note info">No unit costs yet, so every cost shows as zero. {isOwner() ? "Type what each item costs you below." : "Ask an owner to type the unit costs."}</p>}
      <Card>
        <CardHeader title="By campaign" />
        {!data.rows.length ? <EmptyState icon="rocket" title="No campaigns yet">Add companies to a campaign on the Find clients page.</EmptyState> : (
          <div className="fc-scroll"><table className="fc-table" data-testid="cost-table">
            <thead><tr><th>Campaign</th><th>Leads</th><th>E-mails</th><th>WhatsApp</th><th>Calls</th><th>Replies</th><th>Meetings</th><th>Won</th><th>Spend</th><th>Per lead</th><th>Per meeting</th><th>Per client</th></tr></thead>
            <tbody>{data.rows.map((r) => (
              <tr key={r.campaign_id}><td><b>{r.name}</b></td><td>{r.leads}</td><td>{r.emails}</td><td>{r.whatsapp}</td><td>{r.calls}</td><td>{r.replied}</td><td>{r.meetings}</td><td>{r.customers}</td>
                <td>{money(r.spend)}</td><td>{money(r.per_lead)}</td><td>{money(r.per_meeting)}</td><td>{money(r.per_customer)}</td></tr>))}</tbody></table></div>)}
      </Card>
      {isOwner() && (
        <Card as="form" onSubmit={save}>
          <CardHeader title="Unit costs" description={`In ${cur}. Use what you really pay: provider prices, a caller's cost per call, data you bought.`} />
          <div className="fc-units">
            {Object.entries(data.unit_labels).map(([k, label]) => (
              <label className="field" key={k}><span className="field-label">{label}</span>
                <input type="number" min="0" step="0.01" value={units[k] ?? 0} onChange={(e) => setUnits({ ...units, [k]: e.target.value })} /></label>))}
          </div>
          <h4 className="u-mt-12">Fixed amount per campaign (tools, staff, ads)</h4>
          <div className="fc-units">
            {data.rows.map((r) => (
              <label className="field" key={r.campaign_id}><span className="field-label">{r.name}</span>
                <input type="number" min="0" step="1" value={fixed[r.campaign_id] ?? 0} onChange={(e) => setFixed({ ...fixed, [r.campaign_id]: e.target.value })} /></label>))}
          </div>
          <div className="u-mt-12"><Button type="submit" disabled={saving}>{saving ? "Saving…" : "Save costs"}</Button></div>
        </Card>
      )}
    </div>
  );
}
