"""PIPOS_ABI.md states the ABI major of tools/rimg.py and tells no history of other versions."""

import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import rimg  # noqa: E402

with open(os.path.join(ROOT, "docs", "spec", "PIPOS_ABI.md"), encoding="utf-8") as f:
    SPEC = f.read()

HISTORY = re.compile(
    r"since ABI|from ABI|before ABI|added in ABI|up to 1\.\d|before 1\.\d|since 1\.\d"
    r"|ABI 1\.[1-9]|ABI 2\.|0x0002000\d|0x0001000[1-9]|major 2|2\.x|2\.0 draft", re.I)


def test_the_spec_states_the_abi_of_the_tools():
    major = rimg.ABI_MAJOR["ROM1"]
    assert rimg.ABI_MAJOR["ROBCO78"] == major
    assert f"The ABI version is {major}.0, `abi_version = 0x{major << 16:08x}`" in SPEC


def test_the_spec_holds_no_history_of_other_versions():
    hits = [f"{n}: {line.strip()[:80]}" for n, line in enumerate(SPEC.splitlines(), 1)
            if HISTORY.search(line)]
    assert hits == []


def test_the_changes_table_has_one_row():
    rows = re.findall(r"^\| (\d+\.\d+) \|", SPEC[SPEC.index("## Changes"):], re.M)
    assert rows == ["1.0"]
