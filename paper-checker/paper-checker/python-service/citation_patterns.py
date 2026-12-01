import re
from datetime import date
from collections import Counter
from reference_checker import first_author_surname


def get_year(ref_text):
    """Best guess of the publication year of a reference."""
    in_brackets = re.search(r"\(((?:19|20)\d\d)[a-z]?\)", ref_text)  # APA style: (2020)
    if in_brackets:
        return int(in_brackets.group(1))
    years = re.findall(r"\b((?:19[5-9]|20[0-4])\d)\b", ref_text)
    if years:
        return int(years[-1])  # in IEEE style the year is usually the last one
    return None


def expand_group(group):
    """'4, 6-8' becomes [4, 6, 7, 8]"""
    numbers = []
    for part in group.split(","):
        part = part.strip()
        if "-" in part or "–" in part:
            ends = re.split(r"[-–]", part)
            if len(ends) == 2 and ends[0].strip().isdigit() and ends[1].strip().isdigit():
                first = int(ends[0])
                last = int(ends[1])
                if 0 < last - first < 100:
                    numbers.extend(range(first, last + 1))
        elif part.isdigit():
            numbers.append(int(part))
    return numbers


def analyze_citation_patterns(body, refs):
    """Looks at HOW the paper cites. Odd patterns are leads, not proof."""
    flags = []
    this_year = date.today().year

    # 1. How old are the references?
    years = sorted([y for y in [get_year(t) for t in refs.values()] if y])
    stats = None
    if len(years) >= 5:
        stats = {
            "medianYear": years[len(years) // 2],
            "olderThan10": round(100 * len([y for y in years if this_year - y > 10]) / len(years)),
            "last5": round(100 * len([y for y in years if this_year - y <= 5]) / len(years)),
        }

    # 2. Does one first author dominate the list?
    surnames = [first_author_surname(t) for t in refs.values()]
    surnames = [s for s in surnames if s != ""]
    if len(refs) >= 10 and len(surnames) > 0:
        name, count = Counter(surnames).most_common(1)[0]
        if count >= 4 and count / len(refs) >= 0.2:
            flags.append({
                "title": "One first author dominates the reference list",
                "detail": name.title() + " is first author of " + str(count) + " of " + str(len(refs)) + " references.",
            })

    # 3. Many references cited together in one place, like [1-8]
    stacks = 0
    for group in re.findall(r"\[([\d,\s\-–]+)\]", body):
        if len(set(expand_group(group))) >= 6:
            stacks = stacks + 1
    if stacks > 0:
        flags.append({
            "title": "Many references cited at once",
            "detail": str(stacks) + " place(s) cite 6 or more references together, which can hide weak support.",
        })

    return {"stats": stats, "flags": flags}