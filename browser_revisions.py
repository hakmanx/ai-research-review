"""R05 through a disposable installation with two actual make demo launches."""
import tempfile
from pathlib import Path

from playwright.sync_api import expect
from browser_sources import local_browser, service


def exercise(root, screenshot=None):
    with local_browser(root) as (url, page, click):
        cards = page.locator("#comparison article")

        def verify():
            expect(cards).to_have_count(3)
            expect(cards.locator("h2 span")).to_have_text(["Исправлено", "Осталось", "Частично"])
            expect(cards.nth(0)).to_contain_text("Решение профессора · Принято")
            expect(cards.nth(1)).to_contain_text("Решение профессора · Принято")
            expect(cards.nth(1)).to_contain_text("v2 · Выводы, абзац 4")
            expect(cards.nth(2)).to_contain_text("0,8 МВт·ч")
            expect(cards.nth(2)).to_contain_text("Ожидается")

        with service(root):
            page.goto(url)
            click("Проверить рукопись")
            click("Принять")
            click("Редакции")
            click("Сравнить редакции")
            click("Принять R-002")
            verify()
            if screenshot:
                page.locator("#revisions").screenshot(path=screenshot)
        with service(root):
            page.set_viewport_size({"width": 360, "height": 780})
            page.goto(url)
            click("Редакции")
            verify()
            click("Сравнить редакции")
            verify()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            click("Журнал")
            expect(page.locator("#events")).to_contain_text("Принято R-002")
            click("Сценарий")
            click("Показать оригинал")
            expect(page.locator("#facts")).to_contain_text("составила 10 МВт.")
    print("R05 PASS 1180 / 360")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
