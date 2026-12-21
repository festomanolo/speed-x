"""DeskDive integration: phrases, click targeting and the confirmation gate (no real input)."""

import unittest
from unittest import mock

from speed_x.core import meta
from speed_x.tools import desktop


def plan(text):
    found = meta.match(text)
    return found[0] if found else None


class PhraseTests(unittest.TestCase):
    def test_click_variants(self):
        d = plan("Hey Speed X, double click on the second Downloads folder.")
        self.assertEqual((d.domain, d.action), ("desktop", "click"))
        self.assertEqual(d.params, {"nth": 2, "query": "Downloads folder", "count": 2})
        self.assertEqual(plan("bofya Reload").params["query"], "Reload")

    def test_risky_click_needs_confirmation(self):
        self.assertTrue(plan("click delete").requires_confirmation)
        self.assertFalse(plan("click reload").requires_confirmation)

    def test_keys_type_scroll(self):
        self.assertEqual(plan("press command shift t").params["chord"], ["cmd", "shift", "t"])
        self.assertEqual(plan("type Hello World").params["text"], "Hello World")
        self.assertEqual(plan("scroll down a lot").params["delta"], 15)

    def test_music_phrases_are_left_alone(self):
        for text in ("press play", "hit pause", "play music"):
            self.assertIsNone(plan(text), text)


class ClickTests(unittest.TestCase):
    def run_click(self, hits, **params):
        with mock.patch.object(desktop, "find_on_screen", return_value=hits), mock.patch.object(
            desktop, "deskdive"
        ) as engine, mock.patch.object(desktop, "BIN_OCR") as ocr:
            ocr.exists.return_value = True
            engine.act.return_value = "executed"
            return desktop.DesktopTool().execute("click", params), engine

    def test_clicks_the_hit(self):
        result, engine = self.run_click([{"line": "Reload", "x": 0.25, "y": 0.5}], query="reload")
        self.assertTrue(result.success)
        self.assertEqual(
            engine.act.call_args[0][0]["click"]["target"], {"point": {"x": 0.25, "y": 0.5}}
        )

    def test_ambiguous_or_hidden_risk_does_not_click(self):
        two = [{"line": "Open", "x": 0.1, "y": 0.1}, {"line": "Open", "x": 0.2, "y": 0.2}]
        for hits, query in ((two, "open"), ([{"line": "Delete All", "x": 0.1, "y": 0.1}], "all")):
            result, engine = self.run_click(hits, query=query)
            self.assertFalse(result.success)
            engine.act.assert_not_called()

    def test_risky_keys_skip_deskdive_review_but_ask_first(self):
        self.assertTrue(plan("press enter").requires_confirmation)
        self.assertTrue(plan("press command q").requires_confirmation)
        self.assertFalse(plan("press tab").requires_confirmation)
        with mock.patch.object(desktop, "deskdive") as engine, mock.patch.object(
            desktop.DesktopTool, "_run_applescript"
        ) as script, mock.patch.object(desktop.context_engine, "front_app_hint", None):
            desktop.DesktopTool().execute("key", {"chord": ["cmd", "q"]})
        engine.act.assert_not_called()
        self.assertIn('keystroke "q" using {command down}', script.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
