"""R01/R02 on a disposable local installation."""
from contextlib import contextmanager
from pathlib import Path
import json
import shutil
import socket
import subprocess
import tempfile

from playwright.sync_api import expect, sync_playwright

BASE = Path(__file__).resolve().parent


def make(root, *args):
    subprocess.run(["make", "-s", *args], cwd=root, check=True, timeout=20)


@contextmanager
def service(root):
    make(root, "demo")
    try:
        yield
    finally:
        make(root, "stop-demo")


@contextmanager
def local_browser(root):
    for path in ("module.json", "run.py", "engine.py", "retention.py", "outbox.py", "domain.py", "closed_review.py", "Makefile"):
        shutil.copyfile(BASE / path, root / path)
    shutil.copytree(BASE / "web", root / "web")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    meta = json.loads((root / "module.json").read_text())
    meta["port"] = port
    (root / "module.json").write_text(json.dumps(meta))
    url = f"http://127.0.0.1:{port}/"
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
        page = browser.new_page(viewport={"width": 1180, "height": 900})
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: errors.append(str(error)))

        def restrict(route):
            if route.request.url.startswith(url):
                return route.continue_()
            errors.append("external request")
            route.abort()

        page.route("**/*", restrict)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()
            expect(page.locator("#waiting")).to_be_hidden()
            expect(page.locator("#warning")).to_be_hidden()

        yield url, page, click
        assert not errors, errors
        print("Chromium", browser.version)
        browser.close()


def exercise(root, screenshot=None):
    with local_browser(root) as (url, page, click):
        def check():
            first = page.locator('[data-case="R01"]')
            second = page.locator('[data-case="R02"]')
            expect(first).to_contain_text("Есть расхождение")
            expect(first).to_contain_text("Поддержка тезиса · Не проверено")
            expect(first).to_contain_text("название, автор, год")
            expect(second).to_contain_text("Подтверждена в DEMO")
            expect(second).to_contain_text("Полный текст недоступен")
            expect(second).to_contain_text("число не проверено")
            expect(second.locator("h2")).to_contain_text("87,4")
            expect(second.locator("dl")).not_to_contain_text("87,4")
            expect(second.locator("dd").last).to_have_text("Не установлена")

        with service(root):
            page.goto(url)
            click("Источники")
            click("Сверить ссылки")
            check()
            if screenshot:
                page.locator("#sources").screenshot(path=screenshot)
            click("Имитировать сбой каталога")
            expect(page.locator("#references .caution")).to_have_count(2)
            expect(page.locator("#references")).to_contain_text("Сервис недоступен")
            expect(page.locator("#references")).not_to_contain_text("Подтверждена")
            click("Сверить ссылки")
            check()
            click("Журнал")
            expect(page.locator("#events")).to_contain_text("R01 — Расходятся поля")
            expect(page.locator("#events")).to_contain_text("число не проверено")
        with service(root):
            page.set_viewport_size({"width": 360, "height": 780})
            page.goto(url)
            click("Источники")
            check()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("R01 R02 PASS 1180 / 360")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp))
