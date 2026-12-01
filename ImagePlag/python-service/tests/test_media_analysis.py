import unittest
from unittest.mock import patch

import cv2
import numpy as np

from app.media_analysis import _extract_sample_frames, analyze_video_file


class VideoFrameExtractionTests(unittest.TestCase):
    class FakeCapture:
        def __init__(self, duration):
            self.duration = duration

        def isOpened(self):
            return True

        def get(self, property_id):
            if property_id == cv2.CAP_PROP_FPS:
                return 30
            if property_id == cv2.CAP_PROP_FRAME_COUNT:
                return self.duration * 30
            return 0

        def set(self, property_id, value):
            return True

        def read(self):
            return True, np.zeros((2, 2, 3), dtype=np.uint8)

        def release(self):
            pass

    def test_five_minute_video_uses_ten_thirty_second_windows(self):
        capture = self.FakeCapture(300)
        with patch("app.media_analysis.cv2.VideoCapture", return_value=capture):
            with patch("app.media_analysis.random.uniform", side_effect=lambda start, end: start):
                duration, frames = _extract_sample_frames("five-minutes.mp4")

        self.assertEqual(duration, 300)
        self.assertEqual(len(frames), 10)
        self.assertEqual(frames[0]["timestamp_seconds"], 0)
        self.assertEqual(
            [frame["time_range"] for frame in frames],
            [f"{start}-{start + 30}s" for start in range(0, 300, 30)],
        )

    def test_video_longer_than_five_minutes_is_rejected(self):
        capture = self.FakeCapture(300.1)
        with patch("app.media_analysis.cv2.VideoCapture", return_value=capture):
            with self.assertRaisesRegex(ValueError, "exceeds the 5-minute limit"):
                _extract_sample_frames("too-long.mp4")


class VideoMediaAnalysisTests(unittest.TestCase):
    @patch("app.media_analysis._extract_sample_frames")
    @patch("app.media_analysis.detect_ai_generated")
    @patch("app.media_analysis._image_match")
    def test_video_reports_visual_similarity_separately_from_ai_vote(
        self, image_match, detect_ai, extract_frames
    ):
        extract_frames.return_value = (
            60.0,
            [
                {
                    "frame_index": 1,
                    "time_range": "0-30s",
                    "timestamp_seconds": 0.0,
                    "image_bytes": b"frame-one",
                },
                {
                    "frame_index": 2,
                    "time_range": "30-60s",
                    "timestamp_seconds": 40.0,
                    "image_bytes": b"frame-two",
                },
            ],
        )
        detect_ai.side_effect = [
            {"label": "artificial", "confidence": 0.8, "agreement": "2/3"},
            {"label": "human", "confidence": 0.7, "agreement": "2/3"},
        ]
        image_match.side_effect = [
            {
                "filename": "registered.jpg",
                "cosine_similarity": 0.96,
                "verdict": "similar",
                "hash_distance": 10,
            },
            {
                "filename": "registered.jpg",
                "cosine_similarity": 0.50,
                "verdict": "no_match",
                "hash_distance": 20,
            },
        ]

        result = analyze_video_file(
            "video.mp4",
            "visual",
            [{"filename": "registered.jpg", "phash": "0", "embedding": [0.0]}],
            [],
        )

        picture = result["video_picture_check"]
        self.assertEqual(picture["visual_similarity_percent"], 73.0)
        self.assertEqual(picture["matched_frame_percent"], 50.0)
        self.assertEqual(picture["ai_provenance"]["majority_label"], "AI-generated")
        self.assertEqual(picture["ai_provenance"]["confidence_percent"], 80.0)
        self.assertEqual(len(picture["frame_results"]), 2)


if __name__ == "__main__":
    unittest.main()
