export default {
  id: "findclients", title: "Find clients", group: "Menu pages", order: 25, kind: "page", menu: "Find clients",
  summary: "Six steps from your website to approved first e-mails: your profile, competitors, campaign ideas, matching companies, decision makers and drafts.",
  blocks: [
    ["p", "{{menu:Find clients}} helps you win new business clients. Type your website (or describe your business), and the page walks you through six steps. Nothing is ever sent until a person approves an e-mail and presses **Send approved**."],
    ["h", "The six steps"],
    ["steps", [
      "**Your company**: the app reads your own website (home, services, about and clients pages; it respects robots.txt) and shows what you sell, where you work and any proof points, each with the page it came from. If the site cannot be read, fill in the short form. Press **Edit** to correct anything.",
      "**Competitors**: phrases buyers might search for, and companies that sell the same thing. These come from a search service you connected in {{menu:Data sources}} (Brave Search), or from companies already in your data. If nothing is found, the page says so.",
      "**Campaign ideas**: up to six groups of companies to target. Each card shows the likely pain, three criteria, a one-line pitch, and how many matching companies you already have. When you have none, it says unknown.",
      "**Find customers**: type the kind of company you want in plain words, in English or Hinglish (for example: NBFCs in Noida that need telecalling). Check the filters it understood, search, and pick companies. Each one has a fit score with the reasons. **Search the map** looks for more on OpenStreetMap (free) and adds them as leads.",
      "**Decision makers**: the people you already know at those companies, from the lead itself and the prospect database. A company with no known contact shows unknown.",
      "**Write e-mails**: one draft per person, built only from facts on the lead and your own profile. Edit, approve and send.",
    ]],
    ["h", "Who can do what"],
    ["ul", [
      "Owners, admins and callers can read the website, search, add companies to a list and write drafts.",
      "Only owners and workspace admins can save the business profile, approve drafts and press **Send approved**.",
      "A login limited to a workspace only sees its own leads; the prospect database and campaigns are not shown to it.",
    ]],
    ["h", "AI"],
    ["p", "Everything works without AI. When the AI writer is connected in {{menu:Integrations}}, it helps read your request and your website and may write the drafts; anything it adds that is not on your pages or in the facts is dropped."],
  ],
};
