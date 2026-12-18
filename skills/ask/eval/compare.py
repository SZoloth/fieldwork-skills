#!/usr/bin/env -S python3 -I
"""Paired comparison of two OpenAI chat models on the ask fixture.

    OPENAI_API_KEY=... python3 -I skills/ask/eval/compare.py \
        --model gpt-6-luna@low --model gpt-6.3-astra@low \
        --price gpt-6-luna=IN,OUT --price gpt-6.3-astra=IN,OUT [--reps 3]

Each case runs through ask-http's own request() and answer() functions, so a pass here means the
`openai:` target in ask would pass too. Prices are USD per million input and output tokens; leave
them out and cost reads "n/a". Prints accuracy with a 95% Wilson interval, a paired sign test on
the cases where the models disagree, p50/p95 latency, and cost per 1,000 items. --check grades
each case's gold answer and calls nothing. Makes real API calls otherwise.
"""
import argparse, importlib.machinery, importlib.util, json, math, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURE = HERE / "fixture.jsonl"


def load_http():
    path = str(HERE.parent / "scripts/ask-http")
    loader = importlib.machinery.SourceFileLoader("ask_http", path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("ask_http", loader))
    loader.exec_module(mod)
    return mod


def cases(path=FIXTURE):
    return [json.loads(line) for line in open(path) if line.strip()]


def prompt_for(case):
    """The case prompt, with the file attached the way `ask extract -f FILE "q"` builds it."""
    if "file" not in case:
        return case["prompt"]
    text = (ROOT / case["file"]).read_text().splitlines()
    lo, hi = case.get("lines", [1, len(text)])
    body = "\n".join(text[lo - 1:hi])
    return f"{case['prompt']}\n\nFILE: {case['file']}\n```\n{body}\n```"


def grade(check, out):
    s = out.strip().rstrip(".").strip("`*\"' ")
    if "exact" in check:
        return s.lower() == check["exact"].lower()
    if "regex" in check:
        return re.fullmatch(check["regex"], s) is not None
    if "all" in check:
        return all(x in s for x in check["all"])
    raise ValueError(f"unknown check {check}")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def sign_test(b, c):
    """Two-sided exact binomial p-value on discordant pairs (McNemar exact)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    i = (len(xs) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def run_one(http, spec, prompt, key):
    model, _, effort = spec.partition("@")
    t = time.monotonic()
    try:
        with urllib.request.urlopen(http.request("openai", model, effort, key, prompt), timeout=http.TIMEOUT) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        return {"ok": False, "err": http.http_error("openai", e), "sec": time.monotonic() - t}
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        return {"ok": False, "err": type(e).__name__, "sec": time.monotonic() - t}
    sec = time.monotonic() - t
    text, why = http.answer("openai", data)
    u = data.get("usage") or {}
    return {"ok": why is None, "err": why, "text": text, "sec": sec,
            "in": u.get("prompt_tokens", 0), "out": u.get("completion_tokens", 0)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", action="append", default=[])
    ap.add_argument("--price", action="append", default=[], help="model=IN,OUT USD per 1M tokens")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--fixture", default=str(FIXTURE))
    ap.add_argument("--out", help="write raw rows as JSONL here")
    ap.add_argument("--check", action="store_true", help="grade gold answers; no calls")
    a = ap.parse_args(argv)
    cs = cases(a.fixture)
    if a.check:
        bad = [c["id"] for c in cs if not grade(c["check"], c["gold"])]
        for c in cs:
            prompt_for(c)  # every referenced file and line range must exist
        print(f"{len(cs)} cases, {len(bad)} gold failures {bad}")
        return 1 if bad else 0
    if len(a.model) != 2:
        ap.error("give exactly two --model (current first, candidate second)")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        print("compare: OPENAI_API_KEY not set", file=sys.stderr)
        return 1
    prices = {}
    for p in a.price:
        m, _, v = p.partition("=")
        i, _, o = v.partition(",")
        prices[m] = (float(i), float(o))
    http = load_http()
    rows = []
    for rep in range(a.reps):
        for c in cs:
            pr = prompt_for(c)
            for spec in a.model:
                r = run_one(http, spec, pr, key)
                r.update(model=spec, id=c["id"], rep=rep, correct=r["ok"] and grade(c["check"], r.get("text", "")))
                rows.append(r)
                print(f"{'pass' if r['correct'] else 'FAIL'} {spec:24} {c['id']:24} {r['sec']:5.1f}s "
                      f"{(r.get('text') or r.get('err') or '')[:50]!r}", file=sys.stderr)
    if a.out:
        Path(a.out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    summary = {}
    for spec in a.model:
        rs = [r for r in rows if r["model"] == spec]
        k, n = sum(r["correct"] for r in rs), len(rs)
        lo, hi = wilson(k, n)
        secs = [r["sec"] for r in rs if r["ok"]]
        name = spec.partition("@")[0]
        cost = "n/a"
        if name in prices:
            pi, po = prices[name]
            per = sum(r.get("in", 0) * pi + r.get("out", 0) * po for r in rs) / 1e6 / n
            cost = round(per * 1000, 4)
        summary[spec] = {"acc": round(k / n, 3), "k": k, "n": n, "ci95": [round(lo, 3), round(hi, 3)],
                         "p50_s": round(pct(secs, .5), 2), "p95_s": round(pct(secs, .95), 2),
                         "errors": sum(not r["ok"] for r in rs), "usd_per_1k": cost,
                         "fails": sorted({r["id"] for r in rs if not r["correct"]})}
    cur, cand = a.model
    by = {(r["id"], r["rep"], r["model"]): r["correct"] for r in rows}
    pairs = [(by[(c["id"], rep, cur)], by[(c["id"], rep, cand)]) for c in cs for rep in range(a.reps)]
    b = sum(x and not y for x, y in pairs)
    c = sum(y and not x for x, y in pairs)
    summary["paired"] = {"current_only": b, "candidate_only": c, "sign_test_p": round(sign_test(b, c), 4)}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
