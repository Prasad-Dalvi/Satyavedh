"""Video sampling and multimodal reference comparison for the combined app."""

import math
import random

import cv2
import numpy as np

from .ai_detection import detect_ai_generated
from .audio_plag.engine import AudioDecodeError, analyze_audio_file
from .compare import compare_images
from .embeddings import compute_embedding
from .hashing import compute_phash

MAX_VIDEO_SECONDS = 300
MAX_VIDEO_FRAMES = 10
FRAME_WINDOW_SECONDS = 30


def _image_match(image_bytes: bytes, references: list[dict]) -> dict | None:
    if not references:
        return None

    phash = compute_phash(image_bytes)
    embedding = compute_embedding(image_bytes)
    matches = []
    for reference in references:
        result = compare_images(
            phash,
            reference["phash"],
            embedding,
            reference["embedding"],
        )
        matches.append({"filename": reference["filename"], **result})
    return max(matches, key=lambda match: match["cosine_similarity"])


def _extract_sample_frames(video_path: str) -> tuple[float, list[dict]]:
    capture = cv2.VideoCapture(video_path)
    if not capture.isOpened():
        raise ValueError("Could not open video file")

    try:
        fps = capture.get(cv2.CAP_PROP_FPS)
        total_frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if fps <= 0 or total_frames <= 0:
            raise ValueError("Could not read video duration")

        duration = total_frames / fps
        if duration <= 0:
            raise ValueError("Video has zero duration")
        if duration > MAX_VIDEO_SECONDS:
            raise ValueError("Video duration exceeds the 5-minute limit")

        frame_count = min(MAX_VIDEO_FRAMES, max(1, math.ceil(duration / FRAME_WINDOW_SECONDS)))
        window_size = (
            FRAME_WINDOW_SECONDS
            if duration >= MAX_VIDEO_SECONDS
            else duration / frame_count
        )
        frames = []
        for index in range(frame_count):
            start = index * window_size
            end = min(start + window_size, duration)
            timestamp = start if index == 0 else random.uniform(start, max(start, end - 1 / fps))
            capture.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(timestamp * fps)))
            success, frame = capture.read()
            if not success and timestamp != start:
                timestamp = start
                capture.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(timestamp * fps)))
                success, frame = capture.read()
            if not success:
                continue

            encoded, image_buffer = cv2.imencode(
                ".jpg",
                frame,
                [int(cv2.IMWRITE_JPEG_QUALITY), 88],
            )
            if encoded:
                frames.append(
                    {
                        "frame_index": index + 1,
                        "time_range": f"{int(start)}-{int(end)}s",
                        "timestamp_seconds": round(timestamp, 2),
                        "image_bytes": image_buffer.tobytes(),
                    }
                )
    finally:
        capture.release()

    if not frames:
        raise ValueError("No frames could be extracted from the video")
    return duration, frames


def _aggregate_ai_results(frame_results: list[dict]) -> dict:
    counts = {"AI-generated": 0, "Real": 0}
    confidence_totals = {"AI-generated": 0.0, "Real": 0.0}
    for frame in frame_results:
        label = frame["ai_label"]
        counts[label] += 1
        confidence_totals[label] += frame["ai_confidence_percent"]

    majority = max(
        counts,
        key=lambda label: (counts[label], confidence_totals[label]),
    )
    return {
        "majority_label": majority,
        "confidence_percent": round(
            confidence_totals[majority] / max(1, counts[majority]),
            1,
        ),
        "label_counts": counts,
    }


def analyze_video_file(
    video_path: str,
    mode: str,
    image_references: list[dict],
    audio_references: list[dict],
) -> dict:
    duration, frames = _extract_sample_frames(video_path)
    response = {
        "duration_seconds": round(duration, 2),
        "frames_analyzed": len(frames),
        "mode": mode,
    }

    if mode in {"visual", "both"}:
        frame_results = []
        for frame in frames:
            ai_result = detect_ai_generated(frame["image_bytes"])
            ai_label = "AI-generated" if ai_result["label"] == "artificial" else "Real"
            best_match = _image_match(frame["image_bytes"], image_references)
            frame_results.append(
                {
                    "frame_index": frame["frame_index"],
                    "time_range": frame["time_range"],
                    "timestamp_seconds": frame["timestamp_seconds"],
                    "ai_label": ai_label,
                    "ai_confidence_percent": round(100 * ai_result["confidence"], 1),
                    "ai_model_agreement": ai_result["agreement"],
                    "best_image_reference": (
                        {
                            "filename": best_match["filename"],
                            "similarity_percent": round(
                                100 * max(0, min(1, best_match["cosine_similarity"])),
                                1,
                            ),
                            "verdict": best_match["verdict"],
                            "hash_distance": best_match["hash_distance"],
                        }
                        if best_match is not None
                        else None
                    ),
                }
            )

        visual_scores = [
            frame["best_image_reference"]["similarity_percent"]
            for frame in frame_results
            if frame["best_image_reference"] is not None
        ]
        matched_frames = sum(
            frame["best_image_reference"] is not None
            and frame["best_image_reference"]["verdict"] != "no_match"
            for frame in frame_results
        )
        response["video_picture_check"] = {
            "image_reference_count": len(image_references),
            "visual_similarity_percent": (
                round(float(np.mean(visual_scores)), 1) if visual_scores else None
            ),
            "matched_frame_percent": (
                round(100 * matched_frames / len(frame_results), 1)
                if image_references
                else None
            ),
            "ai_provenance": _aggregate_ai_results(frame_results),
            "frame_results": frame_results,
            "note": (
                "Similarity is against this app's registered image library; it is not "
                "a whole-web search or a legal plagiarism finding."
            ),
        }

    if mode in {"audio", "both"}:
        try:
            response["audio_check"] = analyze_audio_file(video_path, audio_references)
        except AudioDecodeError as exc:
            response["audio_check"] = {
                "available": False,
                "error": f"No usable audio track: {exc}",
            }

    return response
