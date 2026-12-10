export default {
  id: "costs", title: "Cost per result", group: "Menu pages", order: 28, kind: "page", menu: "Cost per result",
  summary: "What a lead, a reply, a meeting and a client won cost per campaign, from counts the app keeps and unit costs you type.",
  blocks: [
    ["p", "{{menu:Cost per result}} shows each campaign's leads, e-mails, WhatsApp messages, calls, replies, meetings and clients won, and what each result cost."],
    ["ul", [
      "Owners type the unit costs: per e-mail sent, per WhatsApp message, per call logged, per lead bought or found, and per Google Places credit, plus a fixed amount per campaign (tools, staff, ads).",
      "Practice e-mails cost nothing. A call marked meeting booked counts as a meeting.",
      "When a campaign has no meetings or clients yet, the cost shows as no result yet.",
    ]],
  ],
};
