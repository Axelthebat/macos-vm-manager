# SPDX-License-Identifier: MIT
"""Tests for running outside programs from the curses menu."""

from __future__ import annotations

import unittest
from unittest import mock

from macosvm import tui


class ShellModeTest(unittest.TestCase):
    def test_the_create_runs_with_the_curses_screen_suspended(self) -> None:
        events: list[str] = []
        screen = mock.Mock()
        screen.clearok.side_effect = lambda *_a, **_k: events.append("clearok")
        screen.refresh.side_effect = lambda *_a, **_k: events.append("refresh")
        with (
            mock.patch.object(tui.vms, "list_vms", return_value=[]),
            mock.patch.object(tui, "_ask", return_value="mac"),
            mock.patch.object(tui, "_choose", return_value="ventura"),
            mock.patch.object(
                tui.vms,
                "create",
                side_effect=lambda *_a, **_k: events.append("create"),
            ),
            mock.patch.object(tui.curses, "def_prog_mode", side_effect=lambda: events.append("defprog")),
            mock.patch.object(tui.curses, "endwin", side_effect=lambda: events.append("endwin")),
            mock.patch.object(tui.curses, "reset_prog_mode", side_effect=lambda: events.append("resetprog")),
        ):
            message = tui._act(screen, mock.Mock(), "create")
        self.assertEqual(
            events,
            ["defprog", "endwin", "create", "resetprog", "clearok", "refresh"],
        )
        self.assertEqual(message, "the VM mac is ready")

    def test_the_screen_comes_back_even_when_the_program_fails(self) -> None:
        events: list[str] = []
        screen = mock.Mock()
        screen.clearok.side_effect = lambda *_a, **_k: events.append("clearok")
        screen.refresh.side_effect = lambda *_a, **_k: events.append("refresh")

        def fail(*_a: object, **_k: object) -> None:
            events.append("create")
            raise RuntimeError("boom")

        with (
            mock.patch.object(tui.vms, "list_vms", return_value=[]),
            mock.patch.object(tui, "_ask", return_value="mac"),
            mock.patch.object(tui, "_choose", return_value="ventura"),
            mock.patch.object(tui.vms, "create", side_effect=fail),
            mock.patch.object(tui.curses, "def_prog_mode", side_effect=lambda: events.append("defprog")),
            mock.patch.object(tui.curses, "endwin", side_effect=lambda: events.append("endwin")),
            mock.patch.object(tui.curses, "reset_prog_mode", side_effect=lambda: events.append("resetprog")),
        ):
            with self.assertRaises(RuntimeError):
                tui._act(screen, mock.Mock(), "create")
        self.assertEqual(
            events,
            ["defprog", "endwin", "create", "resetprog", "clearok", "refresh"],
        )


if __name__ == "__main__":
    unittest.main()
