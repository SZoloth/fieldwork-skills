# Obsidian · company and product research

**Test whether a new Sync subscriber can tell which service is moving their notes.** One subscriber signed in on two PCs and expected their notes to appear. Another could see the same files on two devices but could not tell whether Obsidian or iCloud had moved them. Both accounts point to a specific test: can someone connect a second device and recognize success? [Two-PC report](https://www.reddit.com/r/ObsidianMD/comments/1jb1cw1/) · [iPad report](https://www.reddit.com/r/ObsidianMD/comments/1oynho4/) · [Current setup flow](https://obsidian.md/help/sync/setup)

Public sources inspected November 21, 2026. The subject is the note-taking product at obsidian.md, published on the US App Store by Dynalist Inc.

## What the company sells

Obsidian lets people keep their notes locally as Markdown files. The core app is free, including at work. In February 2025 the company made its commercial license optional, citing confusion over the old terms. Obsidian says users fund the company. Its paid services include Sync, starting at US$4 per user per month billed annually or US$5 billed monthly, and Publish. Its public statements establish its funding model; they do not disclose revenue, profitability or how much either service contributes. No reliable spend or layoff figure for this entity emerged from the sources checked. [Commercial change](https://obsidian.md/blog/free-for-work/) · [Company](https://obsidian.md/about) · [Pricing](https://obsidian.md/pricing)

The product reaches people outside the editor. Its free Web Clipper saves material from a browser to a vault, and its public directory lets people discover plugins before installing them. A November 2 desktop release improved plugin startup time and added commands for inserting content under a heading. Those are visible distribution and development activities. Traffic, search rank and the share of users acquired through plugins remain unknown. [Web Clipper](https://obsidian.md/help/web-clipper) · [Community directory](https://obsidian.md/help/community-directory) · [Desktop release](https://obsidian.md/changelog/2026-11-02-desktop-v1.15.0/)

## What customers experience

| Situation | Evidence | What it changes |
|---|---|---|
| A subscriber adds another computer | The two-PC user had bought Sync, logged in twice and enabled the feature. Their question was why no files had appeared. In a separate thread a subscriber with files on both devices still doubted the setup. | Observe users through the first note that travels between devices. Counting logins or purchases would miss both experiences. [First account](https://www.reddit.com/r/ObsidianMD/comments/1jb1cw1/) · [Second account](https://www.reddit.com/r/ObsidianMD/comments/1oynho4/) |
| A writer builds a personal knowledge base | One US App Store reviewer preferred the flexibility to Notion after learning Markdown. Another praised desktop plugins but preferred Apple Notes for quick mobile notes and objected to paying for sync. | A writer who likes the desktop app may still choose another mobile tool. Better setup can help an existing subscriber; it cannot resolve a price objection. [US App Store reviews](https://apps.apple.com/us/app/obsidian-connected-notes/id1557175442?see-all=reviews) |
| A new user starts with an empty workspace | A G2 reviewer described spending early weeks configuring plugins before writing. Obsidian’s directory confirms there are many ways to extend the product. | Test a small starter workflow for people who arrive to write. Preserve the ability to configure a workspace for users who want it. [Customer review](https://www.g2.com/products/obsidian/reviews) · [Plugin directory](https://obsidian.md/help/community-directory) |

**Counterevidence.** Obsidian already has a disconnected state, an activity log and instructions for connecting a second device. A historic forum report described a second login resolving a setup failure and is filed in the bug graveyard. These sources support testing whether people understand today's flow. They do not establish a current sync defect. [Status and activity log](https://obsidian.md/help/sync/messages) · [Historic support thread](https://forum.obsidian.md/t/initial-setup-of-obsidian-sync-doesnt-load-vaults-until-you-login-a-second-time/85822)

## What else a customer can choose

The comparison follows one job: write on a computer and find the note on another device. Prices use the currency and billing period shown on the source page.

| Product | How it handles the job | Reason to choose it |
|---|---|---|
| Obsidian | Local Markdown files; optional managed, encrypted Sync starts at US$4/month billed annually. | Keep a file-based collection and add a managed service when needed. [Plans](https://obsidian.md/pricing) |
| Joplin | Joplin Cloud Basic lists €2.99/month or €28.69/year. OneDrive is also a supported sync target. | Choose between managed hosting and an existing storage account. [Plans](https://joplinapp.org/plans/) · [OneDrive](https://joplinapp.org/help/apps/sync/onedrive/) |
| Standard Notes | Its free Standard plan includes encrypted notes and unlimited device sync. More editors and storage sit in paid plans. | Avoid a subscription for the specific job of keeping basic encrypted notes in sync. [Plans](https://standardnotes.com/plans) |
| Notion | A free plan is available. Its desktop and mobile apps let users select pages for offline use; paid plans also download recent and favorite pages automatically. | Use a shared workspace and choose which material to carry offline. [Pricing](https://www.notion.com/pricing) · [Offline behavior](https://www.notion.com/help/use-pages-offline) |
| Apple Notes | Notes stored in iCloud stay up to date across devices using the same account. A reviewer already used Apple Notes for quick mobile capture. | Keep a familiar Apple workflow with no new notes app to adopt. [Apple’s guide](https://support.apple.com/en-euro/guide/icloud/-mm2d069f7097/icloud) · [Customer comparison](https://apps.apple.com/us/app/obsidian-connected-notes/id1557175442?see-all=reviews) |

A switching account illustrates what the comparison table misses. In 2021, a Joplin user tried Obsidian because the notes stayed on their hard drive, then returned to Joplin because their tag-heavy workflow was easier there. That account identifies a task to test in today's products. Its age rules it out as evidence of a present feature gap. [User’s comparison](https://discourse.joplinapp.org/t/back-to-joplin-after-a-few-weeks-with-obsidian/15390)

## Product decisions

1. **Test the first paid sync before building another indicator.** Observe new subscribers connecting a second device. Ask them to create one note, find it on the other device, and explain which service moved it. Record where they stall and whether the existing status or log helps. If they understand the setup but the file fails to arrive, investigate reliability instead.
2. **Address price objections separately.** Compare people who passed on Sync with those who bought it but got stuck. Ask what they use instead and what they expected to pay for. If the former group already gets the sync it wants for free, clearer onboarding alone is unlikely to change the purchase. [Pricing](https://obsidian.md/pricing) · [Free alternative](https://standardnotes.com/plans)
3. **Test whether customization helps people start or delays them.** Compare the current first session with one optional starter workflow. Measure whether newcomers write a note they return to within a week. Interview people who prefer the blank workspace before changing the default. A plugin ecosystem could drive repeat use, but the cited reviews establish neither retention nor causation. [Customer evidence](https://www.g2.com/products/obsidian/reviews)

## How far the evidence goes

The run started with the name alone. Public lookup returned several similarly named apps, including the separate Obsidian Web Clipper. The publisher and product ID identified the notes app. The collector checked its US review feed, Hacker News and reporting leads. One headline concerned a geothermal project and was excluded. The investigation also opened first-party product documentation, customer discussions, review pages and competitor pricing. The documentation was inspected; a paid two-device setup was not exercised.

The collector read the 50 most recent reviews returned by the US App Store feed. On the full review bodies, its keyword rules tagged 35 for mobile, 20 for integration, 19 for features and two for pricing. A review can appear in more than one group. Those counts guide further reading; the sample gives little basis for treating price as the dominant complaint. The two subscriber threads identify a testable problem but cannot establish its frequency. Search volume, acquisition mix, retention cohorts and current financials remain unverified. [Product listing](https://apps.apple.com/us/app/obsidian-connected-notes/id1557175442)
