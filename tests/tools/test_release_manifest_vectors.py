"""tools/release/manifest.py against the suite manifest vectors in tests/vectors/suite/.

The vectors pin the format of releases/README.md. A reader in another
language runs the same files and must give the same results.
"""

import filecmp
import importlib.util
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VEC = os.path.join(ROOT, "tests", "vectors", "suite")
TOOL = os.path.join(ROOT, "tools", "release", "manifest.py")

_spec = importlib.util.spec_from_file_location("suite_manifest_under_test", TOOL)
manifest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(manifest)

KEYS = {"input", "expect", "problems"}
PREFIX = "::error::manifest: "


def read_vectors():
    vectors, cur = [], None
    with open(os.path.join(VEC, "vectors.ini"), encoding="utf-8") as f:
        for line in f.read().split("\n"):
            line = line.strip()
            if not line or line[0] in "#;":
                continue
            if line.startswith("[") and line.endswith("]"):
                head = line[1:-1]
                assert head.startswith("vector "), f"section {head!r}"
                cur = {"id": head[7:].strip()}
                vectors.append(cur)
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            assert cur is not None and key in KEYS and key not in cur, f"key {key!r}"
            cur[key] = value.strip()
    for v in vectors:
        assert "input" in v and v.get("expect") in ("ok", "refused"), v
        if "problems" in v:
            assert v["expect"] == "refused" and int(v["problems"]) > 0, v
    return vectors


VECTORS = read_vectors()
IDS = [v["id"] for v in VECTORS]


@pytest.mark.parametrize("v", VECTORS, ids=IDS)
def test_vector(v):
    path = os.path.join(VEC, v["input"])
    if v["expect"] == "ok":
        assert manifest.shape_errors(manifest.load(path)) == []
    elif "problems" in v:
        assert len(manifest.shape_errors(manifest.load(path))) == int(v["problems"])
    else:
        try:
            data = manifest.load(path)
        except manifest.ManifestError:
            return
        assert manifest.shape_errors(data) != []


@pytest.mark.parametrize("v", VECTORS, ids=IDS)
def test_command_line(v):
    r = subprocess.run([sys.executable, "-I", TOOL, "tags", "--manifest",
                        os.path.join(VEC, v["input"])], capture_output=True, text=True)
    if v["expect"] == "ok":
        assert r.returncode == 0, r.stdout
        return
    assert r.returncode == 1, r.stdout
    assert "Traceback" not in r.stderr, r.stderr
    errors = [line for line in r.stdout.splitlines() if line.startswith(PREFIX)]
    assert errors
    if "problems" in v:
        assert len(errors) == int(v["problems"]), errors


def test_generator_reproduces_the_committed_files(tmp_path):
    subprocess.run([sys.executable, os.path.join(VEC, "generate.py"), str(tmp_path)],
                   check=True)
    made = sorted(os.listdir(tmp_path))
    committed = sorted(n for n in os.listdir(VEC) if n != "generate.py" and n != "__pycache__")
    assert made == committed
    match, mismatch, errors = filecmp.cmpfiles(VEC, tmp_path, made, shallow=False)
    assert (mismatch, errors) == ([], [])


def test_both_results_have_vectors():
    results = [v["expect"] for v in VECTORS]
    assert results.count("ok") >= 1
    assert results.count("refused") >= 30


def test_every_file_is_a_vector():
    inputs = [v["input"] for v in VECTORS]
    for name in os.listdir(VEC):
        if name.endswith(".json"):
            assert inputs.count(name) == 1, name
    assert all(os.path.isfile(os.path.join(VEC, name)) for name in inputs)
