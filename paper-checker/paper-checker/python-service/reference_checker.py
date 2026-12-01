import re
import time
import threading
import unicodedata
import xml.etree.ElementTree as ET
import requests

HEADERS = {"User-Agent": "paper-checker/1.0 (student project)"}

# Only 3 internet lookups at the same time, so the free databases do not say "too many requests"
LIMIT = threading.Semaphore(3)
ARXIV_LOCK = threading.Lock()
last_arxiv_call = [0.0]

# Everyday words that appear in many titles. They say nothing about whether two titles are the same paper.
GENERIC = {"the", "and", "for", "with", "from", "that", "this", "are", "was", "not", "its", "our", "into",
           "using", "via", "systematic", "review", "literature", "survey", "study", "analysis", "approach",
           "based", "towards", "toward", "novel", "framework", "system", "systems", "model", "models",
           "method", "methods"}


# ---------- small helpers ----------
def words_of(text):
    """Lowercase words only. Accents and hyphens are removed: 'Bogotá' = 'bogota', 'multi-model' = 'multimodel'."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join([c for c in text if not unicodedata.combining(c)])
    text = text.lower().replace("-", "")
    return re.findall(r"[a-z0-9]+", text)


def title_match_score(title, ref_text):
    """What share of the found title's words also appear in our reference text? (0 to 1)"""
    title_words = [w for w in words_of(title) if len(w) > 2 and w not in GENERIC]
    if len(title_words) == 0:
        return 0
    ref_words = set(words_of(ref_text))
    hits = 0
    for word in title_words:
        if word in ref_words:
            hits = hits + 1
    return hits / len(title_words)


def get_quoted_title(ref_text):
    """IEEE style puts the title in quotes. Returns '' if there are no quotes (books, for example)."""
    match = re.search(r"[“\"]([^”\"]{15,})[”\"]", ref_text)
    if match:
        return match.group(1)
    # APA / author-year style: Smith, J. (2020). The title of the paper. Journal...
    apa = re.search(r"\((?:19|20)\d\d[a-z]?\)\.\s*(.+?)\.\s", ref_text)
    if apa and len(apa.group(1)) >= 15:
        return apa.group(1)
    return ""


def get_title_from_ref(ref_text):
    """The text we search with: the quoted title if there is one, otherwise the start of the reference."""
    quoted = get_quoted_title(ref_text)
    if quoted:
        return quoted
    return ref_text[:200]


def guess_kind(ref_text):
    """Some things are often missing from online databases: books, preprints, reports."""
    low = ref_text.lower()
    if "arxiv" in low:
        return "arXiv preprint"
    if "tech. blog" in low or " rep." in low or "technical report" in low:
        return "report or blog post"
    if "[online]" in low or "http" in low:
        return "web page"
    has_quotes = get_quoted_title(ref_text) != ""
    if "vol." not in low and "proc." not in low and not has_quotes:
        return "book"
    return ""


def first_author_surname(ref_text):
    """'D. Uricochea and P. Morales, ...' -> 'uricochea'. Returns '' if we cannot tell."""
    match = re.match(r"\s*(?:[A-Z]\.\s*)+([A-Z][A-Za-z\-']+)", ref_text)
    if match:
        return "".join(words_of(match.group(1)))  # 'Chacon-Albero' -> 'chaconalbero'
    match = re.match(r"\s*([A-Z][A-Za-z\-']+),\s+[A-Z]\.", ref_text)  # 'Smith, J.' (author-year style)
    if match:
        return "".join(words_of(match.group(1)))
    return ""


def ref_year_of(ref_text):
    """The year printed in the reference (APA: (2020), IEEE: usually the last year in the text)."""
    in_brackets = re.search(r"\(((?:19|20)\d\d)[a-z]?\)", ref_text)
    if in_brackets:
        return int(in_brackets.group(1))
    years = re.findall(r"\b((?:19[5-9]|20[0-4])\d)\b", ref_text)
    if years:
        return int(years[-1])
    return None


def crossref_year(item):
    for key in ("issued", "published", "published-print", "published-online"):
        parts = (item.get(key) or {}).get("date-parts") or [[None]]
        if parts and parts[0] and parts[0][0]:
            return parts[0][0]
    return None


def has_author(surname, candidate_authors):
    """Is the surname among the found paper's authors?"""
    for name in candidate_authors:
        parts = words_of(name)
        if surname in parts:
            return True
        if len(surname) > 5 and surname in "".join(parts):
            return True  # handles 'Chacon Albero' written with a space
    return False


def get_json(url, params=None):
    """Download JSON from a website. Tries up to 3 times (the free databases are sometimes busy)."""
    for attempt in range(3):
        try:
            with LIMIT:
                response = requests.get(url, params=params, headers=HEADERS, timeout=15)
            if response.status_code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            return response.json()
        except Exception:
            time.sleep(1)
    return None


def get_text(url, params=None):
    """Like get_json, but returns the raw text (used for arXiv, which answers in XML)."""
    for attempt in range(3):
        try:
            with LIMIT:
                response = requests.get(url, params=params, headers=HEADERS, timeout=15)
            if response.status_code == 429:
                time.sleep(2 * (attempt + 1))
                continue
            return response.text
        except Exception:
            time.sleep(1)
    return None


# ---------- the three databases ----------
def search_crossref(query, surname):
    params = {"query.bibliographic": query, "rows": 3}
    if surname:
        params["query.author"] = surname
    data = get_json("https://api.crossref.org/works", params)
    if not data:
        return []
    found = []
    for item in data.get("message", {}).get("items", []):
        title = item["title"][0] if item.get("title") else ""
        abstract = re.sub(r"<[^>]+>", " ", item.get("abstract", ""))
        found.append({"title": title, "doi": item.get("DOI", ""), "abstract": abstract,
                      "authors": [a.get("family", "") + " " + a.get("given", "") for a in item.get("author", [])],
                      "year": crossref_year(item),
                      "retracted": False, "source": "Crossref"})
    return found


def abstract_from_openalex(inverted):
    """OpenAlex stores abstracts as {word: [positions]}. Put the words back in order."""
    if not inverted:
        return ""
    by_position = {}
    for word, positions in inverted.items():
        for p in positions:
            by_position[p] = word
    return " ".join([by_position[i] for i in sorted(by_position)])


def search_openalex(query, surname):
    data = get_json("https://api.openalex.org/works", {"search": query, "per-page": 3})
    if not data:
        return []
    found = []
    for item in data.get("results", []):
        doi = (item.get("doi") or "").replace("https://doi.org/", "")
        found.append({"title": item.get("title") or "", "doi": doi,
                      "abstract": abstract_from_openalex(item.get("abstract_inverted_index")),
                      "authors": [(a.get("author") or {}).get("display_name", "") for a in item.get("authorships", [])],
                      "year": item.get("publication_year"),
                      "retracted": bool(item.get("is_retracted")), "source": "OpenAlex"})
    return found


def search_semantic_scholar(query, surname):
    data = get_json("https://api.semanticscholar.org/graph/v1/paper/search",
                    {"query": query[:200], "limit": 3, "fields": "title,abstract,externalIds,authors,year"})
    if not data:
        return []
    found = []
    for item in data.get("data", []):
        ids = item.get("externalIds") or {}
        found.append({"title": item.get("title") or "", "doi": ids.get("DOI", ""),
                      "abstract": item.get("abstract") or "",
                      "authors": [a.get("name", "") for a in item.get("authors", [])],
                      "year": item.get("year"),
                      "retracted": False, "source": "Semantic Scholar"})
    return found


def openalex_is_retracted(doi):
    """Ask OpenAlex whether a paper with this DOI has been retracted."""
    data = get_json("https://api.openalex.org/works/https://doi.org/" + doi)
    if not data:
        return False
    return bool(data.get("is_retracted"))


# ---------- DOI check: if the reference prints a DOI, ask for exactly that paper ----------
def doi_of(ref_text):
    """Find a DOI printed in the reference, like 10.1016/j.wasman.2012.09.008"""
    match = re.search(r"10\.\d{4,9}/[^\s\"”<>]+", ref_text)
    if not match:
        return ""
    doi = match.group(0).rstrip(".,;)]")
    if doi.endswith(("-", "/", "_")):
        return ""  # the DOI was cut at the end of a line in the PDF, so we cannot trust it
    return doi


def crossref_doi_lookup(doi):
    """Returns (found, message). found is True or False, or None if Crossref could not be reached."""
    try:
        with LIMIT:
            response = requests.get("https://api.crossref.org/works/" + doi, headers=HEADERS, timeout=15)
        if response.status_code == 404:
            return False, None
        if response.status_code == 200:
            return True, response.json()["message"]
    except Exception:
        pass
    return None, None


def doi_exists_anywhere(doi):
    """DOIs from other registries (like arXiv) are not in Crossref, so we also ask doi.org."""
    try:
        with LIMIT:
            response = requests.get("https://doi.org/api/handles/" + doi, headers=HEADERS, timeout=15)
        return response.json().get("responseCode") == 1  # 1 = exists, 100 = does not exist
    except Exception:
        return None


def check_doi(doi, ref_text):
    """Returns a result dictionary, or None if we cannot decide (then the normal search is used)."""
    result = {"status": "", "strong": False, "kind": "", "note": "", "score": 0, "title": "",
              "doi": doi, "abstract": "", "source": "Crossref (DOI)", "retracted": False}

    found, message = crossref_doi_lookup(doi)
    if found is True:
        title = message["title"][0] if message.get("title") else ""
        score = title_match_score(title, ref_text)
        quoted = get_quoted_title(ref_text)
        if quoted:
            score = min(score, title_match_score(quoted, title))
        result["title"] = title
        result["score"] = round(score, 2)
        result["abstract"] = re.sub(r"<[^>]+>", " ", message.get("abstract", ""))
        if not abstract_fits_title(result["abstract"], title):
            result["abstract"] = ""
        if score >= 0.5:  # the DOI is exact, so the title only needs to roughly agree
            result["status"] = "verified"
            result["strong"] = score >= 0.65
            result["retracted"] = openalex_is_retracted(doi)
        else:
            result["status"] = "doiProblem"
            result["note"] = 'The DOI in this reference points to a different paper: "' + title + '".'
        return result

    if found is False and doi_exists_anywhere(doi) is False:
        result["status"] = "doiProblem"
        result["note"] = "This DOI does not exist."
        return result

    return None


# ---------- Web pages: if the reference prints a link, open it ----------
def url_of(ref_text):
    match = re.search(r"https?://[^\s\"”<>]+", ref_text)
    if match:
        return match.group(0).rstrip(".,;)]")
    return ""


def check_url(url, ref_text):
    """Open the web page and compare its title with the reference.
    Returns a result dictionary, or None if we cannot decide (some sites block programs)."""
    result = {"status": "", "strong": False, "kind": "web page", "note": "", "score": 0, "title": "",
              "doi": "", "abstract": "", "source": "Web page", "retracted": False}
    try:
        with LIMIT:
            response = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (paper-checker student project)"},
                                    timeout=15)
    except Exception:
        return None

    if response.status_code in (404, 410):
        result["status"] = "doiProblem"  # shown in the "DOI and link problems" list
        result["note"] = "This link does not work (error " + str(response.status_code) + "): " + url
        return result

    if response.status_code == 200:
        found = re.search(r"<title[^>]*>(.*?)</title>", response.text, re.IGNORECASE | re.DOTALL)
        page_title = " ".join(found.group(1).split()) if found else ""
        quoted = get_quoted_title(ref_text)
        if quoted:
            score = title_match_score(quoted, page_title)  # page titles often add the site name, so we check our title inside theirs
        else:
            score = title_match_score(page_title, ref_text)
        result["title"] = page_title
        result["score"] = round(score, 2)
        if score >= 0.65:
            result["status"] = "verified"
        else:
            result["status"] = "possible"
            result["note"] = 'The link works, but the page title ("' + page_title + '") does not match this reference.'
        return result

    return None


# ---------- arXiv shortcut ----------
def wait_for_arxiv():
    """arXiv asks programs to send at most one request every 3 seconds."""
    with ARXIV_LOCK:
        wait = 3 - (time.time() - last_arxiv_call[0])
        if wait > 0:
            time.sleep(wait)
        last_arxiv_call[0] = time.time()



def arxiv_id_of(ref_text):
    match = re.search(r"arxiv:\s*(\d{4}\.\d{4,5})", ref_text, re.IGNORECASE)
    if match:
        return match.group(1)
    return ""


def arxiv_abstract(arxiv_id):
    """The abstract straight from arXiv. (OpenAlex and DataCite sometimes attach the wrong abstract.)"""
    wait_for_arxiv()
    xml_text = get_text("https://export.arxiv.org/api/query", {"id_list": arxiv_id})
    if xml_text:
        try:
            ns = {"a": "http://www.w3.org/2005/Atom"}
            summary = ET.fromstring(xml_text).find("a:entry", ns).find("a:summary", ns)
            return " ".join(summary.text.split())
        except Exception:
            pass
    return ""  # better no abstract than a wrong one


def abstract_fits_title(abstract, title):
    """A quick sanity check: at least one meaningful word of the title should appear in the abstract."""
    if not abstract:
        return False
    abstract_words = set(words_of(abstract))
    for word in words_of(title):
        if len(word) > 2 and word not in GENERIC and word in abstract_words:
            return True
    return False


def lookup_arxiv(arxiv_id):
    """Find an arXiv paper by its number. We ask three places, because the free ones are sometimes busy."""
    doi = "10.48550/arXiv." + arxiv_id

    # 1. Semantic Scholar
    data = get_json("https://api.semanticscholar.org/graph/v1/paper/arXiv:" + arxiv_id,
                    {"fields": "title,abstract,externalIds,authors"})
    if data and data.get("title"):
        ids = data.get("externalIds") or {}
        return {"title": data["title"], "doi": ids.get("DOI") or doi,
                "abstract": data.get("abstract") or "",
                "authors": [a.get("name", "") for a in data.get("authors", [])],
                "retracted": False, "source": "Semantic Scholar (arXiv ID)", "note": ""}

    # 2. OpenAlex, using the arXiv DOI
    data = get_json("https://api.openalex.org/works/https://doi.org/" + doi.lower())
    if data and data.get("title"):
        return {"title": data["title"], "doi": doi,
                "abstract": arxiv_abstract(arxiv_id),
                "authors": [(a.get("author") or {}).get("display_name", "") for a in data.get("authorships", [])],
                "retracted": bool(data.get("is_retracted")), "source": "OpenAlex (arXiv ID)", "note": ""}

    # 3. DataCite (the registry that holds arXiv DOIs)
    data = get_json("https://api.datacite.org/dois/" + doi.lower())
    if data and data.get("data"):
        attributes = data["data"].get("attributes") or {}
        titles = attributes.get("titles") or []
        if titles and titles[0].get("title"):
            descriptions = attributes.get("descriptions") or []
            return {"title": titles[0]["title"], "doi": doi,
                    "abstract": arxiv_abstract(arxiv_id),
                    "authors": [c.get("name", "") for c in attributes.get("creators", [])],
                    "retracted": False, "source": "DataCite (arXiv ID)", "note": ""}

    # 4. arXiv itself (answers in XML)
    wait_for_arxiv()
    xml_text = get_text("https://export.arxiv.org/api/query", {"id_list": arxiv_id})
    if xml_text:
        try:
            ns = {"a": "http://www.w3.org/2005/Atom"}
            entry = ET.fromstring(xml_text).find("a:entry", ns)
            title = " ".join(entry.find("a:title", ns).text.split())
            if title.lower() != "error":
                summary = entry.find("a:summary", ns)
                return {"title": title, "doi": doi,
                        "abstract": " ".join(summary.text.split()) if summary is not None else "",
                        "authors": [a.find("a:name", ns).text for a in entry.findall("a:author", ns)],
                        "retracted": False, "source": "arXiv (arXiv ID)", "note": ""}
        except Exception:
            pass
    return None


# ---------- the main function ----------
def check_reference(ref_text):
    """Look for the reference in Crossref, then OpenAlex, then Semantic Scholar.
    status is 'verified', 'possible' (check by hand) or 'notFound'.
    strong = True when the match is certain enough to use for the claim check."""
    # If the reference prints a DOI, that is the most exact way to check it
    doi_hold = None
    doi_in_ref = doi_of(ref_text)
    if doi_in_ref:
        doi_result = check_doi(doi_in_ref, ref_text)
        if doi_result is not None:
            if doi_result["note"] == "This DOI does not exist.":
                doi_hold = doi_result  # the PDF may have damaged the DOI, so the title search decides
            else:
                return doi_result

    # If the reference prints a web link (and is not an arXiv paper), open the page
    link = url_of(ref_text)
    if link and "arxiv.org" not in link.lower():
        link_result = check_url(link, ref_text)
        if link_result is not None:
            return link_result

    query = get_title_from_ref(ref_text)
    quoted = get_quoted_title(ref_text)
    surname = first_author_surname(ref_text)
    arxiv_id = arxiv_id_of(ref_text)
    ref_year = ref_year_of(ref_text)

    best = None
    best_score = 0

    # If the reference has an arXiv number, ask for exactly that paper
    if arxiv_id:
        found = lookup_arxiv(arxiv_id)
        if found is not None:
            score = title_match_score(found["title"], ref_text)
            if score >= 0.65:
                found["strong"] = True
                found["note"] = ""
                best = found
                best_score = score

    if best is None:
        for search in (search_crossref, search_openalex, search_semantic_scholar):
            for candidate in search(query, surname):
                score = title_match_score(candidate["title"], ref_text)  # their title's words found in our reference
                candidate["note"] = ""
                candidate["strong"] = False
                if quoted:
                    # also check the other direction: our title's words found in their title
                    ref_cov = title_match_score(quoted, candidate["title"])
                    score = min(score, ref_cov)
                    candidate["strong"] = ref_cov >= 0.8

                if surname != "" and len(candidate["authors"]) > 0 and not has_author(surname, candidate["authors"]):
                    candidate["strong"] = False
                    if score >= 0.65:
                        score = 0.6  # similar title but different authors: do not call it verified
                        candidate["note"] = "A paper with a similar title was found, but its authors do not include " + surname.title() + "."
                    else:
                        score = min(score, 0.3)  # weak title match AND different authors: another paper
                elif surname != "" and len(candidate["authors"]) == 0 and score >= 0.65:
                    candidate["strong"] = False
                    score = 0.6  # we cannot confirm the authors, so we do not say "verified"
                    candidate["note"] = "A paper with a similar title was found, but the database lists no authors to confirm it."

                if arxiv_id and arxiv_id not in candidate["doi"].lower() and score >= 0.65:
                    candidate["strong"] = False
                    score = 0.55
                    candidate["note"] = "This reference has the arXiv number " + arxiv_id + ", but the paper found has a different identifier."

                cand_year = candidate.get("year")
                if ref_year and cand_year and abs(cand_year - ref_year) > 1 and score >= 0.65:
                    candidate["strong"] = False
                    score = 0.6  # same title but a different year: probably a different document
                    candidate["note"] = ("A paper with this title was found, but it is from " + str(cand_year)
                                         + " and the reference says " + str(ref_year) + ".")

                if score > best_score:
                    best = candidate
                    best_score = score
            if best_score >= 0.65:
                break  # good enough, no need to ask the other databases

    kind = guess_kind(ref_text)
    if best_score >= 0.65:
        status = "verified"
    elif best_score >= 0.5 or kind != "":
        status = "possible"
    else:
        status = "notFound"

    retracted = False
    if best is not None and status != "notFound":
        retracted = best["retracted"] or best["title"].lower().startswith("retracted")
        if not retracted and status == "verified" and best["doi"]:
            retracted = openalex_is_retracted(best["doi"])

    # For books, reports and blog posts a weak "closest match" is just noise, so hide it
    shown_title = best["title"] if best else ""
    if status == "possible" and kind != "" and best_score < 0.65:
        shown_title = ""

    final = {
        "status": status,
        "strong": bool(status == "verified" and best is not None and best.get("strong")),
        "kind": kind,
        "note": best.get("note", "") if best else "",
        "score": round(best_score, 2),
        "title": shown_title,
        "doi": best["doi"] if best else "",
        "abstract": best["abstract"] if best and abstract_fits_title(best["abstract"], best["title"]) else "",
        "source": best["source"] if best else "",
        "retracted": retracted,
    }

    if doi_hold is not None:
        if final["status"] == "verified":
            final["note"] = "The DOI printed in the paper does not work (it may be cut at a line end), but the paper was found by its title."
        else:
            return doi_hold  # the title search could not rescue it, so report the DOI problem
    return final