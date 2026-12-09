# SPDX-License-Identifier: MIT
"""The terminal, put in a state where a progress line can be rewritten.

Some terminals are set to turn a carriage return into a line feed without
sending the cursor back to the first column. The upstream's progress line
is written as a carriage return, an erase and the new text, so that it
rewrites itself in place; with that setting, every update lands on the next
line and the text marches to the right, one update after the other.

The setting is changed for as long as the tool runs, and put back after.

Every terminal behind the standard streams gets the fix, not just stderr's:
a child may draw its progress on stdout while stderr goes to a file, and
the streams may be different terminals entirely. Termios settings belong
to the device, so each distinct device is fixed once and restored once.
"""

from __future__ import annotations

import contextlib
import os
import signal
import sys
import termios
from collections.abc import Iterator


def _sane_oflag(oflag: int) -> int:
    # OCRNL turns a carriage return into a line feed, and the column stays
    # where it was. ONLCR is the usual: a line feed also goes back to the
    # first column.
    return (oflag & ~termios.OCRNL) | termios.ONLCR | termios.OPOST


def _is_terminal(fd: int) -> bool:
    try:
        return os.isatty(fd)
    except OSError:
        return False


@contextlib.contextmanager
def _ignore_tostop() -> Iterator[None]:
    """Block SIGTTOU while the terminal settings change.

    Setting the attributes of a background job's controlling terminal stops
    the whole process with SIGTTOU before the call returns, so suppressing
    the error changes nothing. Blocking the signal for the duration of the
    change is what POSIX provides for exactly this. Outside the main thread
    there is no mask to set, and the change is attempted unprotected.
    """
    try:
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTTOU})
    except (AttributeError, OSError, ValueError):
        yield
        return
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def _tty_devices() -> list[tuple[int, list]]:
    """Each distinct terminal behind the standard streams, with its settings."""
    devices: list[tuple[int, list]] = []
    seen: set[tuple[int, int]] = set()
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            fd = stream.fileno()
            stat = os.fstat(fd)
        except (AttributeError, OSError, ValueError):
            continue
        if not _is_terminal(fd):
            continue
        key = (stat.st_dev, stat.st_ino)
        if key in seen:
            continue
        seen.add(key)
        try:
            saved = termios.tcgetattr(fd)
        except termios.error:
            continue
        devices.append((fd, saved))
    return devices


@contextlib.contextmanager
def sane_terminal() -> Iterator[None]:
    """Let the programs that draw a progress line rewrite it in place."""
    devices = _tty_devices()
    with _ignore_tostop():
        for fd, saved in devices:
            attributes = list(saved)
            attributes[1] = _sane_oflag(attributes[1])
            with contextlib.suppress(termios.error, OSError):
                termios.tcsetattr(fd, termios.TCSANOW, attributes)

    try:
        yield
    finally:
        with _ignore_tostop():
            for fd, saved in reversed(devices):
                with contextlib.suppress(termios.error, OSError):
                    termios.tcsetattr(fd, termios.TCSANOW, saved)
