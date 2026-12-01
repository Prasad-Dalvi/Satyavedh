import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { API } from "../config";

function UploadPage() {
  const [file, setFile] = useState(null);
  const [pastedText, setPastedText] = useState("");
  const [loading, setLoading] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState("");
  const navigate = useNavigate();

  // Count the seconds while a check is running
  useEffect(() => {
    if (!loading) {
      setSeconds(0);
      return undefined;
    }
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [loading]);

  async function handleCheck() {
    let fileToSend = file;
    if (!fileToSend && pastedText.trim() !== "") {
      // Pasted text is sent as a small text file
      fileToSend = new File([pastedText], "pasted-text.txt", { type: "text/plain" });
    }
    if (!fileToSend) {
      setError("Choose a file or paste some text first.");
      return;
    }
    setError("");
    setLoading(true);

    const formData = new FormData();
    formData.append("file", fileToSend);

    try {
      const response = await fetch(API + "/analyze", { method: "POST", body: formData });
      const data = await response.json();
      if (!response.ok) {
        setError(data.error || "The check failed.");
        setLoading(false);
        return;
      }
      navigate("/report/" + data.id);
    } catch (err) {
      setError("Could not reach the server. Check that it is running.");
    }
    setLoading(false);
  }

  return (
    <div>
      <h1>Check a paper</h1>
      <p className="lead">
        Upload a research paper as a PDF, Word (DOCX) or text file, or paste the text.
        We check that its references exist, that citations match the reference list, and
        flag odd wording, copied passages, unusual citation patterns and statistics that
        do not add up.
      </p>

      <div className="card">
        <label htmlFor="paper-file" className="field-label">File (PDF, DOCX or TXT)</label>
        <input
          id="paper-file"
          type="file"
          accept=".pdf,.docx,.txt"
          onChange={(e) => setFile(e.target.files[0])}
        />

        <label htmlFor="paper-text" className="field-label spaced">Or paste the text</label>
        <textarea
          id="paper-text"
          rows="6"
          placeholder="Paste the paper here, including its reference list"
          value={pastedText}
          onChange={(e) => setPastedText(e.target.value)}
        />

        <div className="actions">
          <button onClick={handleCheck} disabled={loading}>
            {loading ? "Checking..." : "Check paper"}
          </button>
          {loading && <span className="muted">{seconds} s</span>}
        </div>

        {loading && (
          <div>
            <div className="progress"><div className="progress-bar"></div></div>
            <p className="muted">Every reference is looked up online, so this usually takes one to two minutes.</p>
          </div>
        )}
        {error && <p className="error">{error}</p>}
      </div>
    </div>
  );
}

export default UploadPage;