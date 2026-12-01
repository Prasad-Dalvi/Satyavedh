import re
import requests
from reference_checker import words_of

HEADERS = {"Accept": "application/json", "User-Agent": "paper-checker/1.0 (student project)"}


def orcid_checksum_ok(orcid):
    """The last character of an ORCID iD is a check digit (ISO 7064 mod 11-2).
    A made-up or mistyped iD usually fails this test."""
    digits = orcid.replace("-", "")
    total = 0
    for character in digits[:-1]:
        total = (total + int(character)) * 2
    result = (12 - total % 11) % 11
    check = "X" if result == 10 else str(result)
    return digits[-1] == check


def find_orcids(text):
    """Returns a list of (orcid, the 250 characters before it). The text before it should contain the author's name."""
    flat = " ".join(text.split())
    found = []
    seen = set()
    for match in re.finditer(r"\b(\d{4}-\d{4}-\d{4}-\d{3}[\dX])\b", flat):
        orcid = match.group(1)
        if orcid in seen:
            continue
        seen.add(orcid)
        found.append((orcid, flat[max(0, match.start() - 250): match.start()]))
    return found


def get_orcid_name(orcid):
    """Ask ORCID who owns this iD. Returns (status, family_name, given_names).
    status is 'ok', 'missing' or 'error'."""
    try:
        response = requests.get("https://pub.orcid.org/v3.0/" + orcid + "/person", headers=HEADERS, timeout=15)
        if response.status_code == 404:
            return "missing", "", ""
        if response.status_code != 200:
            return "error", "", ""
        name = response.json().get("name") or {}
        family = (name.get("family-name") or {}).get("value") or ""
        given = (name.get("given-names") or {}).get("value") or ""
        return "ok", family, given
    except Exception:
        return "error", "", ""


def check_authors(text):
    result = {"found": 0, "checked": 0, "hidden": 0, "flags": []}
    for orcid, window in find_orcids(text):
        result["found"] = result["found"] + 1

        if not orcid_checksum_ok(orcid):
            result["flags"].append({"orcid": orcid, "problem": "This ORCID iD is not valid (its check digit is wrong)."})
            continue

        status, family, given = get_orcid_name(orcid)
        if status == "missing":
            result["flags"].append({"orcid": orcid, "problem": "No ORCID record exists for this iD."})
        elif status == "ok":
            if family == "":
                result["hidden"] = result["hidden"] + 1  # the owner keeps the name private
            else:
                result["checked"] = result["checked"] + 1
                if "".join(words_of(family)) not in "".join(words_of(window)):
                    result["flags"].append({
                        "orcid": orcid,
                        "problem": "The ORCID record belongs to " + given + " " + family
                                   + ", whose name does not appear next to this iD in the paper.",
                    })
    return result