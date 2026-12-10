// Find clients (app/routes_find_clients.py), first-e-mail drafts, warm leads and cost per result (app/routes_client_outreach.py).
import { apiRequest as request } from "./api.js";

const post = (path, body) => request(path, { method: "POST", body });
const put = (path, body) => request(path, { method: "PUT", body });

export const findApi = {
  meta: () => request("/api/find-clients/meta"),
  website: (url) => post("/api/find-clients/website", { url }),
  profile: () => request("/api/find-clients/profile"),
  saveProfile: (profile) => put("/api/find-clients/profile", { profile }),
  campaigns: (profile) => post("/api/find-clients/campaigns", { profile }),
  competitors: (profile) => post("/api/find-clients/competitors", { profile }),
  interpret: (text) => post("/api/find-clients/interpret", { text }),
  search: (filters) => post("/api/find-clients/search", { filters }),
  people: (lead_ids, titles) => post("/api/find-clients/people", { lead_ids, titles }),
  add: (body) => post("/api/find-clients/add", body),
  harvest: (body) => post("/api/harvest/jobs", body),
  harvestJob: (id) => request(`/api/harvest/jobs/${encodeURIComponent(id)}`),
  addProspects: (person_ids, list_name) => post("/api/prospects/add-to-leads", { person_ids, list_name }),
  lists: () => request("/api/lists"),
  campaignList: () => request("/api/campaigns"),
};

export const draftApi = {
  list: (status = "") => request(`/api/client-drafts${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  generate: (body) => post("/api/client-drafts/generate", body),
  edit: (id, subject, body) => put(`/api/client-drafts/${encodeURIComponent(id)}`, { subject, body }),
  review: (ids, action) => post("/api/client-drafts/review", { ids, action }),
  send: (ids) => post("/api/client-drafts/send", { ids }),
  sending: () => request("/api/settings/live-sending"),
};

export const warmApi = { list: (days = 30, channel = "") => request(`/api/warm-leads?days=${days}${channel ? `&channel=${encodeURIComponent(channel)}` : ""}`) };
export const costApi = { get: () => request("/api/campaign-costs"), save: (body) => put("/api/campaign-costs", body) };

// The journey's state survives a refresh in this browser tab only (never needed for the page to work).
const KEY = "find-clients-state";
export const loadState = () => { try { return JSON.parse(sessionStorage.getItem(KEY) || "{}"); } catch { return {}; } };
export const saveState = (s) => { try { sessionStorage.setItem(KEY, JSON.stringify(s)); } catch { /* storage blocked */ } };
