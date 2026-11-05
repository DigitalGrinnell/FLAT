import gc
import logging
import unittest
import weakref
from copy import deepcopy
from unittest.mock import Mock

import flet as ft

from font_size_control import FontSizeController


class FontSizeControllerTests(unittest.TestCase):
    def setUp(self):
        self.page = Mock(spec=ft.Page)
        self.page.theme = None
        self.page.dark_theme = None
        self.save = Mock()

    def controller(self, saved="100"):
        return FontSizeController(
            self.page,
            load_percent=lambda: saved,
            save_percent=self.save,
        )

    def click(self, controller, label):
        next(
            control for control in controller.controls.controls
            if isinstance(control, ft.ElevatedButton) and control.text == label
        ).on_click(None)

    def test_module_works_without_app_storage_or_logging_setup(self):
        fonts = self.controller("150")
        self.assertEqual(fonts.percent, 150)
        self.assertEqual(self.page.theme.text_theme.body_medium.size, 21)
        self.click(fonts, "A+")
        self.assertEqual(fonts.percent, 160)
        self.save.assert_called_once_with("160")
        self.page.update.assert_called_once()
        self.click(fonts, "Reset")
        self.assertEqual(fonts.percent, 100)

    def test_preserves_custom_light_and_dark_themes_without_mutating_sources(self):
        self.page.theme = ft.Theme(
            font_family="Example Font",
            color_scheme_seed=ft.Colors.GREEN,
            text_theme=ft.TextTheme(
                body_medium=ft.TextStyle(
                    size=20, color=ft.Colors.RED, weight=ft.FontWeight.BOLD,
                    height=1.6, letter_spacing=2, italic=True,
                )
            ),
        )
        self.page.dark_theme = ft.Theme(
            font_family="Dark Font",
            text_theme=ft.TextTheme(body_medium=ft.TextStyle(size=18)),
        )
        original_light = deepcopy(self.page.theme)
        original_dark = deepcopy(self.page.dark_theme)
        light_reference = self.page.theme
        dark_reference = self.page.dark_theme
        fonts = self.controller("200")
        style = self.page.theme.text_theme.body_medium
        self.assertEqual(style.size, 40)
        self.assertEqual(style.letter_spacing, 4)
        self.assertEqual(style.color, ft.Colors.RED)
        self.assertEqual(style.weight, ft.FontWeight.BOLD)
        self.assertEqual(style.height, 1.6)
        self.assertTrue(style.italic)
        self.assertEqual(self.page.theme.font_family, "Example Font")
        self.assertEqual(self.page.theme.color_scheme_seed, ft.Colors.GREEN)
        self.assertEqual(self.page.dark_theme.font_family, "Dark Font")
        self.assertEqual(self.page.dark_theme.text_theme.body_medium.size, 36)
        self.assertEqual(light_reference, original_light)
        self.assertEqual(dark_reference, original_dark)
        self.click(fonts, "Reset")
        self.assertEqual(self.page.theme.text_theme.body_medium.size, 20)
        self.assertEqual(self.page.theme.text_theme.body_medium.letter_spacing, 2)
        self.assertEqual(self.page.dark_theme.text_theme.body_medium.size, 18)

    def test_explicit_text_registration_is_idempotent_and_does_not_retain_dialogs(self):
        fonts = self.controller("150")
        text = ft.Text("Existing heading", size=24)
        self.assertIs(fonts.register_text(text), text)
        self.assertEqual(text.size, 36)
        fonts.register_text(text)
        self.assertEqual(text.size, 36)
        created = fonts.sized_text("New heading", size=18, selectable=True)
        self.assertEqual(created.size, 27)
        self.assertTrue(created.selectable)
        self.click(fonts, "A+")
        self.assertAlmostEqual(text.size, 38.4)
        self.assertAlmostEqual(created.size, 28.8)
        reference = weakref.ref(created)
        del created
        gc.collect()
        self.assertIsNone(reference())
        with self.assertRaisesRegex(ValueError, "explicit Text.size"):
            fonts.register_text(ft.Text("Themed text"))

    def test_invalid_values_and_no_op_at_limit(self):
        for value in ("bad", None, True, 100.5, "74", "201"):
            with self.subTest(value=value):
                with self.assertLogs(
                    logging.getLogger("font_size_control"), level="WARNING"
                ):
                    fonts = self.controller(value)
                self.assertEqual(fonts.percent, 100)
        fonts = self.controller("200")
        self.click(fonts, "A+")
        self.save.assert_not_called()
        self.page.update.assert_not_called()

    def test_storage_errors_are_not_silently_discarded(self):
        fonts = self.controller()
        self.save.side_effect = OSError("Cannot save preference")
        with self.assertRaisesRegex(OSError, "Cannot save preference"):
            self.click(fonts, "A+")
        self.assertEqual(fonts.percent, 100)
        self.assertEqual(self.page.theme.text_theme.body_medium.size, 14)
        self.page.update.assert_not_called()


if __name__ == "__main__":
    unittest.main()
