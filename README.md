# Fieldwork skills

- **finish** carries an agreed task through verification at its destination.
- **product-research** takes a company name, gathers public company and customer evidence, compares alternatives, and writes a sourced product and market dossier.
- **better-transfer** improves a brief by showing how another field solved a similar problem.

## Install in one project

From the unpacked release directory, set `project` to an existing project you own. Run these commands in a POSIX shell for Codex. For Claude Code, change `.agents/skills` to `.claude/skills`.

```sh
project=/path/to/your/project
(
  set -eu
  test -d "$project"
  dest="$project/.agents/skills"
  mkdir -p "$dest"
  for skill in finish product-research better-transfer; do
    if [ -e "$dest/$skill" ] || [ -L "$dest/$skill" ]; then
      echo "Already exists: $dest/$skill" >&2
      exit 1
    fi
  done
  cp -R skills/finish skills/product-research skills/better-transfer "$dest/"
)
```

Start a fresh session in that project. In Codex use `$finish`, `$product-research`, or `$better-transfer`. In Claude Code use the same names with a slash, such as `/finish`.

- **Finish:** “Use finish to deploy the approved change to staging. You have approval to merge this PR and deploy there. Verify the changed behavior at the staging URL.” The skill carries that approval through recoverable failures. A change to the target needs a decision from you.
- **Product research:** “Use product-research on Obsidian.” The agent identifies the product, collects evidence, researches unresolved channels and writes the report. [Read the Obsidian investigation](skills/product-research/examples/obsidian.md).

## Run the research collector

The skill uses Python 3.9 or later and an agent with public web search. You can also run its collector directly. This command sends the company name to Apple’s US App Store search, Hacker News search and Google News. It prints dated JSON with candidate sources, coverage and follow-up queries.

```sh
python3 skills/product-research/scripts/research.py "Obsidian"
```

Once you confirm a product’s App Store ID and publisher domain, add `--domain obsidian.md --app-id 1557175442` to collect up to 50 recent reviews and group them by theme and sentiment. Add `--plan` to print the search queries offline. The separate `--brave` option uses your Brave Search API key and can consume credits. The default run uses public endpoints without credentials.

The agent opens sources and researches the company, pricing, Reddit and forum discussions, competitors, distribution and product changes. It returns the dossier and explains missing evidence. The CLI alone returns research material for that investigation.

## An exercise for /better

Josh published the [original /better skill](https://gist.github.com/joshp123/a1443d30fa1b7c577e74882895cea61b). Sam’s addition is a test for whether an analogy earns its place in a brief. After using the original, try this follow-up:

> Find another field where people face the same decision. What practice do they use there, and which step in our plan would change if we borrowed it? Drop the comparison if the plan stays the same.

Use the included `better-transfer` skill to run that exercise on any brief. In Codex invoke `$better-transfer`; in Claude Code invoke `/better-transfer`. The upstream skill is available from its author at the link above.

## License

The files in this package are available under the [MIT License](LICENSE). Linked publications and third-party source pages retain their own terms.
