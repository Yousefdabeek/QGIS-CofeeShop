import asyncio
import unittest

import analysis
from web import answer, interpret


class PlanningTests(unittest.TestCase):
    def test_arabic_questions(self):
        cases = [
            ("أين المناطق السكنية الأبعد من ٥٠٠ متر عن المدارس؟", None, "gap"),
            ("اعرض المناطق السكنية خارج نطاق 800 متر من المدارس", None, "gap"),
            ("أين نبحث عن مدرسة جديدة؟", None, "gap"),
            ("غيّر المسافة إلى ٨٠٠ متر", "gap", "gap"),
            ("عدل المسافة إلى ٦٠٠م", "gap", "gap"),
            ("كبر المضلعات", "gap", "gap"),
            ("رتب التجمعات حسب النمو السكاني ٢٠٢٠ إلى ٢٠٢٦", None, "growth"),
            ("ما نسبة نمو السكان 2017 إلى 2026؟", None, "growth"),
            ("كم عدد سكان نابلس المتوقع في ٢٠٢٦؟", None, "population"),
            ("ما عدد سكان نابلس في ٢٠٢٠؟", None, "population"),
            ("ما استعمال الأرض عند هذه النقطة؟", None, "point"),
            ("ما تصنيف الأرض هنا؟", None, "point"),
            ("ما مساحات استعمالات الأراضي؟", None, "areas"),
            ("كم مساحة كل تصنيف داخل النطاق المحدد؟", None, "areas"),
            ("ما أقرب المدارس ضمن ٥٠٠ متر؟", None, "nearby"),
            ("اعرض المدارس القريبة ضمن ٨٠٠ متر", None, "nearby"),
            ("ما أحكام المدارس في مخطط نابلس؟", None, "documents"),
            ("ما أحكام تنظيم المباني العامة؟", None, "documents"),
            ("اعرض طبقات البيانات والمصادر", None, "layers"),
            ("ما الطبقات المتاحة؟", None, "layers"),
        ]
        for prompt, previous, expected in cases:
            with self.subTest(prompt=prompt):
                self.assertEqual(interpret(prompt, previous)[0], expected)
        for prompt in ["أين العيادات؟", "ما مدة المشي إلى المدارس؟", "ما تصنيف قطعة ١٢٠؟",
                       "ما مساحة خضراء لكل شخص؟", "لا أفهم", "كم عدد السكان؟"]:
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                interpret(prompt, None)

    def test_source_and_result_checks(self):
        first, second = analysis.school_gap(500), analysis.school_gap(800)
        self.assertGreater(first["gap_m2"], second["gap_m2"])
        self.assertGreater(first["gap_m2"], 0)
        self.assertLess(first["gap_m2"], first["residential_m2"])
        self.assertGreater(first["plan_uncovered_m2"], 0)
        self.assertEqual(analysis.population()["value"], 184152)
        ranking = analysis.growth()
        self.assertEqual(len(ranking["rows"]), 62)
        self.assertEqual(ranking["rows"][0]["growth"], 19394)
        self.assertEqual(ranking["rows"][0]["code"], "150920")
        self.assertFalse(analysis.documents("المدارس", "nablus_plan")["passages"])
        self.assertTrue(analysis.documents("المدارس", "general")["passages"])

    def test_spatial_edge_cases(self):
        with self.assertRaises(ValueError):
            analysis.school_gap(1600)
        with self.assertRaises(ValueError):
            analysis.school_gap(500, [34, 31, 34.1, 31.1])
        self.assertEqual(analysis.land_use_at(34, 31)["status"], "outside_locality")
        self.assertEqual(analysis.land_use_at(35.3241, 32.1800)["features"], [])
        selected = analysis.school_gap(500, [35.24, 32.21, 35.25, 32.22])
        self.assertLess(selected["area_m2"], analysis.school_gap(500)["area_m2"])
        centre = analysis.boundary().representative_point()
        lon, lat = analysis.TO_WGS84(centre.x, centre.y)
        matches = analysis.nearby_schools(lon, lat, 500)["features"]
        self.assertTrue(all(value["properties"]["distance_m"] <= 500 for value in matches))

    def test_mcp_pilot_and_followup(self):
        async def run():
            first = await answer({"question": "أين تقع المناطق السكنية الأبعد من ٥٠٠ متر عن المدارس؟"})
            second = await answer({"question": "غيّر المسافة إلى ٨٠٠ متر ورتّب التجمعات حسب النمو السكاني",
                                   "previous": "gap", "distance": 500})
            return first, second
        first, second = asyncio.run(run())
        self.assertEqual(first["result"]["distance_m"], 500)
        self.assertEqual(second["result"]["distance_m"], 800)
        self.assertEqual(len(second["tools"]), 3)
        self.assertTrue(second["documents"]["passages"])
        self.assertFalse(second["documents"]["local_plan_text_available"])


if __name__ == "__main__":
    unittest.main()
