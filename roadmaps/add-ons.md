# Add-ons for other platforms

**Blocks:** nothing. **Blocked by:** for GrandTotal and Obsidian, the owner; VS Code is decided for later; for the rest, the sign beside each.

Small pieces of LifePete inside a program people already use: a notes app, an invoicing app, a help desk, a chat.
The owner asked on 2026-12-26 where else the product could be put, niche shops included. More than a hundred
platforms were read that day, and the best and the biggest were read twice. This file has what came of it, so
that nobody reads them all again. The counts and sources are in the private plan's folder
([marketing.md](marketing.md) says why it is private).

What has a file of its own: the browser extension and phone apps ([store-apps.md](store-apps.md)), and the
listings for assistants ([mcp.md](mcp.md), *Listings*).

## What the reading found

- **None of them would both show LifePete to strangers and earn it money.** Where customers pay, the shop often
  asks first for customers you already have, for a registered business, or for both. So an add-on makes LifePete
  easier to find, or easier to keep. It is no income.
- **These shops are flooded.** What is quick to build here is quick for everybody, and the typical newcomer of
  2026 is seen by next to nobody. A new time tracker does worse than most.
- **What is ours is the balance**: contract hours, a region's holidays and days off. As a timer we are one of many.
- **An add-on that keeps a customer is worth more than one that looks for strangers.** The question *does it work
  with X?* comes from somebody who already wants to use us.

So the rule: publish what is built, then build the next one when its sign below has come. For most of them the
sign is that somebody asks for it by name.

## What must not happen

- An add-on that works worse without an account than its listing says, or that counts its users.
- One that sends anything to anybody PRIVACY.md does not name.
- Personal data of an organisation's members in another company's program, before the owner has decided it.
- One that is published and then left. Each has to follow its platform's changes, so each has to earn its place.

## Work

### Built, to be published

- [ ] **GrandTotal**, invoicing on the Mac ([integrations/grandtotal](../integrations/grandtotal/README.md)). It can be
  downloaded from [the documentation](../site/docs/grandtotal.md) already. **Owner:** open it once in GrandTotal, which
  no test here has done, then write to its maker, who alone adds to the list where people look for such plug-ins.
- [ ] **Obsidian**, a notes app ([docs/obsidian.md](../docs/obsidian.md)). It needs no account. **Owner:** use it for a day,
  then make the public repository it has to have and send the form.
- [ ] **VS Code** ([integrations/vscode-beats](../integrations/vscode-beats/)): on every release, in neither
  marketplace. Decided 2026-12-08: later. Expect little of it, since the typical new time tracker there has a handful
  of installs.

### Next, each on its own sign

| What | The sign | What to know |
|---|---|---|
| **Accounting programs**: the month's billable hours become a draft invoice in sevdesk, Lexware Office or bexio (M each) | Customers who use one of them ask | The likeliest to be worth money, since firms that bill hours need it. Build it as a feature of ours first: sevdesk and bexio want ten customers before they list anything, and bexio 20 active users too |
| **Microsoft Teams and Outlook**: leave and the balance in one tab (L) | A registered business, and an organisation that asks | Microsoft publishes nobody without proof of registration, and a sole trader's check can be slow. Try the account before writing any code. The same account would let the assistants' server into Microsoft's Copilot |
| **Zapier, Make, n8n** (M) | The first paying organisation that asks | They serve customers we have. Zapier takes no beta. Our API for scripts only reads, so all of them could fetch figures and none could log an hour |
| **ChatGPT's directory**, then Google's Gemini (S to M) | Claude's listing is out | The same server. ChatGPT's reviewers want a demo account they can enter with a password, which we do not have, and the listing may not sell anything. Gemini takes applications for a preview |
| **Google Sheets**: the month sheet with holidays and a running balance (M) | People use the month sheet on lifepete.com | A test, with access to the open sheet alone |
| **Nextcloud**: a small widget with the month and the balance (M) | People who run their own ask | Free apps there have parts of it already. It has to follow every Nextcloud version |
| **Stream Deck**: a free key that says *you can leave at 17:12*, and the week's balance (S) | A device is at hand to test on | The part nobody was seen to offer, and a key that only reads is enough for it. Read the maker's agreement first. If people use it, the same for Logitech's consoles |
| **Launchers and task lists**: Raycast, Todoist (S each) | People ask, and a key may start the timer ([rest-api.md](rest-api.md)) | Until then they could only show figures |
| **Small screens**: a TRMNL page with the next holidays (S) | A device is at hand | Holidays do better than hours on such screens |
| **Shops for people who run their own**: PikaPods, Elestio, Unraid, a template for Railway (M) | People ask for a copy with one click | The first three want one container, and we have three |
| **Stripe**: hours into an invoice (M) | We take payments through Stripe, and people who bill with it ask | Costs no paperwork of its own by then |

### Left out, and why

Read in December 2026. One of these is opened again when a paying customer uses it, and not before.

- **Salesforce**: a private person may join, but a paid app costs $999 for each security review and needs a contract
  and a share of the revenue. The shelf holds free and cheap time trackers that few people review. If a customer on
  Salesforce asks: its category for agents' tools takes a server like ours for assistants without that contract, and
  a package can be handed over by link.
- **HubSpot, Freshdesk, Zendesk**: the one idea that fitted was a panel that shows how many prepaid hours a client
  has left. HubSpot and Freshdesk have such apps, and hardly anybody installs them. HubSpot also wants three
  customers before it lists you.
- **Pipedrive, SAP, Zoho**: Pipedrive's contract expects an insured company, SAP sells through partner firms, and
  Zoho sells time and leave tracking of its own.
- **Trello**: the one work platform where a newcomer is still shown to people, but fewer use it each year and it
  pays nothing. Of 22 add-ons about hours listed there since 2024, 18 are on fewer than 500 boards.
- **Jira and Confluence, Azure DevOps, monday.com, Asana, Notion**: they track time themselves or have large time
  trackers, and new ones stay unseen. **Linear** wants companies.
- **GitHub, GitLab, ClickUp**: a paid app on GitHub needs a hundred installations first, and the other two have no
  shop.
- **Slack, Zoom, Webex, Telegram**: Slack wants customers first, Zoom sells apps in the USA alone, and nothing shows
  that anybody looks for hours in the other two. **Discord**: a focus timer in a call would be seen, by people who
  need neither a contract nor a bill.
- **Odoo**: hours, overtime and holiday modules hardly sell there, those for German, Austrian and Swiss law
  included. **Dolibarr, Frappe**: such modules exist already, Dolibarr's shop took in some 1,550 new entries in a
  year while its sales hardly moved, and its buyers expect support in French. An app in any of the three is a product of its own.
- **Kimai's shop**: whoever looks there already has a time tracker and keeps it.
- **JetBrains**: selling shows the seller's address and phone number, and time tracking there is free.
- **Figma, Canva**: nobody could count what designers want of hours, and Canva pays nothing.
- **Visma e-conomic, Fortnox**: Danish and Swedish accounting, in languages we do not have.
- **Personio, BambooHR, Factorial, DATEV**: they want customers in common or a partner's contract first.
  **Xero** lists an app only on a paid plan. **QuickBooks** sells a time tracker of its own.
- **Microsoft's store, Flathub**: for a desktop app that works without an account, which we do not have.
- **Apify, Etsy**: Apify lets nothing point to a product outside it. A sheet sold on Etsy does less than the month
  sheet we give away.
- **Shopify, Wix, WordPress, Garmin, Setapp, the Mac App Store, sites that sell lifetime deals**: other buyers than ours, or
  shelves where new hours apps go unseen.
- **Review sites** (G2, Capterra, OMR) are no shops: a profile once something can be bought and ten people would
  write a review. An empty one looks worse than none.
