import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import flet as ft

import app


class FontScalingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        for name, value in {
            "PERSISTENCE_FILE": self.folder / "persistent.json",
            "ENCRYPTION_KEY_FILE": self.folder / "encryption_key",
            "DATA_DIR": self.folder,
        }.items():
            patcher = patch.object(app, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def start_page(self):
        page = Mock(spec=ft.Page)
        page.window = SimpleNamespace()
        page.overlay = []
        page.controls = []
        page.theme = None
        page.dark_theme = None
        page.add.side_effect = lambda *controls: page.controls.extend(controls)
        app.main(page)
        return page

    def walk(self, controls):
        for control in controls:
            yield control
            yield from self.walk(control._get_children())

    def find(self, page, kind, **attributes):
        return next(
            control
            for control in self.walk(page.controls + page.overlay)
            if isinstance(control, kind)
            and all(getattr(control, key) == value for key, value in attributes.items())
        )

    def click(self, page, text):
        kind = ft.ElevatedButton if text in ("A-", "A+", "Reset") else ft.TextButton
        self.find(page, kind, text=text).on_click(None)

    def execute(self, page, function):
        dropdown = self.find(page, ft.Dropdown)
        dropdown.value = function
        dropdown.on_change(SimpleNamespace(control=dropdown))

    def test_scaling_reset_and_persistence(self):
        page = self.start_page()
        title = self.find(
            page, ft.Text, value="FLAT — Flet Layout Application Template"
        )
        self.assertEqual(title.size, 24)
        self.click(page, "A+")
        self.assertAlmostEqual(title.size, 26.4)
        for theme in (page.theme, page.dark_theme):
            self.assertAlmostEqual(theme.text_theme.body_medium.size, 15.4)
            self.assertAlmostEqual(theme.text_theme.label_large.size, 15.4)
            self.assertEqual(theme.text_theme.label_large.weight, ft.FontWeight.W_500)
            self.assertEqual(theme.text_theme.body_medium.color, ft.Colors.ON_SURFACE)
            self.assertEqual(theme.text_theme.body_medium.height, 1.43)
        self.find(page, ft.Text, value="110%")
        self.assertEqual(app.PersistentStorage().get_ui_state("font_scale_percent"), "110")

        restarted = self.start_page()
        self.find(restarted, ft.Text, value="110%")
        self.assertAlmostEqual(restarted.theme.text_theme.body_medium.size, 15.4)
        self.click(restarted, "Reset")
        self.assertEqual(restarted.theme.text_theme.body_medium.size, 14)
        self.find(restarted, ft.Text, value="100%")
        self.assertEqual(app.PersistentStorage().get_ui_state("font_scale_percent"), "100")

    def test_limits_and_no_cumulative_rounding(self):
        page = self.start_page()
        for _ in range(20):
            self.click(page, "A-")
        self.find(page, ft.Text, value="75%")
        self.assertTrue(self.find(page, ft.ElevatedButton, text="A-").disabled)
        self.assertFalse(self.find(page, ft.ElevatedButton, text="A+").disabled)
        self.assertEqual(page.theme.text_theme.body_medium.size, 10.5)
        for _ in range(20):
            self.click(page, "A+")
        self.find(page, ft.Text, value="200%")
        self.assertTrue(self.find(page, ft.ElevatedButton, text="A+").disabled)
        self.assertFalse(self.find(page, ft.ElevatedButton, text="A-").disabled)
        self.assertEqual(page.theme.text_theme.body_medium.size, 28)
        self.click(page, "Reset")
        for _ in range(20):
            self.click(page, "A+")
            self.click(page, "A-")
        self.assertEqual(page.theme.text_theme.body_medium.size, 14)

    def test_invalid_saved_sizes_log_warning(self):
        for value in ("not a number", None, "74", "201"):
            with self.subTest(value=value):
                app.PersistentStorage().set_ui_state("font_scale_percent", value)
                with self.assertLogs(app.logger, level="WARNING") as logs:
                    page = self.start_page()
                self.assertIn("Invalid saved font size", logs.output[0])
                self.find(page, ft.Text, value="100%")
                self.assertEqual(page.theme.text_theme.body_medium.size, 14)

    def test_dialogs_help_and_other_state_survive_scaling(self):
        storage = app.PersistentStorage()
        storage.set_ui_state("last_input_dir", str(self.folder))
        storage.set_ui_state("last_output_dir", str(self.folder))
        page = self.start_page()
        self.click(page, "A+")
        self.execute(page, "function_0_app_settings")
        settings_text = self.find(
            page, ft.Text,
            value="Edit app settings and save them to the working directory.",
        )
        self.assertAlmostEqual(settings_text.size, 14.3)
        self.click(page, "A+")
        self.assertAlmostEqual(settings_text.size, 15.6)
        self.click(page, "Cancel")

        for function in (
            "function_1_list_files",
            "function_2_count_files",
            "function_3_system_info",
        ):
            self.execute(page, function)
            dialog = page.overlay[-1]
            self.assertTrue(dialog.open)
            self.assertEqual(dialog.content.content.scroll, ft.ScrollMode.AUTO)
            dialog.actions[0].on_click(None)
            self.assertFalse(dialog.open)

        self.find(page, ft.Checkbox, label="Help Mode").value = True
        self.execute(page, "function_3_system_info")
        self.assertTrue(page.overlay[-1].open)
        self.find(page, ft.Markdown)
        saved = json.loads(app.PERSISTENCE_FILE.read_text())
        self.assertEqual(saved["ui_state"]["last_input_dir"], str(self.folder))
        self.assertEqual(saved["ui_state"]["last_output_dir"], str(self.folder))
        self.assertEqual(saved["ui_state"]["font_scale_percent"], "120")
        self.assertEqual(saved["function_usage"]["Function 0"]["count"], 1)


if __name__ == "__main__":
    unittest.main()
