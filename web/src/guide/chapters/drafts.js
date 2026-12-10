export default {
  id: "drafts", title: "Drafts to approve", group: "Menu pages", order: 26, kind: "page", menu: "Drafts to approve",
  summary: "Review, edit and approve first e-mails written from real facts, then send the approved ones through the normal sending rules.",
  blocks: [
    ["p", "{{menu:Drafts to approve}} lists the first e-mails written on {{menu:Find clients}}. Each one opens with one real fact about the company (for example a role they are hiring for, or their city and line of business), then who you are, the benefit and an easy yes or no question."],
    ["h", "Review and approve"],
    ["steps", [
      "Pick a person on the left. The facts used are shown above the message, with where each came from.",
      "Change the subject or message and press **Save changes**. An edited draft needs approval again.",
      "Owners and workspace admins press **Approve** (or **Approve all shown**), or **Reject**.",
    ]],
    ["h", "Sending"],
    ["ul", [
      "**Send approved** sends a few at a time (the per-run cap). Press it again for the next few.",
      "The usual rules apply: the daily cap and warm-up, one e-mail per company per day, unsubscribed or bounced addresses refused, and the check before the first e-mail when it is on.",
      "While live sending is off, nothing leaves the app: drafts are marked as practice. The page never changes the live sending switch.",
      "A draft that could not go shows why under **Held**.",
    ]],
  ],
};
