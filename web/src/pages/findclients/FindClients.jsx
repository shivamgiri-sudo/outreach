// Find clients: six steps from "here is my website" to approved first e-mails. Each step talks to the server
// (app/routes_find_clients.py, app/routes_client_outreach.py); nothing is sent without a person approving and pressing Send.
import { useCallback, useEffect, useRef, useState } from "react";
import { PageHeader } from "../../ui/index.js";
import Icon from "../../icons.jsx";
import { findApi, loadState, saveState } from "../../findClientsApi.js";
import StepCompany from "./StepCompany.jsx";
import StepCompetitors from "./StepCompetitors.jsx";
import StepCampaigns from "./StepCampaigns.jsx";
import StepCustomers from "./StepCustomers.jsx";
import StepPeople from "./StepPeople.jsx";
import DraftQueue from "./DraftQueue.jsx";
import "../../findclients.css";

export const STEPS = [
  ["company", "Your company", "What you sell, from your website"],
  ["competitors", "Competitors", "How buyers search, who else sells it"],
  ["campaigns", "Campaign ideas", "Segments with pain and criteria"],
  ["customers", "Find customers", "Matching companies, scored"],
  ["people", "Decision makers", "Who to write to"],
  ["emails", "Write e-mails", "Drafts to review and approve"],
];

// The live progress lines shown in the rail while a step works (what the server is doing, in order).
export const WORK = {
  website: ["Reading your home page", "Finding services, about and client pages", "Picking out what you sell and to whom", "Building campaign ideas"],
  competitors: ["Turning your offer into buyer searches", "Looking for companies that sell the same", "Leaving out directories and job boards"],
  campaigns: ["Grouping buyers by industry", "Matching pains to buyers", "Counting matches in your data"],
  search: ["Reading your request", "Searching your leads", "Searching the prospect database", "Scoring fit and writing reasons"],
  people: ["Checking contacts on each lead", "Looking up people at the same companies"],
  drafts: ["Collecting real facts about each company", "Writing one draft per person", "Checking every draft against the facts"],
};

function Rail({ step, setStep, done, busy, tick }) {
  return (
    <nav className="fc-rail" aria-label="Find clients steps">
      <ol>
        {STEPS.map(([id, label, hint], i) => (
          <li key={id}>
            <button type="button" className={`fc-step${done[id] ? " done" : ""}`} aria-current={step === id ? "step" : undefined}
              onClick={() => setStep(id)} data-testid={`fc-step-${id}`}>
              <span className="fc-dot" aria-hidden="true">{done[id] ? <Icon name="check" size={14} /> : i + 1}</span>
              <span><b>{label}</b><small>{hint}</small></span>
            </button>
          </li>
        ))}
      </ol>
      {busy && (
        <div className="fc-live" role="status" aria-live="polite" data-testid="fc-live">
          {(WORK[busy] || []).map((line, i) => <span key={line} className={i < tick ? "ok" : i === tick ? "on" : ""}>{line}</span>)}
        </div>
      )}
    </nav>
  );
}

export default function FindClients() {
  const saved = useRef(loadState()).current;
  const [step, setStepRaw] = useState(saved.step || "company");
  const [state, setState] = useState({ profile: null, cards: [], comp: null, filters: null, results: null, picked: [], leadIds: [], need: "", ...saved });
  const [meta, setMeta] = useState(null);
  const [busy, setBusy] = useState("");
  const [tick, setTick] = useState(0);
  const mainRef = useRef(null);

  useEffect(() => { findApi.meta().then(setMeta).catch(() => setMeta({ industries: [], needs: [] })); }, []);
  useEffect(() => {
    if (!state.profile) findApi.profile().then((r) => r.profile && setState((s) => (s.profile ? s : { ...s, profile: r.profile, cards: r.cards || [] }))).catch(() => {});
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { saveState({ ...state, step }); }, [state, step]);
  useEffect(() => {
    if (!busy) return undefined;
    setTick(0);
    const lines = (WORK[busy] || []).length;
    const t = setInterval(() => setTick((n) => Math.min(n + 1, lines - 1)), 900);
    return () => clearInterval(t);
  }, [busy]);

  const update = useCallback((patch) => setState((s) => ({ ...s, ...(typeof patch === "function" ? patch(s) : patch) })), []);
  const setStep = useCallback((id) => {
    setStepRaw(id);
    requestAnimationFrame(() => mainRef.current?.scrollIntoView?.({ block: "start", behavior: "smooth" }));
  }, []);
  const work = useCallback(async (kind, fn) => {
    setBusy(kind);
    try { return await fn(); } finally { setBusy(""); }
  }, []);
  const reset = () => { setState({ profile: null, cards: [], comp: null, filters: null, results: null, picked: [], leadIds: [], need: "" }); setStepRaw("company"); };

  const done = { company: !!state.profile, competitors: !!state.comp, campaigns: !!state.filters, customers: (state.leadIds || []).length > 0,
                 people: !!state.peopleSeen, emails: !!state.draftsMade };
  const props = { state, update, setStep, work, busy, meta };
  return (
    <div className="page">
      <PageHeader title="Find clients" description="From your website to approved first e-mails in six steps. Nothing is sent until you approve it and press Send."
        actions={state.profile ? <button type="button" className="btn ghost sm" onClick={reset}>Start over</button> : null} />
      <div className="fc">
        <Rail step={step} setStep={setStep} done={done} busy={busy} tick={tick} />
        <div className="fc-main" ref={mainRef}>
          {step === "company" && <StepCompany {...props} />}
          {step === "competitors" && <StepCompetitors {...props} />}
          {step === "campaigns" && <StepCampaigns {...props} />}
          {step === "customers" && <StepCustomers {...props} />}
          {step === "people" && <StepPeople {...props} />}
          {step === "emails" && <DraftQueue {...props} embedded />}
        </div>
      </div>
    </div>
  );
}
