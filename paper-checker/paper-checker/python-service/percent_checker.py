import re


def decimals_of(number_text):
    if "." in number_text:
        return len(number_text.split(".")[1])
    return 0


def rounds_to(count, total, percent, decimals):
    """Does count out of total round to this percentage (with the same number of decimals)?"""
    exact = 100 * count / total
    return abs(exact - percent) <= 0.5 * (10 ** -decimals) + 1e-9


def check_percentages(text):
    """Finds percentages that cannot be right for the stated group size."""
    flat = " ".join(text.split())
    problems = []
    seen = set()

    # Style 1: "35 of 47 (74%)" or "35/47 (74%)"
    for m in re.finditer(r"(?<![\d.])(\d+)\s*(?:of|/)\s*(\d+)\s*\(\s*(\d+(?:\.\d+)?)\s*%\s*\)", flat):
        count = int(m.group(1))
        total = int(m.group(2))
        percent = float(m.group(3))
        if m.group(0) in seen or total == 0:
            continue
        seen.add(m.group(0))
        if count > total:
            problems.append({"text": m.group(0), "problem": "The count is larger than the total."})
        elif not rounds_to(count, total, percent, decimals_of(m.group(3))):
            problems.append({"text": m.group(0),
                             "problem": str(count) + " out of " + str(total) + " is "
                                        + str(round(100 * count / total, 1)) + "%, not " + m.group(3) + "%."})

    # Style 3: "74.5% (35/47; ..." (percentage first, counts in brackets)
    for m in re.finditer(r"(?<![\d.])(\d+(?:\.\d+)?)\s*%\s*\(\s*(\d+)\s*/\s*(\d+)", flat):
        percent = float(m.group(1))
        count = int(m.group(2))
        total = int(m.group(3))
        if m.group(0) in seen or total == 0:
            continue
        seen.add(m.group(0))
        if count > total:
            problems.append({"text": m.group(0), "problem": "The count is larger than the total."})
        elif not rounds_to(count, total, percent, decimals_of(m.group(1))):
            problems.append({"text": m.group(0),
                             "problem": str(count) + " out of " + str(total) + " is "
                                        + str(round(100 * count / total, 1)) + "%, not " + m.group(1) + "%."})

    # Style 2: "74% of 47 residents"
    for m in re.finditer(r"(?<![\d.])(\d+(?:\.\d+)?)\s*%\s+of\s+(?:the\s+)?(\d+)\s+[A-Za-z]+", flat):
        percent = float(m.group(1))
        total = int(m.group(2))
        if m.group(0) in seen or total == 0 or total > 1000:
            continue
        seen.add(m.group(0))
        possible = [k for k in range(total + 1) if rounds_to(k, total, percent, decimals_of(m.group(1)))]
        if len(possible) == 0:
            problems.append({"text": m.group(0),
                             "problem": "No whole number out of " + str(total) + " rounds to " + m.group(1) + "%."})
    return problems