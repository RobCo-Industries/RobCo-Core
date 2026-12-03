"""tools/nightly/studio_cards.py: the cache layout, the boot file, the six
commands and the verdict.

A small script stands in for robco, and two more for the QEMU programs and
for make, so no test builds or boots anything. The nightly runs the real
robco on the real cards."""
import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "nightly"))
import studio_cards  # noqa: E402

QEMU = """#!/bin/sh
if [ "$1" = "--version" ]; then
    echo "QEMU emulator version 10.1.2 (stand-in)"
    echo "Copyright (c) 2003-2025 Fabrice Bellard and the QEMU Project developers"
fi
"""

MAKE = f"""#!{sys.executable}
import os, sys
args = sys.argv[1:]
where = "."
if "-C" in args:
    where = args[args.index("-C") + 1]
if "boot-json" in args:
    out = next(a.split("=", 1)[1] for a in args if a.startswith("BOOT_JSON="))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        f.write('{{"format": 1}}\\n')
else:
    os.makedirs(os.path.join(where, "build"), exist_ok=True)
    with open(os.path.join(where, "build", "fwstub.bin"), "wb") as f:
        f.write(b"stub")
"""

# The robco stand-in records each call and answers by the label of the call,
# from behave.json beside it. The environment it gets is closed, so it finds
# its files by its own place.
ROBCO = f"""#!{sys.executable}
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[1:]
card = os.path.basename(argv[2])
label = argv[1] + "-" + card.split("-")[1].split(".")[0] + ("-input" if "--input" in argv else "")
with open(os.path.join(here, "calls.jsonl"), "a") as f:
    # Python's locale coercion adds LC_CTYPE and macOS adds its text encoding.
    env = {{k: v for k, v in os.environ.items()
           if k not in ("LC_CTYPE", "__CF_USER_TEXT_ENCODING")}}
    f.write(json.dumps({{"argv": argv, "env": env, "label": label}}) + "\\n")
with open(os.path.join(here, "behave.json")) as f:
    behave = json.load(f).get(label, {{}})
if "touch" in behave:
    with open(argv[2], "ab") as f:
        f.write(b"X")
verdicts = behave.get("verdicts", [["layout", "", "held", ""]])
lines = behave.get("lines")
if lines is None:
    lines = [json.dumps({{"v": 1, "kind": "verdict", "check": c, "subject": s, "state": st,
                          "detail": d}}) for c, s, st, d in verdicts]
    count = lambda state: sum(1 for v in verdicts if v[2] == state)
    lines.append(json.dumps({{"v": 1, "kind": "result", "held": count("held"),
                              "failed": count("failed"), "not_run": count("not run")}}))
print("\\n".join(lines))
print("stderr of " + label, file=sys.stderr)
sys.exit(behave.get("rc", 0))
"""

LABELS = ["check-terminal", "check-pipboy", "boot-terminal", "boot-terminal-input",
          "boot-pipboy", "boot-pipboy-input"]


def script(path, text):
    path.write_text(text)
    path.chmod(0o755)
    return path


@pytest.fixture
def setup(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("qemu-system-arm", "qemu-system-aarch64"):
        script(bin_dir / name, QEMU)
    script(bin_dir / "make", MAKE)
    tool = tmp_path / "tool"
    tool.mkdir()
    robco = script(tool / "robco", ROBCO)
    (tool / "behave.json").write_text("{}")
    cards = {}
    for kind in ("terminal", "pipboy"):
        folder = tmp_path / f"card-{kind}"
        folder.mkdir()
        card = folder / f"robco-{kind}.img"
        card.write_bytes(kind.encode() * 1000)
        (folder / "SHA256SUMS").write_text(
            f"{hashlib.sha256(card.read_bytes()).hexdigest()}  {card.name}\n")
        cards[kind] = folder
    core = tmp_path / "core"
    (core / "tests" / "fwstub").mkdir(parents=True)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path / "home"),
           "TMPDIR": str(tmp_path), "SECRET": "must-not-reach-robco"}
    return {"tmp": tmp_path, "bin": bin_dir, "robco": robco, "tool": tool, "cards": cards,
            "core": core, "work": tmp_path / "work", "out": tmp_path / "out", "env": env}


def behave(s, **labels):
    (s["tool"] / "behave.json").write_text(json.dumps(labels))


def run(s, *extra, host="linux-x64", env=None):
    argv = ["--robco", str(s["robco"]), "--terminal", str(s["cards"]["terminal"]),
            "--pipboy", str(s["cards"]["pipboy"]), "--core", str(s["core"]),
            "--work", str(s["work"]), "--out", str(s["out"]), "--timeout", "7", *extra]
    return studio_cards.run(argv, environ=env or s["env"], host=host)


def calls(s):
    path = s["tool"] / "calls.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_the_cache_holds_one_qemu_tool(setup):
    cache = setup["tmp"] / "cache"
    studio_cards.lay_out_cache(str(cache), setup["env"]["PATH"], "linux-x64")
    tool = cache / "tools" / "qemu" / "10.1.2" / "linux-x64"
    assert tool.is_dir() and not tool.is_symlink()
    for name in ("qemu-system-arm", "qemu-system-aarch64"):
        link = tool / "bin" / name
        assert link.is_symlink()
        assert os.readlink(link) == str(setup["bin"] / name)
    marker = (tool / ".robco-archive").read_bytes()
    assert len(marker) == 65 and marker.endswith(b"\n")
    want = hashlib.sha256((setup["bin"] / "qemu-system-arm").read_bytes()).hexdigest()
    assert marker == want.encode() + b"\n"
    assert os.listdir(cache / "tools" / "qemu") == ["10.1.2"]


@pytest.mark.parametrize("line,version", [
    ("QEMU emulator version 10.1.2", "10.1.2"),
    ("QEMU emulator version 10.1.2 (Debian 1:10.1.2+ds-1)", "10.1.2"),
    ("QEMU emulator version 9.2.0 (v9.2.0)", "9.2.0"),
])
def test_the_version_comes_from_the_first_line(line, version):
    assert studio_cards.qemu_version(line + "\nCopyright\n") == version


def test_a_version_line_without_a_version_is_an_error():
    with pytest.raises(studio_cards.StudioError, match="version"):
        studio_cards.qemu_version("something else\n")


@pytest.mark.parametrize("system,machine,host", [
    ("Linux", "x86_64", "linux-x64"), ("Darwin", "arm64", "macos-arm64")])
def test_the_known_hosts(system, machine, host):
    assert studio_cards.host_name(system, machine) == host


@pytest.mark.parametrize("system,machine", [("Linux", "aarch64"), ("Darwin", "x86_64"),
                                            ("Windows", "AMD64")])
def test_an_unknown_host_is_an_error(system, machine):
    with pytest.raises(studio_cards.StudioError, match="no QEMU tool for the host"):
        studio_cards.host_name(system, machine)


def test_an_unknown_host_fails_the_run(setup, monkeypatch, capsys):
    monkeypatch.setattr(studio_cards.platform, "system", lambda: "Plan9")
    assert run(setup, host=None) == 1
    assert "no QEMU tool for the host" in capsys.readouterr().out
    assert calls(setup) == []


def test_the_boot_file_and_the_stub_land_beside_each_other(setup):
    work = setup["tmp"] / "w2"
    work.mkdir()
    studio_cards.boot_files(str(setup["core"]), str(work), setup["env"])
    assert json.loads((work / "boot.json").read_text()) == {"format": 1}
    assert (work / "boot").is_dir() and not (work / "boot").is_symlink()
    stub = work / "boot" / "fwstub.bin"
    assert stub.is_file() and not stub.is_symlink() and stub.read_bytes() == b"stub"


def test_six_commands_run_in_order_with_a_closed_environment(setup, capsys):
    s = setup
    behave(s)
    assert run(s) == 0, capsys.readouterr().out
    got = calls(s)
    assert [c["label"] for c in got] == LABELS
    work = str(s["work"])
    term = str(s["cards"]["terminal"])
    pip = str(s["cards"]["pipboy"])
    boot = os.path.join(work, "boot.json")
    assert [c["argv"] for c in got] == [
        ["card", "check", f"{term}/robco-terminal.img", "--sums", f"{term}/SHA256SUMS", "--json"],
        ["card", "check", f"{pip}/robco-pipboy.img", "--sums", f"{pip}/SHA256SUMS", "--json"],
        ["card", "boot", f"{term}/robco-terminal.img", "--boot", boot, "--timeout", "7", "--json"],
        ["card", "boot", f"{term}/robco-terminal.img", "--boot", boot, "--timeout", "7", "--input",
         "--json"],
        ["card", "boot", f"{pip}/robco-pipboy.img", "--boot", boot, "--timeout", "7", "--json"],
        ["card", "boot", f"{pip}/robco-pipboy.img", "--boot", boot, "--timeout", "7", "--input",
         "--json"],
    ]
    for c in got:
        assert c["env"] == {"PATH": s["env"]["PATH"], "HOME": s["env"]["HOME"],
                            "TMPDIR": s["env"]["TMPDIR"], "LANG": "C",
                            "ROBCO_CACHE": os.path.join(work, "cache")}


def test_all_held_passes_and_removes_the_work_folder(setup, capsys):
    s = setup
    assert run(s) == 0
    out = capsys.readouterr().out
    assert not s["work"].exists()
    for n, label in enumerate(LABELS, 1):
        assert (s["out"] / f"{n}-{label}.stdout").exists()
        assert (s["out"] / f"{n}-{label}.stderr").read_text() == f"stderr of {label}\n"
    assert out.count("1 held, 0 failed, 0 not run") == 6
    assert "studio_cards: robco agrees: every check held" in out


VERDICT_FAILED = [["layout", "", "held", ""], ["stage", "uos", "failed", "no boot marker"]]

# label, behaviour, text the output names
FAILURES = {
    "non-zero-exit": ("boot-terminal", {"rc": 4, "lines": []}, "exit code 4"),
    "failed-verdict-exit-0": ("boot-pipboy", {"verdicts": VERDICT_FAILED},
                              "failed stage uos: no boot marker"),
    "missing-result": ("check-pipboy", {"lines": [
        '{"v":1,"kind":"verdict","check":"layout","subject":"","state":"held","detail":""}']},
        "no result line"),
    "not-json": ("boot-terminal-input", {"lines": [
        '{"v":1,"kind":"result","held":0,"failed":0,"not_run":0}', "plain text"]},
        "a line that is no JSON object: plain text"),
    "json-not-object": ("check-terminal", {"lines": [
        '{"v":1,"kind":"result","held":0,"failed":0,"not_run":0}', "[1, 2]"]},
        "a line that is no JSON object"),
}


@pytest.mark.parametrize("case", sorted(FAILURES))
def test_each_failure_fails_and_names_the_command(setup, case, capsys):
    s = setup
    label, how, says = FAILURES[case]
    behave(s, **{label: how})
    assert run(s) == 1
    out = capsys.readouterr().out
    assert says in out, out
    n = LABELS.index(label) + 1
    assert f"::error::studio_cards: command {n} ({label}) failed" in out
    assert [c["label"] for c in calls(s)] == LABELS
    assert s["work"].exists()


def test_all_six_run_when_the_first_fails(setup, capsys):
    s = setup
    behave(s, **{"check-terminal": {"rc": 1, "verdicts": [["layout", "", "failed", "x"]]}})
    assert run(s) == 1
    assert [c["label"] for c in calls(s)] == LABELS
    out = capsys.readouterr().out
    assert out.count("::error::studio_cards: command") == 1


def test_a_card_that_fails_its_sums_is_not_read(setup, capsys):
    s = setup
    (s["cards"]["pipboy"] / "robco-pipboy.img").write_bytes(b"other")
    assert run(s) == 1
    assert "robco-pipboy.img does not match SHA256SUMS" in capsys.readouterr().out
    assert calls(s) == []


def test_a_card_missing_from_its_sums_is_not_read(setup, capsys):
    s = setup
    (s["cards"]["terminal"] / "SHA256SUMS").write_text("")
    assert run(s) == 1
    assert "SHA256SUMS does not list robco-terminal.img" in capsys.readouterr().out
    assert calls(s) == []


def test_a_card_changed_during_the_run_fails(setup, capsys):
    s = setup
    behave(s, **{"boot-terminal": {"touch": True}})
    assert run(s) == 1
    out = capsys.readouterr().out
    assert "robco-terminal.img changed during the run" in out
    assert [c["label"] for c in calls(s)] == LABELS
    assert s["work"].exists()


def test_a_check_not_run_alone_passes_and_is_listed(setup, capsys):
    s = setup
    behave(s, **{"boot-pipboy-input": {"verdicts": [
        ["layout", "", "held", ""], ["input", "uos login", "not run", "the boot ended"]]}})
    assert run(s) == 0
    out = capsys.readouterr().out
    assert "1 held, 0 failed, 1 not run" in out
    assert "not run input uos login: the boot ended" in out
    assert "studio_cards: robco agrees" in out


def test_the_checks_a_manifest_turns_on_are_named(setup, capsys):
    assert run(setup) == 0
    out = capsys.readouterr().out
    assert out.count("Not asked: manifest, version and commits") == 2


def test_the_summary_gets_the_blocks(setup, capsys):
    s = setup
    summary = s["tmp"] / "summary.md"
    summary.write_text("before\n")
    env = dict(s["env"], GITHUB_STEP_SUMMARY=str(summary))
    behave(s, **{"boot-pipboy": {"verdicts": VERDICT_FAILED}})
    assert run(s, "--studio-commit", "0123456789abcdef", env=env) == 1
    text = summary.read_text()
    assert text.startswith("before\n")
    assert "RobCo-Studio `0123456789ab`" in text
    for label in LABELS:
        assert label in text
    assert "failed stage uos: no boot marker" in text
    assert "SECRET" not in json.dumps(calls(s))


def test_a_work_folder_that_exists_is_refused(setup, capsys):
    setup["work"].mkdir()
    assert run(setup) == 1
    assert "already exists" in capsys.readouterr().out
