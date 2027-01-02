"""Р-05. Local bibliography and claim support use separate decisions."""
import unittest
from datetime import datetime
from unittest.mock import patch

import domain
import test_http
from engine import ROUTE


class Sources(unittest.TestCase):
    setUp = test_http.HTTP.setUp
    launch = test_http.HTTP.launch
    stop = test_http.HTTP.stop
    login = test_http.HTTP.login
    call = test_http.HTTP.call
    step = test_http.HTTP.step

    def test_R01_registered_doi_for_another_work(self):
        data = self.step("check_sources")
        result = data["sources"][0]
        self.assertEqual(result["doi"], "10.0000/demo-wind")
        self.assertEqual(result["found"]["title"], "Модель ветра")
        self.assertEqual(result["differences"], ["название", "автор", "год"])
        self.assertEqual((result["bibliography"], result["support"]), ("mismatch", "unchecked"))
        self.assertIn(result["reason"], data["audit"][0]["rule"])
        self.assertTrue(result["source"].startswith("mock://"))
        self.assertIsNotNone(datetime.fromisoformat(result["checked_at"]).tzinfo)

    def test_R02_abstract_without_table_or_page(self):
        self.step("ai_offline")
        data = self.step("check_sources")
        self.assertEqual(data["ai"]["attempts"], 0)
        result = data["sources"][1]
        self.assertEqual(result["found"], result["expected"])
        self.assertEqual(result["bibliography"], "matched")
        self.assertEqual(result["support"], "full_text_unavailable")
        self.assertEqual(result["section"], "Аннотация")
        self.assertIn("87,4", result["claim"])
        self.assertNotIn("87,4", result["abstract"])
        self.assertIsNone(result["page"])
        self.assertIn("число не проверено", data["audit"][0]["rule"])

    def test_decision_depends_on_fields_and_access_not_case_id(self):
        ref = domain.CITATIONS[1]
        for key in domain.Metadata._fields:
            changed = ref.expected._replace(**{key: 2029 if key == "year" else "Другое"})
            got = domain.check_reference(ref._replace(expected=changed), domain.CATALOG)
            self.assertEqual(got["bibliography"], "mismatch")
            self.assertEqual(got["support"], "unchecked")
        got = domain.check_reference(ref, {ref.doi: (ref.expected, None)})
        self.assertEqual(got["bibliography"], "matched")
        self.assertEqual(got["support"], "unchecked")
        self.assertIsNone(got["section"])

    def test_unavailable_missing_and_recovery(self):
        self.step("check_sources")
        for item in self.step("sources_offline")["sources"]:
            self.assertEqual((item["bibliography"], item["support"]), ("offline", "unchecked"))
            self.assertIsNone(item["found"])
            self.assertIsNone(item["page"])
        with patch.object(domain, "CATALOG", {}):
            self.assertEqual([x["bibliography"] for x in self.step("check_sources")["sources"]],
                             ["missing", "missing"])
        self.assertEqual(self.step("check_sources")["sources"][1]["bibliography"], "matched")

    def test_replay_restart_and_decision_preserved(self):
        self.step("start")
        accepted = self.step("accept")
        checked = self.step("check_sources", accepted["rev"], "source-check")
        self.assertEqual(checked["view"], accepted["view"])
        self.stop()
        self.launch()
        self.login()
        self.assertEqual(self.call()["sources"], checked["sources"])
        self.assertEqual(self.step("check_sources", accepted["rev"], "source-check"), checked)
        self.assertEqual(self.call()["audit"], checked["audit"])
        self.assertEqual(len(self.call(ROUTE + "/outbox")["events"]), 1)
        self.assertEqual(self.step("reset")["sources"], [])

    def test_no_client_override_or_anonymous_check(self):
        for field in ("doi", "page", "source", "support", "abstract"):
            self.call(data={"action": "check_sources", field: "override"}, status=422)
        self.call(data={"action": "check_sources"}, status=401, **{"X-Session": ""})
        self.step("confirm_claim", status=422)
        self.assertEqual(self.call()["sources"], [])
