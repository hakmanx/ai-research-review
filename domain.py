"""Локальная проверка одного синтетического фрагмента, G1.01, Р-04а."""

import hashlib
import json
from decimal import Decimal
from typing import NamedTuple


class Row(NamedTuple):
    ref: str
    power_mw: str
    hours: str
    claimed: str
    unit: str
    exponent: int = 0


ENERGY = "МВт·ч"
MAIN = Row("r1-main", "2.5", "4", "10", "МВт")
IDLE = Row("r1-idle", "0", "4", "0", ENERGY)
LOW = Row("r1-low", "2", "4", "0.8", ENERGY, -1)
ROWS = (MAIN, IDLE, LOW)
ABS_TOL = Decimal("0.005")
REL_TOL = Decimal("0.001")


def number(value):
    """Десятичная запись без округления или экспоненциальной формы."""
    return format(Decimal(value).normalize(), "f").replace(".", ",")


def claim(row):
    return f"{number(row.claimed)} {row.unit}"


def original():
    """Вся исходная версия, включая неоднозначный для имитатора знак."""
    exponent = str(LOW.exponent).translate(str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"))
    return [
        ["Таблица 1 · допущение", "Мощность в каждом интервале постоянна."],
        ["Строка 1 · основной режим", f"{number(MAIN.power_mw)} МВт, {MAIN.hours} ч."],
        ["Строка 2 · простой", f"{IDLE.power_mw} МВт, {IDLE.hours} ч. Энергия {claim(IDLE)}."],
        ["Строка 3 · малая нагрузка",
         f"{LOW.power_mw} × 10{exponent} МВт, {LOW.hours} ч. Энергия {claim(LOW)}."],
        ["Выводы · абзац 1", f"Энергия в основном режиме составила {claim(MAIN)}."],
    ]


SOURCE_HASH = hashlib.sha256(
    json.dumps(original(), ensure_ascii=False, separators=(",", ":")).encode()
).hexdigest()


def calculate(row):
    """Входы заданы в МВт и ч. Выражения из текста не интерпретируются."""
    power = Decimal(row.power_mw).scaleb(row.exponent)
    energy = power * Decimal(row.hours)
    error = abs(Decimal(row.claimed) - energy)
    tolerance = max(ABS_TOL, REL_TOL * abs(energy))
    return {
        "source": row.ref,
        "power": number(power),
        "energy": number(energy),
        "number_ok": error <= tolerance,
        "unit_ok": row.unit == ENERGY,
        "error": number(error),
        "relative": number(error / abs(energy)) if energy else None,
        "tolerance": number(tolerance),
    }


def initial():
    return {
        "source_hash": SOURCE_HASH,
        "screen": "intro",
        "decision": "pending",
        "ambiguous": False,
        "round": 0,
        "results": {},
    }


DECISIONS = {
    "pending": "Ожидается",
    "request": "Нужны данные",
    "accept": "Принято",
    "reject": "Отклонено",
}


def actions(state):
    if state["screen"] == "intro":
        return [["start", "Проверить рукопись"]]
    if state["screen"] == "original":
        back = ["back", "Вернуться к замечанию"]
        return [["confirm_minus", "Подтвердить −1"], back] if state["ambiguous"] else [back]

    items = [["original", "Показать оригинал"], ["repeat", "Повторить расчёт"]]
    if state["decision"] in ("pending", "request"):
        items.extend([["accept", "Принять"], ["reject", "Отклонить"]])
        if state["decision"] == "pending":
            items.append(["request", "Запросить данные"])
    if not state["ambiguous"]:
        items.append(["ocr_fault", "Сбой распознавания"])
    return items


def apply(state, action):
    if action not in [key for key, _ in actions(state)]:
        raise ValueError("Недоступное действие")
    if state["source_hash"] != SOURCE_HASH:
        raise ValueError("Изменилась версия фрагмента")

    if action in ("start", "repeat", "ocr_fault", "confirm_minus"):
        if action in ("ocr_fault", "confirm_minus"):
            state["ambiguous"] = action == "ocr_fault"
        state["results"] = {
            row.ref: calculate(row)
            for row in ROWS
            if row != LOW or not state["ambiguous"]
        }
        state["round"] += 1
        state["screen"] = "finding"
    elif action == "original":
        state["screen"] = "original"
    elif action == "back":
        state["screen"] = "finding"
    else:
        state["decision"] = action


def formula(row, result):
    return f"{result['power']} МВт × {row.hours} ч = {result['energy']} {ENERGY}"


def view(state):
    source = original()
    result = {
        "heading": "Энергия за четыре часа",
        "summary": "Сверьте вывод статьи с таблицей. Все три режима работы вымышлены.",
        "stats": [["Версия", "v1"], ["Расчёты", "0 из 3"], ["Режим", "Закрытый"]],
        "facts": [source[1], source[-1], ["Метод", "E = P × t при постоянной мощности."]],
        "actions": actions(state),
        "evidence": [row.ref for row in ROWS] + ["r1-conclusion"],
    }
    if state["screen"] == "intro":
        return result

    if state["screen"] == "original":
        result["heading"] = "Оригинал · версия 1"
        result["summary"] = (
            "Сверьте показатель степени в строке 3. В оригинале виден минус."
            if state["ambiguous"] else "Строка 1 таблицы и первый абзац выводов относятся к одному режиму."
        )
        result["stats"] = [["Таблица", "1"], ["Строки", "3"], ["Версия", "v1"]]
        result["facts"] = source + [["SHA-256", state["source_hash"]]]
        return result

    checks = state["results"]
    main = checks[MAIN.ref]
    decision = state["decision"]
    proposed = f"{main['energy']} {ENERGY}"
    comparison = "Число совпало" if main["number_ok"] else "Расхождение превышает допуск"
    result["heading"] = "Ошибка в единице энергии" if not main["unit_ok"] else "Сверка энергии"
    result["summary"] = (
        f"При постоянной мощности получается {proposed}. "
        f"В выводе указано {claim(MAIN)} — это мощность."
    )
    result["stats"] = [
        ["Замечание", "R-001"],
        ["Расчёты", f"{len(checks)} из 3"],
        ["Решение", DECISIONS[decision]],
    ]
    facts = [
        ["Адрес · v1", "Выводы, абзац 1. Основание — таблица 1, строка 1."],
        ["Расчёт E = P × t", formula(MAIN, main)],
        ["Сравнение чисел", f"{comparison}. Разность {main['error']}, допуск {main['tolerance']}."],
        ["Влияние", "МВт обозначает мощность. Для расчёта энергии нужно учесть и время работы."],
        ["Предложение", f"Заменить «{claim(MAIN)}» на «{proposed}» при подтверждении постоянной мощности."],
        ["Что проверить", "Запросить профиль нагрузки. Установленная мощность не доказывает выработку."],
        ["Решение профессора", f"{DECISIONS[decision]}. Оригинал не изменён."],
        ["Простой · строка 2", formula(IDLE, checks[IDLE.ref]) + ". Относительное отклонение не определено."],
    ]
    if decision == "request":
        facts.insert(0, ["Запрос данных", "Нужен профиль нагрузки. Сообщение не отправлялось."])
    if state["ambiguous"]:
        facts.insert(0, ["Сверка · строка 3",
                         "Знак степени неясен. Расчёт приостановлен. Нажмите «Показать оригинал»."])
    else:
        facts.append(["Малая нагрузка · строка 3", formula(LOW, checks[LOW.ref])])
    facts.append(["Вычислитель v1",
                  f"Прогон {state['round']}. Допуск DEMO — большее из 0,005 и 0,1% от модуля пересчёта."])
    result["facts"] = facts
    return result


# Р-05. Immutable fixtures of a local registry, with no DOI resolver or document fetch.
class Metadata(NamedTuple):
    title: str
    author: str
    journal: str
    year: int


class Citation(NamedTuple):
    code: str
    doi: str
    expected: Metadata
    claim: str


CITATIONS = (
    Citation("R01", " DOI:10.0000/DEMO-WIND ",
             Metadata("Модель нагрева", "Группа А", "Учебные модели", 2030),
             "При нагреве потери снизились вдвое."),
    Citation("R02", "10.0000/demo-cells",
             Metadata("Ресурс ячеек", "Группа Б", "Учебные модели", 2030),
             "По данным таблицы доля исправных ячеек составила 87,4 %."),
)
CATALOG = {
    "10.0000/demo-wind": (
        Metadata("Модель ветра", "Группа В", "Учебные модели", 2029), None),
    "10.0000/demo-cells": (
        Metadata("Ресурс ячеек", "Группа Б", "Учебные модели", 2030),
        "Сопоставлены две серии ячеек после испытаний."),
}
FIELD_NAMES = ("название", "автор", "издание", "год")


def check_reference(citation, catalog):
    """Compare bibliographic fields. This registry never supplies table evidence."""
    doi = citation.doi.strip().casefold().removeprefix("doi:").strip()
    entry = catalog.get(doi) if catalog is not None else None
    metadata, abstract = entry or (None, None)
    differences = []
    support = "unchecked"
    if catalog is None:
        status, reason = "offline", "Каталог недоступен. Повторите сверку позже."
    elif metadata is None:
        status, reason = "missing", "В локальном каталоге нет записи для этого DOI."
    else:
        differences = [name for name, a, b in zip(FIELD_NAMES, citation.expected, metadata)
                       if a != b]
        if differences:
            status = "mismatch"
            reason = "Расходятся поля — " + ", ".join(differences) + "."
        elif abstract:
            status, support = "matched", "full_text_unavailable"
            reason = "Доступна только аннотация. Таблица недоступна, число не проверено."
        else:
            status, reason = "matched", "Есть только метаданные. Тезис не проверен."
    return dict(code=citation.code, doi=doi, claim=citation.claim,
                expected=citation.expected._asdict(), found=metadata._asdict() if metadata else None,
                bibliography=status, support=support, differences=differences, reason=reason,
                source="mock://catalog/" + doi, abstract=abstract,
                section="Аннотация" if abstract else None, page=None)


def check_sources(offline, checked_at):
    catalog = None if offline else CATALOG
    return [dict(check_reference(ref, catalog), checked_at=checked_at) for ref in CITATIONS]
