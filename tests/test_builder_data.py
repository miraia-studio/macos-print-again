from __future__ import annotations
# Property test for data.write_data: a Data_File written and read back is
# equal. The dicts have the shape of the Data_File in design.md, filled with
# synthetic values: non-ASCII and Latin-1 text, null product and device_id,
# booleans and sizes. Nothing here runs an external command.
import json
import tempfile
import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect.builder import data as data_module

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
    "hand_written": st.booleans(),
})
EXCLUDED = st.fixed_dictionaries({"model_name": TEXT, "source_file": TEXT, "reason": TEXT})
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


if __name__ == "__main__":
    unittest.main()
