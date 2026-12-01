"""Audio reference matching and Hugging Face synthetic-audio screening."""

import base64
import shutil
import subprocess
import zlib

import numpy as np

SAMPLE_RATE = 16_000
FRAME_SIZE = 4_096
FRAME_HOP = 4_000
FEATURE_BINS = 32
MAX_DURATION_SECONDS = 300
MODEL_NAMES = (
    "mo-thecreator/Deepfake-audio-detection",
    "MelodyMachine/Deepfake-audio-detection-V2",
)
MODEL_REVISIONS = {
    "mo-thecreator/Deepfake-audio-detection": "e4d9874b493362149cec96ced85f00b00b1a04c0",
    "MelodyMachine/Deepfake-audio-detection-V2": "de3cde5a29c449bb5268814e421b46bf6ebdcd72",
}
MATCH_THRESHOLD = 0.92
MIN_MATCH_FRAMES = 4
CLASSIFICATION_CHUNK_SECONDS = 5
MAX_CLASSIFICATION_CHUNKS = 8
_pipelines = {}


class AudioDecodeError(ValueError):
    """Raised when an audio stream cannot be decoded into supported samples."""


def decode_audio(path: str) -> tuple[np.ndarray, float]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise AudioDecodeError("ffmpeg was not found on PATH")

    command = [
        ffmpeg,
        "-nostdin",
        "-v",
        "error",
        "-i",
        path,
        "-map",
        "0:a:0",
        "-t",
        str(MAX_DURATION_SECONDS + 0.1),
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-f",
        "f32le",
        "pipe:1",
    ]
    try:
        result = subprocess.run(command, capture_output=True, timeout=180, check=False)
    except subprocess.TimeoutExpired as exc:
        raise AudioDecodeError("Audio decoding exceeded the 180-second limit") from exc

    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise AudioDecodeError(detail or "No decodable audio stream was found")

    samples = np.frombuffer(result.stdout, dtype="<f4").copy()
    if len(samples) < SAMPLE_RATE:
        raise AudioDecodeError("Audio must contain at least one second of decodable sound")

    duration = len(samples) / SAMPLE_RATE
    if duration > MAX_DURATION_SECONDS:
        raise AudioDecodeError("Audio must not exceed 5 minutes")

    return samples, duration


def _spectral_features(samples: np.ndarray) -> np.ndarray:
    if samples.ndim != 1 or samples.size == 0:
        raise AudioDecodeError("No audio samples were decoded")

    starts = np.arange(0, samples.size, FRAME_HOP, dtype=np.int64)
    frames = np.zeros((len(starts), FRAME_SIZE), dtype=np.float32)
    for row, start in enumerate(starts):
        segment = samples[start : start + FRAME_SIZE]
        frames[row, : len(segment)] = segment

    frames *= np.hanning(FRAME_SIZE).astype(np.float32)
    spectrum = np.abs(np.fft.rfft(frames, axis=1)) ** 2
    frequencies = np.fft.rfftfreq(FRAME_SIZE, d=1 / SAMPLE_RATE)
    edges = np.geomspace(80, 7_600, FEATURE_BINS + 1)
    features = np.zeros((len(starts), FEATURE_BINS), dtype=np.float32)

    for band in range(FEATURE_BINS):
        selected = (frequencies >= edges[band]) & (frequencies < edges[band + 1])
        if np.any(selected):
            features[:, band] = np.log1p(np.mean(spectrum[:, selected], axis=1))

    norms = np.linalg.norm(features, axis=1, keepdims=True)
    return features / np.maximum(norms, 1e-8)


def create_fingerprint(samples: np.ndarray) -> dict:
    features = _spectral_features(samples).astype("<f2")
    packed = zlib.compress(features.tobytes(), level=6)
    return {
        "features_b64": base64.b64encode(packed).decode("ascii"),
        "feature_count": int(features.shape[0]),
        "feature_bins": FEATURE_BINS,
        "frame_step_seconds": FRAME_HOP / SAMPLE_RATE,
    }


def _decode_fingerprint(reference: dict) -> np.ndarray:
    try:
        count = int(reference["feature_count"])
        bins = int(reference["feature_bins"])
        packed = base64.b64decode(reference["features_b64"], validate=True)
        raw = zlib.decompress(packed)
        features = np.frombuffer(raw, dtype="<f2")
        if count <= 0 or bins != FEATURE_BINS or features.size != count * bins:
            raise ValueError("Stored audio fingerprint dimensions are invalid")
        return features.reshape(count, bins).astype(np.float32)
    except (KeyError, TypeError, ValueError, zlib.error) as exc:
        raise ValueError("An audio reference fingerprint is invalid") from exc


def _best_alignment(query: np.ndarray, reference: np.ndarray) -> dict:
    similarity = query @ reference.T
    best = None
    query_count, reference_count = similarity.shape
    min_overlap = min(MIN_MATCH_FRAMES, query_count, reference_count)

    for offset in range(-reference_count + 1, query_count):
        query_start = max(0, offset)
        reference_start = max(0, -offset)
        overlap = min(query_count - query_start, reference_count - reference_start)
        if overlap < min_overlap:
            continue

        aligned = similarity[
            query_start : query_start + overlap,
            reference_start : reference_start + overlap,
        ].diagonal()
        matching = aligned >= MATCH_THRESHOLD
        matching_count = int(np.count_nonzero(matching))

        run = 0
        longest_run = 0
        for is_match in matching:
            run = run + 1 if is_match else 0
            longest_run = max(longest_run, run)

        candidate = {
            "matching_count": matching_count,
            "longest_run": longest_run,
            "mean_similarity": float(np.mean(aligned[matching])) if matching_count else 0.0,
            "query_start": query_start,
            "reference_start": reference_start,
        }
        if best is None or (
            candidate["matching_count"], candidate["longest_run"], candidate["mean_similarity"]
        ) > (
            best["matching_count"], best["longest_run"], best["mean_similarity"]
        ):
            best = candidate

    if best is None or best["longest_run"] < min_overlap:
        return {
            "overlap_percent": 0.0,
            "matched_duration_seconds": 0.0,
            "similarity_percent": 0.0,
            "query_start_seconds": None,
            "reference_start_seconds": None,
        }

    step = FRAME_HOP / SAMPLE_RATE
    return {
        "overlap_percent": round(100 * best["matching_count"] / query_count, 1),
        "matched_duration_seconds": round(best["matching_count"] * step, 2),
        "similarity_percent": round(100 * best["mean_similarity"], 1),
        "query_start_seconds": round(best["query_start"] * step, 2),
        "reference_start_seconds": round(best["reference_start"] * step, 2),
    }


def match_references(samples: np.ndarray, duration: float, references: list[dict]) -> dict:
    if not references:
        return {
            "available": False,
            "reason": "Register reference audio to calculate an overlap estimate.",
            "reference_count": 0,
            "best_match": None,
        }

    query = _spectral_features(samples)
    matches = []
    for reference in references:
        ref_features = _decode_fingerprint(reference)
        alignment = _best_alignment(query, ref_features)
        matches.append(
            {
                "filename": reference.get("filename", "reference audio"),
                **alignment,
            }
        )

    best_match = max(
        matches,
        key=lambda item: (item["overlap_percent"], item["similarity_percent"]),
    )
    return {
        "available": True,
        "reason": "Experimental spectral-fingerprint comparison against registered files only.",
        "reference_count": len(references),
        "query_duration_seconds": round(duration, 2),
        "best_match": best_match,
        "matches": sorted(
            matches,
            key=lambda item: (item["overlap_percent"], item["similarity_percent"]),
            reverse=True,
        )[:5],
    }


def _load_pipeline(model_name: str):
    if model_name not in _pipelines:
        from transformers import pipeline
        import torch

        device = 0 if torch.cuda.is_available() else -1
        _pipelines[model_name] = pipeline(
            "audio-classification",
            model=model_name,
            revision=MODEL_REVISIONS[model_name],
            device=device,
        )
    return _pipelines[model_name]


def _fake_score(classifier, samples: np.ndarray) -> float:
    results = classifier({"array": samples, "sampling_rate": SAMPLE_RATE}, top_k=None)
    scores = {}
    for result in results:
        label = str(result["label"]).strip().lower()
        if label in {"fake", "spoof", "synthetic", "artificial", "generated"}:
            scores["fake"] = scores.get("fake", 0.0) + float(result["score"])
        elif label in {"real", "human", "genuine", "bonafide", "bona fide"}:
            scores["real"] = scores.get("real", 0.0) + float(result["score"])

    if not scores:
        raise ValueError("Audio model returned labels that are not recognized as real or fake")
    return min(1.0, max(0.0, scores.get("fake", 0.0)))


def classify_synthetic_audio(samples: np.ndarray) -> dict:
    chunk_size = CLASSIFICATION_CHUNK_SECONDS * SAMPLE_RATE
    count = min(MAX_CLASSIFICATION_CHUNKS, max(1, int(np.ceil(len(samples) / chunk_size))))
    last_start = max(0, len(samples) - chunk_size)
    starts = np.linspace(0, last_start, num=count, dtype=np.int64)
    chunks = [samples[start : min(start + chunk_size, len(samples))] for start in starts]
    chunks = [chunk for chunk in chunks if len(chunk) >= SAMPLE_RATE]

    model_results = []
    for model_name in MODEL_NAMES:
        classifier = _load_pipeline(model_name)
        chunk_scores = [_fake_score(classifier, chunk) for chunk in chunks]
        score = float(np.mean(chunk_scores))
        model_results.append(
            {
                "model": model_name,
                "synthetic_score_percent": round(score * 100, 1),
                "label": "likely_synthetic" if score >= 0.5 else "not_flagged",
            }
        )

    ensemble_score = float(np.mean([item["synthetic_score_percent"] for item in model_results]))
    labels = [item["label"] for item in model_results]
    return {
        "label": "likely_synthetic" if ensemble_score >= 50 else "not_flagged",
        "synthetic_score_percent": round(ensemble_score, 1),
        "model_agreement": f"{max(labels.count('likely_synthetic'), labels.count('not_flagged'))}/{len(labels)}",
        "models": model_results,
        "chunks_sampled": len(chunks),
        "warning": "Uncalibrated screening scores; model checkpoints share a training lineage and are not independent evidence.",
    }


def analyze_audio_file(path: str, references: list[dict]) -> dict:
    samples, duration = decode_audio(path)
    reference_match = match_references(samples, duration, references)
    synthetic_detection = classify_synthetic_audio(samples)
    return {
        "available": True,
        "duration_seconds": round(duration, 2),
        "reference_match": reference_match,
        "synthetic_detection": synthetic_detection,
    }
