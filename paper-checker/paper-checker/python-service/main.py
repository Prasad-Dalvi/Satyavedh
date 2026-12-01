import os
from dotenv import load_dotenv
load_dotenv()

from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import JSONResponse
from document_reader import read_document
from pdf_reader import split_paper, split_references, match_citations
from reference_checker import check_reference
from text_checker import find_tortured_phrases, check_ai_text
from similarity_checker import find_similar_passages
from stats_checker import check_statistics
from claim_checker import check_claims
from citation_patterns import analyze_citation_patterns
from author_checker import check_authors
from percent_checker import check_percentages

app = FastAPI()


def ai_text_result(body):
    """The AI-text guess is experimental and unreliable, so it only runs if you put
    ENABLE_AI_TEXT_CHECK=true in python-service/.env"""
    if os.getenv("ENABLE_AI_TEXT_CHECK", "").strip().lower() == "true":
        return check_ai_text(body)
    return {"likelihood": "off", "reason": ""}


def explain(result):
    """A short sentence saying why a reference needs a manual check."""
    if result["note"]:
        reason = result["note"]
    elif result["kind"] == "arXiv preprint":
        reason = "This is an arXiv preprint and the lookup failed this time. Check it on arxiv.org."
    elif result["kind"]:
        article = "an" if result["kind"][0] in "aeiou" else "a"
        reason = "This looks like " + article + " " + result["kind"] + ", which online databases often miss."
    else:
        reason = "Only a partial match was found."
    if result["title"] and result["score"] >= 0.4:
        reason = reason + ' Closest match: "' + result["title"] + '" (' + result["source"] + ")."
    return reason


@app.post("/analyze")
async def analyze(file: UploadFile = File(...)):
    file_bytes = await file.read()
    groq_ready = bool(os.getenv("GROQ_API_KEY"))

    # 1. Read the file (PDF, DOCX or TXT) and split the paper
    try:
        full_text = read_document(file_bytes, file.filename or "")
    except ValueError as error:
        return JSONResponse(status_code=400, content={"error": str(error)})
    body, reference_text = split_paper(full_text)
    refs, style = split_references(reference_text)
    cited_but_missing, never_cited = match_citations(body, refs, style)

    # 2. Check all references (5 at the same time)
    numbers = list(refs.keys())
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(check_reference, [refs[n] for n in numbers]))

    verified_count = 0
    verified_list = []
    not_found = []
    doi_problems = []
    check_manually = []
    retracted = []
    ref_info = {}
    for number, result in zip(numbers, results):
        if result["status"] == "verified":
            verified_count = verified_count + 1
            if result["strong"]:
                ref_info[number] = result  # only certain matches are used for the claim check
            verified_list.append({"number": number, "title": result["title"],
                                  "source": result["source"], "doi": result["doi"]})
        elif result["status"] == "doiProblem":
            doi_problems.append({"number": number, "text": refs[number], "doi": result["doi"], "problem": result["note"]})
        elif result["status"] == "notFound":
            closest = result["title"] if result["score"] >= 0.3 else ""
            not_found.append({"number": number, "text": refs[number], "closest": closest})
        else:
            check_manually.append({"number": number, "text": refs[number], "reason": explain(result)})
        if result["retracted"]:
            retracted.append({"number": number, "title": result["title"]})

    # 3. Claim check: needs numbered citations and a Groq key
    claim_ran = False
    claim_error = ""
    claim_checks = []
    claim_skipped = 0
    if style == "numbered" and groq_ready:
        claim_checks, error, claim_skipped = check_claims(body, ref_info)
        claim_ran = error is None
        if error:
            claim_error = error

    return {
        "services": {"groq": groq_ready},
        "references": {
            "total": len(refs),
            "style": style,
            "verifiedCount": verified_count,
            "verifiedList": verified_list,
            "notFound": not_found,
            "doiProblems": doi_problems,
            "checkManually": check_manually,
            "citedButMissing": cited_but_missing,
            "listedButNeverCited": never_cited,
            "possiblyRetracted": retracted,
            "claimCheckRan": claim_ran,
            "claimCheckError": claim_error,
            "claimSkipped": claim_skipped,
            "claimChecks": claim_checks,
        },
        "citationPatterns": analyze_citation_patterns(body, refs),
        "authorChecks": check_authors(full_text),
        "text": {
            "torturedPhrases": find_tortured_phrases(body),
            "aiCheck": ai_text_result(body),
            "similarPassages": find_similar_passages(body),
            "statErrors": check_statistics(body),
            "percentErrors": check_percentages(body),
        },
    }