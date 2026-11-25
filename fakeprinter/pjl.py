from __future__ import annotations

# The incremental classifier for the bytes a client sends to the
# Fake_Printer (design.md, "fakeprinter/pjl.py: classifying the incoming
# stream").
#
# The server feeds every received chunk to StreamClassifier.feed. While the
# connection is query-only, feed returns the INFO_Query keys that became
# complete, in order. The first data that is not a query-only token ends
# query-only mode for the rest of the connection. This module does no I/O.

import re

UEL = b"\x1b%-12345X"
QUERIES = ("INFO ID", "INFO STATUS", "INFO PAGECOUNT")   # canonical keys

# A line longer than this, counted without its LF, cannot be a token.
LINE_LIMIT = 256

# Complete lines, each including its final LF. Letters in "@PJL", "INFO" and
# the query word match without regard to case.
_BLANK_LINE = re.compile(rb"[ \t\r]*\n")
_PJL_LINE = re.compile(rb"@PJL[ \t]*\r?\n", re.IGNORECASE)
_QUERY_LINE = re.compile(
    rb"@PJL[ \t]+INFO[ \t]+(ID|STATUS|PAGECOUNT)[ \t]*\r?\n", re.IGNORECASE)

# The first byte of every token: "@" for a @PJL line or an INFO_Query line,
# ESC for a UEL, space, tab, CR or LF for a blank line.
_TOKEN_START = b"@\x1b \t\r\n"
_PJL_PREFIX = b"@PJL"


class StreamClassifier:
    """Classify one connection's incoming bytes, chunk by chunk."""

    def __init__(self) -> None:
        self._received = bytearray()
        self._line = bytearray()      # the token that is not complete yet
        self._query_only = True

    @property
    def query_only(self) -> bool:
        """True while every byte so far is, or can still become, a token."""
        return self._query_only

    @property
    def received(self) -> bytes:
        """Every byte fed so far, unchanged."""
        return bytes(self._received)

    def feed(self, data: bytes) -> list[str]:
        """Take the next chunk. Return the INFO_Query keys it completed, in order.

        Once query-only mode has ended, the bytes are only appended to
        ``received`` and no keys are returned.
        """
        self._received += data
        keys: list[str] = []
        if not self._query_only:
            return keys
        for value in data:
            self._line.append(value)
            if not self._step(keys):
                self._query_only = False
                self._line.clear()
                break
        return keys

    def finish(self) -> None:
        """Called once when the peer has closed the connection.

        An unterminated last line that would be framing or an INFO_Query if
        an LF followed keeps the connection query-only. It gets no reply,
        because the peer has closed. Any other unterminated last line ends
        query-only mode.
        """
        if self._query_only and self._line:
            line = bytes(self._line) + b"\n"
            if not (_BLANK_LINE.fullmatch(line) or _PJL_LINE.fullmatch(line)
                    or _QUERY_LINE.fullmatch(line)):
                self._query_only = False
        self._line.clear()

    def _step(self, keys: list[str]) -> bool:
        """Look at the token after one more byte. False ends query-only mode."""
        line = self._line
        if line[0] not in _TOKEN_START:
            return False
        if line[0] == UEL[0]:
            # A UEL is matched exactly and needs no LF.
            if line != UEL[:len(line)]:
                return False
            if len(line) == len(UEL):
                line.clear()
            return True
        if line[-1] != ord("\n"):
            # Not complete yet. End early only when it cannot become a token.
            if len(line) >= LINE_LIMIT:
                return False
            if line[0] == ord("@"):
                prefix = bytes(line[:len(_PJL_PREFIX)]).upper()
                if prefix != _PJL_PREFIX[:len(prefix)]:
                    return False
            return True
        complete = bytes(line)
        line.clear()
        match = _QUERY_LINE.fullmatch(complete)
        if match:
            keys.append("INFO " + match.group(1).decode("ascii").upper())
            return True
        return bool(_BLANK_LINE.fullmatch(complete) or _PJL_LINE.fullmatch(complete))
