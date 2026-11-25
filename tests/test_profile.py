from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

from fakeprinter.profile import (
    Failure,
    IppAttempt,
    Profile,
    ProfileError,
    bytes_to_lines,
    from_json,
    load,
    profile_file_name,
    save,
    to_json,
)

# Every byte value except the ASCII digits 0x30 to 0x39.
_NON_DIGIT_BYTES = st.binary().map(
    lambda data: bytes(b for b in data if not 0x30 <= b <= 0x39)
)
_DIGIT_RUNS = st.text(alphabet="0123456789", min_size=1).map(
    lambda text: text.encode("ascii")
)
# A PAGECOUNT reply split into (prefix, digit run, suffix), or None for no reply.
_PAGECOUNT_PARTS = st.none() | st.tuples(_NON_DIGIT_BYTES, _DIGIT_RUNS, _NON_DIGIT_BYTES)


def _profile_with_pagecount(pagecount: bytes | None) -> Profile:
    return Profile(
        model=None,
        captured="2000-01-01",
        failures=[],
        ipp_version=None,
        ipp_path=None,
        ipp_layout_recognised=None,
        ipp_attempts=[],
        ipp_output=None,
        pjl_id=None,
        pjl_status=[],
        pjl_pagecount=pagecount,
    )


class PagecountReplyPropertyTest(unittest.TestCase):
    # Feature: fake-printer, Property 6: The page counter rises by exactly the number of stored jobs
    # Pure part only. The server part is in tests/test_server.py.
    # Validates: Requirements 5.3
    @settings(max_examples=200, deadline=None)
    @given(parts=_PAGECOUNT_PARTS, jobs=st.integers(min_value=0, max_value=10**30))
    @example(parts=None, jobs=0)
    def test_counter_rises_by_jobs_and_nothing_else_changes(self, parts, jobs):
        if parts is None:
            self.assertIsNone(_profile_with_pagecount(None).pagecount_reply(jobs))
            return

        prefix, old, suffix = parts
        reply = _profile_with_pagecount(prefix + old + suffix).pagecount_reply(jobs)

        self.assertIsInstance(reply, bytes)
        self.assertTrue(reply.startswith(prefix))
        self.assertTrue(reply.endswith(suffix))
        self.assertGreaterEqual(len(reply), len(prefix) + len(suffix))
        new = reply[len(prefix):len(reply) - len(suffix)]
        self.assertTrue(all(0x30 <= b <= 0x39 for b in new))
        self.assertEqual(int(new), int(old) + jobs)
        self.assertEqual(len(new), max(len(old), len(str(int(old) + jobs))))


# At least one byte, none of them an ASCII digit. Separates two digit runs.
_NON_EMPTY_NON_DIGIT_BYTES = st.lists(
    st.integers(min_value=0, max_value=255).filter(lambda b: not 0x30 <= b <= 0x39),
    min_size=1,
).map(bytes)


@st.composite
def _pagecount_reply_with_run_count(draw):
    """A non-empty PAGECOUNT reply and the number of digit runs in it."""
    count = draw(st.integers(min_value=0, max_value=5))
    if count == 0:
        return draw(_NON_EMPTY_NON_DIGIT_BYTES), 0
    parts = [draw(_NON_DIGIT_BYTES)]
    for index in range(count):
        parts.append(draw(_DIGIT_RUNS))
        last = index == count - 1
        parts.append(draw(_NON_DIGIT_BYTES if last else _NON_EMPTY_NON_DIGIT_BYTES))
    return b"".join(parts), count


class PagecountValidationPropertyTest(unittest.TestCase):
    # Feature: fake-printer, Property 7: A Profile loads only if its PAGECOUNT reply has exactly one number
    # Validates: Requirements 5.4, 6.3
    @settings(max_examples=200, deadline=None)
    @given(case=st.none() | _pagecount_reply_with_run_count())
    @example(case=None)
    @example(case=(b"x", 0))
    @example(case=(b"7", 1))
    @example(case=(b"1 2", 2))
    def test_loads_only_with_exactly_one_digit_run(self, case):
        if case is None:
            loaded = from_json(to_json(_profile_with_pagecount(None)))
            self.assertIsNone(loaded.pjl_pagecount)
            return

        reply, count = case
        self.assertNotEqual(reply, b"")
        text = to_json(_profile_with_pagecount(reply))

        if count == 1:
            self.assertEqual(from_json(text).pjl_pagecount, reply)
            return

        with self.assertRaises(ProfileError) as caught:
            from_json(text)
        self.assertEqual(
            str(caught.exception),
            "pjl.INFO PAGECOUNT: must contain exactly one decimal number, "
            f"found {count}",
        )


# Bytes inside one IPP output line: anything except LF. A bare CR is drawn
# often on purpose, so it appears inside lines and just before an LF ending.
_LINE_BODY = st.lists(
    st.just(b"\r")
    | st.binary(min_size=1, max_size=8).map(lambda data: data.replace(b"\n", b"")),
    max_size=6,
).map(b"".join)
_LINE_ENDING = st.sampled_from([b"\n", b"\r\n"])


@st.composite
def _ipp_output(draw):
    """Non-empty IPP output: lines ending in LF or CR LF, with an optional
    last part that has no line ending."""
    lines = draw(st.lists(st.tuples(_LINE_BODY, _LINE_ENDING), max_size=5))
    tail = draw(_LINE_BODY)
    data = b"".join(body + ending for body, ending in lines) + tail
    if data == b"":
        data = draw(_LINE_BODY.filter(lambda body: body != b""))
    return data


_IPP_VERSION = st.sampled_from(["2.0", "1.1"])
_IPP_PATH = st.sampled_from(["/ipp/print", "/ipp"])
_EXIT_STATUS = st.none() | st.integers()
_NON_EMPTY_BYTES = st.binary(min_size=1)


@st.composite
def _valid_profile(draw):
    """A Profile that from_json accepts, covering every valid IPP combination."""
    recognised = draw(st.sampled_from([True, False, None]))
    attempt_count = draw(st.integers(min_value=0 if recognised is None else 1, max_value=4))
    attempts = [
        IppAttempt(version=draw(_IPP_VERSION), path=draw(_IPP_PATH),
                   exit_status=draw(_EXIT_STATUS), stored=False)
        for _ in range(attempt_count)
    ]
    if recognised is None:
        ipp_version = None
        ipp_path = None
        ipp_output = None
    else:
        stored_index = draw(st.integers(min_value=0, max_value=attempt_count - 1))
        attempts[stored_index].stored = True
        ipp_version = attempts[stored_index].version if recognised else None
        ipp_path = attempts[stored_index].path if recognised else None
        ipp_output = draw(_ipp_output())

    failures = draw(st.lists(
        st.builds(
            Failure,
            part=st.sampled_from(["ipp", "pjl"]),
            query=st.none() | st.text(),
            reason=st.text(),
        ),
        max_size=3,
    ))
    pagecount_parts = draw(_PAGECOUNT_PARTS)
    pagecount = None if pagecount_parts is None else b"".join(pagecount_parts)

    return Profile(
        model=draw(st.none() | st.text()),
        captured=draw(st.text()),
        failures=failures,
        ipp_version=ipp_version,
        ipp_path=ipp_path,
        ipp_layout_recognised=recognised,
        ipp_attempts=attempts,
        ipp_output=ipp_output,
        pjl_id=draw(st.none() | _NON_EMPTY_BYTES),
        pjl_status=draw(st.lists(_NON_EMPTY_BYTES, max_size=3)),
        pjl_pagecount=pagecount,
    )


class SaveLoadRoundTripPropertyTest(unittest.TestCase):
    # Feature: fake-printer, Property 8: Saving and loading a Profile keeps every byte
    # Validates: Requirements 3.3, 3.6
    @settings(max_examples=200, deadline=None)
    @given(profile=_valid_profile())
    @example(profile=Profile(
        model="synthetic \u00e9 \u4e00",
        captured="2000-01-01",
        failures=[
            Failure(part="ipp", query="/ipp/print 2.0", reason="synthetic"),
            Failure(part="ipp", query="/ipp/print 1.1", reason="synthetic"),
            Failure(part="ipp", query="/ipp 2.0", reason="synthetic"),
        ],
        ipp_version="1.1",
        ipp_path="/ipp",
        ipp_layout_recognised=True,
        ipp_attempts=[
            IppAttempt(version="2.0", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="1.1", path="/ipp/print", exit_status=1, stored=False),
            IppAttempt(version="2.0", path="/ipp", exit_status=None, stored=False),
            IppAttempt(version="1.1", path="/ipp", exit_status=0, stored=True),
        ],
        # LF ending, bare CR inside a line, CR LF ending, no final line ending.
        ipp_output=b"lf line\nbare\rcr\ncrlf line\r\nno ending",
        pjl_id=b"synthetic-id\x00\xff",
        pjl_status=[b"synthetic-status\x0c"],
        pjl_pagecount=b"synthetic-count 7\x0c",
    ))
    def test_save_then_load_returns_the_same_profile(self, profile):
        self.assertEqual(from_json(to_json(profile)), profile)

        with tempfile.TemporaryDirectory() as directory:
            # The subdirectory does not exist yet, so save must create it.
            path = Path(directory) / "profiles" / "round-trip.json"
            save(profile, path, overwrite=False)
            loaded = load(path)
            raw = path.read_bytes()

        self.assertEqual(loaded, profile)

        text = raw.decode("ascii")  # raises UnicodeDecodeError if not pure ASCII
        document = json.loads(text)
        self.assertEqual(document["format"], 2)
        self.assertIsInstance(document["format"], int)
        saved_attempts = document["metadata"]["ipp_attempts"]
        self.assertEqual(len(saved_attempts), len(profile.ipp_attempts))
        for item, attempt in zip(saved_attempts, profile.ipp_attempts):
            self.assertIn("path", item)
            self.assertIn(item["path"], ("/ipp/print", "/ipp"))
            self.assertEqual(item["path"], attempt.path)
        output = document["ipp"]["output"]
        if output is not None:
            for line in output[:-1]:
                self.assertTrue(line.endswith("\n"), repr(line))


def _example_profile() -> Profile:
    """A valid synthetic Profile with every part filled in."""
    return Profile(
        model="Synthetic Model 1",
        captured="2000-01-01",
        failures=[Failure(part="pjl", query="INFO ID", reason="synthetic reason")],
        ipp_version="2.0",
        ipp_path="/ipp/print",
        ipp_layout_recognised=True,
        ipp_attempts=[IppAttempt(version="2.0", path="/ipp/print", exit_status=0, stored=True)],
        ipp_output=b"    synthetic-attr (keyword) = value\n",
        pjl_id=b"@PJL INFO ID\r\nSYNTHETIC\r\n\x0c",
        pjl_status=[b"@PJL INFO STATUS\r\nCODE=10001\r\n\x0c"],
        pjl_pagecount=b"@PJL INFO PAGECOUNT\r\n42\r\n\x0c",
    )


def _example_document() -> dict:
    return json.loads(to_json(_example_profile()))


class FromJsonValidationMessageTest(unittest.TestCase):
    # Examples for each rule in the "Validation in from_json" list of design.md.
    # Validates: Requirements 5.4, 6.3

    def assertRejected(self, document, message):
        text = document if isinstance(document, str) else json.dumps(document)
        with self.assertRaises(ProfileError) as caught:
            from_json(text)
        self.assertEqual(str(caught.exception), message)
        return caught.exception

    def test_example_document_is_valid(self):
        self.assertEqual(from_json(json.dumps(_example_document())), _example_profile())

    # Rule: the text is not JSON, or the top level is not an object.
    def test_not_json_gives_line_and_column(self):
        error = self.assertRejected(
            '{\n  "format": 1,\n  oops\n}\n', "not valid JSON (line 3, column 3)"
        )
        self.assertEqual((error.line, error.column), (3, 3))

    def test_valid_profile_error_has_no_line_or_column(self):
        error = self.assertRejected("[]", "top level: must be an object")
        self.assertEqual((error.line, error.column), (None, None))

    # Rule: format is not 2. Format 1 has its own message (3.7).
    def test_format(self):
        cases = [
            ("missing", None, "format: is missing"),
            ("1", 1, "format: version 1 is no longer supported; capture the "
                     "profile again with python3 -m fakeprinter.capture"),
            ("3", 3, "format: must be 2"),
            ("0", 0, "format: must be 2"),
            ("string", "2", "format: must be 2"),
            ("string 1", "1", "format: must be 2"),
            ("true", True, "format: must be 2"),
            ("float", 2.0, "format: must be 2"),
        ]
        for name, value, message in cases:
            with self.subTest(name):
                document = _example_document()
                if name == "missing":
                    del document["format"]
                else:
                    document["format"] = value
                self.assertRejected(document, message)

    # Rule: metadata, ipp or pjl is missing or not an object.
    def test_sections_missing_or_not_objects(self):
        for key in ("metadata", "ipp", "pjl"):
            with self.subTest(key=key, case="missing"):
                document = _example_document()
                del document[key]
                self.assertRejected(document, f"{key}: is missing")
            with self.subTest(key=key, case="list"):
                document = _example_document()
                document[key] = []
                self.assertRejected(document, f"{key}: must be an object")

    # Rule: metadata.model, metadata.captured and metadata.failures.
    def test_model_and_captured(self):
        document = _example_document()
        document["metadata"]["model"] = 5
        self.assertRejected(document, "metadata.model: must be a string or null")

        document = _example_document()
        document["metadata"]["captured"] = None
        self.assertRejected(document, "metadata.captured: must be a string")

        document = _example_document()
        del document["metadata"]["model"]
        self.assertRejected(document, "metadata.model: is missing")

    def test_failures(self):
        where = "metadata.failures[0]"
        cases = [
            ("not a list", lambda f: {}, "metadata.failures: must be a list"),
            ("item not object", lambda f: [5], f"{where}: must be an object"),
            ("part missing", lambda f: [{"query": None, "reason": ""}], f"{where}.part: is missing"),
            ("part not string", lambda f: [dict(f[0], part=1)], f"{where}.part: must be a string"),
            ("part unknown", lambda f: [dict(f[0], part="usb")], f'{where}.part: must be "ipp" or "pjl"'),
            ("query number", lambda f: [dict(f[0], query=1)], f"{where}.query: must be a string or null"),
            ("reason null", lambda f: [dict(f[0], reason=None)], f"{where}.reason: must be a string"),
        ]
        for name, change, message in cases:
            with self.subTest(name):
                document = _example_document()
                metadata = document["metadata"]
                metadata["failures"] = change(metadata["failures"])
                self.assertRejected(document, message)

    # Rule: metadata.ipp_version and metadata.ipp_attempts.
    def test_ipp_version(self):
        document = _example_document()
        document["metadata"]["ipp_version"] = "3.0"
        self.assertRejected(document, 'metadata.ipp_version: must be "2.0", "1.1" or null')

    def test_ipp_path(self):
        message = 'metadata.ipp_path: must be "/ipp/print", "/ipp" or null'
        for value in ("/ipp/other", "ipp/print", "/ipp/", "", 5):
            with self.subTest(value=value):
                document = _example_document()
                document["metadata"]["ipp_path"] = value
                self.assertRejected(document, message)

        document = _example_document()
        del document["metadata"]["ipp_path"]
        self.assertRejected(document, "metadata.ipp_path: is missing")

    def test_ipp_attempts(self):
        where = "metadata.ipp_attempts[0]"
        path_message = f'{where}.path: must be "/ipp/print" or "/ipp"'
        cases = [
            ("not a list", lambda a: None, "metadata.ipp_attempts: must be a list"),
            ("item not object", lambda a: ["2.0"], f"{where}: must be an object"),
            ("version unknown", lambda a: [dict(a[0], version="1.0")], f'{where}.version: must be "2.0" or "1.1"'),
            ("path missing", lambda a: [{"version": "2.0", "exit_status": 0, "stored": True}], f"{where}.path: is missing"),
            ("path unknown", lambda a: [dict(a[0], path="/ipp/other")], path_message),
            ("path with host", lambda a: [dict(a[0], path="ipp://printer.invalid:631/ipp")], path_message),
            ("path null", lambda a: [dict(a[0], path=None)], path_message),
            ("exit_status string", lambda a: [dict(a[0], exit_status="0")], f"{where}.exit_status: must be an integer or null"),
            ("exit_status true", lambda a: [dict(a[0], exit_status=True)], f"{where}.exit_status: must be an integer or null"),
            ("stored null", lambda a: [dict(a[0], stored=None)], f"{where}.stored: must be true or false"),
            ("stored missing", lambda a: [{"version": "2.0", "path": "/ipp/print", "exit_status": 0}], f"{where}.stored: is missing"),
        ]
        for name, change, message in cases:
            with self.subTest(name):
                document = _example_document()
                metadata = document["metadata"]
                metadata["ipp_attempts"] = change(metadata["ipp_attempts"])
                self.assertRejected(document, message)

    # Rule: metadata.ipp_layout_recognised is missing or not true, false or null.
    def test_ipp_layout_recognised(self):
        document = _example_document()
        del document["metadata"]["ipp_layout_recognised"]
        self.assertRejected(document, "metadata.ipp_layout_recognised: is missing")

        document = _example_document()
        document["metadata"]["ipp_layout_recognised"] = "yes"
        self.assertRejected(
            document, "metadata.ipp_layout_recognised: must be true, false or null"
        )

    # Rule: the IPP fields disagree.
    def test_ipp_combinations(self):
        field = "metadata.ipp_layout_recognised"
        stored_1_1 = {"version": "1.1", "path": "/ipp/print", "exit_status": 0, "stored": True}
        cases = [
            ("output without stored attempt",
             {"ipp_attempts": [{"version": "2.0", "path": "/ipp/print",
                                "exit_status": 0, "stored": False}]}, {},
             "metadata.ipp_attempts: exactly one attempt must have stored true when "
             "ipp.output is not null, found 0"),
            ("output with two stored attempts",
             {"ipp_attempts": [{"version": "2.0", "path": "/ipp/print",
                                "exit_status": 0, "stored": True}, stored_1_1]}, {},
             "metadata.ipp_attempts: exactly one attempt must have stored true when "
             "ipp.output is not null, found 2"),
            ("true without output", {}, {"output": None},
             f"{field}: is true but ipp.output is null"),
            ("true without version", {"ipp_version": None}, {},
             f"{field}: is true but metadata.ipp_version is null"),
            ("true with other version", {"ipp_version": "1.1"}, {},
             f'{field}: is true but the stored attempt has version "2.0" '
             'and metadata.ipp_version is "1.1"'),
            ("false without output",
             {"ipp_layout_recognised": False, "ipp_version": None}, {"output": None},
             f"{field}: is false but ipp.output is null"),
            ("false with version", {"ipp_layout_recognised": False}, {},
             f"{field}: is false but metadata.ipp_version is not null"),
            ("null with output", {"ipp_layout_recognised": None, "ipp_version": None}, {},
             f"{field}: is null but ipp.output is not null"),
            ("null with version", {"ipp_layout_recognised": None}, {"output": None},
             f"{field}: is null but metadata.ipp_version is not null"),
            ("null with stored attempt",
             {"ipp_layout_recognised": None, "ipp_version": None, "ipp_path": None},
             {"output": None},
             f"{field}: is null but 1 attempt(s) in metadata.ipp_attempts have stored true"),
            # Rules for ipp_path (3.6).
            ("true without path", {"ipp_path": None}, {},
             f"{field}: is true but metadata.ipp_path is null"),
            ("true with other path", {"ipp_path": "/ipp"}, {},
             f'{field}: is true but the stored attempt has path "/ipp/print" '
             'and metadata.ipp_path is "/ipp"'),
            ("false with path",
             {"ipp_layout_recognised": False, "ipp_version": None}, {},
             f"{field}: is false but metadata.ipp_path is not null"),
            ("null with path",
             {"ipp_layout_recognised": None, "ipp_version": None}, {"output": None},
             f"{field}: is null but metadata.ipp_path is not null"),
        ]
        for name, metadata_change, ipp_change, message in cases:
            with self.subTest(name):
                document = _example_document()
                document["metadata"].update(metadata_change)
                document["ipp"].update(ipp_change)
                self.assertRejected(document, message)

    # Rule: ipp.output is not null or a non-empty list of non-empty strings,
    # or a string other than the last does not end with LF.
    def test_ipp_output(self):
        shape = "ipp.output: must be null or a non-empty list of non-empty strings"
        cases = [
            ("string", "line\n", shape),
            ("empty list", [], shape),
            ("empty string", ["a\n", ""], "ipp.output[1]: must be a non-empty string"),
            ("number", [1], "ipp.output[0]: must be a non-empty string"),
            ("no LF before last", ["a\r", "b"],
             "ipp.output[0]: must end with LF, because it is not the last line"),
        ]
        for name, value, message in cases:
            with self.subTest(name):
                document = _example_document()
                document["ipp"]["output"] = value
                self.assertRejected(document, message)

    # Rule: pjl has a key other than INFO ID, INFO STATUS and INFO PAGECOUNT.
    def test_pjl_unknown_key(self):
        document = _example_document()
        document["pjl"]["INFO VARIABLES"] = "x"
        self.assertRejected(
            document,
            'pjl: unknown key "INFO VARIABLES"; allowed keys are '
            '"INFO ID", "INFO STATUS" and "INFO PAGECOUNT"',
        )

    # Rule: INFO ID or INFO PAGECOUNT is not a non-empty string; INFO STATUS
    # is not a list of non-empty strings; a missing INFO STATUS is an empty list.
    def test_pjl_reply_shapes(self):
        cases = [
            ("INFO ID", 5, "pjl.INFO ID: must be a string"),
            ("INFO ID", "", "pjl.INFO ID: must not be empty"),
            ("INFO PAGECOUNT", None, "pjl.INFO PAGECOUNT: must be a string"),
            ("INFO PAGECOUNT", "", "pjl.INFO PAGECOUNT: must not be empty"),
            ("INFO STATUS", "x", "pjl.INFO STATUS: must be a list"),
            ("INFO STATUS", ["ok", ""], "pjl.INFO STATUS[1]: must not be empty"),
            ("INFO STATUS", [7], "pjl.INFO STATUS[0]: must be a string"),
        ]
        for key, value, message in cases:
            with self.subTest(key=key, value=value):
                document = _example_document()
                document["pjl"][key] = value
                self.assertRejected(document, message)

    def test_missing_info_status_is_empty_list(self):
        document = _example_document()
        del document["pjl"]["INFO STATUS"]
        self.assertEqual(from_json(json.dumps(document)).pjl_status, [])

    # Rule: a stored string contains a character above code point 255.
    def test_character_above_255(self):
        cases = [
            ("pjl", "INFO ID", "\u0100",
             "pjl.INFO ID: contains the character U+0100 at position 0, "
             "which is above code point 255"),
            ("pjl", "INFO STATUS", ["ok", "ab\u4e00"],
             "pjl.INFO STATUS[1]: contains the character U+4E00 at position 2, "
             "which is above code point 255"),
            ("ipp", "output", ["a\n", "b\u20ac\n"],
             "ipp.output[1]: contains the character U+20AC at position 1, "
             "which is above code point 255"),
        ]
        for section, key, value, message in cases:
            with self.subTest(key=key):
                document = _example_document()
                document[section][key] = value
                self.assertRejected(document, message)

    # Rule: INFO PAGECOUNT does not contain exactly one run of ASCII digits.
    def test_pagecount_digit_runs(self):
        for value, count in (("no number\r\n", 0), ("1 of 2", 2)):
            with self.subTest(value=value):
                document = _example_document()
                document["pjl"]["INFO PAGECOUNT"] = value
                self.assertRejected(
                    document,
                    "pjl.INFO PAGECOUNT: must contain exactly one decimal number, "
                    f"found {count}",
                )


class LoadMessageTest(unittest.TestCase):
    # Messages from the Error Handling table of design.md.
    # Validates: Requirements 6.3

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "absent.json"
            with self.assertRaises(ProfileError) as caught:
                load(path)
        self.assertEqual(str(caught.exception), f"Cannot load profile {path}: file not found.")
        self.assertIsInstance(caught.exception.__cause__, FileNotFoundError)

    def test_not_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "not-utf8.json"
            # Byte 7 is 0xFF, which never occurs in UTF-8.
            path.write_bytes(b'{"a": "\xff"}')
            with self.assertRaises(ProfileError) as caught:
                load(path)
        self.assertEqual(
            str(caught.exception),
            f"Cannot load profile {path}: not valid UTF-8 text (byte 7).",
        )

    def test_invalid_content(self):
        cases = [
            ("not-json.json", "{\n  oops\n",
             "not valid JSON (line 2, column 3)", (2, 3)),
            ("bad-format.json", '{"format": 3}', "format: must be 2", (None, None)),
            ("format-1.json", '{"format": 1, "metadata": {}, "ipp": {}, "pjl": {}}',
             "format: version 1 is no longer supported; capture the profile "
             "again with python3 -m fakeprinter.capture", (None, None)),
            ("bad-pagecount.json",
             to_json(_profile_with_pagecount(b"no number")),
             "pjl.INFO PAGECOUNT: must contain exactly one decimal number, found 0",
             (None, None)),
        ]
        with tempfile.TemporaryDirectory() as directory:
            for name, text, problem, position in cases:
                with self.subTest(name):
                    path = Path(directory) / name
                    path.write_text(text, encoding="ascii")
                    with self.assertRaises(ProfileError) as caught:
                        load(path)
                    self.assertEqual(
                        str(caught.exception), f"Cannot load profile {path}: {problem}."
                    )
                    self.assertEqual(
                        (caught.exception.line, caught.exception.column), position
                    )


class IppOutputLinesTest(unittest.TestCase):
    # Validates: Requirements 3.3

    def test_split_at_lf_but_not_at_bare_cr(self):
        data = b"a\rb\nc\r\n\x0cd\re"
        expected = ["a\rb\n", "c\r\n", "\x0cd\re"]
        self.assertEqual(bytes_to_lines(data), expected)

        profile = _example_profile()
        profile.ipp_output = data
        text = to_json(profile)
        self.assertEqual(json.loads(text)["ipp"]["output"], expected)
        self.assertEqual(from_json(text).ipp_output, data)


class PagecountReplyExampleTest(unittest.TestCase):
    # Validates: Requirements 5.3

    def test_zero_padding_keeps_leading_zeros(self):
        profile = _profile_with_pagecount(b"@PJL INFO PAGECOUNT\r\n0042\r\n\x0c")
        self.assertEqual(profile.pagecount_reply(0), b"@PJL INFO PAGECOUNT\r\n0042\r\n\x0c")
        self.assertEqual(profile.pagecount_reply(1), b"@PJL INFO PAGECOUNT\r\n0043\r\n\x0c")
        self.assertEqual(profile.pagecount_reply(58), b"@PJL INFO PAGECOUNT\r\n0100\r\n\x0c")

    def test_number_gains_a_digit(self):
        profile = _profile_with_pagecount(b"PAGECOUNT=999\r\n")
        self.assertEqual(profile.pagecount_reply(1), b"PAGECOUNT=1000\r\n")
        padded = _profile_with_pagecount(b"PAGECOUNT=0999\r\n")
        self.assertEqual(padded.pagecount_reply(1), b"PAGECOUNT=1000\r\n")
        self.assertEqual(padded.pagecount_reply(9001), b"PAGECOUNT=10000\r\n")


class ProfileFileNameTest(unittest.TestCase):
    # Validates: Requirements 3.1

    def test_with_a_model(self):
        self.assertEqual(profile_file_name("Brother DCP-1610W"), "brother-dcp-1610w.json")
        self.assertEqual(profile_file_name("  HP  LaserJet_1020! "), "hp-laserjet-1020.json")

    def test_long_model_is_cut_to_64_characters(self):
        self.assertEqual(profile_file_name("A" * 70), "a" * 64 + ".json")

    def test_cut_does_not_leave_a_trailing_dash(self):
        # After replacement the stem is "a" * 63 + "-b". The 64th character is "-".
        name = profile_file_name("A" * 63 + " B")
        self.assertEqual(name, "a" * 63 + ".json")
        self.assertFalse(name[:-len(".json")].endswith("-"))

    def test_with_no_model(self):
        self.assertEqual(profile_file_name(None), "unknown-printer.json")

    def test_with_only_unsafe_characters(self):
        for model in ("", "!!! ---", "\u65e5\u672c"):
            with self.subTest(model=model):
                self.assertEqual(profile_file_name(model), "unknown-printer.json")


class SaveExampleTest(unittest.TestCase):
    # Validates: Requirements 3.1, 3.2

    def test_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "existing.json"
            path.write_bytes(b"original content\n")
            with self.assertRaises(FileExistsError):
                save(_example_profile(), path, overwrite=False)
            self.assertEqual(path.read_bytes(), b"original content\n")
            self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), ["existing.json"])

    def test_creates_a_missing_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            target_dir = Path(directory) / "fakeprinter" / "profiles"
            self.assertFalse(target_dir.exists())
            path = target_dir / "synthetic.json"
            save(_example_profile(), path, overwrite=False)
            self.assertEqual(sorted(p.name for p in target_dir.iterdir()), ["synthetic.json"])
            self.assertEqual(path.read_text(encoding="ascii"), to_json(_example_profile()))
            self.assertEqual(load(path), _example_profile())


if __name__ == "__main__":
    unittest.main()
