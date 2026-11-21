#!/usr/bin/env python3
"""Collect public product research leads, or print a search plan for a host agent."""

import argparse
from datetime import datetime, timezone
from html import unescape
import http.client
import json
import os
from pathlib import Path
import re
import runpy
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from xml.etree import ElementTree


def name(value):
    value = value.strip()
    if not value or len(value) > 100 or not value.isprintable():
        raise argparse.ArgumentTypeError("supply a single-line name of 1–100 characters")
    return value


def domain_name(value):
    value = value.lower().strip().rstrip(".")
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if len(value) > 253 or not re.fullmatch(rf"(?:{label}\.)+[a-z]{{2,63}}", value):
        raise argparse.ArgumentTypeError("use the verified domain, such as example.com")
    return value


def search_plan(company, domain, competitors):
    target = f'"{company}"'
    site = f"site:{domain}" if domain else target
    queries = [
        ("profile", f"{target} company overview products customers"),
        ("leadership", f"{target} CEO leadership product team"),
        ("funding", f"{target} funding investors financial results"),
        ("health", f"{target} layoffs restructuring hiring"),
        ("spend", f"{target} site:ramp.com vendor spending"),
        ("reddit", f"{target} site:reddit.com user experience problems"),
        ("app_store", f"{target} site:apps.apple.com reviews"),
        ("g2", f"{target} site:g2.com reviews"),
        ("capterra", f"{target} site:capterra.com reviews"),
        ("forums", f"{target} community forum support feedback"),
        ("search_presence", f"{company} {domain or 'official website'}"),
        ("content", f"{site} blog engineering product insights"),
        ("releases", f"{site} changelog OR releases"),
        ("competitors", f'{target} alternatives OR competitors comparison'),
    ]
    for other in competitors:
        queries.extend([("competitor_reviews", f'"{other}" site:g2.com reviews'),
                        ("comparison", f'{target} vs "{other}"')])
    return [{"channel": channel, "query": query} for channel, query in queries]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url, headers, timeout):
    # All request URLs are constructed from fixed service endpoints. Never follow result URLs.
    request = Request(url, headers={"User-Agent": "Fieldwork-Product-Research/1.0", **headers})
    with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("response too large")
    return body


def rows(value):
    if not isinstance(value, list):
        raise ValueError("expected a list")
    return value


def public_link(value):
    if not isinstance(value, str) or not value.isprintable() or any(c.isspace() for c in value):
        return None
    parts = urlsplit(value)
    if parts.scheme in {"https", "http"} and parts.hostname and not parts.username and not parts.password:
        return value
    return None


def apps(body, company, domain, requested_id):
    found = []
    for app in rows(json.loads(body)["results"]):
        app_id = str(app["trackId"])
        if not re.fullmatch(r"[1-9][0-9]{0,14}", app_id):
            continue
        if requested_id and (app_id != requested_id or app.get("kind") != "software"):
            continue
        publisher = app.get("sellerName") or ""
        title = app["trackName"]
        host = urlsplit(public_link(app.get("sellerUrl")) or "").hostname or ""
        domain_match = domain and (host == domain or host.endswith("." + domain))
        if requested_id and not domain:
            match = "supplied_app_id"
        elif domain_match:
            match = "seller_domain"
        elif requested_id:
            match = "seller_domain_unconfirmed"
        elif re.search(r"(?<!\w)" + re.escape(company) + r"(?!\w)", title + " " + publisher, re.I):
            match = "name_candidate"
        else:
            continue
        found.append({"title": title, "id": app_id, "url": f"https://apps.apple.com/us/app/id{app_id}",
                      "publisher": publisher, "seller_domain": host or None, "match": match,
                      "rating": app.get("averageUserRating"), "rating_count": app.get("userRatingCount")})
    return found


def reviews(body, listing):
    feed = json.loads(body)["feed"]
    found = {}
    for item in rows(feed.get("entry", [])):
        review_id = str(item.get("id", {}).get("label", ""))
        if "im:rating" in item and re.fullmatch(r"[1-9][0-9]{0,19}", review_id):
            found[review_id] = {"id": review_id, "channel": "review", "url": listing,
                                "title": item["title"]["label"][:160],
                                "rating": item["im:rating"]["label"], "date": item["updated"]["label"],
                                "excerpt": item.get("content", {}).get("label", "").strip()}
        if len(found) == 50:
            break
    return list(found.values())


def discussions(body):
    found = []
    for story in rows(json.loads(body)["hits"]):
        post = str(story["objectID"])
        if post.isascii() and post.isdecimal() and story.get("title"):
            found.append({"title": story["title"][:200], "url": f"https://news.ycombinator.com/item?id={post}",
                          "date": story.get("created_at"), "comment_count": story.get("num_comments")})
    return found


def reporting(body):
    root = ElementTree.fromstring(body)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("expected RSS")
    return [{"title": item.findtext("title")[:240], "url": item.findtext("link"),
             "publisher": item.findtext("source"), "date": item.findtext("pubDate")}
            for item in root.findall("channel/item")[:5]
            if item.findtext("title") and public_link(item.findtext("link"))]


def web_results(body):
    data = json.loads(body)
    if data.get("type") != "search":
        raise ValueError("unexpected search response")
    return [{"title": unescape(result["title"])[:240], "url": result["url"]}
            for result in rows(data.get("web", {}).get("results", []))
            if result.get("title") and public_link(result.get("url"))]


def collect(company, domain, queries, brave_key=None, app_id=None):
    deadline = time.monotonic() + (90 if brave_key else 30)
    sources = []

    def read(channel, url, parse, *, headers=None, query=None):
        source = {"channel": channel, "url": url, "results": []}
        if query:
            source["query"] = query
        sources.append(source)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            source["status"] = "time_budget_exhausted"
            return source
        try:
            source["results"] = parse(fetch(url, headers or {}, min(6, remaining)))
            source["status"] = "candidates" if source["results"] else "no_matches"
        except HTTPError as exc:
            source.update(status="unavailable", error=f"HTTP {exc.code}")
        except (OSError, http.client.HTTPException) as exc:
            source.update(status="unavailable", error=type(exc).__name__)
        except (ValueError, KeyError, TypeError, AttributeError, ElementTree.ParseError):
            source.update(status="unavailable", error="invalid or incomplete response")
        return source

    if app_id:
        search_url = "https://itunes.apple.com/lookup?" + urlencode({"id": app_id, "country": "us"})
    else:
        search_url = "https://itunes.apple.com/search?" + urlencode(
            {"term": company, "entity": "software", "country": "us", "limit": 8})
    listings = read("app_store", search_url, lambda body: apps(body, company, domain, app_id))
    verified = [app for app in listings["results"] if app["match"] in {"seller_domain", "supplied_app_id"}]
    if len(verified) == 1:
        listing = verified[0]["url"]
        listing_id = verified[0]["id"]
        feed = f"https://itunes.apple.com/us/rss/customerreviews/page=1/id={listing_id}/sortby=mostrecent/json"
        review_source = read("app_reviews", feed, lambda body: reviews(body, listing))
        review_source["listing"] = listing
        if review_source["status"] in {"candidates", "no_matches"}:
            sample = [row for row in review_source["results"] if row["excerpt"]]
            review_source["missing_excerpts"] = len(review_source["results"]) - len(sample)
            summarize = runpy.run_path(str(Path(__file__).with_name("voices.py")))["summarize"]
            review_source["voice_summary"] = summarize(sample)
            for row in sample:
                row["excerpt"] = row["excerpt"][:180]
    else:
        status = "ambiguous_listing" if verified else "unverified_listing"
        reason = ("Multiple publisher apps matched. Supply the verified product's --app-id." if verified
                  else "No verified product match. Check the company domain or supply a verified --app-id.")
        sources.append({"channel": "app_reviews", "status": status, "url": search_url,
                        "results": [], "reason": reason})
    hn = "https://hn.algolia.com/api/v1/search?" + urlencode({"query": company, "tags": "story", "hitsPerPage": 5})
    read("hacker_news", hn, discussions)
    news = "https://news.google.com/rss/search?" + urlencode(
        {"q": f'"{company}"', "hl": "en-US", "gl": "US", "ceid": "US:en"})
    read("public_reporting", news, reporting)
    if brave_key:
        stop_reason = None
        for query in queries:
            url = "https://api.search.brave.com/res/v1/web/search?" + urlencode({"q": query["query"], "count": 3})
            if stop_reason:
                sources.append({**query, "url": url, "status": "skipped", "reason": stop_reason, "results": []})
                continue
            result = read(query["channel"], url, web_results, headers={"X-Subscription-Token": brave_key},
                          query=query["query"])
            if result.get("error") in {"HTTP 401", "HTTP 403", "HTTP 429"}:
                stop_reason = result["error"]
            elif result["status"] == "time_budget_exhausted":
                stop_reason = result["status"]
            else:
                time.sleep(1)
    return sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company", type=name)
    parser.add_argument("--domain", type=domain_name, help="verified company domain for publisher matching and search")
    parser.add_argument("--app-id", help="verified numeric US App Store product ID; uses Apple's exact lookup")
    parser.add_argument("--competitor", type=name, action="append", default=[], help="known alternative (up to two)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="print search queries without contacting any source")
    mode.add_argument("--brave", action="store_true", help="also query Brave Search using BRAVE_SEARCH_API_KEY (may use credits)")
    args = parser.parse_args()
    if len(args.competitor) > 2:
        parser.error("supply at most two competitors")
    if args.app_id and not re.fullmatch(r"[1-9][0-9]{0,14}", args.app_id):
        parser.error("--app-id must be a positive numeric App Store ID")
    key = os.getenv("BRAVE_SEARCH_API_KEY") if args.brave else None
    if args.brave and not key:
        parser.error("--brave requires BRAVE_SEARCH_API_KEY")
    queries = search_plan(args.company, args.domain, args.competitor)
    sources = [] if args.plan else collect(args.company, args.domain, queries, key, args.app_id)
    print(json.dumps({"company": args.company, "domain": args.domain, "app_id": args.app_id, "competitors": args.competitor,
                      "mode": "plan" if args.plan else "brave" if args.brave else "public",
                      "as_of": datetime.now(timezone.utc).date().isoformat(),
                      "queries": queries, "sources": sources}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
