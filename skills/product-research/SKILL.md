---
name: product-research
description: Run company, product, market and customer research from a company or product name. Collect public evidence, compare alternatives and deliver a sourced research dossier with product decisions and tests.
---

# Product research

“Research Acme” is enough to start. Run the investigation yourself. The user does not need to supply sources, a research question or a filled template. Default to the whole company and its main product. A follow-up question can narrow the investigation. If unrelated companies share a name, resolve the identity from context and public sources, or ask which company the user means.

## Collect

From this skill directory, run `python3 scripts/research.py "Company"`. Read the JSON: `sources` contains live results and failures; `queries` contains the searches still needed. Keep the research files in a new working folder. Use the agent's own web search for those queries. If the reader has explicitly opted into Brave Search, the CLI can run them with `--brave`. Search results are leads. Open the pages that support a finding. When a source is blocked, try another public source and record the gap. If web search is unavailable, deliver what the collectors establish and identify the missing channels.

Confirm the official website and product from a first-party page. For an iOS product, verify its Apple listing from the publisher's site, then rerun with `--domain example.com --app-id 12345` using the real domain and ID. Once you identify alternatives, add up to two `--competitor "Name"` flags for deeper searches. Record research date, source date where known, URL, market/country and sample size for numerical claims.

| Investigate | Evidence to collect and checks to make |
| --- | --- |
| Company and health | Identify leadership, customer and buyer, business model, funding or financial disclosures, and recent moves. Search for dated layoff or hiring evidence and, where applicable, a matching Ramp vendor. Separate a company statement, a third-party indicator, and an unknown. Verify the legal entity before attaching a funding round. |
| Shipped product and distribution | Inspect pricing, documentation, release notes, and the public path to first use. Check the homepage, blog or technical content, releases and search results for the buyer's task. Say which surfaces you used and which you read about. Search hits alone cannot establish ranking, traffic or growth. Use historical prices, keyword-volume or AI-answer data only when the relevant source is accessible and authorized. |
| Customer experience | Discover relevant Reddit communities, then look for comparisons, complaints and praise within them. Also seek app reviews, G2/Capterra and a product forum or issue tracker. Sample favorable, critical and ordinary experiences. Keep each excerpt linked to the review or thread; confirm speaker and context. Treat one repeated account as one voice. Contrast channels and note who is missing. |
| Market and substitutes | Identify alternatives customers actually mention, including a manual/default option. Compare the same job, entry price, billing period, included features, switching costs and reason to choose each. Aim for four to six credible alternatives when the category supports it. Investigate the closest two more deeply. Check launch, pricing or partnership changes that could affect the comparison. |

## Analyze the evidence

The App Store collector groups reviews using the same keyword categories as the customer-research workflow. For additional sources you opened, create `voices.json` as an array of objects with `channel` (`reddit`, `community`, or `review`), `url` and `excerpt`. Use a distinct public item `id` when several reviews share one listing URL. Run `python3 scripts/voices.py < voices.json` to group discussion themes and review sentiment and trace them to source IDs or URLs. Read the underlying evidence before interpreting the counts. A keyword match can misread irony or negation; an untagged review can still be important. Use short, necessary excerpts in shared reports.

Before citing a theme, open the matching items and check what the keyword refers to. “Freely drag” can match pricing; switching between two screens can match switching vendors. A reviewer can love the product and still report crashes. Use the verified meaning in the dossier and label mechanical counts as keyword matches.

Describe the people who use the product by situation: what they are trying to do, what happens instead, and which workaround they use. Seek independent voices for recurring pains. Compare each opportunity with the feature the company already ships. For a growth decision, trace discovery → first value → repeat use → payment; identify the feedback loop, delay and constraint. Separate observations from assumptions about conversion or retention.

Develop three to five findings when the evidence warrants them. For each, show the evidence across channels, an alternative explanation, the decision it would change and the smallest test that could reverse the recommendation. Check the strongest claim against a contrary source. Drop or narrow any claim that fails. Preserve uncertainty explicitly, especially when the sample comes from support forums, the company does not publish financials or a competitor serves a different buyer.

## Deliver

Give the user a readable Markdown dossier: lead with the most consequential finding, then company and product, customer evidence, competitor comparison, and decisions with tests. Include dated source links near the claims, what you actually collected, unavailable channels and unresolved questions. Supply the path to the supporting evidence and theme counts when you have a workspace. Share the dossier first. A JSON result, list of queries, or file of user quotations is intermediate work.

[Read a completed investigation of Obsidian](examples/obsidian.md). For a narrowly scoped follow-up, the optional `scripts/brief.py` renders a [compact evidence record](examples/github-issue-forms.json).
