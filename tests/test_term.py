# SPDX-License-Identifier: MIT
"""Tests for the terminal fix that keeps progress lines rewriting in place."""

from __future__ import annotations

import io
import os
import pty
import signal
import termios
import unittest
from unittest import mock

from macosvm import term


class FakeStream:
    """Just enough of a stream for term._tty_devices: a fileno."""

    def __init__(self, fd: int) -> None:
        self._fd = fd

    def fileno(self) -> int:
        return self._fd


class SaneOflagTest(unittest.TestCase):
    def test_ocrnl_is_cleared_and_onlcr_opost_are_set(self) -> None:
        flags = termios.OCRNL | termios.XTABS
        result = term._sane_oflag(flags)
        self.assertFalse(result & termios.OCRNL)
        self.assertTrue(result & termios.ONLCR)
        self.assertTrue(result & termios.OPOST)

    def test_the_other_flags_survive(self) -> None:
        flags = termios.OCRNL | termios.XTABS | 0o10000
        result = term._sane_oflag(flags)
        mask = termios.OCRNL | termios.ONLCR | termios.OPOST
        self.assertEqual(result & ~mask, flags & ~mask)


@unittest.skipUnless(hasattr(signal, "pthread_sigmask"), "needs signal masks")
class TostopMaskTest(unittest.TestCase):
    def test_sigttoU_is_blocked_inside_and_the_mask_restored(self) -> None:
        before = signal.pthread_sigmask(signal.SIG_BLOCK, set())
        with term._ignore_tostop():
            during = signal.pthread_sigmask(signal.SIG_BLOCK, set())
            self.assertIn(signal.SIGTTOU, during)
        after = signal.pthread_sigmask(signal.SIG_BLOCK, set())
        self.assertEqual(after, before)

    def test_the_mask_is_restored_even_when_the_body_raises(self) -> None:
        before = signal.pthread_sigmask(signal.SIG_BLOCK, set())
        with self.assertRaises(RuntimeError), term._ignore_tostop():
            raise RuntimeError("boom")
        after = signal.pthread_sigmask(signal.SIG_BLOCK, set())
        self.assertEqual(after, before)


@unittest.skipUnless(hasattr(pty, "openpty"), "needs a unix pty")
class SaneTerminalTest(unittest.TestCase):
    def setUp(self) -> None:
        self.master, self.slave = pty.openpty()
        self.addCleanup(os.close, self.master)
        self.addCleanup(os.close, self.slave)
        # The terminal as the bug reports it: CR becomes LF, column stays.
        # sane_terminal restores the settings it found on entry, so the
        # "broken" state is the baseline the restore assertions compare to.
        original = termios.tcgetattr(self.slave)
        broken = list(original)
        broken[1] = (broken[1] | termios.OCRNL) & ~termios.ONLCR
        termios.tcsetattr(self.slave, termios.TCSANOW, broken)
        self.broken = termios.tcgetattr(self.slave)

    def test_the_stdout_terminal_is_fixed_even_when_stderr_is_a_file(self) -> None:
        streams = {
            "stdin": io.StringIO(),
            "stdout": FakeStream(self.slave),
            "stderr": io.StringIO(),
        }
        with mock.patch.multiple(term.sys, **streams), term.sane_terminal():
            during = termios.tcgetattr(self.slave)
            self.assertFalse(during[1] & termios.OCRNL)
            self.assertTrue(during[1] & termios.ONLCR)
            self.assertTrue(during[1] & termios.OPOST)
        self.assertEqual(termios.tcgetattr(self.slave), self.broken)

    def test_the_same_terminal_twice_is_restored_to_the_original(self) -> None:
        # stdin+stdout+stderr on one terminal must count as one device, or
        # the restore would leave the "fixed" settings behind.
        streams = {
            "stdin": FakeStream(self.slave),
            "stdout": FakeStream(self.slave),
            "stderr": io.StringIO(),
        }
        with mock.patch.multiple(term.sys, **streams), term.sane_terminal():
            pass
        self.assertEqual(termios.tcgetattr(self.slave), self.broken)

    def test_without_any_terminal_it_is_a_noop(self) -> None:
        streams = {"stdin": io.StringIO(), "stdout": io.StringIO(), "stderr": io.StringIO()}
        with mock.patch.multiple(term.sys, **streams), term.sane_terminal():
            pass


if __name__ == "__main__":
    unittest.main()
