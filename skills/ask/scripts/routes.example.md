# ask routes

Copy this file to `${XDG_CONFIG_HOME:-~/.config}/ask/routes.md` and edit it, or point `ASK_ROUTES` at any file.

Each line is `ask <task>: target, target`. The first target that answers wins. A limit error,
timeout or empty answer moves on to the next one. Targets are `provider:model` with an optional
`@effort`, such as `claude:sonnet@low`. Run `ask models` to see the names each provider accepts.
Delete any target whose CLI or API key you don't have; `ask` skips it and tries the next one, but
a shorter list fails faster.

A task with no line here uses `claude:sonnet@low`.

ask fast: claude:sonnet@low, codex:gpt-6-luna@low
ask extract: claude:sonnet@low, codex:gpt-6-luna@low
ask triage: claude:sonnet@low, codex:gpt-6-luna@low
ask review: codex:gpt-6.1-sol@medium, claude:sonnet@medium
ask challenge: claude:opus@medium, codex:gpt-6.1-sol@medium
ask research: claude:sonnet@medium, openrouter:z-ai/glm-5.3

## Local only

`private` and `private-deep` are local-only tasks. They accept `ollama` targets and nothing else,
and they never fall back to the default route, so the prompt cannot leave your machine. Without a
line here they refuse to run. Pull the model first with `ollama pull`.

ask private: ollama:gemma4:e2b-it-q4_K_M
ask private-deep: ollama:gemma4:26b@high
