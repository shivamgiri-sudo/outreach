// Warm leads: everyone who showed interest by e-mail reply, WhatsApp, a call or a meeting, hottest first (app/warm_leads.py).
import { useEffect, useState } from "react";
import { Card, CardHeader, EmptyState, PageHeader, Segmented, Stat, Stats, useToast } from "../ui/index.js";
import { warmApi } from "../findClientsApi.js";
import { setHashParams } from "../route.js";
import "../findclients.css";

const CHANNELS = [["", "All"], ["email", "E-mail"], ["whatsapp", "WhatsApp"], ["call", "Calls"], ["meeting", "Meetings"], ["linkedin", "LinkedIn"]];
const when = (at) => { try { return new Date(at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); } catch { return ""; } };

export default function WarmLeads() {
  const toast = useToast();
  const [channel, setChannel] = useState("");
  const [days, setDays] = useState(30);
  const [data, setData] = useState(null);
  useEffect(() => { setData(null); warmApi.list(days, channel).then(setData).catch((e) => toast(e.message, "err")); }, [channel, days, toast]);
  const open = (id) => { window.location.hash = "#leads"; setTimeout(() => setHashParams({ lead: id }), 50); };
  return (
    <div className="page">
      <PageHeader title="Warm leads" description="Everyone who replied with interest, asked a question, booked a meeting or asked for a call back, on any channel. Hottest first." />
      {data && <Stats><Stat label="Warm leads" value={data.total} icon="flame" tone="amber" /><Stat label="Hot (60+)" value={data.hot} icon="zap" tone="violet" />
        <Stat label="From e-mail" value={data.by_channel.email || 0} icon="mail" tone="blue" /><Stat label="From WhatsApp / calls" value={(data.by_channel.whatsapp || 0) + (data.by_channel.call || 0)} icon="phone" tone="green" /></Stats>}
      <Card>
        <CardHeader title="Who to talk to now" actions={
          <label className="row u-gap-8"><span className="sub-inline">Signals from the last</span>
            <select value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Window">{[7, 30, 90].map((d) => <option key={d} value={d}>{d} days</option>)}</select></label>} />
        <Segmented value={channel} onChange={setChannel} items={CHANNELS.map(([id, label]) => ({ id, label }))} label="Channel" />
        {!data ? <p className="sub">Loading…</p> : !data.leads.length ? (
          <EmptyState icon="flame" title="No warm leads yet">When someone replies with interest, answers on WhatsApp or a call goes well, they show up here.</EmptyState>
        ) : (
          <div className="fc-scroll u-mt-12"><table className="fc-table stack plain" data-testid="warm-table">
            <thead><tr><th>Heat</th><th>Company and contact</th><th>Latest signal</th><th>Channels</th><th>Next step</th></tr></thead>
            <tbody>{data.leads.map((l) => (
              <tr key={l.lead_id} data-testid="warm-row">
                <td><span className={`fc-heat ${l.band}`}>{l.heat}</span></td>
                <td data-wide><button type="button" className="btn quiet sm" onClick={() => open(l.lead_id)}><b>{l.company || l.contact}</b></button>
                  <div className="fc-why">{[l.contact, l.title, l.phone].filter(Boolean).join(" · ")}</div></td>
                <td data-wide><div>{l.last.text || l.last.kind.replace(/_/g, " ")}</div><div className="fc-why">{l.last.channel} · {l.last.kind.replace(/_/g, " ")} · {when(l.last.at)}</div></td>
                <td data-label="Channels">{l.channels.join(", ")}</td><td data-wide className="fc-why">{l.next_step}</td>
              </tr>))}</tbody></table></div>
        )}
      </Card>
    </div>
  );
}
