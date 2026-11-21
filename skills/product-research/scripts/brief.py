#!/usr/bin/env python3
"""Validate a product research record and print its Markdown brief."""

import argparse
from datetime import date
from html import escape
from ipaddress import ip_address
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import quote, urlsplit


def line(record, key):
    value = record.get(key) if isinstance(record, dict) else None
    if not isinstance(value, str) or not value.strip() or any(
        unicodedata.category(c) in {"Cc", "Cs", "Zl", "Zp"} for c in value
    ):
        raise ValueError(f"{key} must be nonempty, single-line text")
    return value.strip()


def items(record, key):
    value = record.get(key) if isinstance(record, dict) else None
    if not isinstance(value, list) or not value:
        raise ValueError(f"{key} must be a nonempty list")
    return value


def literal(text):
    # Protect Markdown syntax, raw HTML, and bare URL/email autolinks.
    text = escape(text, quote=False)
    text = re.sub(r"([\\`*_{}\[\]()#!|~])", r"\\\1", text)
    text = re.sub(r"(?i)\b(www)\.", r"\1&#46;", text)
    text = re.sub(r"^(\d+)[.](?=\s)", r"\1\\.", text)
    if text.startswith(("-", "+", "=")):
        text = "\\" + text
    return text.replace("://", "&#58;//").replace("@", "&#64;")


def source_url(value):
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        if not (
            parts.scheme in {"https", "http"} and host and parts.username is None
            and re.fullmatch(r"(?:\[[0-9a-fA-F:.]+\]|[^:\[\]]+)(?::[0-9]+)?", parts.netloc)
            and parts.port != 0
        ):
            raise ValueError
        if any(c.isspace() or c in '\\<>"' for c in value):
            raise ValueError
        try:
            address = ip_address(host)
        except ValueError:
            labels = host.split(".")
            if (
                len(labels) < 2 or len(host) > 253
                or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
                or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", labels[-1])
                or labels[-1] in {"local", "localhost", "internal"} or host.endswith(".home.arpa")
            ):
                raise ValueError
        else:
            if not address.is_global or address.is_multicast:
                raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("url must be a public HTTP(S) URL without credentials") from None
    return escape(quote(value, safe=":/?#[]@!$&'()*+,;=%~-"), quote=False)


def render(record):
    company = literal(line(record, "company"))
    question = literal(line(record, "question"))
    next_test = literal(line(record, "next_test"))
    sources = {}
    for index, source in enumerate(items(record, "sources"), 1):
        try:
            sid = line(source, "id")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", sid) or sid in sources:
                raise ValueError("id must be unique and use letters, digits, hyphens or underscores")
            title = literal(line(source, "title"))
            url = source_url(line(source, "url"))
            observed = line(source, "observed")
            try:
                if date.fromisoformat(observed).isoformat() != observed:
                    raise ValueError
            except ValueError:
                raise ValueError("observed must be a calendar date in YYYY-MM-DD format") from None
            sources[sid] = (url, f"- `{sid}` [{title}](<{url}>) (observed {observed})")
        except ValueError as error:
            raise ValueError(f"source {index}: {error}") from None

    findings = []
    for index, finding in enumerate(items(record, "findings"), 1):
        try:
            kind = line(finding, "kind")
            if kind not in {"Observation", "Inference"}:
                raise ValueError("kind must be Observation or Inference")
            text = literal(line(finding, "text"))
            refs = items(finding, "sources")
            if any(not isinstance(ref, str) or ref not in sources for ref in refs):
                raise ValueError("sources must reference IDs from the source list")
            citations = ", ".join(f"[{ref}](<{sources[ref][0]}>)" for ref in refs)
            findings.append(f"- **{kind}** {text} ({citations})")
        except ValueError as error:
            raise ValueError(f"finding {index}: {error}") from None

    return "\n".join([
        f"# {company}", "", "## Question", "", question, "", "## Findings", "",
        *findings, "", "## Next test", "", next_test, "", "## Sources", "",
        *(entry for _, entry in sources.values()),
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path, help="path to a UTF-8 JSON research record")
    args = parser.parse_args()
    try:
        with args.record.open(encoding="utf-8") as stream:
            brief = render(json.load(stream))
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
    print(brief)


if __name__ == "__main__":
    main()
