function ReportView(props) {
  const result = props.report.result;
  const refs = result.references;
  const text = result.text;

  // Older saved reports may not have the newer fields, so we give them defaults
  const patterns = result.citationPatterns || { stats: null, flags: [] };
  const checkManually = refs.checkManually || [];
  const verified = refs.verifiedCount !== undefined ? refs.verifiedCount : refs.total - refs.notFound.length;
  const claimRan = refs.claimCheckRan !== false;
  const groqOk = result.services ? result.services.groq : true;
  const claimNo = refs.claimChecks.filter((c) => c.supported === "no");
  const claimUnsure = refs.claimChecks.filter((c) => c.supported !== "no");
  const verifiedList = refs.verifiedList || [];
  const doiProblems = refs.doiProblems || [];
  const authorChecks = result.authorChecks || { found: 0, checked: 0, hidden: 0, flags: [] };
  const authorFlags = authorChecks.flags;
  const percentErrors = text.percentErrors || [];

  const refFlags =
    refs.notFound.length +
    refs.citedButMissing.length +
    refs.listedButNeverCited.length +
    refs.possiblyRetracted.length +
    claimNo.length +
    doiProblems.length +
    authorFlags.length +
    patterns.flags.length;

  const textFlags =
    text.torturedPhrases.length +
    text.similarPassages.length +
    text.statErrors.length +
    percentErrors.length;

  const totalFlags = refFlags + textFlags;

  return (
    <div>
      <div className="summary">
        <div className="stat">
          <span className="stat-number">{refs.total}</span>
          <span className="stat-label">references read</span>
        </div>
        <div className="stat">
          <span className="stat-number">{verified}</span>
          <span className="stat-label">verified online</span>
        </div>
        <div className="stat">
          <span className="stat-number">{checkManually.length}</span>
          <span className="stat-label">to check by hand</span>
        </div>
        <div className="stat">
          <span className={totalFlags > 0 ? "stat-number flagged" : "stat-number"}>{totalFlags}</span>
          <span className="stat-label">flags</span>
        </div>
      </div>

      <p className="note">
        Flags are leads for a person to check. They are not proof that anything is wrong.
      </p>
      {!groqOk && (
        <p className="note">
          No Groq key was found, so the AI-text check and the citation-support check were skipped.
        </p>
      )}

      <h2>References</h2>
      <p className="muted">Citation style detected: {refs.style}</p>

      {verifiedList.length > 0 && (
        <details className="section">
          <summary>Show the {verifiedList.length} verified references and the paper each one matched</summary>
          <ul className="findings neutral">
            {verifiedList.map((v) => (
              <li key={v.number}>
                <p>[{v.number}] {v.title}</p>
                <p className="muted">{v.source}{v.doi ? ", DOI " + v.doi : ""}</p>
              </li>
            ))}
          </ul>
        </details>
      )}

      <Section title="Not found in Crossref, OpenAlex or Semantic Scholar" count={refs.notFound.length}>
        {refs.notFound.map((r) => (
          <li key={r.number}>
            <p>[{r.number}] {r.text}</p>
            {r.closest && <p className="muted">Closest match found is a different paper: "{r.closest}"</p>}
          </li>
        ))}
      </Section>

      <Section title="DOI and link problems" count={doiProblems.length}>
        {doiProblems.map((d) => (
          <li key={d.number}>
            <p>[{d.number}] {d.text}</p>
            <p className="muted">{d.problem}</p>
          </li>
        ))}
      </Section>

      <Section title="Could not verify online, check by hand" count={checkManually.length} tone="neutral">
        {checkManually.map((r) => (
          <li key={r.number}>
            <p>[{r.number}] {r.text}</p>
            <p className="muted">{r.reason}</p>
          </li>
        ))}
      </Section>

      <Section title="Cited in the text but missing from the list" count={refs.citedButMissing.length}>
        {refs.citedButMissing.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </Section>

      <Section title="In the list but never cited" count={refs.listedButNeverCited.length}>
        {refs.listedButNeverCited.map((n) => (
          <li key={n}>Reference {n}</li>
        ))}
      </Section>

      <Section title="Possibly retracted" count={refs.possiblyRetracted.length}>
        {refs.possiblyRetracted.map((r) => (
          <li key={r.number}>[{r.number}] {r.title}</li>
        ))}
      </Section>

      {claimRan ? (
        <div>
          <Section title="Citation may not support the sentence" count={claimNo.length}>
            {claimNo.map((c) => (
              <li key={c.refNumber + c.sentence}>
                <p>{c.sentence}</p>
                <p className="muted">Reference {c.refNumber}: {c.reason}</p>
              </li>
            ))}
          </Section>
          <Section title="Could not confirm from the abstract, re-read the source" count={claimUnsure.length} tone="neutral">
            {claimUnsure.map((c) => (
              <li key={c.refNumber + c.sentence}>
                <p>{c.sentence}</p>
                <p className="muted">Reference {c.refNumber}: {c.reason}</p>
              </li>
            ))}
          </Section>
          {refs.claimSkipped > 0 && (
            <p className="muted">
              {refs.claimSkipped} citing sentences were not checked because the cited paper's abstract was missing or the match was not certain.
            </p>
          )}
        </div>
      ) : (
        <div className="section">
          <h3>Citation may not support the sentence</h3>
          <p className="muted">
            Skipped.{" "}
            {refs.claimCheckError
              ? "Groq error: " + refs.claimCheckError
              : "This check needs a Groq key and numbered citations."}
          </p>
        </div>
      )}

      <h2>Citation patterns</h2>
      {patterns.stats ? (
        <p className="muted">
          Reference years: median {patterns.stats.medianYear}, {patterns.stats.olderThan10}% older than 10 years,
          {" "}{patterns.stats.last5}% from the last 5 years.
        </p>
      ) : (
        <p className="muted">Not enough reference years were found to describe their age.</p>
      )}
      <Section title="Unusual patterns" count={patterns.flags.length}>
        {patterns.flags.map((f) => (
          <li key={f.title}>
            <p>{f.title}</p>
            <p className="muted">{f.detail}</p>
          </li>
        ))}
      </Section>

      <h2>Authors</h2>
      <p className="muted">
        {authorChecks.found} ORCID iDs found, {authorChecks.checked} confirmed with ORCID.
        {authorChecks.hidden > 0 ? " " + authorChecks.hidden + (authorChecks.hidden === 1 ? " has" : " have") + " a private name and could not be compared." : ""}
      </p>
      <Section title="ORCID problems" count={authorFlags.length}>
        {authorFlags.map((a) => (
          <li key={a.orcid}>
            <p>{a.orcid}</p>
            <p className="muted">{a.problem}</p>
          </li>
        ))}
      </Section>

      <h2>Text</h2>

      <Section title="Tortured phrases" count={text.torturedPhrases.length}>
        {text.torturedPhrases.map((t) => (
          <li key={t.phrase}>
            <p>"{t.phrase}" probably means "{t.probably_means}"</p>
            {t.context && <p className="muted">...{t.context}...</p>}
          </li>
        ))}
      </Section>

      <Section title="Passages found in other papers" count={text.similarPassages.length}>
        {text.similarPassages.map((p) => (
          <li key={p.sentence}>
            <p>{p.sentence}</p>
            <p className="muted">
              {Math.round(p.share * 100)}% matches a passage in "{p.matchedTitle}"
            </p>
          </li>
        ))}
      </Section>

      <Section title="Statistics that do not add up" count={text.statErrors.length}>
        {text.statErrors.map((s) => (
          <li key={s.reported}>
            {s.reported} (we calculate p = {s.computedP})
          </li>
        ))}
      </Section>

      <Section title="Percentages that cannot be right" count={percentErrors.length}>
        {percentErrors.map((p) => (
          <li key={p.text}>
            <p>{p.text}</p>
            <p className="muted">{p.problem}</p>
          </li>
        ))}
      </Section>

      {text.aiCheck.likelihood !== "off" && (
        <div className="section">
          <h3>AI-written text check</h3>
          <p className="muted">Experimental. This guess changed between runs on the same paper, so do not rely on it.</p>
          {text.aiCheck.likelihood === "unknown" ? (
            <p className="muted">Not run. {text.aiCheck.reason}</p>
          ) : (
            <p>
              Likelihood: <strong>{text.aiCheck.likelihood}</strong>. {text.aiCheck.reason}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

// Shows a heading with a count, then the list, or "None found."
// tone="neutral" is for things that need a look but are not red flags
function Section(props) {
  const listClass = props.tone === "neutral" ? "findings neutral" : "findings";
  return (
    <div className="section">
      <h3>
        {props.title} ({props.count})
      </h3>
      {props.count === 0 ? <p className="muted">None found.</p> : <ul className={listClass}>{props.children}</ul>}
    </div>
  );
}

export default ReportView;