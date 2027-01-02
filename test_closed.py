"""R06 · synthetic DOCX history and closed-mode HTTP boundary."""
import socket
import unittest
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import closed_review as doc
import test_http
from engine import ROUTE


class Closed(unittest.TestCase):
    setUp = test_http.HTTP.setUp
    launch = test_http.HTTP.launch
    stop = test_http.HTTP.stop
    login = test_http.HTTP.login
    call = test_http.HTTP.call
    step = test_http.HTTP.step

    def test_R06_original_and_history(self):
        before = doc.document(False)
        annotated = doc.document(True)
        self.assertEqual(before, doc.document(False))
        self.assertNotEqual(before, annotated)
        with ZipFile(BytesIO(before)) as old, ZipFile(BytesIO(annotated)) as new:
            self.assertEqual(old.namelist(), new.namelist())
            for path in old.namelist():
                part = new.read(path)
                if path == doc.MAIN:
                    part = part.replace(b'<w:r><w:commentReference w:id="3"/></w:r>', b'')
                elif path == doc.COMMENTS:
                    part = part[:part.index(b'<w:comment w:id="3"')] + b'</w:comments>'
                self.assertEqual(part, old.read(path))
        facts = dict(doc.inspect(True))
        self.assertEqual(facts["Удаление 11"], "Автор А · 2")
        self.assertEqual(facts["Вставка 12"], "Автор Б · 2,5")
        self.assertEqual(facts["К1 · абзац 1"], "Автор А · Сверить мощность.")
        self.assertEqual(facts["К2 · абзац 2"], "Автор Б · Уточнить интервал.")
        self.assertIn("DEMO", facts["К3 · абзац 2"])

    def test_closed_http_no_adapter_or_remote_connection(self):
        connect = socket.socket.connect
        addresses = []

        def local(sock, addr):
            addresses.append(addr)
            self.assertEqual(addr, ("127.0.0.1", self.server.server_port))
            return connect(sock, addr)

        rev = self.call()["rev"]
        with patch("socket.socket.connect", local), patch("engine.suggestion") as model, \
                patch("domain.check_sources") as search:
            opened = self.step("open_closed", rev)
            self.assertIsNone(opened["ai"]["adapter"])
            self.assertEqual(opened["ai"]["attempts"], 0)
            self.call(data={"action": "annotate_copy", "text": "override"}, status=422)
            for action in ("ai_mock", "ai_offline", "start", "check_sources", "compare_editions", "show_copy"):
                self.step(action, status=422)
            result = self.step("annotate_copy")
            self.assertEqual(self.call(ROUTE + "/outbox")["events"], [])
            self.assertNotIn("Сверить мощность", str(result["audit"]))
            self.assertNotIn("Проверить постоянство", str(result["audit"]))
            self.assertEqual(self.call(ROUTE + "/export")["result"]["facts"], result["view"]["facts"])
            self.assertTrue(addresses)
            model.assert_not_called()
            search.assert_not_called()

    def test_version_mismatch_withholds_text_and_blocks_copy(self):
        self.step("open_closed")
        with patch.object(doc, "ORIGINAL", b"unexpected version"):
            view = self.call()["view"]
            self.assertFalse(view["actions"] or view["facts"])
            self.step("annotate_copy", status=422)
            self.assertFalse(self.call(ROUTE + "/export")["result"]["facts"])

    def test_closed_restart_and_replay(self):
        source = self.step("open_closed")
        copy = self.step("annotate_copy", source["rev"], "local-copy")
        self.stop()
        self.launch()
        self.login()
        self.assertEqual(self.call()["ai"]["mode"], "closed")
        self.assertEqual(self.call()["view"], copy["view"])
        self.assertEqual(self.step("annotate_copy", source["rev"], "local-copy"), copy)
        self.step("annotate_copy", status=422)
        self.assertEqual(self.step("show_original")["view"]["facts"], source["view"]["facts"])
        self.assertEqual(self.step("show_copy")["view"], copy["view"])
        self.assertEqual(self.step("reset")["ai"]["mode"], "mock")
