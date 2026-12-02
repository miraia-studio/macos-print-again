from __future__ import annotations
# Property test for data.write_data: a Data_File written and read back is
# equal. The dicts have the shape of the Data_File in design.md, filled with
# synthetic values: non-ASCII and Latin-1 text, null product and device_id,
# booleans and sizes. BuildDataFormat2Test checks build_data() on synthetic
# prepared and excluded files. Nothing here runs an external command.
import json
import tempfile
import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder import data as data_module
from resurrect.builder.package import Installed, PackageResult
from resurrect.builder.ppd import Excluded, Prepared
from tests.synthetic_git import synthetic_recipe

# Text with ASCII, Latin-1 and other non-ASCII characters. Hypothesis
# leaves out surrogates by default, which UTF-8 cannot encode.
TEXT = st.text(alphabet=st.one_of(
    st.characters(min_codepoint=0x20, max_codepoint=0xff),
    st.characters(blacklist_categories=("Cs",))), max_size=20)
OPTIONAL_TEXT = st.one_of(st.none(), TEXT)
SIZE = st.integers(min_value=0, max_value=2 ** 40)
HEX = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64)


def file_facts():
    return st.fixed_dictionaries({"file": TEXT, "sha256": HEX, "size": SIZE})


def package():
    return st.tuples(file_facts(), TEXT, TEXT, st.lists(TEXT, max_size=3)).map(
        lambda t: dict(t[0], version=t[1], identifier_prefix=t[2], identifiers=t[3]))


MODEL = st.fixed_dictionaries({
    "model_name": TEXT, "manufacturer": TEXT, "use_name": TEXT,
    "settings_file": TEXT, "product": OPTIONAL_TEXT, "device_id": OPTIONAL_TEXT,
    "hand_written": st.booleans(), "maker_fix_reason": OPTIONAL_TEXT,
})
EXCLUDED = st.fixed_dictionaries({"model_name": TEXT, "source_file": TEXT,
                                  "reason": TEXT, "printer": st.booleans()})
INSTALLED = st.fixed_dictionaries({"path": TEXT, "mode": st.sampled_from(["644", "755"])})

DATA_FILE = st.fixed_dictionaries({
    "format": st.just(data_module.FORMAT),
    "development_build": st.booleans(),
    "driver": st.fixed_dictionaries({
        "id": TEXT, "name": TEXT, "credit": TEXT, "source": TEXT,
        "commit": TEXT, "commit_url": TEXT,
        "licence": st.fixed_dictionaries({"spdx": TEXT, "file": TEXT}),
    }),
    "package": package(),
    "source_archive": file_facts(),
    "installed": st.lists(INSTALLED, max_size=4),
    "models": st.lists(MODEL, max_size=4),
    "excluded": st.lists(EXCLUDED, max_size=3),
    "built_with": st.fixed_dictionaries({"macos": TEXT, "builder": TEXT}),
})


class WriteDataPropertyTest(unittest.TestCase):
    @settings(max_examples=200, deadline=None)
    @given(DATA_FILE)
    def test_written_and_read_back_is_equal(self, data):  # 6.6
        """**Validates: Requirements 6.6, 6.9**"""
        with tempfile.TemporaryDirectory(prefix="synthetic-data-") as tmp:
            path = data_module.write_data(data, tmp)
            self.assertEqual(path, Path(tmp) / "data.json")
            raw = path.read_bytes()
        text = raw.decode("utf-8")  # raises when the file is not UTF-8
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(json.loads(text), data)
        self.assertEqual(text, data_module.dumps(data))


COMMIT = "0123456789abcdef0123456789abcdef01234567"
FIX_REASON = "synthetic: the driver lists this printer under another maker"


def prepared(model, manufacturer="Synthetic", reason=None):
    return Prepared(
        source=f"{model}.ppd", hand_written=False,
        file_name=f"Resurrect-synthetic-{model}.ppd.gz",
        use_name=f"{manufacturer} {model} (Resurrect)",
        model_name=f"{manufacturer} {model}", manufacturer=manufacturer,
        product=None, device_id=None, data=b"synthetic", gz=b"synthetic gz",
        maker_fix_reason=reason)


class BuildDataFormat2Test(unittest.TestCase):
    def build(self):
        with tempfile.TemporaryDirectory(prefix="synthetic-data-") as tmp:
            pkg = Path(tmp) / "resurrect-synthetic-1.pkg"
            pkg.write_bytes(b"synthetic package")
            archive = Path(tmp) / f"synthetic-{COMMIT}.tar.gz"
            archive.write_bytes(b"synthetic archive")
            result = PackageResult(
                path=pkg, identifiers=["invalid.resurrect.synthetic.filter"],
                components=[], installed=[Installed("/synthetic/path", "644")])
            return data_module.build_data(
                synthetic_recipe("file:///synthetic", COMMIT), result,
                "invalid.resurrect", archive,
                [prepared("Two", "Othermaker", FIX_REASON), prepared("One")],
                [Excluded("Synthetic Test B", "b.ppd", "synthetic: test", False),
                 Excluded("Synthetic Left A", "a.ppd", "synthetic: left out", True)],
                macos="26.0")

    def test_format_2_fields(self):  # 6.12
        data = self.build()
        self.assertEqual(data["format"], 2)
        self.assertEqual(
            [(m["model_name"], m["manufacturer"], m["use_name"], m["maker_fix_reason"])
             for m in data["models"]],
            [("Othermaker Two", "Othermaker", "Othermaker Two (Resurrect)", FIX_REASON),
             ("Synthetic One", "Synthetic", "Synthetic One (Resurrect)", None)])
        self.assertEqual(data["excluded"], [
            {"model_name": "Synthetic Left A", "source_file": "a.ppd",
             "reason": "synthetic: left out", "printer": True},
            {"model_name": "Synthetic Test B", "source_file": "b.ppd",
             "reason": "synthetic: test", "printer": False},
        ])
        written = json.loads(data_module.dumps(data))
        self.assertIsNone(written["models"][1]["maker_fix_reason"])
        self.assertIs(written["excluded"][1]["printer"], False)

    def test_signed_and_notarized_fields(self):  # package-signing 3.4
        data = self.build()
        self.assertIs(data["package"]["signed"], False)
        self.assertIs(data["package"]["notarized"], False)


if __name__ == "__main__":
    unittest.main()
