import re
from groq_helper import ask_groq_json

MAX_CHECKS = 10  # how many sentences we ask Groq about (spread over the whole paper)


def trim_to_cited_part(sentence, marker):
    """Keep only the part of the sentence the citation belongs to.
    We stop at 'but', 'however', ';' and similar words, because what comes after is
    usually the authors' own argument, not something the cited paper says."""
    position = sentence.find(marker)
    before = sentence[: position + len(marker)]
    after = sentence[position + len(marker):]
    cut = re.search(r",?\s+(but|however|while|whereas|although)\b|;", after)
    if cut:
        after = after[: cut.start()]
    return before + after


def check_claims(body, ref_info):
    """For sentences that cite exactly ONE numbered reference, ask Groq if the cited
    paper (title and abstract) plausibly supports the sentence.
    ref_info is a dictionary like {3: {"title": "...", "abstract": "..."}}
    Returns (problems, error_text, skipped). error_text is None when everything worked.
    skipped = sentences we could not check because no abstract was found."""
    clean = " ".join(body.split())
    sentences = re.split(r"(?<=[.!?])\s+", clean)

    candidates = []
    skipped = 0
    for sentence in sentences:
        if len(sentence) < 40 or len(sentence) > 500:
            continue  # too short = a broken fragment, too long = table text mixed in by the PDF reader
        cited = set(re.findall(r"\[(\d+)\]", sentence))
        has_list_or_range = re.search(r"\[[\d\s]*[,\-–][\d,\s\-–]*\]", sentence)
        if len(cited) != 1 or has_list_or_range:
            continue  # several citations in one sentence: we cannot tell which part each supports
        number = int(list(cited)[0])
        info = ref_info.get(number)
        if info is None or info["title"] == "" or not info["abstract"]:
            skipped = skipped + 1  # no certain match or no abstract: we cannot judge this claim
            continue
        claim = trim_to_cited_part(sentence, "[" + str(number) + "]")
        candidates.append((sentence, claim, number, info))

    # Pick sentences spread evenly across the paper, not only the first ones
    if len(candidates) > MAX_CHECKS:
        picked = []
        for i in range(MAX_CHECKS):
            picked.append(candidates[int(i * len(candidates) / MAX_CHECKS)])
        candidates = picked

    problems = []
    for sentence, claim, number, info in candidates:
        question = (
            "A paper says this sentence and cites a source for it.\n\nSentence: " + claim
            + "\n\nCited source:\nTitle: " + info["title"] + "\nAbstract: " + info["abstract"][:800]
            + "\n\nYou can only see the title and a short abstract, not the full paper. "
            "The citation may support only part of the sentence. Parts that are the authors' own argument, "
            "results or contribution do not need support from this source: judge only what the sentence "
            "attributes to other work. "
            "Answer \"no\" ONLY if the source is clearly about something different. "
            "If you cannot tell from this information, answer \"unsure\". "
            'Reply ONLY with JSON like {"supported": "yes" or "no" or "unsure", "reason": "one short sentence"}'
        )
        answer, error = ask_groq_json(question)
        if answer is None:
            return problems, error, skipped
        verdict = answer.get("supported", "unsure")
        reason = answer.get("reason", "")
        claim_without_markers = re.sub(r"\[[\d,\s\-–]+\]", "", claim)  # the [7] in the sentence is not a "number"
        if verdict == "no" and re.search(r"\d", claim_without_markers):
            # An abstract can never confirm exact numbers, so a "no" here is not trustworthy
            verdict = "unsure"
            reason = "The sentence contains specific numbers, which an abstract cannot confirm. Re-read the source."
        if verdict != "yes":
            problems.append({
                "refNumber": number,
                "sentence": sentence,
                "supported": verdict,
                "reason": reason,
            })
    return problems, None, skipped