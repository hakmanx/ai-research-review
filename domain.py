"""Локальная проверка одного синтетического фрагмента, G1.01, Р-04а."""

import hashlib
import json
import re
from decimal import Decimal
from typing import NamedTuple

import closed_review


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
    if "closed" in state:
        if state.get("doc_hash") != hashlib.sha256(closed_review.ORIGINAL).hexdigest():
            return []
        if state["closed"] == "original":
            return [["annotate_copy", "Добавить комментарий на копии"]]
        if state["closed"] == "copy":
            return [["show_original", "Сверить с оригиналом"]]
        return [["show_copy", "Показать копию"]]
    if state["screen"] == "intro":
        return [["start", "Проверить рукопись"], ["open_closed", "Закрытая проверка DOCX"]]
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

    if action == "open_closed":
        state["closed"] = "original"
        state["doc_hash"] = closed_review.ORIGINAL_HASH
    elif "closed" in state:
        state["closed"] = "compared" if action == "show_original" else "copy"
    elif action in ("start", "repeat", "ocr_fault", "confirm_minus"):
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
    if "closed" in state:
        if not actions(state):
            return dict(heading="Исходная версия DOCX изменилась", summary="Начните проверку заново.",
                        stats=[["Режим", "Закрытый"]], actions=[], facts=[], evidence=["docx-v1"])
        copy = state["closed"] == "copy"
        facts = closed_review.inspect(copy)
        return {
            "heading": "Копия с пометкой" if copy else "Оригинал DOCX · v1",
            "summary": "Текст показан с учётом вставки и удаления. Прежние правки не приняты и не отклонены.",
            "stats": [["Режим", "Закрытый"], ["Комментарии", "3" if copy else "2"], ["Правки", "2"]],
            "facts": facts, "actions": actions(state),
            "evidence": ["docx-v1", "K1", "K2"] + (["K3"] if copy else []),
        }
    source = original()
    result = {
        "heading": "Энергия за четыре часа",
        "summary": "Сверьте вывод статьи с таблицей. Все три режима работы вымышлены.",
        "stats": [["Версия", "v1"], ["Расчёты", "0 из 3"], ["Режим", "Локальный"]],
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


# Р-06. The two excerpts share the same synthetic table. Only v1 has finding IDs.
class Finding(NamedTuple):
    key: str
    paragraph: int
    subject: str
    row: Row


FINDINGS = (
    Finding("R-001", 1, "Энергия в основном режиме составила", MAIN),
    Finding("R-002", 2, "При простое энергия составила", IDLE),
    Finding("R-003", 3, "При малой нагрузке энергия составила", LOW),
)
FIRST = (
    original()[-1][1],
    "При простое энергия составила 1 МВт·ч.",
    "При малой нагрузке энергия составила 8 МВт.",
    "Период наблюдения одинаков для всех режимов.",
)
SECOND = (
    "Энергия в основном режиме составила 10 МВт·ч.",
    FIRST[3],
    "При малой нагрузке энергия составила 0,8 МВт.",
    FIRST[1],
)


def check_passage(finding, text):
    match = re.fullmatch(re.escape(finding.subject) + r" (\d+(?:[,.]\d+)?) (МВт(?:·ч)?)\.", text)
    if not match:
        return None
    value, unit = match.groups()
    row = finding.row._replace(claimed=value.replace(",", "."), unit=unit)
    result = calculate(row)
    errors = []
    if not result["number_ok"]:
        errors.append("число")
    if not result["unit_ok"]:
        errors.append("единица")
    return errors


def compare_editions(paragraphs=SECOND):
    results = []
    for finding in FINDINGS:
        old = FIRST[finding.paragraph - 1]
        old_errors = check_passage(finding, old)
        matches = [(i, text) for i, text in enumerate(paragraphs, 1)
                   if text.startswith(finding.subject + " ")]
        item = dict(id=finding.key, before=old, old_paragraph=finding.paragraph,
                    after=None, new_paragraph=None, status="unmatched",
                    evidence=finding.row.ref, calculation=formula(finding.row, calculate(finding.row)),
                    reason="Нет однозначного соответствия в разделе «Выводы».")
        results.append(item)
        if len(matches) != 1:
            continue
        index, text = matches[0]
        errors = check_passage(finding, text)
        if errors is None:
            item["reason"] = "Формат значения требует ручной сверки."
            continue
        item.update(new_paragraph=index, after=text)
        if not errors:
            item.update(status="fixed", reason="Число и единица совпадают с расчётом.")
        elif set(errors) < set(old_errors):
            item.update(status="partial", reason="Осталось исправить — " + ", ".join(errors) + ".")
        else:
            note = "Текст перенесён без правки. " if old == text and index != finding.paragraph else ""
            item.update(status="remains", reason=note + "Расхождение — " + ", ".join(errors) + ".")
    return results


def revision_view(state):
    decisions = state.get("review_decisions", {})
    return [dict(item, decision=DECISIONS[state["decision"] if item["id"] == "R-001"
                                         else decisions.get(item["id"], "pending")])
            for item in state.get("comparison", [])]
