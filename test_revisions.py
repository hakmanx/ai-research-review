"""R05. Compare two immutable excerpts and exercise the public HTTP actions."""
import unittest
from unittest.mock import patch

import domain
import test_http


class Revisions(unittest.TestCase):
    setUp = test_http.HTTP.setUp
    launch = test_http.HTTP.launch
    stop = test_http.HTTP.stop
    login = test_http.HTTP.login
    call = test_http.HTTP.call
    step = test_http.HTTP.step

    def test_R05_identity_addresses_and_evidence(self):
        old = domain.original()
        data = self.step("compare_editions")
        rows = data["revisions"]
        self.assertEqual([r["id"] for r in rows], ["R-001", "R-002", "R-003"])
        self.assertEqual([r["status"] for r in rows], ["fixed", "remains", "partial"])
        self.assertEqual([r["new_paragraph"] for r in rows], [1, 4, 3])
        self.assertEqual(rows[1]["before"], rows[1]["after"])
        self.assertEqual([r["evidence"] for r in rows], [r.ref for r in domain.ROWS])
        self.assertIn("0,8 МВт·ч", rows[2]["calculation"])
        self.assertIn("единица", rows[2]["reason"])
        self.assertEqual(domain.original(), old)
        self.assertEqual(self.step("compare_editions")["revisions"], rows)

    def test_matching_uses_text_and_recalculates(self):
        self.assertEqual([r["status"] for r in domain.compare_editions(domain.FIRST)],
                         ["remains"] * 3)
        corrected = ("При простое энергия составила 0 МВт·ч.", *domain.SECOND[:3])
        rows = domain.compare_editions(corrected)
        self.assertEqual(rows[1]["status"], "fixed")
        self.assertEqual(rows[1]["new_paragraph"], 1)
        for paragraphs in (domain.SECOND[:-1], domain.SECOND + (domain.SECOND[-1],)):
            row = domain.compare_editions(paragraphs)[1]
            self.assertEqual(row["status"], "unmatched")
            self.assertIsNone(row["new_paragraph"])
            self.assertIsNone(row["after"])
        with patch.object(domain, "calculate", wraps=domain.calculate) as recalc:
            domain.compare_editions()
            self.assertGreaterEqual(recalc.call_count, 3)

    def test_review_is_independent_across_restart_and_replay(self):
        self.step("ai_offline")
        self.step("start")
        self.step("accept")
        initial = self.step("compare_editions")
        self.assertEqual(initial["ai"]["attempts"], 0)
        self.assertEqual(initial["revisions"][0]["decision"], "Принято")
        data = self.step("accept_r002", initial["rev"], "review-002")
        self.assertEqual(data["revisions"][1]["decision"], "Принято")
        self.assertEqual(data["revisions"][1]["status"], "remains")
        self.assertEqual(data["revisions"][2]["decision"], "Ожидается")
        self.stop()
        self.launch()
        self.login()
        self.assertEqual(self.call()["revisions"], data["revisions"])
        self.assertEqual(self.step("accept_r002", initial["rev"], "review-002"), data)
        self.assertEqual(self.step("compare_editions")["revisions"], data["revisions"])
        self.assertEqual(self.step("reset")["revisions"], [])

    def test_no_overrides_and_no_stale_comparison_during_ocr_fault(self):
        self.step("accept_r003", status=422)
        self.call(data={"action": "compare_editions", "status": "fixed"}, status=422)
        self.call(data={"action": "compare_editions"}, status=401, **{"X-Session": ""})
        self.step("start")
        self.step("compare_editions")
        self.assertEqual(self.step("ocr_fault")["revisions"], [])
        self.step("compare_editions", status=422)
        self.step("original")
        self.step("confirm_minus")
        self.assertEqual(len(self.step("compare_editions")["revisions"]), 3)
