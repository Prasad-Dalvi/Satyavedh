import os
import re
import json
from groq_helper import ask_groq_json

# The list lives in tortured_phrases.json so you can add phrases without touching the code.
# Format: "odd phrase": "what it probably means"
PHRASE_FILE = os.path.join(os.path.dirname(__file__), "tortured_phrases.json")


def load_phrases():
    try:
        with open(PHRASE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


PHRASES = load_phrases()


def find_tortured_phrases(text):
    found = []
    flat = " ".join(text.split())
    for fake, real in PHRASES.items():
        match = re.search(r"\b" + re.escape(fake) + r"\b", flat, re.IGNORECASE)
        if match:
            start = max(0, match.start() - 50)
            end = min(len(flat), match.end() + 50)
            found.append({"phrase": fake, "probably_means": real, "context": flat[start:end]})
    return found


def check_ai_text(text):
    """Ask Groq how AI-written a sample of the paper looks. (Experimental, not reliable.)"""
    question = (
        "Look at this research paper text. Does it look AI-generated? "
        'Reply ONLY with JSON like {"likelihood": "low" or "medium" or "high", "reason": "one short sentence"}.\n\n'
        + text[:4000]
    )
    answer, error = ask_groq_json(question)
    if answer is None:
        return {"likelihood": "unknown", "reason": "Groq call failed: " + error}
    return answer