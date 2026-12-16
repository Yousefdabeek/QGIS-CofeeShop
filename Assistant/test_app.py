"""Regression checks using the shipped GIS data. Run: python -B -m unittest test_app"""
import unittest
from unittest.mock import patch

import app


class StudyTests(unittest.TestCase):
    def test_computed_counts_and_map(self):
        for scope, spacing, count in (
            ("all_campuses", 250, 65), ("all_campuses", 150, 90),
            ("all_campuses", 350, 43), ("named_campuses", 250, 47),
            ("named_campuses", 150, 64),
        ):
            with self.subTest(scope=scope, spacing=spacing):
                evidence = app.measure({"scope": scope, "cafe_spacing_m": spacing})
                self.assertEqual((evidence["total"], evidence["baseline"]), (1032, 65))
                self.assertEqual(evidence["passing"], count)
                self.assertEqual(sum(cell[2] for cell in evidence["cells"]), count)

    def test_conflicting_model_plans(self):
        misleading = {"choices": [{"message": {"content":
            '{"scope":"all_campuses","cafe_spacing_m":250}'}}]}
        with patch.object(app, "model_request", return_value=misleading):
            for question in ("Require 250 m to a road", "Use a 250 m university radius",
                             "How many cafés are mapped?", "How much is rent?",
                             "What if café spacing is 500 m?", "Use 0.25 km café spacing",
                             "Use 100 m café spacing", "Use 800 m café spacing",
                             "Which cells are at least 250 m away in the eastern half of Nablus?",
                             "Can we include only the old campus?",
                             "What if the minimum distance from cafes is five metres?",
                             "Which cells are not at least 250 m from a café?"):
                with self.subTest(question=question), self.assertRaises(app.QuestionError):
                    app.interpret(question)

    def test_opposite_direction_same_number(self):
        response = {"choices": [{"message": {"content":
            '{"scope":"all_campuses","cafe_spacing_m":350}'}}]}
        with patch.object(app, "model_request", return_value=response):
            with self.assertRaises(app.QuestionError):
                app.interpret("How many cells are less than 350 metres from a cafe?")

    def test_two_named_campuses(self):
        response = {"choices": [{"message": {"content":
            '{"scope":"named_campuses","cafe_spacing_m":250}'}}]}
        with patch.object(app, "model_request", return_value=response):
            plan, _ = app.interpret("How many cells pass using the two named campuses?")
            self.assertEqual(plan["scope"], "named_campuses")

    def test_upstream_failure_is_visible(self):
        with patch.object(app, "model_request", side_effect=app.ModelError("offline")):
            with self.assertRaises(app.ModelError):
                app.interpret("How many cells qualify?")

    def test_bad_input(self):
        for question in ("", None, "x" * 601):
            with self.assertRaises(app.QuestionError):
                app.check_question(question)


if __name__ == "__main__":
    unittest.main()
