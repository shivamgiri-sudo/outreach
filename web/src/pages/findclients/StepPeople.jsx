// Step 5: the decision makers we already know at the picked companies (lead records, saved people, the prospect database).
import { useEffect, useState } from "react";
import { Button, Card, CardHeader, EmptyState, useToast } from "../../ui/index.js";
import { draftApi, findApi } from "../../findClientsApi.js";

export default function StepPeople({ state, update, setStep, work, busy }) {
  const toast = useToast();
  const [data, setData] = useState(null);
  const ids = state.leadIds || [];

  useEffect(() => {
    if (!ids.length) return;
    work("people", () => findApi.people(ids, state.filters?.titles || [])).then((r) => { setData(r); update({ peopleSeen: true }); }).catch((e) => toast(e.message, "err"));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const write = async () => {
    try {
      const r = await work("drafts", () => draftApi.generate({ lead_ids: ids, need: state.need || state.filters?.need || "", profile: state.profile || undefined }));
      const why = r.skipped.length ? ` ${r.skipped.length} skipped (${[...new Set(r.skipped.map((s) => s.reason))].join("; ")}).` : "";
      toast(`${r.created} ${r.created === 1 ? "draft" : "drafts"} written.${why}`, r.created ? "ok" : "");
      update({ draftsMade: true });
      setStep("emails");
    } catch (err) { toast(err.message, "err"); }
  };
  if (!ids.length) return <Card><EmptyState icon="users" title="Pick companies first" action={<Button onClick={() => setStep("customers")}>Go to step 4</Button>}>Choose companies in step 4 and add them.</EmptyState></Card>;
  return (
    <>
      <Card data-testid="fc-people">
        <CardHeader title="Decision makers" description={data ? `${data.with_people} of ${data.companies.length} companies have a known contact` : "Looking up the contacts you already have…"} />
        {data && (
          <div className="fc-scroll"><table className="fc-table stack plain">
            <thead><tr><th>Name</th><th>Job title</th><th>Company</th><th>Country</th><th>Found in</th></tr></thead>
            <tbody>{data.companies.flatMap((c) => (c.people.length ? c.people.map((p, i) => (
              <tr key={`${c.lead_id}-${i}`}><td data-wide><b>{p.name}</b>{p.email ? "" : <span className="fc-why"> · no e-mail</span>}</td><td data-label="Title">{p.title || "unknown"}</td><td data-label="Company">{c.company}</td><td data-label="Country">{p.country || c.country || "unknown"}</td><td data-label="Found in" className="fc-why">{p.source}</td></tr>))
              : [<tr key={c.lead_id}><td data-wide className="fc-why">Unknown: no contact found in your connected sources</td><td data-label="Title">unknown</td><td data-label="Company">{c.company}</td><td data-label="Country">{c.country || "unknown"}</td><td className="fc-why">Enrich it from the lead, or connect Apollo / Hunter</td></tr>]))}</tbody>
          </table></div>
        )}
      </Card>
      <div className="row u-gap-8"><Button icon="mail" onClick={write} disabled={!!busy} data-testid="fc-write">{busy === "drafts" ? "Writing…" : `Write first e-mails (${ids.length})`}</Button></div>
    </>
  );
}
