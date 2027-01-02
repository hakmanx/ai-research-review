"""R06 in a disposable loopback installation. Only the built-in fixture is used."""
import tempfile
from pathlib import Path

from playwright.sync_api import expect
from browser_sources import local_browser, service


def exercise(root, screenshot=None):
    with local_browser(root) as (url, page, click):
        facts = page.locator("#facts")
        with service(root):
            page.goto(url)
            click("Закрытая проверка DOCX")
            expect(page.locator("#ai")).to_be_hidden()
            expect(page.locator('[data-tab="sources"]')).to_be_hidden()
            expect(page.locator("#status")).to_contain_text("ИИ и поиск отключены")
            expect(facts).to_contain_text("Автор А · Сверить мощность.")
            expect(facts).to_contain_text("Автор Б · Уточнить интервал.")
            original = facts.inner_text()
            click("Добавить комментарий на копии")
            expect(facts).to_contain_text("DEMO · Проверить постоянство нагрузки.")
            expect(facts).to_contain_text("Удаление 11")
            expect(facts).to_contain_text("Вставка 12")
            if screenshot:
                page.locator("#work").screenshot(path=screenshot)
        with service(root):
            page.set_viewport_size({"width": 360, "height": 780})
            page.goto(url)
            expect(facts).to_contain_text("К3 · абзац 2")
            expect(page.locator("#ai")).to_be_hidden()
            click("Сверить с оригиналом")
            assert facts.inner_text() == original
            click("Показать копию")
            expect(facts).to_contain_text("К3 · абзац 2")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            click("Журнал")
            expect(page.locator("#events")).to_contain_text("R06 · DOCX v1 · без ИИ и поиска")
    print("R06 PASS 1180 / 360")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
