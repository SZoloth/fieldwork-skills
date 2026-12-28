# Fieldwork skills

Four skills from [Primitives](https://primitives.szoloth.com), small, finished tools for you and your agents. They work in Claude Code and Codex.

- **finish** carries an agreed task through verification at its destination.
- **product-research** takes a company name, gathers public company and customer evidence, compares alternatives, and writes a sourced product and market dossier.
- **ask** sends a bounded prompt, a pile of files or a long log to another model, with a fallback chain, a tool mode and a spend gate, so you don't read it all into your own context.
- **better** turns a rough request into a sharper brief, with a way to check the answer. It also works on something already underway. For plans, it also asks what a 10x version would take.

## Install in one project

Run this in your project and choose the skills and agents you want. It needs Node and uses the [skills](https://github.com/vercel-labs/skills) installer.

```sh
npx skills add SZoloth/fieldwork-skills
```

To copy them by hand instead, get the files first:

```sh
git clone https://github.com/SZoloth/fieldwork-skills
cd fieldwork-skills
```

Then set `project` to your project's folder and run this. It installs for Codex. For Claude Code, change `.agents/skills` to `.claude/skills`.

```sh
project=/path/to/your/project
(
  set -eu
  test -d "$project"
  dest="$project/.agents/skills"
  mkdir -p "$dest"
  for skill in finish product-research better ask; do
    if [ -e "$dest/$skill" ] || [ -L "$dest/$skill" ]; then
      echo "Already exists: $dest/$skill" >&2
      exit 1
    fi
  done
  cp -R skills/finish skills/product-research skills/better skills/ask "$dest/"
)
```

Start a fresh session in that project. In Codex use `$finish`, `$product-research`, `$better`, or `$ask`. In Claude Code use the same names with a slash, such as `/finish`.

- **Finish:** “Use finish to deploy the approved change to staging. You have approval to merge this PR and deploy there. Verify the changed behavior at the staging URL.” The skill carries that approval through recoverable failures. A change to the target needs a decision from you.
- **Product research:** “Use product-research on Obsidian.” The agent identifies the product, collects evidence, researches unresolved channels and writes the report. [Read the Obsidian investigation](skills/product-research/examples/obsidian.md).

## Run the research collector

The skill uses Python 3.9 or later and an agent with public web search. You can also run its collector directly. This command sends the company name to Apple’s US App Store search, Hacker News search and Google News. It prints dated JSON with candidate sources, coverage and follow-up queries.

```sh
python3 skills/product-research/scripts/research.py "Obsidian"
```

Once you confirm a product’s App Store ID and publisher domain, add `--domain obsidian.md --app-id 1557175442` to collect up to 50 recent reviews and group them by theme and sentiment. Add `--plan` to print the search queries offline. The separate `--brave` option uses your Brave Search API key and can consume credits. The default run uses public endpoints without credentials.

The agent opens sources and researches the company, pricing, Reddit and forum discussions, competitors, distribution and product changes. It returns the dossier and explains missing evidence. The CLI alone returns research material for that investigation.

## Use better

Try `/better Help me figure out why people abandon checkout`. You get a sharper research prompt and a way to check the answer. If you already have an investigation underway, try `/better We only looked at completed orders`. The agent revises the brief and follows it within the scope you approved.

This edition builds on Josh’s original idea. Sam added the cross-field research step, guidance for choosing methods and checks, and a 10x question adapted from Addy Osmani’s essay “Your Ambition is your Agent’s Bottleneck.” The skill uses its own wording and works on its own. [Josh’s original /better](https://gist.github.com/joshp123/a1443d30fa1b7c577e74882895cea61b).

## Use ask

Copy `skills/ask/scripts/routes.example.md` to `~/.config/ask/routes.md` and delete the targets you can't run. Then try it from a shell, with no model call yet:

```sh
python3 skills/ask/scripts/ask fast --dry-run "Summarize this log"
```

You get the resolved route and the exact command it would run. Drop `--dry-run` and pipe in text, such as `cat build.log | python3 skills/ask/scripts/ask extract "List every error"`, and the first model on the route that answers wins. A limit error, timeout or empty answer moves on to the next one. Models get no tools unless you pass `--tools read` or `--tools write`. API keys come from your environment, and OpenRouter calls stop at a daily spending limit until you approve more. The skill tells your agent when to use it, how to keep private text on local models, and to ask you before it passes `--approve-spend`. [Read the setup notes](skills/ask/SKILL.md).

## License

The files in this package are available under the [MIT License](LICENSE). Linked publications and third-party source pages retain their own terms.
