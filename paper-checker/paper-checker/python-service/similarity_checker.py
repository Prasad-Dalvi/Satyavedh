import re
import difflib
import requests


def find_similar_passages(body):
    """Take the longest sentences, search for them in open-access papers (Semantic Scholar),
    and flag any that are mostly copied word for word."""
    clean = " ".join(body.split())
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    long_ones = [s for s in sentences if len(s) > 120]
    long_ones = sorted(long_ones, key=len, reverse=True)[:8]

    found = []
    for sentence in long_ones:
        try:
            response = requests.get(
                "https://api.semanticscholar.org/graph/v1/snippet/search",
                params={"query": sentence[:300], "limit": 3},
                timeout=15,
            )
            results = response.json().get("data", [])
        except Exception:
            continue

        for item in results:
            snippet = item.get("snippet", {}).get("text", "")
            if not snippet:
                continue
            a = sentence.lower()
            b = snippet.lower()
            match = difflib.SequenceMatcher(None, a, b).find_longest_match(0, len(a), 0, len(b))
            share = match.size / len(a)  # how much of our sentence is copied in one piece
            if share > 0.6:
                title = item.get("paper", {}).get("title", "unknown paper")
                found.append({"sentence": sentence, "matchedTitle": title, "share": round(share, 2)})
                break
    return found
