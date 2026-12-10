// Step 6 (and the "Drafts to approve" page): people on the left, the editable draft on the right, approve, then send the
// approved ones. Sending goes through the normal sending path; while live sending is off it is practice only.
import { useCallback, useEffect, useMemo, useState } from "react";
import { Button, Card, CardHeader, EmptyState, PageHeader, Segmented, useToast } from "../../ui/index.js";
import { canAdminister, canWrite } from "../../api.js";
import { useConfirm } from "../../Dialog.jsx";
import { draftApi } from "../../findClientsApi.js";
import "../../findclients.css";

const TABS = [["draft", "To review"], ["approved", "Approved"], ["practice", "Practice sent"], ["sent", "Sent"], ["held", "Held"], ["all", "All"]];

function Editor({ d, onSaved, toast }) {
  const [subject, setSubject] = useState(d.subject);
  const [body, setBody] = useState(d.body);
  useEffect(() => { setSubject(d.subject); setBody(d.body); }, [d.id, d.subject, d.body]);
  const dirty = subject !== d.subject || body !== d.body;
  const locked = d.status === "sent";
  const save = async () => { try { onSaved(await draftApi.edit(d.id, subject, body)); toast("Saved. It needs approval again.", "ok"); } catch (e) { toast(e.message, "err"); } };
  const act = async (action) => { try { await draftApi.review([d.id], action); onSaved(null); } catch (e) { toast(e.message, "err"); } };
  return (
    <div className="fc-editor" data-testid="fc-editor">
      <div className="row u-gap-8" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
        <div><b>{d.contact || "No name"}</b> · {d.company} <span className="fc-why">{d.to}</span></div>
        <span className="pill">{d.status}</span>
      </div>
      <div className="fc-facts" aria-label="Facts used">{d.facts.map((f) => <span key={f.key} title={`Source: ${f.source}`}>{f.label}: {f.value}</span>)}</div>
      {d.note && <p className="fc-note info">{d.note}</p>}
      {(d.warnings || []).map((w) => <p key={w} className="fc-note">{w}</p>)}
      {d.send_note && <p className={`fc-note ${d.status === "held" || d.status === "failed" ? "" : "info"}`}>{d.send_note}</p>}
      <label className="field"><span className="field-label">Subject</span><input value={subject} onChange={(e) => setSubject(e.target.value)} disabled={locked || !canWrite()} maxLength={160} /></label>
      <label className="field"><span className="field-label">Message</span><textarea value={body} onChange={(e) => setBody(e.target.value)} disabled={locked || !canWrite()} data-testid="fc-body" /></label>
      <span className="fc-src">An unsubscribe line and your sender details are added when it is sent. Written by {d.source === "ai" ? "the AI (checked against the facts)" : "the built-in writer"}.</span>
      {!locked && (
        <div className="row u-gap-8" style={{ flexWrap: "wrap" }}>
          {canWrite() && <Button variant="secondary" onClick={save} disabled={!dirty}>Save changes</Button>}
          {canAdminister() && d.status !== "approved" && <Button icon="check" onClick={() => act("approve")} disabled={dirty} data-testid="fc-approve">Approve</Button>}
          {canAdminister() && d.status !== "rejected" && <Button variant="ghost" onClick={() => act("reject")}>Reject</Button>}
          {canAdminister() && ["rejected", "approved"].includes(d.status) && <Button variant="ghost" onClick={() => act("reopen")}>Back to review</Button>}
        </div>
      )}
    </div>
  );
}

export default function DraftQueue({ embedded }) {
  const toast = useToast();
  const confirm = useConfirm();
  const [tab, setTab] = useState("draft");
  const [data, setData] = useState(null);
  const [pick, setPick] = useState("");
  const [mode, setMode] = useState(null);
  const [sending, setSending] = useState(false);
  const load = useCallback(() => draftApi.list("all").then(setData).catch((e) => toast(e.message, "err")), [toast]);
  useEffect(() => { load(); draftApi.sending().then(setMode).catch(() => {}); }, [load]);

  const [autoTab, setAutoTab] = useState(true);
  useEffect(() => {                         // first load: open the first tab that has something in it
    if (!data || !autoTab) return;
    setAutoTab(false);
    const c = data.counts || {};
    if (!c.draft) { const first = TABS.find(([v]) => v !== "all" && c[v]); if (first) setTab(first[0]); }
  }, [data, autoTab]);
  const shown = useMemo(() => (data?.drafts || []).filter((d) => tab === "all" || d.status === tab || (tab === "held" && d.status === "failed")), [data, tab]);
  const current = shown.find((d) => d.id === pick) || shown[0];
  const approved = (data?.drafts || []).filter((d) => d.status === "approved" || d.status === "practice");
  const approveAll = async () => { try { const r = await draftApi.review(shown.map((d) => d.id), "approve"); toast(`${r.changed} approved.`, "ok"); load(); } catch (e) { toast(e.message, "err"); } };
  const send = async () => {
    const live = mode?.on && mode?.email_ready;
    const ok = await confirm({ title: live ? "Send for real?" : "Practice send?", message: live
      ? `${approved.length} approved e-mails go out now, a few per click, with all sending rules (daily cap, one per company per day, checks before the first e-mail).`
      : `Live sending is off, so nothing leaves the app: the ${approved.length} approved e-mails are recorded as practice only.`, confirmLabel: live ? "Send" : "Practice send" });
    if (!ok) return;
    setSending(true);
    try {
      const r = await draftApi.send(approved.map((d) => d.id));
      toast(`${r.sent} sent, ${r.practice} practice, ${r.held} held, ${r.failed} failed${r.waiting ? `, ${r.waiting} waiting (press again)` : ""}.`, r.failed || r.held ? "" : "ok");
      load();
    } catch (e) { toast(e.message, "err"); } finally { setSending(false); }
  };
  const counts = data?.counts || {};
  const body = (
    <>
      <div className={`fc-mode ${mode?.on && mode?.email_ready ? "live" : "practice"}`} role="status" data-testid="fc-mode">
        {mode?.on && mode?.email_ready ? "Live sending is on: approved e-mails go to real inboxes when you press Send." : "Practice mode: live sending is off, so nothing is sent to anyone. Approve and practice freely."}
      </div>
      <Card>
        <CardHeader title="First e-mails" description="Each draft opens with one real fact about the company, then who you are, the benefit and an easy yes/no question."
          actions={canAdminister() ? <>
            {tab === "draft" && shown.length > 0 && <Button variant="secondary" size="sm" onClick={approveAll}>Approve all shown ({shown.length})</Button>}
            <Button size="sm" icon="send" onClick={send} disabled={!approved.length || sending} data-testid="fc-send">{sending ? "Sending…" : `Send approved (${approved.length})`}</Button></> : null} />
        <Segmented value={tab} onChange={setTab} items={TABS.map(([v, l]) => ({ id: v, label: l, count: counts[v] || null }))} label="Draft status" />
        {!data ? <p className="sub">Loading…</p> : !shown.length ? (
          <EmptyState icon="mail" title={tab === "draft" ? "Nothing to review" : "Nothing here"}>{embedded ? "Pick companies in step 4, then press Write first e-mails in step 5." : "Drafts written on the Find clients page show up here."}</EmptyState>
        ) : (
          <div className="fc-mail u-mt-12">
            <div className="fc-people" role="list" aria-label="People">
              {shown.map((d) => (
                <button type="button" role="listitem" key={d.id} className="fc-person" aria-pressed={current?.id === d.id} onClick={() => setPick(d.id)} data-testid="fc-person">
                  <b>{d.contact || d.to}</b><small>{d.company}</small><small>{d.subject}</small>
                </button>))}
            </div>
            {current && <Editor d={current} toast={toast} onSaved={() => load()} />}
          </div>
        )}
      </Card>
    </>
  );
  if (embedded) return body;
  return <div className="page"><PageHeader title="Drafts to approve" description="First e-mails written from real facts. Approve, then send; nothing goes out by itself." />{body}</div>;
}
