"""Regression coverage for the website's contract settings."""
import unittest

from tools.build_site import example_problem, utility


class SiteSettings(unittest.TestCase):
    def setUp(self):
        self.item = {"id": "video.timeline.example", "title": "Retime video",
                     "input": "Video", "output": "Video", "summary": "Change timing."}
        self.contract = {
            "inputs": {"video": {"type": "Video", "primary": True}},
            "settings": {
                "keyframes": {"default": [], "description": "Custom points."},
                "ladder": {"description": "Rendition heights."},
                "mode": {"type": "string", "enum": ["normal", "fast"]},
                "strength": {"type": "number", "minimum": 0, "maximum": 1},
                "label": {"type": "string", "enum": ["123"]},
            },
        }
        self.types = {"Video": {"extensions": ["mp4"]}}

    def problem(self, options):
        return example_problem("clip.mp4 " + options, self.contract, self.types)

    def test_reference_handles_untyped_settings(self):
        html = utility(self.item, self.contract)
        self.assertIn("--keyframes</code> value (default [])", html)
        self.assertIn("--ladder</code> value", html)
        self.assertIn("--mode</code> normal | fast", html)
        self.assertIn("--strength</code> number from 0 to 1", html)

    def test_job_examples_accept_untyped_structured_values(self):
        for options in (
            """--keyframes '[{"t":0,"speed":1},{"t":1,"speed":2}]'""",
            """--ladder '[720, 480]'""",
            """--keyframes '{"t":0}'""",
            "--ladder 720",
        ):
            with self.subTest(options=options):
                self.assertIsNone(self.problem(options))

    def test_malformed_untyped_value_is_reported(self):
        self.assertIn("does not accept --keyframes", self.problem("--keyframes '['"))

    def test_typed_constraints_are_preserved(self):
        self.assertIsNone(self.problem("--mode fast --strength 0.5 --label 123"))
        for options in ("--mode invalid", "--strength 2", "--strength true", "--strength abc"):
            with self.subTest(options=options):
                self.assertIn("does not accept", self.problem(options))

    def test_untyped_numeric_bounds_reject_incomparable_values(self):
        self.contract["settings"]["dial"] = {"minimum": 0, "maximum": 1}
        self.assertIsNone(self.problem("--dial 0.5"))
        for value in ("abc", "true", "null", "[]", "-1", "2", ".nan"):
            with self.subTest(value=value):
                self.assertIn("does not accept --dial", self.problem("--dial " + value))

    def test_untyped_enum_is_still_checked(self):
        self.contract["settings"]["choice"] = {"enum": [1, 2]}
        self.assertIsNone(self.problem("--choice 2"))
        self.assertIn("does not accept --choice", self.problem("--choice 3"))

    def test_typed_structured_settings_are_checked(self):
        self.contract["settings"]["keyframes"]["type"] = "array"
        self.contract["settings"]["tuning"] = {"type": "object"}
        self.assertIsNone(self.problem("""--keyframes '[{"t":0,"speed":1}]' --tuning '{"strength":0.5}'"""))
        self.assertIn("does not accept --keyframes", self.problem("""--keyframes '{"t":0}'"""))
        self.assertIn("does not accept --tuning", self.problem("--tuning '[]'"))


if __name__ == "__main__":
    unittest.main()
