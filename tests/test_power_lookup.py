from __future__ import annotations
# The model name alone leads to the driver (power Requirement 8).
#
# The site here is written by resurrect.site from a synthetic Data_File in
# the shape of the maintainers' carps-cups build: the driver id and source
# come from recipes/carps-cups/recipe.json, the model names are written
# here. The find command is taken from SKILL.md as the agent reads it, and
# run with the Builder_Copy against that site folder. Nothing is fetched.
import contextlib
import io
import json
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from typing import List, Tuple

from hypothesis import given, settings
from hypothesis import strategies as st

from resurrect import system
from resurrect.builder import find
from resurrect.builder.errors import Stop
from resurrect.site.__main__ import main as site_main
from tests.site_inputs import SETTINGS_FOLDER, SiteInputs, synthetic_data
from tests.test_power_skill import SKILL_DIR, flat, split_skill

ROOT = Path(__file__).resolve().parent.parent
COPY = SKILL_DIR / "scripts"
RECIPE = json.loads((ROOT / "recipes" / "carps-cups" / "recipe.json").read_text(encoding="utf-8"))
SERVED = ["Canon MF3110", "Canon MF5730", "Canon FP-L170/MF350/L380/L398"]
LEFT_OUT = ("Canon MF3200 Series",
            "Needs the libtiff library for G4 compression, which this package does not include.")

# What the agent must never ask the User for, or tell the User to copy.
TECHNICAL_ASKS = ["system_profiler", "product ID", "vendor ID", "USB ID",
                  "copy those lines", "copy the lines", "paste"]


def carps_data() -> dict:
    data = synthetic_data()
    driver_id, version = RECIPE["id"], RECIPE["package_version"]
    data["driver"].update({k: RECIPE[k] for k in ("id", "name", "credit", "source",
                                                  "commit", "licence")})
    data["driver"]["commit_url"] = RECIPE["commit_url"].replace("{commit}", RECIPE["commit"])
    package = data["package"]
    package["file"] = f"resurrect-{driver_id}-{version}.pkg"
    package["version"] = version
    package["identifiers"] = [f"{package['identifier_prefix']}.{driver_id}.{part}"
                              for part in ("filter", "ppds", "docs")]
    data["source_archive"]["file"] = f"{driver_id}-{RECIPE['commit']}.tar.gz"
    models, installed = [], []
    for name in SERVED:
        stem = re.sub(r"[^A-Za-z0-9]+", "-", name.split(" ", 1)[1])
        settings_file = f"Resurrect-{driver_id}-{stem}.ppd.gz"
        installed.append({"path": SETTINGS_FOLDER + settings_file, "mode": "644"})
        models.append({"model_name": name, "manufacturer": "Canon",
                       "use_name": f"{name} (Resurrect)", "settings_file": settings_file,
                       "product": None, "device_id": None, "hand_written": False,
                       "maker_fix_reason": None})
    installed += [
        {"path": f"/Library/Printers/Resurrect/{driver_id}/{RECIPE['licence']['file']}",
         "mode": "644"},
        {"path": f"/Library/Printers/Resurrect/{driver_id}/SOURCE.txt", "mode": "644"},
        {"path": f"/usr/libexec/cups/filter/{RECIPE['filter']['install_base']}-{version}",
         "mode": "755"},
    ]
    data["installed"] = installed
    data["models"] = models
    data["excluded"] = [{"model_name": LEFT_OUT[0], "source_file": "carps.drv",
                         "reason": LEFT_OUT[1], "printer": True}]
    return data


def find_command() -> List[str]:
    """The find command line from SKILL.md, as argument words."""
    _, body = split_skill()
    lines = [line for block in re.findall(r"```\n(.*?)```", body, re.S)
             for line in block.split("\n") if " resurrect.builder find " in line]
    if len(lines) != 1:
        raise AssertionError(f"SKILL.md has {len(lines)} find command lines, not 1")
    return shlex.split(lines[0])


class LookupFromTheSkill(unittest.TestCase):
    """The command written in SKILL.md, run with the Builder_Copy."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.inputs = SiteInputs(carps_data())
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = site_main([str(cls.inputs.data_file), "--out", str(cls.inputs.out),
                              "--recipes", str(cls.inputs.recipes)])
        if code != 0:
            raise AssertionError(out.getvalue())

    @classmethod
    def tearDownClass(cls) -> None:
        cls.inputs._temp.cleanup()

    def run_find(self, model: str) -> Tuple[int, str, str]:
        words = find_command()
        env = [w.replace("<skill>", str(SKILL_DIR)) for w in words if "=" in w.split(" ")[0]
               and w.split("=", 1)[0].isupper()]
        rest = words[len(env):]
        self.assertEqual(rest[:3], ["python3", "-m", "resurrect.builder"])
        args = [sys.executable] + rest[1:]
        args = [model if w == "<model>" else w for w in args]
        self.assertIn(model, args, "the command must take the model as the User wrote it")
        with tempfile.TemporaryDirectory() as workspace:
            result = system.run(["/usr/bin/env", "-i"] + env + args
                                + ["--site", str(self.inputs.out)], timeout=60, cwd=workspace)
            self.assertEqual(list(Path(workspace).iterdir()), [])
        return result.returncode, result.stdout.decode(), result.stderr.decode()

    def test_skill_runs_the_copy(self) -> None:
        env = [w for w in find_command() if w.startswith("PYTHONPATH=")]
        self.assertEqual(env, ['PYTHONPATH=<skill>/scripts'])

    def test_canon_mf3110_leads_to_the_driver(self) -> None:
        code, out, err = self.run_find("Canon MF3110")
        self.assertEqual(code, 0, err)
        self.assertIn("Found: Canon MF3110\n", out)
        self.assertIn(f"  Driver: {RECIPE['id']}\n", out)
        self.assertRegex(out, r"  Page: .*canon-mf3110\.html\n")
        self.assertIn(f"  Recipe: {find.RECIPES}{RECIPE['id']}/recipe.json\n", out)
        self.assertEqual(out.count("Found: "), 1)

    def test_the_name_as_people_write_it(self) -> None:
        for model in ("canon mf3110", "Canon MF-3110", "MF 3110",
                      "Canon i-SENSYS MF3110", "my printer is a Canon MF3110"):
            code, out, err = self.run_find(model)
            self.assertEqual(code, 0, f"{model}: {err}")
            self.assertIn("Found: Canon MF3110\n", out, model)

    def test_a_similar_model_is_not_a_match(self) -> None:
        for model in ("Canon MF3111", "Canon MF311", "Canon 3110 MF5"):
            code, out, _ = self.run_find(model)
            self.assertEqual(code, 1, model)
            self.assertIn("Not in the printagain model list.\n", out, model)

    def test_left_out_model_gives_the_reason(self) -> None:
        code, out, _ = self.run_find("Canon MF3200")
        self.assertEqual(code, 1)
        self.assertIn(f"Left out: {LEFT_OUT[0]}\n  Reason: {LEFT_OUT[1]}\n", out)

    def test_one_of_several_names(self) -> None:
        code, out, _ = self.run_find("Canon L380")
        self.assertEqual(code, 0)
        self.assertIn("Found: Canon FP-L170/MF350/L380/L398\n", out)

    def test_a_maker_alone_is_not_a_model(self) -> None:
        code, out, err = self.run_find("Canon")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("Stopped at find:", err)
        self.assertIn("Ask the User what it says on the front of the printer.", err)


class SkillOrder(unittest.TestCase):
    """The lookup comes first, and asks the User for the model only."""

    def setUp(self) -> None:
        _, self.body = split_skill()
        self.flat = flat(self.body)

    def position(self, heading: str) -> int:
        match = re.search(r"(?m)^## " + re.escape(heading), self.body)
        self.assertIsNotNone(match, heading)
        return match.start()

    def test_lookup_before_tools_and_source(self) -> None:
        lookup = self.position("Step 2: find the driver from the model name")
        self.assertLess(self.position("Step 1: find the builder"), lookup)
        self.assertLess(lookup, self.position("Step 3: check the tools"))
        self.assertLess(lookup, self.position("Step 4: read the source"))

    def test_rules(self) -> None:
        for sentence in [
            "The model name is all the User has to give.",
            "Never name a driver, a protocol or a printer language from memory, not even as a guess.",
            "Never ask the User for technical facts: no driver names, URLs, protocol names, "
            "USB or device IDs, and no Terminal output to copy.",
            'If the User has not named the model, ask in these words: '
            '"What does it say on the front of your printer?"',
            "Stop at the first lookup that finds it, and keep the page where you found it.",
            "Do not suggest a driver for a similar model. Ask nothing technical.",
        ]:
            self.assertIn(sentence, self.flat)

    def test_lookups_in_order(self) -> None:
        names = ["### 1. The printagain model list", "### 2. OpenPrinting",
                 "### 3. The driver project's own model list", "### 4. A general web search"]
        places = [self.body.find(n) for n in names]
        self.assertNotIn(-1, places)
        self.assertEqual(places, sorted(places))
        self.assertIn(find.SITE, self.body)

    def test_no_technical_question(self) -> None:
        for words in TECHNICAL_ASKS:
            self.assertNotIn(words.lower(), self.body.lower(), words)

    def test_description_says_look_up_first(self) -> None:
        front, _ = split_skill()
        self.assertIn("model name alone", front["description"])
        self.assertIn("never guess a driver or protocol from memory", front["description"])


_SEPARATORS = st.sampled_from(["", " ", "-"])


class MatchProperty(unittest.TestCase):
    # Feature: power, Property 3: A model is found by its own name
    @settings(max_examples=200)
    @given(maker=st.sampled_from(["Acme", "Zeta"]),
           letters=st.text(alphabet="ABCDEFGHKLMNPQRSTUVW", min_size=1, max_size=3),
           number=st.integers(min_value=1, max_value=99999),
           sep=_SEPARATORS, upper=st.booleans())
    def test_found_in_any_case_and_spacing(self, maker, letters, number, sep, upper) -> None:
        name = f"{maker} {letters}{number}"
        entries = [find.Entry(name, True), find.Entry(f"{maker} {letters}{number + 1}", True)]
        query = f"{maker} {letters}{sep}{number}"
        query = query.upper() if upper else query.lower()
        self.assertEqual([e.name for e in find.lookup(query, entries)], [name])

    # Feature: power, Property 3: A model is found by its own name
    @settings(max_examples=200)
    @given(words=st.lists(st.text(alphabet="abcdefgh -/", max_size=8), max_size=4))
    def test_no_number_stops(self, words) -> None:
        with self.assertRaises(Stop):
            find.lookup(" ".join(words), [find.Entry("Acme X1", True)])


if __name__ == "__main__":
    unittest.main()
