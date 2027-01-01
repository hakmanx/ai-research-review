"""Проверки G1.01 по сценарию профессора, только синтетические данные."""

import json
import unittest
from unittest.mock import patch

import domain


def simulate(*actions):
    state = domain.initial()
    for action in actions:
        domain.apply(state, action)
        state = json.loads(json.dumps(state))
    return state


class ReviewTests(unittest.TestCase):
    def test_r03_value_and_unit_are_independent(self):
        state = simulate("start")
        result = state["results"]["r1-main"]
        self.assertEqual(result["energy"], "10")
        self.assertTrue(result["number_ok"])
        self.assertFalse(result["unit_ok"])
        view = domain.view(state)
        self.assertEqual(view["heading"], "Ошибка в единице энергии")
        self.assertIn("10 МВт·ч", view["summary"])
        facts = dict(view["facts"])
        self.assertEqual(facts["Расчёт E = P × t"], "2,5 МВт × 4 ч = 10 МВт·ч")
        self.assertIn("абзац 1", facts["Адрес · v1"])
        self.assertIn("профиль нагрузки", facts["Что проверить"])

    def test_r03_zero_has_no_relative_error(self):
        state = simulate("start")
        result = state["results"]["r1-idle"]
        self.assertEqual(result["energy"], "0")
        self.assertIsNone(result["relative"])
        self.assertTrue(result["unit_ok"])
        self.assertTrue(result["number_ok"])
        self.assertIn("0 МВт·ч", dict(domain.view(state)["facts"])["Простой · строка 2"])

    def test_r03_absolute_and_relative_boundaries(self):
        for row, at_limit, over_limit in (
            (domain.MAIN, "10.01", "10.01001"),
            (domain.IDLE, "0.005", "0.00501"),
        ):
            with self.subTest(source=row.ref):
                at = domain.calculate(row._replace(claimed=at_limit))
                over = domain.calculate(row._replace(claimed=over_limit))
                self.assertTrue(at["number_ok"])
                self.assertFalse(over["number_ok"])

    def test_r04_only_dependent_row_stops(self):
        state = simulate("start")
        reference = state["results"]
        with patch.object(domain, "calculate", wraps=domain.calculate) as calc:
            domain.apply(state, "ocr_fault")
            self.assertEqual([call.args[0] for call in calc.call_args_list],
                             [domain.MAIN, domain.IDLE])
        domain.apply(state, "repeat")
        self.assertEqual(state["results"], {k: reference[k] for k in ("r1-main", "r1-idle")})
        view = domain.view(state)
        self.assertIn(["Расчёты", "2 из 3"], view["stats"])
        self.assertIn("Показать оригинал", dict(view["facts"])["Сверка · строка 3"])
        self.assertNotIn("0,8 МВт·ч", str(view))
        with self.assertRaises(ValueError):
            domain.apply(state, "confirm_minus")
        domain.apply(state, "original")
        self.assertIn("10⁻¹", str(domain.view(state)["facts"]))
        domain.apply(state, "confirm_minus")
        self.assertEqual(state["results"], reference)
        self.assertEqual(state["results"]["r1-low"]["energy"], "0,8")
        self.assertIn(["Расчёты", "3 из 3"], domain.view(state)["stats"])

    def test_r04_back_without_confirmation_keeps_fault(self):
        state = simulate("start", "ocr_fault", "original", "back", "repeat")
        self.assertTrue(state["ambiguous"])
        self.assertNotIn("r1-low", state["results"])

    def test_professor_request_is_local_then_user_decides(self):
        state = simulate("start", "request")
        self.assertIn(["Решение", "Нужны данные"], domain.view(state)["stats"])
        self.assertIn("Сообщение не отправлялось", str(domain.view(state)["facts"]))
        domain.apply(state, "reject")
        self.assertIn(["Решение", "Отклонено"], domain.view(state)["stats"])

    def test_professor_decision_preserved_and_original_unchanged(self):
        before = domain.view(simulate("start", "original"))["facts"]
        for decision in ("accept", "reject"):
            with self.subTest(decision=decision):
                state = simulate("start", decision, "repeat", "ocr_fault", "original",
                                 "confirm_minus", "original")
                self.assertEqual(domain.view(state)["facts"], before)
                self.assertEqual(state["decision"], decision)
                domain.apply(state, "back")
                for action in ("accept", "reject", "request"):
                    with self.assertRaises(ValueError):
                        domain.apply(state, action)

    def test_changed_source_blocks_decision(self):
        state = simulate("start")
        state["source_hash"] = "другая редакция"
        with self.assertRaises(ValueError):
            domain.apply(state, "accept")
        self.assertEqual(state["decision"], "pending")

    def test_invalid_actions_preserve_state(self):
        other = domain.initial()
        state = domain.initial()
        for action in ("accept", "repeat", "unknown", "confirm_minus", "reset", "admin", {}, None):
            with self.subTest(action=action), self.assertRaises(ValueError):
                domain.apply(state, action)
            self.assertEqual(state, other)
        domain.apply(state, "start")
        self.assertEqual(other, domain.initial())

    def test_ui_view_is_pure_and_json_serializable(self):
        state = domain.initial()
        self.assertEqual(domain.view(state)["actions"][0], ["start", "Проверить рукопись"])
        for action in ("start", "original", "back", "request", "ocr_fault", "original",
                       "confirm_minus", "repeat", "accept"):
            domain.apply(state, action)
            saved = json.dumps(state)
            view = domain.view(state)
            self.assertEqual(json.dumps(state), saved)
            self.assertEqual(json.loads(json.dumps(view)), view)
            self.assertEqual(set(view), {"heading", "summary", "stats", "facts", "actions", "evidence"})
            self.assertEqual(view["evidence"], ["r1-main", "r1-idle", "r1-low", "r1-conclusion"])
            self.assertLessEqual(len(view["stats"]), 3)
            for key, _ in view["actions"]:
                self.assertRegex(key, r"^[a-z][a-z0-9_]{0,39}$")
            for pair in view["actions"] + view["facts"] + view["stats"]:
                self.assertEqual(len(pair), 2)
                self.assertTrue(all(isinstance(value, str) for value in pair))


if __name__ == "__main__":
    unittest.main()
