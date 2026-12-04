---
name: ask
description: Send a bounded prompt, a pile of files or a long log to another model through the ask CLI, with a fallback chain and spend limits, instead of reading it all into your own context.
---

# Ask

`ask <task> "prompt"` sends a prompt to the first model on that task's route that answers. A limit error, timeout or empty answer moves on to the next model. Every call logs its metadata (task, model, time, cost) and never the prompt text.

The script is `scripts/ask`. Run it by path, or put it on your PATH. It needs Python 3.9 or later and `ask-http` in the same folder.

## Set up once

1. Copy `scripts/routes.example.md` to `~/.config/ask/routes.md` (or `$XDG_CONFIG_HOME/ask/routes.md`). Set `ASK_ROUTES` to use a file somewhere else. Delete the targets you can't run.
2. Install the CLIs you want to route to: `claude`, `codex`, `agy` (Google Antigravity), `pi`, `grok` (Grok Build) and `poolside`. Each is found on your PATH and uses its own login.
3. For HTTP targets, export the key in the environment before the call: `NVIDIA_API_KEY`, `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`. `ask` never stores keys. A target whose variable is unset is skipped with the reason `<VAR> not set`. `ollama` targets need no key. They talk to `127.0.0.1:11434`, or the loopback address in `ASK_OLLAMA_HOST`.
4. To let Grok edit files, add this to `~/.grok/sandbox.toml`. Without it Grok refuses to start in write mode, so write calls fail closed:

   ```toml
   [profiles.ask-write]
   extends = "workspace"
   ```

State lives in `$XDG_STATE_HOME/ask` (default `~/.local/state/ask`): `calls.jsonl`, `cooldown.json` and `spend.json`.

## When to use it

Use `ask` when the text to process is large and not already in your context: several files, a long log, a transcript, a batch of documents, or a loop over many items in a script. Pipe it in instead of reading it yourself or starting a subagent just to summarize it.

```sh
cat a.log b.log | ask extract "List every distinct error and its first timestamp."
git diff | ask review "Find bugs in this change."
ask fast -f notes.md "Summarize in five bullets."
```

Don't use it for short text you already hold, for exploring a repo, or for judgment the user will read. Do that work yourself.

Treat every answer as a candidate. Check it against the source or run a test before you rely on it.

## Tools

By default the model gets no tools and gives one answer. Use that for text in, text out.

- `--tools read` lets the model read and search files under the current directory over several steps.
- `--tools write` also lets it edit files there. It needs a git repo. If an attempt fails and the files changed, `ask` stops the chain instead of letting the next model edit on top of a half-finished change. Check `git diff` before you go on. The check can't see gitignored files.
- `pi` is read-only. Targets that can't use tools are skipped in these modes.
- `codex` and `grok` get their connectors, plugins, MCP servers, web search, image tools and subagents switched off. Lean `codex` calls also skip your `~/.codex/config.toml`, so its profiles and settings don't apply, and its shell sees only a minimal environment, never your keys.
- `--full-context` keeps the repo, MCP and skill context the model would normally load. The default is lean. With tools off, `codex` and `grok` still get no MCP or connector tools.

## Pin a model

`--via claude:sonnet@low` forces one model. A comma list is its own fallback chain. Effort goes after `@`. `ask models` lists the names each provider takes.

## Privacy

Don't send client data, an employer's proprietary material or code diffs through a cloud route you haven't cleared. Use the local-only tasks `private` and `private-deep` for sensitive text. They accept `ollama` targets only, never fall back to the default route, and refuse to run if the routes file has no local line for them. Models whose name ends in `cloud` are refused, because a signed-in Ollama daemon sends those to a remote service. Turn Ollama's cloud features off if you need the guarantee for every model.

To keep personal data about other people on one provider, pin it with `--via claude:<model>` so it never falls back across providers. An empty `--via` is an error.

## Spend

Only OpenRouter is metered. Once today's spend reaches the approved amount (`ASK_OPENROUTER_DAILY_USD`, default $10), the call stops with "ask the user". Ask the user in chat. Rerun with `--approve-spend` only after they say yes. Each approval opens another block of the same size. At a terminal, `ask` prompts instead. If an OpenRouter call fails or times out and its cost is unknown, `ask` counts the rest of today's block as spent, so the next paid call needs approval.

Agy runs with `useG1Credits` off, so past its plan quota it fails and the chain moves on. It never buys AI credits.

## Other commands

- `ask <task> --dry-run "q"` prints the resolved route and the exact command, and calls nothing.
- `ask routes` shows the routing table. `ask stats [days]` shows calls, fallbacks, failures and callers.
- Set `ASK_CALLER=<name>` in scripts so the log records who called.
- `ASK_TIMEOUT` (seconds, default 600) caps each attempt.

## Check the install

`scripts/live_check.sh` makes real model calls: every route and target, then read and write checks in a throwaway repo for whichever of claude, codex and grok are installed. It can spend quota or API credit. It exits non-zero if any check fails.
