import React, { useEffect, useState } from "react";
import {
  analyzeAudio,
  analyzeVideo,
  deleteAudioReference,
  listAudioReferences,
  registerAudioReference,
} from "../services/api";
import "./MediaPanel.css";

const AUDIO_ACCEPT = ".wav,.mp3,.m4a,.flac,.ogg,.aac,.webm";
const VIDEO_ACCEPT = ".mp4,.mov,.avi,.mkv,.webm";

function percent(value) {
  return value === null || value === undefined ? "N/A" : `${value.toFixed(1)}%`;
}

export default function MediaPanel({ mode }) {
  const isVideo = mode.startsWith("video_");
  const [file, setFile] = useState(null);
  const [referenceFile, setReferenceFile] = useState(null);
  const [references, setReferences] = useState([]);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refreshReferences = async () => {
    try {
      setReferences(await listAudioReferences());
    } catch (requestError) {
      setError(
        requestError.response?.data?.error ||
          "Could not load the audio reference library."
      );
    }
  };

  useEffect(() => {
    setFile(null);
    setResult(null);
    setError("");
  }, [mode]);

  useEffect(() => {
    refreshReferences();
  }, []);

  const submitAnalysis = async (event) => {
    event.preventDefault();
    if (!file) {
      setError(`Choose a ${isVideo ? "video" : "audio"} file first.`);
      return;
    }
    setBusy(true);
    setError("");
    setResult(null);
    try {
      if (isVideo) {
        const analysisMode = mode === "video_visual"
          ? "visual"
          : mode === "video_audio" ? "audio" : "both";
        setResult({
          kind: "video",
          data: await analyzeVideo(file, analysisMode),
        });
      } else {
        setResult({ kind: "audio", data: await analyzeAudio(file) });
      }
    } catch (requestError) {
      setError(
        requestError.response?.data?.error ||
          requestError.response?.data?.detail ||
          "Media analysis failed. Check that the combined services are running."
      );
    } finally {
      setBusy(false);
    }
  };

  const submitReference = async (event) => {
    event.preventDefault();
    if (!referenceFile) {
      setError("Choose a reference audio file to register.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await registerAudioReference(referenceFile);
      setReferenceFile(null);
      event.target.reset();
      await refreshReferences();
    } catch (requestError) {
      setError(
        requestError.response?.data?.error ||
          "Could not register this audio reference."
      );
    } finally {
      setBusy(false);
    }
  };

  const removeReference = async (referenceId) => {
    setBusy(true);
    setError("");
    try {
      await deleteAudioReference(referenceId);
      await refreshReferences();
    } catch (requestError) {
      setError(
        requestError.response?.data?.error ||
          "Could not remove this audio reference."
      );
    } finally {
      setBusy(false);
    }
  };

  const data = result?.data;
  const videoPicture = data?.video_picture_check;
  const audioCheck = result?.kind === "video" ? data?.audio_check : data;
  const audioMatch = audioCheck?.reference_match;
  const synthetic = audioCheck?.synthetic_detection;
  const modeTitle = {
    video_visual: "Video picture comparison",
    video_audio: "Video audio comparison",
    video_both: "Video picture + audio comparison",
    audio: "Audio comparison",
  }[mode];

  return (
    <section className="media-workspace">
      <section className="scan-card media-scan-card">
        <div className="scan-header">
          <span>01 / {modeTitle.toUpperCase()}</span>
          <span className="mono">
            {isVideo ? "UP TO 5 MIN · 10 FRAME SAMPLES" : "LOCAL REFERENCE + HF MODELS"}
          </span>
        </div>
        <form onSubmit={submitAnalysis}>
          <label className="media-file-picker">
            <span>{file ? file.name : `Choose ${isVideo ? "a video" : "an audio"} file`}</span>
            <small>
              {isVideo
                ? "MP4, MOV, AVI, MKV or WebM"
                : "WAV, MP3, M4A, FLAC, OGG, AAC or WebM"}
            </small>
            <input
              type="file"
              accept={isVideo ? VIDEO_ACCEPT : AUDIO_ACCEPT}
              onChange={(event) => setFile(event.target.files?.[0] || null)}
            />
          </label>
          <button className="media-action" disabled={busy}>
            {busy ? "ANALYZING..." : "RUN SELECTED CHECKS →"}
          </button>
        </form>
        <p className="media-disclaimer">
          Similarity is measured only against registered files. A similarity or
          model score is a screening signal, not proof of plagiarism or AI
          generation.
        </p>
        {error && <p className="error">— {error}</p>}
      </section>

      <section className="scan-card audio-reference-card">
        <div className="scan-header">
          <span>02 / AUDIO REFERENCE LIBRARY</span>
          <span className="mono">{references.length} / 50 REGISTERED</span>
        </div>
        <p className="media-disclaimer">
          Register audio you have permission to use as a comparison reference.
          Only its compact acoustic fingerprint is retained, not the uploaded
          reference recording.
        </p>
        <form className="reference-form" onSubmit={submitReference}>
          <label className="reference-picker">
            <span>{referenceFile ? referenceFile.name : "Choose reference audio"}</span>
            <input
              type="file"
              accept={AUDIO_ACCEPT}
              onChange={(event) =>
                setReferenceFile(event.target.files?.[0] || null)
              }
            />
          </label>
          <button className="media-action secondary-action" disabled={busy}>
            REGISTER REFERENCE
          </button>
        </form>
        {references.length > 0 ? (
          <div className="reference-list">
            {references.map((reference) => (
              <div className="reference-row" key={reference._id}>
                <span>{reference.filename}</span>
                <small>{reference.durationSeconds.toFixed(1)}s</small>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => removeReference(reference._id)}
                  aria-label={`Remove ${reference.filename}`}
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        ) : (
          <p className="empty">No audio references registered yet.</p>
        )}
      </section>

      {result && (
        <section className="result-card media-results">
          <div className="section-label">03 / SEPARATE ANALYSIS SCORES</div>
          {videoPicture && (
            <>
              <h2>Video picture results</h2>
              <div className="media-metrics">
                <article className="media-metric">
                  <span>AVERAGE FRAME SIMILARITY</span>
                  <strong>{percent(videoPicture.visual_similarity_percent)}</strong>
                  <small>Against registered ImagePlag images</small>
                </article>
                <article className="media-metric">
                  <span>FRAMES WITH A MATCH</span>
                  <strong>{percent(videoPicture.matched_frame_percent)}</strong>
                  <small>{videoPicture.image_reference_count} image references checked</small>
                </article>
                <article className="media-metric">
                  <span>FRAME AI-PROVENANCE VOTE</span>
                  <strong>{videoPicture.ai_provenance.majority_label}</strong>
                  <small>
                    {videoPicture.ai_provenance.confidence_percent.toFixed(1)}%
                    confidence · {videoPicture.ai_provenance.label_counts["AI-generated"]} AI /
                    {" "}{videoPicture.ai_provenance.label_counts.Real} real
                  </small>
                </article>
              </div>
              <div className="media-findings">
                {videoPicture.frame_results.map((frame) => (
                  <div className="media-finding" key={frame.frame_index}>
                    <span>Frame {frame.frame_index} · {frame.time_range}</span>
                    <b>
                      {frame.best_image_reference
                        ? `${frame.best_image_reference.similarity_percent.toFixed(1)}%`
                        : "No image library"}
                    </b>
                    <small>
                      {frame.best_image_reference
                        ? `${frame.best_image_reference.filename} · ${frame.best_image_reference.verdict}`
                        : `${frame.ai_label} · ${frame.ai_confidence_percent.toFixed(1)}%`}
                    </small>
                  </div>
                ))}
              </div>
            </>
          )}

          {audioCheck && (
            <>
              <h2>Audio results</h2>
              {audioCheck.available === false ? (
                <p className="error">{audioCheck.error}</p>
              ) : (
                <div className="media-metrics">
                  <article className="media-metric">
                    <span>REFERENCE AUDIO OVERLAP</span>
                    <strong>
                      {audioMatch?.available
                        ? percent(audioMatch.best_match?.overlap_percent)
                        : "N/A"}
                    </strong>
                    <small>
                      {audioMatch?.available
                        ? audioMatch.best_match?.filename || "No match"
                        : audioMatch?.reason || "No registered audio"}
                    </small>
                  </article>
                  <article className="media-metric">
                    <span>SYNTHETIC-AUDIO SCREENING</span>
                    <strong>{synthetic?.label?.replace("_", " ") || "Unavailable"}</strong>
                    <small>
                      {synthetic
                        ? `${synthetic.synthetic_score_percent.toFixed(1)}% model score · ${synthetic.model_agreement} agree`
                        : "Model result unavailable"}
                    </small>
                  </article>
                </div>
              )}
              {audioMatch?.best_match && (
                <p className="media-disclaimer">
                  Best registered match: {audioMatch.best_match.filename} ·
                  {" "}{audioMatch.best_match.matched_duration_seconds.toFixed(1)}s
                  aligned at {audioMatch.best_match.similarity_percent.toFixed(1)}%
                  spectral similarity.
                </p>
              )}
              {synthetic?.models?.map((model) => (
                <div className="model-score" key={model.model}>
                  <span>{model.model}</span>
                  <b>{model.synthetic_score_percent.toFixed(1)}%</b>
                </div>
              ))}
              {synthetic?.warning && (
                <p className="media-disclaimer">{synthetic.warning}</p>
              )}
            </>
          )}
        </section>
      )}
    </section>
  );
}
