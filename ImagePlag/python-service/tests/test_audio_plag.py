import unittest

import numpy as np

from app.audio_plag.engine import create_fingerprint, match_references


class AudioReferenceMatchingTests(unittest.TestCase):
    def setUp(self):
        sample_rate = 16_000
        times = np.arange(sample_rate * 4, dtype=np.float32) / sample_rate
        self.samples = (0.25 * np.sin(2 * np.pi * 440 * times)).astype(np.float32)

    def test_identical_audio_matches_full_duration(self):
        reference = {
            "filename": "registered.wav",
            **create_fingerprint(self.samples),
        }

        result = match_references(self.samples, 4.0, [reference])

        self.assertTrue(result["available"])
        self.assertEqual(result["best_match"]["filename"], "registered.wav")
        self.assertEqual(result["best_match"]["overlap_percent"], 100.0)

    def test_missing_reference_library_does_not_report_zero_match(self):
        result = match_references(self.samples, 4.0, [])

        self.assertFalse(result["available"])
        self.assertIsNone(result["best_match"])


if __name__ == "__main__":
    unittest.main()
