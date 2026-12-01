import re
import fitz  # PyMuPDF


def read_pdf(file_bytes):
    """Read a PDF and return all its text as one string."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    full_text = ""
    for page in doc:
        full_text = full_text + page.get_text() + "\n"
    return full_text


def split_paper(full_text):
    """Split into (body, references) using the LAST 'References' heading."""
    last_match = None
    for match in re.finditer(r"\n\s*(references|bibliography)\s*\n", full_text, re.IGNORECASE):
        last_match = match
    if last_match is None:
        return full_text, ""
    return full_text[: last_match.start()], full_text[last_match.end():]


def split_numbered(reference_text):
    """Numbered style: [1] Smith... [2] Lee..."""
    pieces = re.split(r"\n\s*\[(\d+)\]\s*", "\n" + reference_text)
    refs = {}
    for i in range(1, len(pieces) - 1, 2):
        refs[int(pieces[i])] = " ".join(pieces[i + 1].split())
    return refs


def split_author_year(reference_text):
    """Author-year style: each entry starts like 'Smith, J.' on a new line."""
    entries = re.split(r"\n(?=[A-Z][A-Za-z\-']+,\s+[A-Z]\.)", "\n" + reference_text.strip())
    pieces = []
    current = ""
    for entry in entries:
        entry = " ".join(entry.split())
        if entry == "":
            continue
        if current != "" and not re.search(r"\b(?:19|20)\d\d[a-z]?\b", current):
            current = current + " " + entry  # the reference has no year yet, so this line continues it
        else:
            if current != "":
                pieces.append(current)
            current = entry
    if current != "":
        pieces.append(current)
    refs = {}
    number = 1
    for text in pieces:
        if len(text) > 30:
            refs[number] = text
            number = number + 1
    return refs


def split_references(reference_text):
    """Returns (refs dictionary, style). Style is 'numbered' or 'author-year'."""
    refs = split_numbered(reference_text)
    if len(refs) >= 2:
        return refs, "numbered"
    return split_author_year(reference_text), "author-year"


def find_numbered_citations(body):
    """Find numbers cited like [3], [4, 5] or [6-8]."""
    cited = set()
    for group in re.findall(r"\[([\d,\s\-–]+)\]", body):
        for part in group.split(","):
            part = part.strip()
            if "-" in part or "–" in part:
                ends = re.split(r"[-–]", part)
                if len(ends) == 2 and ends[0].strip().isdigit() and ends[1].strip().isdigit():
                    for n in range(int(ends[0]), int(ends[1]) + 1):
                        cited.add(n)
            elif part.isdigit():
                cited.add(int(part))
    return cited


def find_author_year_citations(body):
    """Find citations like Smith (2020), (Smith, 2020), (Smith et al., 2020)."""
    pattern = r"([A-Z][A-Za-z\-']+)(?:\s+et al\.?|\s+(?:and|&)\s+[A-Z][A-Za-z\-']+)?(?:,\s*|\s+\()((?:19|20)\d\d)"
    cited = set()
    for surname, year in re.findall(pattern, body):
        cited.add((surname.lower(), year))
    return cited


def match_citations(body, refs, style):
    """Returns (cited_but_missing list, never_cited list)."""
    if style == "numbered":
        cited = find_numbered_citations(body)
        missing = ["[" + str(n) + "]" for n in sorted(cited) if n not in refs]
        never = sorted([n for n in refs if n not in cited])
        return missing, never

    # author-year: make a (surname, year) key for every reference
    keys = {}
    for number, text in refs.items():
        surname = text.split(",")[0].strip().lower()
        year_match = re.search(r"(?:19|20)\d\d", text)
        year = year_match.group(0) if year_match else ""
        keys[number] = (surname, year)

    cited = find_author_year_citations(body)
    all_keys = set(keys.values())
    missing = [s.title() + " " + y for (s, y) in sorted(cited) if (s, y) not in all_keys]
    never = sorted([n for n in keys if keys[n] not in cited])
    return missing, never