"""Group reviewed customer excerpts using discussion themes and review tags."""

import json
import sys
from urllib.parse import urlsplit


THEMES = {
    "painPoints": ["frustrating", "annoying", "hate", "terrible", "broken", "sucks", "disappointed", "useless", "waste", "problem", "issue", "bug"],
    "switchingCosts": ["switching", "migrate", "transfer", "export", "import", "stuck", "locked", "trapped", "moving from"],
    "networkEffects": ["everyone uses", "my friends use", "team uses", "share with", "collaborate", "together", "group"],
    "pricing": ["expensive", "price", "cost", "worth", "value", "pay", "subscription", "tier", "free", "premium"],
    "competitors": ["vs", "versus", "compared to", "better than", "worse than", "alternative", "instead of", "switched to", "switched from"],
    "features": ["feature", "wish", "want", "need", "missing", "add", "should have", "would love", "please add"],
    "praise": ["love", "amazing", "great", "excellent", "best", "recommend", "perfect", "game changer"],
}

TAGS = {
    "ux": ["confusing", "intuitive", "easy to use", "hard to use", "ui", "interface", "design", "navigation", "layout"],
    "performance": ["slow", "fast", "lag", "crash", "bug", "freeze", "responsive", "speed", "loading"],
    "pricing": ["expensive", "cheap", "worth", "overpriced", "affordable", "value", "subscription", "free tier"],
    "support": ["support", "help", "response", "customer service", "ticket", "documentation", "community"],
    "features": ["feature", "missing", "wish", "want", "need", "add", "roadmap", "update"],
    "reliability": ["reliable", "unreliable", "downtime", "stable", "outage", "trust", "depend"],
    "integration": ["integrate", "api", "connect", "sync", "export", "import", "plugin", "extension"],
    "onboarding": ["onboarding", "learning curve", "getting started", "tutorial", "documentation", "setup"],
    "mobile": ["mobile", "app", "ios", "android", "phone", "tablet"],
    "enterprise": ["enterprise", "team", "organization", "admin", "permissions", "security", "sso"],
}

SENTIMENT = {
    "positive": ["love", "amazing", "excellent", "perfect", "best", "great", "awesome", "fantastic", "recommend", "game changer"],
    "negative": ["hate", "terrible", "awful", "worst", "horrible", "disappointed", "frustrating", "waste", "regret", "avoid"],
    "neutral": ["okay", "fine", "average", "decent", "acceptable"],
}


def summarize(entries):
    if not isinstance(entries, list):
        raise ValueError("expected an array of excerpts")
    themes, tags, seen = {}, {}, set()
    for index, row in enumerate(entries, 1):
        if not isinstance(row, dict):
            raise ValueError(f"entry {index}: expected channel, url, excerpt")
        channel, url, excerpt = (row.get(k) for k in ("channel", "url", "excerpt"))
        if channel not in ("reddit", "community", "review"):
            raise ValueError(f"entry {index}: use reddit, community, or review")
        if not isinstance(excerpt, str) or not excerpt.strip() or not isinstance(url, str):
            raise ValueError(f"entry {index}: public URL and excerpt required")
        loc = urlsplit(url)
        if loc.scheme not in ("https", "http") or not loc.hostname or loc.username is not None:
            raise ValueError(f"entry {index}: public source link required")
        text = " ".join(excerpt.lower().split())
        item_id = row.get("id")
        if item_id is not None and (not isinstance(item_id, str) or not item_id.strip()):
            raise ValueError(f"entry {index}: id must be a nonempty string")
        identity = (url, item_id or text)
        if identity in seen:
            continue
        seen.add(identity)
        if channel != "review":
            matches = [name for name, terms in THEMES.items() if any(w in text for w in terms)]
            for name in matches or ["general"]:
                themes.setdefault(name, []).append(item_id or url)
            continue
        positive = sum(w in text for w in SENTIMENT["positive"])
        negative = sum(w in text for w in SENTIMENT["negative"])
        tone = "positive" if positive > negative else "negative" if negative > positive else "neutral"
        for name, terms in TAGS.items():
            if any(w in text for w in terms):
                tags.setdefault(name, {}).setdefault(tone, []).append(item_id or url)
    return {"sample_size": len(seen), "discussion_themes": themes, "review_tags": tags}


if __name__ == "__main__":
    try:
        print(json.dumps(summarize(json.load(sys.stdin)), indent=2, ensure_ascii=False))
    except (ValueError, UnicodeError) as error:
        sys.exit(f"Invalid evidence: {error}")
