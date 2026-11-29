from __future__ import annotations

# Example tests for resurrect/builder/ppd.py on synthetic settings files.
# Every input here is made in memory; names and values say "synthetic".

import gzip
import re
import unittest
from typing import List, Optional

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder import ppd
from resurrect.builder.errors import Stop
from resurrect.builder.recipe import ExcludeRule

BRLASER_FILTER = '*cupsFilter: "application/vnd.cups-raster 0 rastertobrlaser"'
SPLIX_FILTER = '*cupsFilter: "application/vnd.cups-raster 0 rastertoqpdl"'
SPLIX_FILTER2 = ('*cupsFilter2: "application/vnd.cups-raster '
                 'application/vnd.cups-qpdl 0 rastertoqpdl"')


def synthetic_ppd(model: str = "Synthetic Model One",
                  manufacturer: Optional[str] = "Synthetic",
                  nick: Optional[str] = "Synthetic Model One, synthetic 1.0",
                  filters: Optional[List[str]] = None,
                  extra: Optional[List[str]] = None,
                  newline: str = "\n") -> bytes:
    if filters is None:
        filters = [BRLASER_FILTER]
    lines = [
        "*PPD-Adobe: \"4.3\"",
        "*% synthetic settings file for tests",
        "*FormatVersion: \"4.3\"",
    ]
    if manufacturer is not None:
        lines.append(f'*Manufacturer: "{manufacturer}"')
    lines.append(f'*ModelName: "{model}"')
    if nick is not None:
        lines.append(f'*NickName: "{nick}"')
    lines.append('*Product: "(Synthetic Model One)"')
    lines.append('*1284DeviceID: "MFG:Synthetic;MDL:Synthetic Model One;"')
    lines.extend(filters)
    lines.extend(extra or [])
    lines.append('*DefaultResolution: 600dpi')
    return "".join(line + newline for line in lines).encode("latin-1")


def rule_filter_not(program: str, reason: str = "synthetic reason") -> ExcludeRule:
    return ExcludeRule(kind="filter_not", reason=reason, program=program)


def rule_compression(values: List[int],
                     reason: str = "synthetic compression reason") -> ExcludeRule:
    return ExcludeRule(kind="cups_compression_in", reason=reason, values=values)


def rule_model_names(names: List[str],
                     reason: str = "synthetic model reason") -> ExcludeRule:
    return ExcludeRule(kind="model_name_in", reason=reason, names=names)


class StopMixin:
    def assertStop(self, message: str, func, *args):
        with self.assertRaises(Stop) as cm:
            func(*args)
        self.assertEqual(cm.exception.step, "settings files")
        self.assertEqual(cm.exception.message, message)


class ReadTest(StopMixin, unittest.TestCase):
    def test_reads_values(self):
        sf = ppd.read("synthetic.ppd", synthetic_ppd(
            extra=['*cupsModelNumber: 1',
                   '*ColorModel Gray/Grayscale: "<</cupsCompression 19>>setpagedevice"']))
        self.assertEqual(sf.model_name, "Synthetic Model One")
        self.assertEqual(sf.manufacturer, "Synthetic")
        self.assertEqual(sf.nick_name, "Synthetic Model One, synthetic 1.0")
        self.assertEqual(sf.product, "(Synthetic Model One)")
        self.assertEqual(sf.device_id, "MFG:Synthetic;MDL:Synthetic Model One;")
        self.assertEqual(sf.programs, ["rastertobrlaser"])
        self.assertEqual(sf.compression, [19])

    def test_splix_like_filter_lines(self):
        sf = ppd.read("synthetic-splix.ppd",
                      synthetic_ppd(filters=[SPLIX_FILTER, SPLIX_FILTER2]))
        self.assertEqual([(f.keyword, f.program) for f in sf.filters],
                         [("cupsFilter", "rastertoqpdl"),
                          ("cupsFilter2", "rastertoqpdl")])

    def test_missing_keywords(self):
        self.assertStop("synthetic.ppd: *ModelName is missing", ppd.read,
                        "synthetic.ppd",
                        synthetic_ppd().replace(b'*ModelName: "Synthetic Model One"\n', b""))
        self.assertStop("synthetic.ppd: *Manufacturer is missing", ppd.read,
                        "synthetic.ppd", synthetic_ppd(manufacturer=None))
        self.assertStop("synthetic.ppd: *NickName is missing", ppd.read,
                        "synthetic.ppd", synthetic_ppd(nick=None))

    def test_rewritten_value_over_two_lines(self):
        data = synthetic_ppd(nick=None, extra=['*NickName: "Synthetic',
                                               'two lines"'])
        lines = data.split(b"\n")
        line_no = lines.index(b'*NickName: "Synthetic') + 1
        self.assertStop(
            f"synthetic.ppd: the *NickName value on line {line_no} "
            "does not end on that line",
            ppd.read, "synthetic.ppd", data)

    def test_filter_line_names_no_program(self):
        data = synthetic_ppd(filters=['*cupsFilter: ""'])
        line_no = data.split(b"\n").index(b'*cupsFilter: ""') + 1
        self.assertStop(
            f"synthetic.ppd: the *cupsFilter line {line_no} names no program",
            ppd.read, "synthetic.ppd", data)


class DecideTest(StopMixin, unittest.TestCase):
    def test_brlaser_like_kept(self):
        sf = ppd.read("synthetic.ppd", synthetic_ppd())
        decision = ppd.decide([sf], [], "rastertobrlaser")
        self.assertEqual(decision.kept, [sf])
        self.assertEqual(decision.excluded, [])

    def test_splix_like_kept(self):
        sf = ppd.read("synthetic-splix.ppd",
                      synthetic_ppd(filters=[SPLIX_FILTER, SPLIX_FILTER2]))
        decision = ppd.decide([sf], [rule_filter_not("rastertoqpdl")],
                              "rastertoqpdl")
        self.assertEqual(decision.kept, [sf])

    def test_no_filter_line_excluded_by_filter_not(self):
        keep = ppd.read("synthetic-keep.ppd", synthetic_ppd())
        drop = ppd.read("synthetic-nofilter.ppd",
                        synthetic_ppd(model="Synthetic Model Two", filters=[]))
        decision = ppd.decide(
            [keep, drop],
            [rule_filter_not("rastertobrlaser", "synthetic: no filter")],
            "rastertobrlaser")
        self.assertEqual(decision.kept, [keep])
        self.assertEqual(
            [(e.model_name, e.source_file, e.reason) for e in decision.excluded],
            [("Synthetic Model Two", "synthetic-nofilter.ppd", "synthetic: no filter")])

    def test_no_filter_line_stops_without_rule(self):
        sf = ppd.read("synthetic-nofilter.ppd", synthetic_ppd(filters=[]))
        self.assertStop("synthetic-nofilter.ppd: no *cupsFilter or *cupsFilter2 line",
                        ppd.decide, [sf], [], "rastertobrlaser")

    def test_other_program_stops_without_rule(self):
        data = synthetic_ppd(filters=[SPLIX_FILTER])
        line_no = data.split(b"\n").index(SPLIX_FILTER.encode()) + 1
        sf = ppd.read("synthetic-splix.ppd", data)
        self.assertStop(
            f"synthetic-splix.ppd: *cupsFilter on line {line_no} names "
            "rastertoqpdl, not rastertobrlaser",
            ppd.decide, [sf], [], "rastertobrlaser")

    def test_cupsfilter2_other_program_named(self):
        data = synthetic_ppd(filters=[BRLASER_FILTER, SPLIX_FILTER2])
        line_no = data.split(b"\n").index(SPLIX_FILTER2.encode()) + 1
        sf = ppd.read("synthetic-mixed.ppd", data)
        self.assertStop(
            f"synthetic-mixed.ppd: *cupsFilter2 on line {line_no} names "
            "rastertoqpdl, not rastertobrlaser",
            ppd.decide, [sf], [], "rastertobrlaser")

    def test_cups_compression_19_excluded(self):
        keep = ppd.read("synthetic-keep.ppd", synthetic_ppd())
        drop = ppd.read("synthetic-jbig.ppd", synthetic_ppd(
            model="Synthetic Model Two", filters=[SPLIX_FILTER],
            extra=['*ColorModel Gray/Grayscale: "<</cupsCompression 19>>setpagedevice"']))
        rule = rule_compression([19], "synthetic: compression 19")
        decision = ppd.decide([keep, drop], [rule], "rastertobrlaser")
        self.assertEqual(decision.kept, [keep])
        self.assertEqual(decision.excluded[0].reason, "synthetic: compression 19")
        self.assertEqual(decision.excluded[0].source_file, "synthetic-jbig.ppd")

    def test_model_name_in_matches_exact_model_name(self):
        drop = ppd.read("synthetic-drop.ppd", synthetic_ppd(model="Synthetic Model Two"))
        keep = [ppd.read(f"synthetic-keep-{i}.ppd", synthetic_ppd(model=m))
                for i, m in enumerate(["Synthetic Model Two Duplex",
                                       "Synthetic Model", "synthetic model two"])]
        rule = rule_model_names(["Synthetic Model Two"], "synthetic: not a printer")
        decision = ppd.decide([drop] + keep, [rule], "rastertobrlaser")
        self.assertEqual(decision.kept, keep)
        self.assertEqual([(e.model_name, e.source_file, e.reason) for e in decision.excluded],
                         [("Synthetic Model Two", "synthetic-drop.ppd",
                           "synthetic: not a printer")])

    def test_model_name_in_not_applied_to_hand_written(self):
        sf = ppd.read("ppd/synthetic-hand.ppd", synthetic_ppd(), hand_written=True)
        decision = ppd.decide([sf], [rule_model_names(["Synthetic Model One"])],
                              "rastertobrlaser")
        self.assertEqual(decision.kept, [sf])

    def test_first_matching_rule_gives_reason(self):
        sf = ppd.read("synthetic-jbig.ppd", synthetic_ppd(
            filters=[], extra=['*Synthetic: "cupsCompression 19"']))
        rules = [rule_compression([19], "synthetic first"),
                 rule_filter_not("rastertobrlaser", "synthetic second")]
        keep = ppd.read("synthetic-keep.ppd",
                        synthetic_ppd(model="Synthetic Model Two"))
        decision = ppd.decide([sf, keep], rules, "rastertobrlaser")
        self.assertEqual(decision.excluded[0].reason, "synthetic first")

    def test_hand_written_not_touched_by_rules(self):
        sf = ppd.read("ppd/synthetic-hand.ppd", synthetic_ppd(
            extra=['*Synthetic: "cupsCompression 19"']), hand_written=True)
        rules = [rule_compression([19]), rule_filter_not("rastertoqpdl")]
        decision = ppd.decide([sf], rules, "rastertobrlaser")
        self.assertEqual(decision.kept, [sf])
        self.assertEqual(decision.excluded, [])

    def test_hand_written_still_checked_for_program(self):
        sf = ppd.read("ppd/synthetic-hand.ppd", synthetic_ppd(filters=[]),
                      hand_written=True)
        self.assertStop("ppd/synthetic-hand.ppd: no *cupsFilter or *cupsFilter2 line",
                        ppd.decide, [sf], [rule_filter_not("rastertobrlaser")],
                        "rastertobrlaser")

    def test_nothing_kept_stops(self):
        sf = ppd.read("synthetic-nofilter.ppd", synthetic_ppd(filters=[]))
        self.assertStop("no settings file is left to install", ppd.decide,
                        [sf], [rule_filter_not("rastertobrlaser")], "rastertobrlaser")
        self.assertStop("no settings file is left to install", ppd.decide,
                        [], [], "rastertobrlaser")


class WriteTest(StopMixin, unittest.TestCase):
    INSTALLED = "rastertosynthetic-resurrect-6"

    def test_only_program_word_changes(self):
        original = synthetic_ppd(filters=[SPLIX_FILTER, SPLIX_FILTER2])
        sf = ppd.read("synthetic-splix.ppd", original)
        out = ppd.rewrite(sf, self.INSTALLED).split(b"\n")
        before = original.split(b"\n")
        self.assertIn(
            b'*cupsFilter: "application/vnd.cups-raster 0 '
            b'rastertosynthetic-resurrect-6"', out)
        self.assertIn(
            b'*cupsFilter2: "application/vnd.cups-raster '
            b'application/vnd.cups-qpdl 0 rastertosynthetic-resurrect-6"', out)
        self.assertEqual(len(out), len(before))
        changed = [i for i, (a, b) in enumerate(zip(before, out)) if a != b]
        expected = sorted([f.index for f in sf.filters] + [sf.nick_name_index])
        self.assertEqual(changed, expected)

    def test_nickname_with_manufacturer_added(self):
        sf = ppd.read("synthetic.ppd", synthetic_ppd(model="Model One synthetic"))
        self.assertEqual(ppd.use_name(sf), "Synthetic Model One synthetic (Resurrect)")
        self.assertIn(b'*NickName: "Synthetic Model One synthetic (Resurrect)"\n',
                      ppd.rewrite(sf, self.INSTALLED))

    def test_nickname_manufacturer_not_doubled(self):
        sf = ppd.read("synthetic.ppd", synthetic_ppd(model="Synthetic Model One"))
        self.assertEqual(ppd.use_name(sf), "Synthetic Model One (Resurrect)")

    def test_manufacturer_needs_space_after_it(self):
        sf = ppd.read("synthetic.ppd", synthetic_ppd(model="SyntheticX One"))
        self.assertEqual(ppd.use_name(sf), "Synthetic SyntheticX One (Resurrect)")

    def test_file_name(self):
        sf = ppd.read("synthetic.ppd",
                      synthetic_ppd(model="Synthetic DCP-0000W  series (v2)"))
        self.assertEqual(ppd.file_name(sf, "synthetic"),
                         "Resurrect-synthetic-DCP-0000W-series-v2.ppd.gz")
        sf = ppd.read("synthetic.ppd", synthetic_ppd(model="Other Model"))
        self.assertEqual(ppd.file_name(sf, "synthetic"),
                         "Resurrect-synthetic-Other-Model.ppd.gz")

    def test_file_name_without_letters_stops(self):
        sf = ppd.read("synthetic-empty.ppd", synthetic_ppd(model="Synthetic ***"))
        self.assertStop(
            "synthetic-empty.ppd: the *ModelName 'Synthetic ***' gives no file name "
            "(it has no ASCII letters or digits)",
            ppd.file_name, sf, "synthetic")

    def test_crlf_lines_kept(self):
        original = synthetic_ppd(newline="\r\n")
        sf = ppd.read("synthetic-crlf.ppd", original)
        out = ppd.rewrite(sf, self.INSTALLED)
        out_lines = ppd.split_lines(out)
        self.assertEqual(len(out_lines), len(sf.lines))
        for line in out_lines:
            self.assertTrue(line.endswith(b"\r\n"), line)
        self.assertIn(b'*cupsFilter: "application/vnd.cups-raster 0 '
                      b'rastertosynthetic-resurrect-6"\r\n', out_lines)
        self.assertIn(b'*NickName: "Synthetic Model One (Resurrect)"\r\n', out_lines)
        changed = {i for i, (a, b) in enumerate(zip(sf.lines, out_lines)) if a != b}
        self.assertEqual(changed, {sf.filters[0].index, sf.nick_name_index})

    def test_latin1_line_kept_byte_for_byte(self):
        original = synthetic_ppd(extra=['*Synthetic: "caf\xe9 synthetic"'])
        sf = ppd.read("synthetic.ppd", original)
        self.assertIn(b'*Synthetic: "caf\xe9 synthetic"\n',
                      ppd.rewrite(sf, self.INSTALLED))

    def test_gzip_deterministic(self):
        data = synthetic_ppd()
        first = ppd.gzip_bytes(data)
        self.assertEqual(first, ppd.gzip_bytes(data))
        self.assertEqual(gzip.decompress(first), data)
        self.assertEqual(first[4:8], b"\x00\x00\x00\x00")  # mtime 0
        self.assertEqual(first[3] & 0x08, 0)  # no file name

    def test_prepare(self):
        sf = ppd.read("ppd/synthetic-hand.ppd", synthetic_ppd(), hand_written=True)
        [p] = ppd.prepare([sf], "synthetic", self.INSTALLED)
        self.assertEqual(p.file_name, "Resurrect-synthetic-Model-One.ppd.gz")
        self.assertEqual(p.use_name, "Synthetic Model One (Resurrect)")
        self.assertEqual(p.source, "ppd/synthetic-hand.ppd")
        self.assertTrue(p.hand_written)
        self.assertEqual(p.product, "(Synthetic Model One)")
        self.assertEqual(p.data, ppd.rewrite(sf, self.INSTALLED))
        self.assertEqual(gzip.decompress(p.gz), p.data)

    def test_duplicate_name_stops(self):
        one = ppd.read("synthetic-a.ppd", synthetic_ppd(model="Synthetic Model One"))
        two = ppd.read("ppd/synthetic-b.ppd", synthetic_ppd(model="Model One"),
                       hand_written=True)
        self.assertStop(
            "synthetic-a.ppd and ppd/synthetic-b.ppd would both be installed as "
            "Resurrect-synthetic-Model-One.ppd.gz",
            ppd.prepare, [one, two], "synthetic", self.INSTALLED)


# Property tests. Every generated file is synthetic: filler keywords start
# with "Synthetic", and the required lines are placed between filler chunks,
# never inside a quoted value that spans several lines.

ENDINGS = [b"\n", b"\r\n", b"\r"]
INSTALLED_P = "synthetic-resurrect-6"


def latin1_text(exclude: str = '"\r\n', min_size: int = 0,
                max_size: int = 30) -> st.SearchStrategy[str]:
    return st.text(st.characters(codec="latin-1", exclude_characters=exclude),
                   min_size=min_size, max_size=max_size)


# Quoted values of the required lines: Latin-1, with spaces, no quote or line break.
VALUE = latin1_text(min_size=1)
SYNTHETIC_KEYWORD = st.from_regex(r"Synthetic[A-Za-z0-9]{0,8}", fullmatch=True)
PROGRAM = st.from_regex(r"[A-Za-z0-9._-]{1,20}", fullmatch=True)


@st.composite
def filler_chunk(draw) -> List[bytes]:
    """One or more line contents (without endings) that read() must ignore."""
    kind = draw(st.sampled_from(
        ["comment", "quoted", "unquoted", "option", "multi", "bytes"]))
    if kind == "comment":
        return [b"*%" + draw(latin1_text("\r\n")).encode("latin-1")]
    key = draw(SYNTHETIC_KEYWORD)
    if kind == "quoted":
        text = f'*{key}: "{draw(latin1_text())}"'
    elif kind == "unquoted":
        text = f"*{key}: {draw(latin1_text())}"
    elif kind == "option":
        opt = draw(st.from_regex(r"[A-Za-z0-9]{1,8}", fullmatch=True))
        label = draw(latin1_text('":\r\n'))
        text = f'*{key} {opt}/{label}: "{draw(latin1_text())}"'
    elif kind == "multi":
        # A quoted value over several lines. The middle lines may look like
        # the rewritten keywords; inside the quote they must be ignored.
        head = f'*{key}: "{draw(latin1_text())}'
        middle = draw(st.lists(st.one_of(
            latin1_text(min_size=1),
            st.just("*NickName: synthetic inside a quote"),
            st.just("*cupsFilter: synthetic inside a quote")), max_size=3))
        tail = draw(latin1_text()) + '"'
        return [t.encode("latin-1") for t in [head] + middle + [tail]]
    else:
        first = draw(st.integers(0, 255).filter(
            lambda b: b not in (ord("*"), 10, 13)))
        rest = draw(st.binary(max_size=30).map(
            lambda b: b.replace(b"\r", b"").replace(b"\n", b"")))
        return [bytes([first]) + rest]
    return [text.encode("latin-1")]


@st.composite
def generated_ppd(draw):
    """A synthetic settings file with random filler and random endings.

    Returns (data, info). ``info`` holds the generated values and the line
    index of each required line."""
    maker = draw(VALUE)
    if draw(st.booleans()):
        model = maker + " " + draw(latin1_text())
    else:
        model = draw(VALUE)
    nick = draw(VALUE)
    program = draw(PROGRAM)
    required = [
        ("Manufacturer", f'*Manufacturer: "{maker}"'),
        ("ModelName", f'*ModelName: "{model}"'),
        ("NickName", f'*NickName: "{nick}"'),
    ]
    filters = draw(st.lists(st.sampled_from(["cupsFilter", "cupsFilter2"]),
                            min_size=1, max_size=2))
    for keyword in filters:
        mime = draw(st.sampled_from(["application/vnd.cups-raster",
                                     "application/vnd.cups-raster synthetic/x"]))
        inner_tail = draw(st.sampled_from(["", " ", "  "]))
        outer_tail = draw(st.sampled_from(["", " ", "\t"]))
        required.append(("filter", f'*{keyword}: "{mime} 0 {program}{inner_tail}"'
                                   f"{outer_tail}"))
    chunks: List[List[bytes]] = draw(st.lists(filler_chunk(), max_size=8))
    tagged = [(None, chunk) for chunk in chunks]
    for tag, text in required:
        position = draw(st.integers(0, len(tagged)))
        tagged.insert(position, (tag, [text.encode("latin-1")]))
    contents: List[bytes] = []
    tags: List[Optional[str]] = []
    for tag, chunk in tagged:
        for content in chunk:
            contents.append(content)
            tags.append(tag)
    endings = draw(st.lists(st.sampled_from(ENDINGS),
                            min_size=len(contents), max_size=len(contents)))
    if draw(st.booleans()):
        endings[-1] = b""
    # A CR ending followed by an empty line would join into CRLF.
    for i in range(1, len(contents)):
        if endings[i - 1] == b"\r" and not contents[i]:
            endings[i - 1] = b"\n"
    lines = [c + e for c, e in zip(contents, endings)]
    info = {
        "maker": maker, "model": model, "program": program, "lines": lines,
        "rewritten": {i for i, t in enumerate(tags) if t in ("NickName", "filter")},
        "nick_index": tags.index("NickName"),
        "filter_indexes": [i for i, t in enumerate(tags) if t == "filter"],
    }
    return b"".join(lines), info


class WritePropertyTest(unittest.TestCase):
    """**Validates: Requirements 4.5, 4.6, 4.7, 4.9**"""

    @settings(max_examples=300, deadline=None)
    @given(generated_ppd())
    def test_lines_not_rewritten_kept_byte_for_byte(self, case):
        data, info = case
        sf = ppd.read("synthetic-generated.ppd", data)
        self.assertEqual(sf.lines, info["lines"])
        self.assertEqual(sf.nick_name_index, info["nick_index"])
        self.assertEqual([f.index for f in sf.filters], info["filter_indexes"])
        out = ppd.split_lines(ppd.rewrite(sf, INSTALLED_P))
        self.assertEqual(len(out), len(info["lines"]))
        for i, (before, after) in enumerate(zip(info["lines"], out)):
            if i in info["rewritten"]:
                self.assertEqual(ppd.line_ending(after), ppd.line_ending(before))
            else:
                self.assertEqual(after, before, f"line {i + 1}")
        for i in info["filter_indexes"]:
            text = out[i].decode("latin-1")
            self.assertIn(f" 0 {INSTALLED_P}", text)
            self.assertEqual(text.replace(INSTALLED_P, info["program"], 1),
                             info["lines"][i].decode("latin-1"))

    @settings(max_examples=300, deadline=None)
    @given(generated_ppd())
    def test_names_with_spaces_and_latin1_survive(self, case):
        data, info = case
        sf = ppd.read("synthetic-generated.ppd", data)
        self.assertEqual(sf.model_name, info["model"])
        self.assertEqual(sf.manufacturer, info["maker"])
        name = ppd.use_name(sf)
        self.assertTrue(name.endswith(info["model"] + " (Resurrect)"))
        self.assertTrue(name.startswith(info["maker"] + " "))
        line = ppd.split_lines(ppd.rewrite(sf, INSTALLED_P))[info["nick_index"]]
        ending = ppd.line_ending(line)
        self.assertEqual(line, f'*NickName: "{name}"'.encode("latin-1") + ending)

    @settings(max_examples=300, deadline=None)
    @given(maker=VALUE, rest=latin1_text(), prefixed=st.booleans())
    def test_manufacturer_never_doubled(self, maker, rest, prefixed):
        model = maker + " " + rest if prefixed else rest or "synthetic"
        sf = ppd.read("synthetic.ppd", synthetic_ppd(model=model, manufacturer=maker))
        name = ppd.use_name(sf)
        if model.startswith(maker + " "):
            self.assertEqual(name, f"{model} (Resurrect)")
        else:
            self.assertEqual(name, f"{maker} {model} (Resurrect)")

    @settings(max_examples=300, deadline=None)
    @given(maker=VALUE, model=VALUE)
    def test_file_names_only_letters_digits_hyphens(self, maker, model):
        sf = ppd.read("synthetic.ppd", synthetic_ppd(model=model, manufacturer=maker))
        rest = model[len(maker) + 1:] if model.startswith(maker + " ") else model
        if not re.search(r"[A-Za-z0-9]", rest):
            with self.assertRaises(Stop):
                ppd.file_name(sf, "synthetic")
            return
        name = ppd.file_name(sf, "synthetic")
        self.assertRegex(
            name, r"\AResurrect-synthetic-[A-Za-z0-9]+(-[A-Za-z0-9]+)*\.ppd\.gz\Z")

    @settings(max_examples=200, deadline=None)
    @given(st.binary(max_size=4096))
    def test_gzip_same_input_same_bytes(self, data):
        first = ppd.gzip_bytes(data)
        self.assertEqual(first, ppd.gzip_bytes(bytes(data)))
        self.assertEqual(gzip.decompress(first), data)


if __name__ == "__main__":
    unittest.main()
