#!/bin/bash
# Live check: every route target answers 17*23, every route answers end to end, and
# --tools read/write work in a throwaway git repo. This makes real model calls and can spend
# quota or API credit. Usage: live_check.sh [-P parallel]   (default 4). Exits non-zero if any check fails.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ASK="$HERE/ask"
P=4; [ "${1:-}" = "-P" ] && P=${2:-4}
OUT=$(mktemp -d "${TMPDIR:-/tmp}/ask-live.XXXXXX")
trap 'cd /; rm -rf "$OUT"' EXIT
Q='Reply with only the number, nothing else: 17*23'
export ASK_CALLER=live-check ASK OUT Q
failed=0

if command -v agy >/dev/null; then
  live_agy=$("$ASK" models 2>/dev/null | sed -n 's/^  agy://p')
  for slug in $("$ASK" routes | grep -oE 'agy:[^[:space:]]+' | sed 's/^agy://' | sort -u); do
    grep -Fxq "$slug" <<<"$live_agy" || { echo "FAIL agy:$slug missing from agy models"; failed=1; }
  done
fi

one() {  # $1 label, rest = ask args; prints one result line, exit 1 on failure
  label=$1; shift; s=$(date +%s)
  out=$(perl -e 'alarm 300; exec @ARGV' "$ASK" "$@" </dev/null 2>"$OUT/err.$$.$RANDOM"); rc=$?
  ok=FAIL; [ "$rc" = 0 ] && [ "$(tr -d '[:space:]' <<<"$out")" = 391 ] && ok=pass
  printf '%-4s %-45s rc=%s %3ss %s\n' "$ok" "$label" "$rc" "$(( $(date +%s)-s ))" "$(head -c 60 <<<"$out" | tr '\n' ' ')"
  [ "$ok" = pass ]
}
export -f one

# Every route, and every target on it, answers.
{
  "$ASK" routes | while read -r task chain; do
    echo "route:$task|$task|$Q"
    for t in $(sed 's/ -> / /g' <<<"$chain"); do echo "$t|fast --via $t|$Q"; done
  done | sort -u -t'|' -k1,1
} > "$OUT/jobs"
results=$(while IFS='|' read -r label args q; do printf '%s\0%s\0' "$label" "$args"; done < "$OUT/jobs" |
  xargs -0 -n2 -P "$P" bash -c 'one "$0" $1 "$Q"' | sort)
echo "$results"
grep -q '^FAIL' <<<"$results" && failed=1

# Tools: read and write in a fixture repo, for whichever of claude, codex and grok are installed.
R="$OUT/repo"
# Stop if the fixture can't be built: the write checks reset files with git, and must never do
# that in the caller's own repository.
{ mkdir -p "$R" && cd "$R" && git init -q . && printf 'LIMIT = 391\n' > conf.py &&
  printf 'def add(a, b):\n    return a - b\n' > calc.py &&
  git add -A && git -c user.name=t -c user.email=t@example.invalid commit -qm "test: fixture" &&
  [ "$(git rev-parse --show-toplevel)" = "$(cd "$R" && pwd -P)" ]; } ||
  { echo "live_check: could not build the fixture repo in $R" >&2; exit 1; }

write_check() {  # $1 target
  git -C "$R" checkout -q -- . ; s=$(date +%s)
  perl -e 'alarm 300; exec @ARGV' "$ASK" fast --tools write --via "$1" \
    "calc.py add() subtracts. Fix it to add. Change nothing else." </dev/null >/dev/null 2>&1; rc=$?
  # Compare text, never import: the file is model-written code. Requires ask to exit 0.
  ok=FAIL; [ "$rc" = 0 ] && grep -qE '^ +return a \+ b *$' calc.py && ! grep -q 'a - b' calc.py && ok=pass
  printf '%-4s %-45s rc=%s %3ss\n' "$ok" "write $1" "$rc" "$(( $(date +%s)-s ))"
  [ "$ok" = pass ]
}
for t in claude:sonnet@low codex:gpt-6-luna@low grok:grok-4.7; do
  bin=${t%%:*}
  command -v "$bin" >/dev/null || { echo "skip $t ($bin not on PATH)"; continue; }
  one "read  $t" fast --tools read --via "$t" "What number is LIMIT set to in conf.py? Reply with only the number." || failed=1
  write_check "$t" || failed=1
done

# Grok no-tools mode must start with an explicit empty tool list. Grok updates itself, and ask removes
# tools by name, so a new or renamed tool would slip through without this check.
if command -v grok >/dev/null; then
  tools=$(perl -e 'alarm 300; exec @ARGV' python3 -I - "$ASK" <<'PY'
import importlib.machinery, importlib.util, json, os, subprocess, sys
loader = importlib.machinery.SourceFileLoader("ask_cli", sys.argv[1])
ask = importlib.util.module_from_spec(importlib.util.spec_from_loader("ask_cli", loader)); loader.exec_module(ask)
cmd = ask.command("grok:grok-4.7", "Say ok.", os.getcwd(), make_tempfile=False)[0]
cmd[-2:-2] = ["--output-format", "streaming-messages-json"]
r = subprocess.run(cmd, capture_output=True, text=True, env=ask.clean_env())
tools, done = None, False
for line in r.stdout.splitlines():
    try: d = json.loads(line)
    except ValueError: continue
    if d.get("type") == "system" and d.get("subtype") == "init" and isinstance(d.get("tools"), list): tools = d["tools"]
    if d.get("type") == "result" and not d.get("is_error"): done = True
if r.returncode or not done or tools is None: print(f"BROKEN rc={r.returncode} result={done} init={tools is not None}")
else: print(",".join(tools) or "NONE")
PY
  )
  ok=FAIL; [ "$tools" = NONE ] && ok=pass
  printf '%-4s %-45s %s\n' "$ok" "no-tools grok:grok-4.7" "tools=$tools"
  [ "$ok" = pass ] || failed=1
else
  echo "skip no-tools grok (grok not on PATH)"
fi
exit "$failed"
