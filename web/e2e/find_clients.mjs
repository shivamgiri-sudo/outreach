// Find clients walkthrough at 1400px and 375px: website -> competitors -> campaign ideas -> customers -> decision makers ->
// drafts -> approve -> practice send, then Warm leads and Cost per result. Fails on console errors, failed requests or
// sideways scroll. Live sending stays off (practice only).
//   API: OUTREACH_DATA_FILE=<tmp>/d.json OUTREACH_ADMIN_PASSWORD= .venv/bin/uvicorn app.main:app --port 8093   (seed leads first)
//   UI:  npx vite build --outDir <tmp>/dist && node e2e/static_proxy.mjs <tmp>/dist 5293 http://127.0.0.1:8093
//   cd web && E2E_UI=http://127.0.0.1:5293 FC_SITE=bookmyinterview.ai node e2e/find_clients.mjs
import { chromium } from "playwright";
import fs from "node:fs";

const BASE = process.env.E2E_UI || "http://127.0.0.1:5293";
const SITE = process.env.FC_SITE || "bookmyinterview.ai";
const S = process.env.SHOT_DIR || "e2e-shots/find-clients";
fs.mkdirSync(S, { recursive: true });
const browser = await chromium.launch();
const results = [];
const check = (name, ok, extra = "") => { results.push([ok, name]); console.log(ok ? "PASS" : "FAIL", name, extra); };

async function run(width) {
  const W = `[${width}]`;
  const page = await browser.newPage({ viewport: { width, height: width < 760 ? 820 : 900 } });
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("favicon")) errors.push(`HTTP ${r.status()} ${r.url()}`); });
  const shot = (n) => page.screenshot({ path: `${S}/${n}-${width}.png`, fullPage: true });
  const noSideScroll = async (where) => {
    const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    check(`${W} no sideways scroll (${where})`, over <= 1, `overflow ${over}px`);
  };
  const step = async (id) => { await page.getByTestId(`fc-step-${id}`).click(); await page.waitForTimeout(300); };

  await page.goto(`${BASE}/#findclients`);
  await page.evaluate(() => sessionStorage.clear());
  await page.reload();
  await page.getByTestId("fc-hero").waitFor({ timeout: 15000 });
  check(`${W} hero with one big box`, await page.getByTestId("fc-website").isVisible());
  await shot("1-hero"); await noSideScroll("hero");

  await page.getByTestId("fc-website").fill(SITE);
  await page.getByRole("button", { name: /Read my website/ }).click();
  const live = await page.getByTestId("fc-live").isVisible().catch(() => false);
  if (width >= 900) check(`${W} live progress lines while reading`, live);
  await page.getByTestId("fc-profile").or(page.getByTestId("fc-profile-form")).first().waitFor({ timeout: 60000 });
  const manual = await page.getByTestId("fc-profile-form").isVisible().catch(() => false);
  if (manual) {
    await page.getByLabel("Company name").fill("Test Co");
    await page.getByLabel(/What you sell/).fill("We run telecalling teams for lenders.");
    await page.getByRole("button", { name: "Save and continue" }).click();
  }
  check(`${W} profile shown (manual form: ${manual})`, true);
  await shot("2-profile"); await noSideScroll("profile");

  if (!manual) await page.getByTestId("fc-next-competitors").click();
  await page.getByTestId("fc-competitors").waitFor({ timeout: 30000 });
  await page.waitForFunction(() => !document.querySelector("[data-testid=fc-live]"), null, { timeout: 30000 });
  check(`${W} competitors step answers honestly`, /No competitors found|Found with|own data/.test(await page.getByTestId("fc-competitors").textContent()));
  await shot("3-competitors"); await noSideScroll("competitors");

  await page.getByTestId("fc-next-campaigns").click();
  await page.getByTestId("fc-card").first().waitFor({ timeout: 30000 });
  const cards = await page.getByTestId("fc-card").count();
  check(`${W} 3-6 campaign cards`, cards >= 3 && cards <= 6, `${cards}`);
  const first = await page.getByTestId("fc-card").first().textContent();
  check(`${W} card has pain, criteria and a count or 'unknown'`, /Likely pain/.test(first) && /Industry:/.test(first) && (/matching companies/.test(first) || /unknown/.test(first)));
  await shot("4-campaigns"); await noSideScroll("campaigns");

  // a Hinglish request in the "New campaign" box
  await page.getByTestId("fc-new-campaign").fill("Noida ke staffing agencies jinko hiring chahiye");
  await page.getByTestId("fc-new-campaign").press("Enter");
  await page.getByTestId("fc-results").waitFor({ timeout: 30000 });
  const rows = await page.getByTestId("fc-row").count();
  check(`${W} Hinglish request finds companies`, rows >= 1, `${rows} rows`);
  await shot("5-customers"); await noSideScroll("customers");

  await page.getByTestId("fc-row").first().locator("input[type=checkbox]").check();
  await page.getByTestId("fc-addbar").waitFor();
  await page.getByTestId("fc-add").click();
  await page.getByTestId("fc-people").waitFor({ timeout: 20000 });
  await page.waitForFunction(() => /have a known contact/.test(document.querySelector("[data-testid=fc-people]")?.textContent || ""), null, { timeout: 20000 });
  check(`${W} decision makers listed`, /Director|Founder|Head|unknown/i.test(await page.getByTestId("fc-people").textContent()));
  await shot("6-people"); await noSideScroll("people");

  await page.getByTestId("fc-write").click();
  await page.getByTestId("fc-editor").waitFor({ timeout: 30000 });
  const body = await page.getByTestId("fc-body").inputValue();
  check(`${W} draft opens with a real fact`, /I came across|I saw that/.test(body), body.slice(0, 80));
  check(`${W} practice mode banner`, /Practice mode/.test(await page.getByTestId("fc-mode").textContent()));
  await shot("7-drafts"); await noSideScroll("drafts");
  await page.getByTestId("fc-approve").click();
  await page.waitForTimeout(500);
  await page.getByTestId("fc-send").click();
  await page.getByTestId("app-dialog").waitFor();
  await page.getByTestId("dialog-ok").click();
  await page.waitForTimeout(800);
  check(`${W} practice send recorded`, (await page.locator(".ui-toast").allTextContents()).some((t) => /practice/.test(t)));

  // a reply and a booked call, as they would arrive, then the warm-leads view and the cost page
  const leads = await (await page.request.get(`${BASE}/api/leads`)).json();
  const kav = leads.find((l) => /TalentBridge/.test(l.company));
  const voice = leads.find((l) => /VoiceOne/.test(l.company));
  await page.request.post(`${BASE}/api/leads/${kav.id}/reply`, { data: { text: "Yes, interested. Can you call me tomorrow?" } });
  await page.request.post(`${BASE}/api/leads/${voice.id}/activity`, { data: { type: "call", outcome: "meeting_booked", notes: "Demo on Friday" } });
  await page.goto(`${BASE}/#warm`); await page.getByTestId("warm-row").first().waitFor({ timeout: 10000 });
  check(`${W} warm leads from e-mail reply and call`, (await page.getByTestId("warm-row").count()) >= 2);
  await shot("8-warm"); await noSideScroll("warm leads");
  await page.request.put(`${BASE}/api/campaign-costs`, { data: { units: { lead: 20, call: 40, email: 0.5 } } });
  await page.goto(`${BASE}/#costs`); await page.getByTestId("cost-table").waitFor({ timeout: 10000 });
  check(`${W} cost per lead shown`, /₹/.test(await page.getByTestId("cost-table").textContent()));
  await shot("9-costs"); await noSideScroll("costs");
  await page.goto(`${BASE}/#drafts`); await page.waitForTimeout(800);
  await shot("10-drafts-page"); await noSideScroll("drafts page");

  check(`${W} no console errors or failed requests`, errors.length === 0, errors.slice(0, 5).join(" | "));
  await page.close();
}

await run(1400);
await run(375);
await browser.close();
const failed = results.filter(([ok]) => !ok);
console.log(`\n${results.length - failed.length}/${results.length} passed`);
process.exit(failed.length ? 1 : 0);
