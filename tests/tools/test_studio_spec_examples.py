"""The examples in the Studio specs are valid under the rules the specs state.

Covers docs/spec/STUDIO_CLI.md, STUDIO_PROJECT.md and SDK_PACKAGE.md: the
JSON lines of each command, the error code table and the order of checks,
the scenario files, the manifests, the lock and its writer, the package
files, the index and its resolver, RUNNER.CFG and the runner ROM's marker
lines with the key of a run. It also holds the boot.json example of
TESTING.md and the PBM number rule of IMAGE_FORMAT.md to their rules.
RobCo-Studio reads these formats too, but this test holds the examples to
the text: each closed table of the specs, such as the flag shapes, the
feature list, the code table and the plain names, is checked against the
examples that use it.
"""

import json
import pathlib
import re

import pytest

try:
    import tomllib
except ModuleNotFoundError:
    # Python 3.9 and 3.10: tomli is the parser that became tomllib, and
    # tests/requirements.txt installs it there. No test here skips for want of it.
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        raise ModuleNotFoundError(
            "no TOML parser: run make venv to install tomli from tests/requirements.txt") from None

SPEC = pathlib.Path(__file__).resolve().parents[2] / "docs" / "spec"
CLI = (SPEC / "STUDIO_CLI.md").read_text(encoding="utf-8")
PROJECT = (SPEC / "STUDIO_PROJECT.md").read_text(encoding="utf-8")
PACKAGE = (SPEC / "SDK_PACKAGE.md").read_text(encoding="utf-8")

# The keys of each kind of JSON line, after "v" and "kind", in table order.
LINE_KEYS = {
    "step": ["step", "item", "state"],
    "diagnostic": ["program", "text"],
    "item": ["type", "name", "version", "host", "installed", "offered"],
    "serial": ["t_ms", "text"],
    "scenario": ["name", "state", "board", "outcome", "failed_step", "updated", "ms"],
    "check": ["scenario", "index", "action", "ok", "reason", "detail", "ms"],
    "error": ["code", "detail", "exit"],
    "verdict": ["check", "subject", "state", "detail"],
}
PIXEL_KEYS = ["x", "y", "want", "got", "count"]
# The keys a result line adds after "command", "ok" and "exit".
RESULT_OK_KEYS = {
    "": [],
    "sdk list": ["count"],
    "sdk install": ["packages", "tools"],
    "new": ["template", "name", "path", "files"],
    "update": [],
    "build": ["tape", "elf", "size", "sha256", "abi", "gcc", "sources"],
}
RESULT_ALWAYS_KEYS = {
    "run": ["outcome", "board", "line", "tape_result", "tape_rc", "ms"],
    "test": ["scenarios", "passed", "failed", "updated"],
    "card check": ["chain", "held", "failed", "not_run"],
    "card boot": ["chain", "board", "held", "failed", "not_run", "ms"],
}
STEPS = {"resolve", "download", "verify", "install", "compile", "link", "objcopy", "seal",
         "card", "boot"}
ACTIONS = {"expect": str, "press": str, "release": str, "tap": str, "dial": int,
           "sleep_ms": int, "screen": str, "exit": int}
KEY_NAMES = {"up", "down", "left", "right", "select", "back", "dial_push"}
NAME_RE = re.compile(r"[a-z0-9_-]{1,32}")
CODE_PREFIXES = ("usage", "project", "manifest", "lock", "new", "run", "test", "package",
                 "index", "sdk", "tool", "firmware", "cache", "templates", "build", "sim",
                 "guest", "io", "internal", "card", "boot")


def blocks(text, lang):
    """The fenced blocks of `text` whose info string is `lang`, each ending in a line feed."""
    out = []
    current = None
    for line in text.split("\n"):
        if current is None:
            if line.startswith("```"):
                current = (line[3:].strip(), [])
        elif line == "```":
            if current[0] == lang:
                out.append("".join(x + "\n" for x in current[1]))
            current = None
        else:
            current[1].append(line)
    assert current is None, "a fence is left open"
    return out


def error_codes():
    """{code: exit} from the table of "Error codes" in STUDIO_CLI.md."""
    table = CLI[CLI.index("### Error codes"):CLI.index("## JSON lines")]
    codes = {}
    for cell, exit_code in re.findall(r"^\| (`[^|]*) \| (\d+) \|", table, re.M):
        for code in re.findall(r"`([^`]+)`", cell):
            assert code not in codes, f"{code} is listed twice"
            codes[code] = int(exit_code)
    return codes


def exit_codes():
    table = CLI[CLI.index("## Exit codes"):CLI.index("### Error codes")]
    return {int(n) for n in re.findall(r"^\| (\d+) \| `", table, re.M)}


def json_line_runs():
    """Each json block of STUDIO_CLI.md as a list of (raw line, object)."""
    runs = []
    for block in blocks(CLI, "json"):
        lines = [x for x in block.split("\n") if x]
        runs.append([(x, json.loads(x)) for x in lines])
    assert len(runs) >= 10
    return runs


def test_error_code_table_is_complete_and_consistent():
    codes = error_codes()
    exits = exit_codes()
    assert exits == set(range(11))
    assert set(codes.values()) <= exits
    for code in codes:
        assert code.split(":")[0] in CODE_PREFIXES, code
    # Every code the three specs name in backticks is in the table.
    named = set()
    for text in (CLI, PROJECT, PACKAGE):
        for code in re.findall(r"`((?:%s): [a-z][a-z ]*[a-z])`" % "|".join(CODE_PREFIXES), text):
            named.add(code)
    assert named, "the code pattern matches nothing"
    assert named - set(codes) == set()


def test_every_json_line_follows_its_table():
    for run in json_line_runs():
        for raw, obj in run:
            keys = list(obj)
            assert keys[:2] == ["v", "kind"], raw
            assert obj["v"] == 1, raw
            assert "\n" not in raw and "\r" not in raw
            kind = obj["kind"]
            rest = keys[2:]
            if kind == "result":
                assert rest[:3] == ["command", "ok", "exit"], raw
                command = obj["command"]
                assert obj["ok"] is (obj["exit"] == 0), raw
                if command in RESULT_ALWAYS_KEYS:
                    assert rest[3:] == RESULT_ALWAYS_KEYS[command], raw
                else:
                    assert rest[3:] == (RESULT_OK_KEYS[command] if obj["ok"] else []), raw
                    assert command != "" or obj["exit"] == 2, raw
            elif kind == "check" and obj["reason"] == "pixels":
                assert rest == LINE_KEYS["check"] + PIXEL_KEYS, raw
                assert re.fullmatch(r"#[0-9a-f]{6}", obj["want"]), raw
                assert re.fullmatch(r"#[0-9a-f]{6}", obj["got"]), raw
            else:
                assert rest == LINE_KEYS[kind], raw
            if kind == "step":
                assert obj["step"] in STEPS and obj["state"] in ("start", "done", "skip"), raw
            for value in obj.values():
                assert not isinstance(value, float), raw


def test_every_run_ends_with_one_result_and_names_its_error():
    codes = error_codes()
    for run in json_line_runs():
        objs = [o for _, o in run]
        assert [o["kind"] for o in objs].count("result") == 1
        result = objs[-1]
        assert result["kind"] == "result"
        errors = [o for o in objs if o["kind"] == "error"]
        if result["exit"] == 0:
            assert errors == []
            continue
        assert errors == [objs[-2]], "one error line, right before the result"
        error = errors[0]
        assert error["exit"] == result["exit"]
        assert "\n" not in error["detail"]
        wanted = codes[error["code"]]
        if error["code"] == "test: failed":
            assert error["exit"] in (1, 7)
        else:
            assert error["exit"] == wanted, error


def test_steps_open_and_close_in_order():
    for run in json_line_runs():
        open_step = None
        for raw, obj in run:
            if obj["kind"] != "step":
                continue
            ident = (obj["step"], obj["item"])
            if obj["state"] == "start":
                assert open_step is None, raw
                open_step = ident
            elif obj["state"] == "done":
                # A block that shows only the end of a run may start inside a step.
                assert open_step in (ident, None), raw
                open_step = None
            else:
                assert open_step is None, raw


def runs_of(run):
    """The runs of one `robco test` block: (done line, its check lines), told apart by position."""
    runs, checks = [], []
    for _, o in run:
        if o["kind"] == "scenario" and o["state"] == "start":
            checks = []
        elif o["kind"] == "check":
            checks.append(o)
        elif o["kind"] == "scenario":
            assert all(c["scenario"] == o["name"] for c in checks), o
            runs.append((o, checks))
            checks = []
    return runs


def test_test_command_examples_add_up():
    boards_seen = set()
    for run in json_line_runs():
        result = run[-1][1]
        if result["command"] != "test":
            continue
        assert result["passed"] + result["failed"] == result["scenarios"]
        runs = runs_of(run)
        assert len(runs) == result["scenarios"], "one run per scenario and board"
        assert sum(o["outcome"] == "passed" for o, _ in runs) == result["passed"]
        assert sum(o["updated"] for o, _ in runs) == result["updated"]
        assert len({(o["name"], o["board"]) for o, _ in runs}) == len(runs)
        for o, checks in runs:
            failed = [c for c in checks if not c["ok"]]
            assert o["failed_step"] == (failed[0]["index"] if failed else 0)
            if o["outcome"] == "simulator":
                assert all(c["reason"] == "simulator" for c in failed), o
            else:
                assert (o["outcome"] == "passed") == (not failed), o
            boards_seen.add(o["board"])
        # The images of a scenario are written after its last board, and only when every
        # board passed.
        for name in {o["name"] for o, _ in runs}:
            mine = [o for o, _ in runs if o["name"] == name]
            assert all(o["updated"] == 0 for o in mine[:-1]), name
            if any(o["outcome"] != "passed" for o in mine):
                assert mine[-1]["updated"] == 0, name
        for _, o in run:
            if o["kind"] == "scenario" and o["state"] == "start":
                assert (o["outcome"], o["failed_step"], o["updated"], o["ms"]) == ("", 0, 0, 0)
    assert len(boards_seen) >= 2, "an example runs one scenario on two boards"


def test_golden_images_are_shared_by_every_board():
    golden = section(CLI, "Golden images")
    assert "| Path | `tests/golden/SCENARIO/NAME.png`" in golden
    assert "| Boards | One image per screen, shared by every board." in golden
    assert "One image for every board" not in CLI, "the row that read both ways"
    # No golden path of the three specs has a board in it.
    boards = ("raspi0", "raspi1ap", "raspi2b", "raspi3b")
    paths = {m for text in (CLI, PROJECT, PACKAGE)
             for m in re.findall(r"tests/golden/[A-Za-z0-9_/-]+\.png", text)}
    assert len(paths) >= 4
    for path in paths:
        parts = path.split("/")
        assert len(parts) == 4 and not set(parts) & set(boards), path
    # A capture that failed is kept under build/, with its board, so two boards never
    # write one file.
    kept = {m for m in re.findall(r"build/test/[A-Za-z0-9_/-]+\.png", CLI)}
    assert kept and all(len(k.split("/")) == 5 for k in kept), kept
    assert any(k.split("/")[3] in boards for k in kept)
    # The command line of robco test is written the same way in every place.
    form = "robco test [SCENARIO...] [--update-golden] [--board BOARD[,BOARD...]] [--index LOCATION]"
    assert CLI.count(form) == 2 and "[--board BOARD] [--index LOCATION]` | Builds, then runs" not in CLI
    # Each case of the table says what happens with and without --update-golden.
    rows = [r for r in golden.split("\n") if r.startswith("| The ")]
    assert len(rows) == 4 and all(len(r.strip("|").split("|")) == 3 for r in rows)
    assert "test: golden" in rows[0] and "test: failed" in rows[3]


def check_scenario(doc):
    assert set(doc) <= {"format", "timeout_ms", "step"}
    assert doc["format"] == 1
    assert 1000 <= doc.get("timeout_ms", 120000) <= 3600000
    steps = doc["step"]
    assert 1 <= len(steps) <= 256
    for i, step in enumerate(steps):
        actions = [k for k in step if k in ACTIONS]
        assert len(actions) == 1, step
        action = actions[0]
        value = step[action]
        assert type(value) is ACTIONS[action], step
        assert set(step) <= {action, "timeout_ms"}, step
        if "timeout_ms" in step:
            assert action in ("expect", "exit") and 1 <= step["timeout_ms"] <= 600000, step
        if action in ("press", "release", "tap"):
            assert value in KEY_NAMES, step
        elif action == "dial":
            assert value != 0 and -1000000 <= value <= 1000000, step
        elif action == "sleep_ms":
            assert 1 <= value <= 60000, step
        elif action == "screen":
            assert NAME_RE.fullmatch(value), step
        elif action == "expect":
            data = value.encode()
            assert 1 <= len(data) <= 200 and all(0x20 <= b != 0x7F for b in data), step
        elif action == "exit":
            assert 0 <= value <= 255 and i == len(steps) - 1, step
    return steps


def test_scenario_examples_follow_the_step_rules():
    scenarios = [tomllib.loads(b) for b in blocks(CLI, "toml") + blocks(PACKAGE, "toml")
                 if "[[step]]" in b]
    assert len(scenarios) == 2
    used = set()
    for doc in scenarios:
        used |= {k for step in check_scenario(doc) for k in step if k in ACTIONS}
    assert used == set(ACTIONS), "the examples show every kind of step"


def toml_1_0(text):
    """`text` with the forms that only TOML 1.1 has rewritten into TOML 1.0."""
    def one_line(m):
        body = re.sub(r"\s*\n\s*", " ", m[1]).strip()
        return "{ " + body.rstrip(",").strip() + " }"
    text = re.sub(r"\{([^{}]*\n[^{}]*)\}", one_line, text)
    text = re.sub(r"\\x([0-9A-Fa-f]{2})", r"\\u00\1", text)
    return text.replace("\\e", "\\u001B")


def test_toml_1_1_example_means_the_first_manifest():
    for text in (PROJECT, CLI):
        assert "TOML 1.0 in" not in text and "not TOML 1.0" not in text
    plain = next(tomllib.loads(b) for b in blocks(PROJECT, "toml") if "[project]" in b)
    newer = next(b for b in blocks(PROJECT, "toml") if "project = {" in b)
    # It uses forms that only TOML 1.1 has: an inline table over lines, a last comma, \xHH.
    assert re.search(r"\{\n", newer) and re.search(r",\n\}", newer) and "\\x70" in newer
    try:
        parsed = tomllib.loads(newer)
    except tomllib.TOMLDecodeError:
        parsed = tomllib.loads(toml_1_0(newer))    # this Python reads TOML 1.0 only
    assert parsed == plain
    # The order of keys carries no meaning: this example does not start with format.
    assert list(parsed)[0] != "format" and list(plain)[0] == "format"
    assert "first key" not in PROJECT.replace("need not be the first key", "")
    # What the tool writes stays in the forms both versions share.
    for block in blocks(PROJECT, "toml") + blocks(PACKAGE, "toml") + blocks(CLI, "toml"):
        if block != newer:
            assert toml_1_0(block) == block and "\\e" not in block


def test_manifest_examples_parse_and_hold_only_known_keys():
    known = {"project": {"name", "title", "version", "kind", "subtype", "icon"},
             "target": {"platform", "abi"}, "build": {"backend", "sources"}}
    manifests = [tomllib.loads(b) for b in blocks(PROJECT, "toml") + blocks(PACKAGE, "toml")
                 if "[project]" in b]
    assert len(manifests) == 3
    names = set()
    for doc in manifests:
        assert set(doc) == {"format", "project", "target", "build"}
        assert doc["format"] == 1
        for table, keys in known.items():
            assert set(doc[table]) <= keys, doc[table]
        sources = doc["build"]["sources"]
        assert 1 <= len(sources) <= 256 and all(type(s) is str for s in sources)
        assert all("*" not in s.rsplit("/", 1)[0] for s in sources if "/" in s), \
            "a star only in the last component"
        assert doc["build"].get("backend", "robco") == "robco"
        names.add(doc["project"]["name"])
    # The template's manifest holds the token, the other two a real name.
    assert names == {"PIPES", "CULVERT", "@NAME@"}
    culvert = next(d for d in manifests if d["project"]["name"] == "CULVERT")
    assert culvert["build"]["sources"] == ["main.c", "game.c", "logic.c", "draw.c", "input.c"]
    # The limit of sources is stated once as a range and once per end.
    build = section(PROJECT, "[build]")
    assert "| 1 to 256 patterns, each a path pattern |" in build
    assert "`sources` holds 1 to 256 patterns." in build
    assert "| `[]` | `manifest: sources`" in build and "| 257 entries or more | `manifest: sources`" in build


def test_template_tokens_are_only_name():
    template = next(b for b in blocks(PACKAGE, "toml") if "@NAME@" in b)
    assert set(re.findall(r"@[A-Z_]+@", template)) == {"@NAME@"}
    filled = tomllib.loads(template.replace("@NAME@", "PIPES"))
    assert filled["project"]["name"] == "PIPES"


def package_json(marker):
    found = [json.loads(b) for b in blocks(PACKAGE, "json") if marker in b]
    assert len(found) == 1, marker
    return found[0]


VERSION = r"(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})"
HOST = r"[a-z][a-z0-9-]{0,31}"
KNOWN_FORMATS = {"rimg", "flags", "boot", "runner", "templates", "project", "scenario"}


def index_entry(name):
    return next(e for e in package_json('"packages"')["packages"] if e["name"] == name)


def test_sdk_json_and_index_name_the_same_tools():
    sdk = package_json('"firmware"')
    index = package_json('"packages"')
    tools = sdk["tools"]
    assert [t["name"] for t in tools] == ["gcc", "qemu"]
    assert all(set(t) == {"name", "version"} for t in tools)
    assert index_entry("pipos")["tools"] == tools
    offered = {(t["name"], t["version"]) for t in index["tools"]}
    assert {(t["name"], t["version"]) for t in tools} <= offered
    assert sdk["formats"] == {"rimg": 1, "flags": 1, "boot": 1, "runner": 1}
    assert [f["path"] for f in sdk["files"]] == sorted(f["path"] for f in sdk["files"])


def test_sdk_json_examples_equal_their_index_entries():
    """The fields of "What must equal the index entry", and "Which package carries which field"."""
    for marker, name in (('"firmware"', "pipos"), ('"RobCo-Reel"', "templates")):
        sdk = package_json(marker)
        entry = index_entry(name)
        assert sdk["format"] == 1 and sdk["name"] == name
        for field in ("name", "version", "abi", "tools", "formats"):
            assert sdk.get(field) == entry.get(field), (name, field)
        assert sdk.get("requires", []) == entry.get("requires", [])
        assert re.fullmatch(VERSION, sdk["version"])
        assert set(sdk["formats"]) <= KNOWN_FORMATS and set(sdk["formats"].values()) == {1}
        for field in ("abi", "tools", "firmware"):
            assert (field in sdk) == (name == "pipos"), (name, field)
        if name == "pipos":
            assert sdk["abi"] == sdk["version"].rsplit(".", 1)[0]
        paths = [f["path"] for f in sdk["files"]]
        assert all(a.encode() < b.encode() for a, b in zip(paths, paths[1:])), "sorted, none twice"
        assert set(entry) <= {"name", "version", "abi", "requires", "tools", "formats", "url", "size",
                              "sha256"}
        assert {"name", "version", "formats", "url", "size", "sha256"} <= set(entry)
    # The templates package holds the files that templates.json lists, and nothing else.
    templates = package_json('"substitute"')
    listed = {f"{t['id']}/{f['path']}" for t in templates["templates"] for f in t["files"]}
    paths = {f["path"] for f in package_json('"RobCo-Reel"')["files"]}
    assert paths == listed | {"templates.json", "LICENSES/MIT.txt"}
    index = package_json('"packages"')
    keys = [(e["name"], e["version"]) for e in index["packages"]]
    assert len(keys) == len(set(keys))
    for tool in index["tools"]:
        assert tool["name"] in ("gcc", "qemu")
        assert re.fullmatch(r'[!-~]{1,64}', tool["version"]) and not set('"\\') & set(tool["version"])
        for host, archive in tool["archives"].items():
            assert re.fullmatch(HOST, host), host
            assert set(archive) == {"url", "size", "sha256", "root"}


def section(text, heading, level="###"):
    """The text of one section, from its heading to the next heading of that level or above."""
    start = text.index(f"{level} {heading}\n")
    end = min((i for i in (text.find("\n" + "#" * n + " ", start + 1)
                           for n in range(2, len(level) + 1)) if i != -1), default=len(text))
    return text[start:end]


def test_sdk_json_lists_the_files_of_the_layout_table():
    layout = section(PACKAGE, "Layout of pipos")
    first, second = layout.split("The headers are the whole of")[:2]
    paths = set(re.findall(r"^\| `([^`]+)` \|", first, re.M))
    headers = set(re.findall(r"^\| `([a-z0-9]+\.h)` \|", second, re.M))
    assert len(headers) == 10 and "pip.h" in headers and "pipos.h" not in headers
    assert "include/pipos/*.h" in paths
    paths = (paths - {"include/pipos/*.h", "sdk.json"}) | {f"include/pipos/{h}" for h in headers}
    sdk = package_json('"firmware"')
    listed = [f["path"] for f in sdk["files"]]
    assert set(listed) == paths and len(listed) == len(paths)
    assert listed == sorted(listed, key=str.encode), "files is sorted by path in byte order"
    assert all(re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) and f["size"] > 0 for f in sdk["files"])
    # Every path of flags.json is a file of the package.
    flags = package_json('"cflags"')
    for path in [flags["crt0"], *flags["libs"], *flags["linker_scripts"].values()]:
        assert path in paths, path
    assert all(any(p.startswith(d + "/") for p in paths) for d in flags["include_dirs"])
    # The header the template includes ships in the package.
    includes = set(re.findall(r"includes `<(pipos/[a-z0-9]+\.h)>`", PACKAGE))
    assert includes == {"pipos/pip.h"}
    assert all(f"include/{i}" in paths for i in includes)


def test_lock_example_pins_the_tools_the_package_names():
    lock = next(tomllib.loads(b) for b in blocks(PROJECT, "toml") if "[[package]]" in b)
    sdk = package_json('"firmware"')
    assert {t["name"]: t["version"] for t in lock["tool"]} == \
        {t["name"]: t["version"] for t in sdk["tools"]}


def test_templates_json_example_is_sorted_and_matches_the_file_table():
    doc = package_json('"substitute"')
    assert doc["format"] == 1
    ids = [t["id"] for t in doc["templates"]]
    assert ids == sorted(ids) == ["holotape-c"]
    for t in doc["templates"]:
        assert set(t) == {"id", "title", "description", "kind", "files"}
        assert re.fullmatch(r"[a-z][a-z0-9-]{0,31}", t["id"])
        paths = [f["path"] for f in t["files"]]
        assert paths == sorted(paths, key=str.encode)
        assert all(set(f) == {"path", "substitute"} for f in t["files"])
    files = {f["path"]: f["substitute"] for f in doc["templates"][0]["files"]}
    assert files == {"icon.pbm": False, "template.robco": True, "src/main.c": False,
                     "tests/golden/start/ready.png": False, "tests/start.toml": False}
    # The new command's example lists the same files.
    new = next(o for run in json_line_runs() for _, o in run
               if o["kind"] == "result" and o["command"] == "new" and o["ok"])
    # robco new writes template.robco as NAME.robco, and every other file at its path.
    written = [f"{new['name']}.robco" if p == "template.robco" else p for p in files]
    assert new["files"] == sorted(written, key=str.encode)


KEY = r"[0-7][0-9a-f]{7}[0-7][0-9a-f]{7}"
RUNNER_LINE = re.compile(
    r"@RC stage=runner ev=(?:run tape=[!-~]{1,12} key=(?P<run>%s)"
    r"|done result=(?:exit rc=(?:\d|[1-9]\d|1\d\d|2[0-4]\d|25[0-5])"
    r"|fault rc=-14|missing rc=-2|bad rc=-40|io rc=-5|eject rc=-41|error rc=-\d+) key=(?P<done>%s)"
    r"|done result=config rc=(?:0|-\d+) why=(?:open|read|size|parse|name|rand))" % (KEY, KEY))


def runner_lines(block):
    return [x for x in block.split("\n") if x.startswith("@RC stage=runner ")]


def run_end(lines):
    """The line that ends a run and its fields, by the rules of "When a run is over"."""
    key = None
    for line in lines:
        m = RUNNER_LINE.fullmatch(line)
        if m is None:
            if re.search(r"@RC .*\bev=(exception|panic)\b", line):
                return line, "fault"
            if re.search(r"@RC stage=pipos ev=ready\b", line):
                return line, "ready"
            continue
        if m["run"]:
            key = key or m["run"]
        elif m["done"]:
            if key is not None and m["done"] == key:
                return line, "done"
        elif key is None:
            return line, "config"
    return None, "running"


def test_runner_marker_examples_have_the_exact_form():
    lines = [x for text in (PACKAGE, CLI) for x in re.findall(r"@RC stage=runner [^\n\"]*", text)
             if "<" not in x and "`" not in x and "NAME" not in x and "..." not in x]
    assert len(lines) >= 10
    for line in lines:
        assert RUNNER_LINE.fullmatch(line), line
    # The config rows of the failure table give whole lines of the third form.
    table = section(PACKAGE, "What the runner accepts", "####")
    for tail in re.findall(r"`(rc=-?\d+ why=[a-z]+)`", table):
        assert RUNNER_LINE.fullmatch("@RC stage=runner ev=done result=config " + tail), tail


def test_runner_examples_end_by_the_key_of_the_run():
    runs = [b.rstrip("\n").split("\n") for b in blocks(PACKAGE, "") if "stage=runner" in b]
    assert len(runs) == 4
    ends = []
    for lines in runs:
        line, how = run_end(lines)
        ends.append(how)
        assert how in ("done", "config"), lines
        # The runner's line is followed by the kernel's two closing lines and nothing else.
        rest = lines[lines.index(line) + 1:]
        assert [re.sub(r"status=\d", "status=N", x) for x in rest] == \
            ["@RC stage=pipos ev=rom_exit status=N", "@RC stage=pipos ev=ready rom=1"]
        result = re.search(r"result=(\w+)", line)[1]
        assert rest[0].endswith("status=0" if result == "exit" else "status=1")
    assert ends.count("config") == 1
    # The run with a forged line: the tape's own done line is passed over.
    forged = next(r for r in runs if sum("ev=done" in x for x in r) == 2)
    line, how = run_end(forged)
    assert how == "done" and " rc=3 " in line and forged.index(line) > forged.index(
        next(x for x in forged if "ev=done" in x))
    # A tape that prints the forged lines and never ends leaves the run open.
    cut = forged[:forged.index(line)]
    assert run_end(cut) == (None, "running")
    assert run_end(cut + ["@RC stage=runner ev=done result=config rc=0 why=size"]) == (None, "running")
    assert run_end(cut + ["x@RC stage=pipos ev=panic msg=fake"])[1] == "fault"
    # In the JSON examples, a done line carries the key of the run line of the same block.
    for run in json_line_runs():
        texts = [o["text"] for _, o in run if o["kind"] == "serial"]
        keys = {m[1] for x in texts for m in [re.search(r"stage=runner .* key=(\w+)", x)] if m}
        assert len(keys) <= 1, texts
        for _, o in run:
            if o["kind"] == "result" and o["command"] == "run" and o["tape_result"]:
                m = RUNNER_LINE.fullmatch(o["line"])
                assert m and m["done"] and o["tape_rc"] == int(re.search(r"rc=(-?\d+)", o["line"])[1])


def test_card_config_text_is_stable():
    """The simulator card's PIPOS.CFG and RUNNER.CFG, as the spec prints them."""
    cfg = next(b for b in blocks(CLI, "") if b.startswith("[display]"))
    assert cfg.count("\n") == 11 and len(cfg) == 113 and "\r" not in cfg
    keys = re.findall(r"^(\w+) = (\w+)$", cfg, re.M)
    assert keys == [("scheme", "green"), ("line_delay_ms", "0"), ("backend", "hdmi"),
                    ("volume", "100"), ("beep", "no"), ("slot", "off")]
    runner = next(b for b in blocks(PACKAGE, "") if b.startswith("[run]"))
    assert runner == "[run]\ntape = NAME.HTP\n"


# The grammar of "What the runner accepts", as a model of pip_ini_get().
INI_SYNTAX, INI_TOO_LONG, INI_CHAR, INI_NOT_FOUND, INI_SPACE = -2, -3, -4, -5, -6
INI_NAME = set(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")
INI_BLANK = set(b" \t")


def ini_get(text, section, key, out_size):
    """(code, value) for the last `key` of `section`, by the rules of the spec's table."""

    def blank_rest(rest):
        rest = rest.lstrip(b" \t")
        return rest == b"" or rest[:1] in (b"#", b";")

    found, current = None, b""
    for line in text.split(b"\n")[:-1] if text.endswith(b"\n") else text.split(b"\n"):
        if line.endswith(b"\r"):
            line = line[:-1]
        if any((b < 0x20 and b != 9) or b == 0x7F for b in line):
            return INI_CHAR, b""
        line = line.lstrip(b" \t")
        if line == b"" or line[:1] in (b"#", b";"):
            continue
        if line[:1] == b"[":
            close = line.find(b"]")
            body = line[1:close] if close != -1 else b""
            if close == -1 or not set(body) <= INI_NAME | INI_BLANK:
                return INI_SYNTAX, b""
            name = body.strip(b" \t")
            if name == b"":
                return INI_SYNTAX, b""
            if len(name) > 31:
                return INI_TOO_LONG, b""
            if not blank_rest(line[close + 1:]):
                return INI_SYNTAX, b""
            current = name
            continue
        n = 0
        while n < len(line) and line[n] in INI_NAME:
            n += 1
        if n > 31:
            return INI_TOO_LONG, b""
        rest = line[n:].lstrip(b" \t")
        if n == 0 or rest[:1] != b"=":
            return INI_SYNTAX, b""
        rest = rest[1:].lstrip(b" \t")
        if rest[:1] == b'"':
            value, i = bytearray(), 1
            while True:
                if i == len(rest):
                    return INI_SYNTAX, b""
                c = rest[i:i + 1]
                i += 1
                if c == b'"':
                    break
                if c == b"\\":
                    c = {b"n": b"\n", b'"': b'"', b"\\": b"\\"}.get(rest[i:i + 1])
                    i += 1
                    if c is None:
                        return INI_SYNTAX, b""
                value += c
            if len(value) > 127:
                return INI_TOO_LONG, b""
            if not blank_rest(rest[i:]):
                return INI_SYNTAX, b""
            value = bytes(value)
        else:
            stop = len(rest)
            for i, c in enumerate(rest):
                if c in b"#;" and (i == 0 or rest[i - 1] in INI_BLANK):
                    stop = i
                    break
            value = rest[:stop].rstrip(b" \t")
            if len(value) > 127:
                return INI_TOO_LONG, b""
        if current == section and line[:n] == key:
            found = value
    if found is None:
        return INI_NOT_FOUND, b""
    if len(found) >= out_size:
        return INI_SPACE, b""
    return 0, found


def runner_config(data):
    """What the runner makes of RUNNER.CFG: ("run", name) or ("config", rc, why)."""
    if not 1 <= len(data) <= 255:
        return ("config", 0, "size")
    code, value = ini_get(data, b"run", b"tape", 13)
    if code != 0:
        return ("config", code, "parse")
    if not 1 <= len(value) <= 12 or not all(0x21 <= b <= 0x7E for b in value):
        return ("config", 0, "name")
    return ("run", value)


def test_runner_config_grammar_and_failure_table():
    written = next(b for b in blocks(PACKAGE, "") if b.startswith("[run]"))
    for name in ("A", "PIPES", "CULVERT", "ABCD_-78"):
        data = written.replace("NAME", name).encode()
        assert 19 <= len(data) <= 26
        assert runner_config(data) == ("run", f"{name}.HTP".encode())
    cases = {
        b"": (0, "size"),
        b"#" * 256: (0, "size"),
        b"[run]\ntape = A.HTP\x00\n": (INI_CHAR, "parse"),
        b"[run]\rtape = A.HTP\n": (INI_CHAR, "parse"),
        b"\xef\xbb\xbf[run]\ntape = A.HTP\n": (INI_SYNTAX, "parse"),
        b"[run]\nnonsense\n": (INI_SYNTAX, "parse"),
        b"[run\ntape = A.HTP\n": (INI_SYNTAX, "parse"),
        b"[run]\ntape = \"A.HTP\n": (INI_SYNTAX, "parse"),
        b"[run]\ntape = \"A\\x.HTP\"\n": (INI_SYNTAX, "parse"),
        b"[run]\ntape = \"A.HTP\" x\n": (INI_SYNTAX, "parse"),
        b"[" + b"s" * 32 + b"]\n": (INI_TOO_LONG, "parse"),
        b"[run]\n" + b"k" * 32 + b" = 1\n": (INI_TOO_LONG, "parse"),
        b"[run]\ntape = " + b"v" * 128 + b"\n": (INI_TOO_LONG, "parse"),
        b"[other]\ntape = A.HTP\n": (INI_NOT_FOUND, "parse"),
        b"tape = A.HTP\n[run]\n": (INI_NOT_FOUND, "parse"),
        b"[Run]\ntape = A.HTP\n": (INI_NOT_FOUND, "parse"),
        b"[run]\nTape = A.HTP\n": (INI_NOT_FOUND, "parse"),
        b"[run]\ntape = ABCDEFGH.HTPX\n": (INI_SPACE, "parse"),
        b"[run]\ntape = A.HTP\ntape = ABCDEFGH.HTPX\n": (INI_SPACE, "parse"),
        b"[run]\ntape =\n": (0, "name"),
        b"[run]\ntape = A B.HTP\n": (0, "name"),
        b"[run]\ntape = \"A\\n.HTP\"\n": (0, "name"),
        b"[run]\ntape = A\xe9.HTP\n": (0, "name"),
    }
    for data, (rc, why) in cases.items():
        assert runner_config(data) == ("config", rc, why), data
    accepted = {
        b"[run]\r\ntape=A.HTP": b"A.HTP",
        b"  [ run ]  ; the tape\n\ttape\t=\tA.HTP   # comment\n": b"A.HTP",
        b"[run]\ntape = A#B.HTP\n": b"A#B.HTP",
        b"[run]\ntape = \"A.HTP\"\n": b"A.HTP",
        b"[run]\ntape = OLD.HTP\n[x]\nk = v\n[run]\ntape = NEW.HTP\n": b"NEW.HTP",
        b"[run]\ntape = ABCDEFGH.HTP\n": b"ABCDEFGH.HTP",
    }
    for data, name in accepted.items():
        assert runner_config(data) == ("run", name), data
    # The failure table names each code the model can give, and no other.
    table = section(PACKAGE, "What the runner accepts", "####")
    table = table[table.index("Each way the file can be wrong"):]
    pairs = set(re.findall(r"`rc=(-?\d+) why=([a-z]+)`", table))
    assert pairs == {("-2", "open"), ("0", "size"), ("-4", "parse"), ("-2", "parse"), ("-3", "parse"),
                     ("-5", "parse"), ("-6", "parse"), ("0", "name")}
    assert {(str(rc), why) for rc, why in cases.values()} == pairs - {("-2", "open")}


def test_backend_other_than_robco_is_an_unknown_key():
    codes = error_codes()
    errors = [o for run in json_line_runs() for _, o in run
              if o["kind"] == "error" and o["detail"].startswith("build.backend")]
    assert len(errors) == 1
    assert errors[0]["code"] == "manifest: unknown key" and codes[errors[0]["code"]] == 3
    assert re.fullmatch(r'build\.backend = "[^"\\]*"', errors[0]["detail"])
    line = next(b for b in blocks(PROJECT, "") if b.startswith("manifest: unknown key"))
    assert line == "manifest: unknown key: " + errors[0]["detail"] + "\n"


def test_boot_json_example_keeps_placeholders_out_of_names():
    testing = (SPEC / "TESTING.md").read_text(encoding="utf-8")
    boot = next(json.loads(b) for b in blocks(testing, "json") if '"boards"' in b)
    assert boot["format"] == 1
    lists = [boot["common"], boot["sd"]]
    for name, board in boot["boards"].items():
        # machine and qemu are names: a reader fills nothing in them.
        assert "{" not in board["machine"] and "{" not in board["qemu"], name
        assert board["default_mode"] in board["modes"], name
        lists += board["modes"].values()
    # Only the three placeholders exist, and each stands where its form has it.
    found = [m for args in lists for s in args for m in re.findall(r"\{[^}]*\}?", s)]
    assert set(found) == {"{stub}", "{image}", "{sd}"}
    assert all(type(s) is str for args in lists for s in args)
    assert not any("{" in s for s in boot["common"])
    assert [s for s in boot["sd"] if "{" in s] == ["if=sd,format=raw,file={sd}"]
    for name, board in boot["boards"].items():
        for mode, args in board["modes"].items():
            assert [s for s in args if "{" in s] == [
                "loader,file={stub},addr=0x0,force-raw=on",
                "loader,file={image},addr=0x8000,force-raw=on"], (name, mode)
    section_text = section(testing, "boot.json")
    assert "Each placeholder stands only where its form has it: `{stub}` and `{image}` in the list of a mode" in section_text
    assert "A `{` in either makes the file invalid" in section_text


def pbm_number(token):
    """The value of a width or height token, or None: 1 to 9 ASCII digits and nothing else."""
    if not 1 <= len(token) <= 9 or not all(0x30 <= b <= 0x39 for b in token):
        return None
    return int(token)


def test_pbm_number_forms_match_the_tables_of_the_image_spec():
    image = (SPEC / "IMAGE_FORMAT.md").read_text(encoding="utf-8")
    text = section(image, "Numbers in a PBM header", "####")
    assert "| Length | 1 to 9 digits. Leading zeros count toward the length. |" in text
    accepted = {b"32": 32, b"032": 32, b"0032": 32, b"000000032": 32, b"0": 0, b"00": 0,
                b"999999999": 999999999}
    for token, value in accepted.items():
        assert pbm_number(token) == value, token
    refused = [b"+32", b"-32", b"3_2", b"0x20", b"32.0", b"1e1", "\uff13\uff12".encode(),
               b"0000000032", b"32\x0b", b"\x0c32", b"", b" 32"]
    for token in refused:
        assert pbm_number(token) is None, token
    # Every token the refused table and the vector list spell out follows the rule.
    refused_table = text[text.index("These forms are refused"):text.index("State: ")]
    for token in re.findall(r"`([^`]+)`", refused_table):
        if token not in ("io", "size", "0x0B", "0x0C", "0x30", "0x39", "32"):
            assert pbm_number(token.encode()) is None, token
    vectors = re.findall(r"Vector `(\w+)`: width `([^`]+)`[^.]*?, height `([^`]+)`[^.]*\. Expect `(\w+)`",
                         text)
    assert len(vectors) == 7
    for name, width, height, expect in vectors:
        if "0x0B" in text[text.index(name):text.index(name) + 80]:
            width += "\x0b"
        ok = pbm_number(width.encode()) == 32 and pbm_number(height.encode()) == 32
        assert expect == ("ok" if ok else "io"), name
        assert name.startswith("seal_holo_" if ok else "seal_err_"), name


def toml_string(value):
    """A basic string by the rules of "How the tool writes the lock"."""
    out = []
    for ch in value:
        if ch in '\\"':
            out.append("\\" + ch)
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\u00%02x" % ord(ch))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def write_lock(index_location, packages, tools):
    """The bytes of robco.lock, by the layout of "How the tool writes the lock"."""
    lines = ["format = 1", "index = " + toml_string(index_location)]
    for package in sorted(packages, key=lambda p: p["name"].encode()):
        lines += ["", "[[package]]"]
        lines += [f"{key} = {toml_string(package[key])}" for key in ("name", "version", "sha256")]
    for tool in sorted(tools, key=lambda t: t["name"].encode()):
        lines += ["", "[[tool]]", f"name = {toml_string(tool['name'])}",
                  f"version = {toml_string(tool['version'])}", "", "[tool.archives]"]
        lines += [f"{host} = {toml_string(sha)}"
                  for host, sha in sorted(tool["archives"].items(), key=lambda kv: kv[0].encode())]
    return "".join(line + "\n" for line in lines)


def fits(entry, platform, abi):
    """The four fit rules of "Version and ABI rules", on an index entry alone."""
    if entry["name"] != platform or "abi" not in entry:
        return False
    have = [int(x) for x in entry["abi"].split(".")]
    want = [int(x) for x in abi.split(".")]
    known = set(entry["formats"]) <= KNOWN_FORMATS and set(entry["formats"].values()) <= {1}
    return have[0] == want[0] and have[1] >= want[1] and known


def resolve(index, platform, abi):
    """(packages, tools) for a lock, picked from the index and from nothing else."""
    fitting = [e for e in index["packages"] if fits(e, platform, abi)]
    if not fitting:
        return None
    best = max(fitting, key=lambda e: [int(x) for x in e["version"].split(".")])
    tools = []
    for named in best["tools"]:
        entry = next(t for t in index["tools"]
                     if (t["name"], t["version"]) == (named["name"], named["version"]))
        tools.append({"name": entry["name"], "version": entry["version"],
                      "archives": {h: a["sha256"] for h, a in entry["archives"].items()}})
    package = {"name": best["name"], "version": best["version"], "sha256": best["sha256"]}
    return [package], tools


def test_lock_example_is_what_a_resolution_of_the_index_example_writes():
    lock_text = next(b for b in blocks(PROJECT, "toml") if "[[package]]" in b)
    lock = tomllib.loads(lock_text)
    assert set(lock) == {"format", "index", "package", "tool"} and lock["format"] == 1
    # The example is in the writer's layout, byte for byte.
    assert write_lock(lock["index"], lock["package"], lock["tool"]) == lock_text
    # And it is what the index example gives for the first manifest.
    manifest = next(tomllib.loads(b) for b in blocks(PROJECT, "toml") if "[project]" in b)
    index = package_json('"packages"')
    packages, tools = resolve(index, manifest["target"]["platform"], manifest["target"]["abi"])
    assert write_lock(lock["index"], packages, tools) == lock_text
    # The forms of "Keys".
    for package in lock["package"]:
        assert set(package) == {"name", "version", "sha256"}
        assert re.fullmatch(r"[a-z][a-z0-9-]{0,31}", package["name"])
        assert re.fullmatch(VERSION, package["version"])
        assert re.fullmatch(r"[0-9a-f]{64}", package["sha256"])
    assert [t["name"] for t in lock["tool"]] == ["gcc", "qemu"]
    for tool in lock["tool"]:
        assert set(tool) == {"name", "version", "archives"} and tool["archives"]
        assert all(re.fullmatch(HOST, h) and re.fullmatch(r"[0-9a-f]{64}", s)
                   for h, s in tool["archives"].items())
    # A string that needs escapes, as a path on Windows does.
    assert toml_string('C:\\idx\\"a"\x1f.json') == '"C:\\\\idx\\\\\\"a\\"\\u001f.json"'
    assert tomllib.loads("index = " + toml_string('C:\\idx\\"a"\x1f.json'))["index"] == \
        'C:\\idx\\"a"\x1f.json'


def test_resolver_decides_from_the_index_alone():
    index = package_json('"packages"')
    # A newer package in a format this tool does not know is passed over, not picked.
    newer = dict(index_entry("pipos"), version="1.4.0", abi="1.4",
                 formats={"rimg": 1, "flags": 2, "boot": 1, "runner": 1})
    grown = dict(index, packages=index["packages"] + [newer])
    assert resolve(grown, "pipos", "1.3")[0][0]["version"] == "1.3.0"
    readable = dict(newer, formats=index_entry("pipos")["formats"])
    grown = dict(index, packages=index["packages"] + [readable])
    assert resolve(grown, "pipos", "1.3")[0][0]["version"] == "1.4.0"
    # No ABI is worked out from a version, and a templates package fits no project.
    assert resolve(index, "pipos", "1.4") is None
    assert resolve(index, "templates", "0.1") is None
    assert all("formats" in e for e in index["packages"])


def vkey(version):
    return [int(x) for x in version.split(".")]


def resolve_requires(entries, root_name, root_fits, root_text):
    """The passes of "Resolving requires". Returns {name: entry} or the error line."""
    root = ("root", root_name, None)
    reqs = {root}
    while True:
        picks, failed = {}, []
        for name in sorted({r[1] for r in reqs}):
            on = [r for r in reqs if r[1] == name]
            ok = [e for e in entries if e["name"] == name
                  and all(root_fits(e) if r[0] == "root" else fits_requires(e, r[2]) for r in on)]
            if ok:
                picks[name] = max(ok, key=lambda e: vkey(e["version"]))
            else:
                failed.append(name)
        if failed:
            name = failed[0]
            listed = sorted((r for r in reqs if r[1] == name and r[0] != "root"),
                            key=lambda r: (r[0][0].encode(), vkey(r[0][1])))
            parts = [f"{s[0]} {s[1]} abi {abi}" for s, _, abi in listed]
            if root[1] == name:
                parts.insert(0, root_text)
            line = f"sdk: no package: {name}: " + ", ".join(parts)
            # Versions that met every requirement but for rule 4.
            near = [e for e in entries if e["name"] == name and unknown_formats(e) and root[1] != name
                    and all(fits_requires(e, r[2], rule4=False) for r in on)]
            if near:
                e = max(near, key=lambda e: vkey(e["version"]))
                fmt = unknown_formats(e)[0]
                line += f"; {e['version']} needs a newer tool: {fmt} {e['formats'][fmt]}"
            return line
        added = {((e["name"], e["version"]), q["name"], q["abi"])
                 for e in picks.values() for q in e.get("requires", [])} - reqs
        if not added:
            break
        reqs |= added
    reached, todo = set(), [root_name]
    while todo:
        name = todo.pop()
        if name not in reached:
            reached.add(name)
            todo += [q["name"] for q in picks[name].get("requires", [])]
    return {n: picks[n] for n in sorted(reached)}


def versions(picks):
    return {n: e["version"] for n, e in picks.items()}


def unknown_formats(entry):
    """The formats of an entry that this tool does not know, sorted by name."""
    return sorted(f for f, v in entry["formats"].items() if f not in KNOWN_FORMATS or v != 1)


def fits_requires(entry, abi, rule4=True):
    """Rules 2, 3 and 4, with the abi of a requires entry. Rule 4 only when rule4 is set."""
    if "abi" not in entry:
        return False
    have, want = vkey(entry["abi"]), vkey(abi)
    return have[0] == want[0] and have[1] >= want[1] and not (rule4 and unknown_formats(entry))


def closed(packages, tools=None):
    """True when the index is closed, by "A closed index". Rule 4 plays no part."""
    for entry in packages:
        for q in entry.get("requires", []):
            if not any(e["name"] == q["name"] and fits_requires(e, q["abi"], rule4=False)
                       for e in packages):
                return False
        for named in entry.get("tools", []):
            if not any((t["name"], t["version"]) == (named["name"], named["version"]) and t["archives"]
                       for t in tools or []):
                return False
    return True


def spec_arrays():
    """The JSON arrays of the Examples section: the requires, open and limit indexes."""
    text = section(PACKAGE, "Examples", "##")
    return [json.loads(b) for b in blocks(text, "json") if b.lstrip().startswith("[")], text


def test_closed_index_and_the_limit_of_the_resolver():
    (requires, open_index, limit), text = spec_arrays()
    index = package_json('"packages"')
    # The writer accepts the other example indexes and refuses the one that is not closed.
    assert closed(index["packages"], index["tools"]) and closed(requires) and closed(limit)
    assert not closed(open_index)
    assert not closed(index["packages"], [t for t in index["tools"] if t["name"] != "qemu"])
    lines = [b.strip() for b in blocks(text, "text")]
    # The index that is not closed: the newest pipos is picked, and nothing goes back.
    wanted = next(x for x in lines if "no package: gfx" in x)
    abi13 = lambda e: fits(e, "pipos", "1.3")
    assert resolve_requires(open_index, "pipos", abi13, "manifest abi 1.3") == wanted
    assert wanted == "sdk: no package: gfx: pipos 1.4.0 abi 1.4"
    fixed = [e for e in open_index if e["version"] != "1.4.0"]
    assert closed(fixed)
    assert versions(resolve_requires(fixed, "pipos", abi13, "manifest abi 1.3")) == \
        {"gfx": "1.3.0", "pipos": "1.3.0"}
    # A closed index where rule 4 still strands the resolver, though app 1.0.0 would resolve.
    any_app = lambda e: not unknown_formats(e)
    wanted = next(x for x in lines if "needs a newer tool" in x)
    assert resolve_requires(limit, "app", any_app, "command line app") == wanted
    older = [e for e in limit if (e["name"], e["version"]) != ("app", "2.0.0")]
    assert versions(resolve_requires(older, "app", any_app, "command line app")) == \
        {"app": "1.0.0", "log": "1.4.0"}
    # Two majors of one name: closed, and the resolver still fails on it.
    majors = [
        {"name": "app", "version": "1.0.0", "abi": "1.0", "requires": [{"name": "log", "abi": "1.0"}],
         "formats": {}},
        {"name": "app", "version": "2.0.0", "abi": "2.0",
         "requires": [{"name": "log", "abi": "2.0"}, {"name": "ui", "abi": "1.0"}], "formats": {}},
        {"name": "ui", "version": "1.0.0", "abi": "1.0", "requires": [{"name": "log", "abi": "1.0"}],
         "formats": {}},
        {"name": "log", "version": "1.0.0", "abi": "1.0", "requires": [], "formats": {}},
        {"name": "log", "version": "2.0.0", "abi": "2.0", "requires": [], "formats": {}},
    ]
    assert closed(majors)
    assert resolve_requires(majors, "app", any_app, "command line app") == \
        "sdk: no package: log: app 2.0.0 abi 2.0, ui 1.0.0 abi 1.0"


def test_requires_example_resolves_by_name_over_every_requirement():
    text = section(PACKAGE, "Examples", "##")
    entries = next(json.loads(b) for b in blocks(text, "json") if b.lstrip().startswith("["))
    wanted = next(b for b in blocks(text, "text") if "no package: log" in b).strip()
    any_app = lambda e: set(e["formats"]) <= KNOWN_FORMATS
    picks = resolve_requires(entries, "app", any_app, "command line app")
    got = versions(picks)
    assert got == {"app": "1.0.0", "log": "1.5.2", "net": "1.0.0", "ui": "1.0.0"}
    assert list(got) == sorted(got, key=str.encode)
    # The order of the index and of a requires array does not count.
    flipped = [dict(e, requires=e["requires"][::-1]) for e in entries[::-1]]
    assert versions(resolve_requires(flipped, "app", any_app, "command line app")) == got
    # Each picked package meets every requirement the picked packages state.
    for e in picks.values():
        for q in e["requires"]:
            assert fits_requires(picks[q["name"]], q["abi"])
    # Without log 1.5.2, net and ui disagree, and the detail names both.
    short = [e for e in entries if (e["name"], e["version"]) != ("log", "1.5.2")]
    assert resolve_requires(short, "app", any_app, "command line app") == wanted
    assert resolve_requires(short[::-1], "app", any_app, "command line app") == wanted
    # A package the index does not hold at all.
    assert resolve_requires(entries, "nope", any_app, "command line nope") == \
        "sdk: no package: nope: command line nope"
    # The index example has one path: the passes pick what resolve() picks.
    index = package_json('"packages"')
    picks = resolve_requires(index["packages"], "pipos", lambda e: fits(e, "pipos", "1.3"),
                             "manifest abi 1.3")
    assert {n: e["version"] for n, e in picks.items()} == \
        {p["name"]: p["version"] for p in resolve(index, "pipos", "1.3")[0]}


def test_order_of_checks_names_a_known_code_for_every_step():
    codes = set(error_codes())
    text = section(CLI, "Order of checks")
    rows = [r for r in text.split("\n") if r.startswith("| ") and not r.startswith("| File")
            and not r.startswith("|---")]
    assert len(rows) == 7
    seen = set()
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert len(cells) == 7, row
        for cell in cells[1:]:
            for code in re.findall(r"`((?:%s): [a-z][a-z ]*[a-z])`" % "|".join(CODE_PREFIXES), cell):
                assert code in codes, code
                seen.add(code)
        # Steps 2 and 3 always fail with a code, and step 3 with the format code of the file.
        assert "`" in cells[2] and "format`" in cells[3], row
    # Every code of a file that is refused when it is read has its place in the table.
    read_codes = {c for c in codes if c.split(":")[0] in ("manifest", "templates")
                  or c in ("lock: syntax", "lock: format", "lock: unknown key", "lock: entry",
                           "index: syntax", "index: format", "index: entry", "index: duplicate",
                           "test: syntax", "test: format", "test: unknown key", "project: none")}
    value_codes = {"manifest: name", "manifest: version", "manifest: title", "manifest: kind",
                   "manifest: subtype", "manifest: platform", "manifest: abi"}
    read_codes -= value_codes | {"templates: none"}    # no package installed: no file is read
    assert read_codes <= seen, sorted(read_codes - seen)


CODE_RE = r"`((?:%s)(?:: [a-z][a-z ]*[a-z])?)`" % "|".join(CODE_PREFIXES)
STEPS_HEADING = "The steps of update, build, run and test"


def anchors(text):
    """The anchors of the headings of one file, as GitHub makes them."""
    found, fence = {}, False
    for line in text.split("\n"):
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"#{1,6} +(.*?) *$", line)
        if m:
            anchor = re.sub(r"[^\w\- ]", "", m[1].lower()).replace(" ", "-")
            n = found.get(anchor, -1) + 1
            found[anchor] = n
            if n:
                found[f"{anchor}-{n}"] = 0
    return set(found)


def test_every_heading_a_spec_points_at_exists():
    files = {name: (SPEC / name).read_text(encoding="utf-8") for name in
             ("TESTING.md", "IMAGE_FORMAT.md", "PIPOS_ABI.md", "BOOT_PROTOCOL.md",
              "BOARD_SUPPORT.md")}
    files.update({"STUDIO_CLI.md": CLI, "STUDIO_PROJECT.md": PROJECT, "SDK_PACKAGE.md": PACKAGE})
    known = {name: anchors(text) for name, text in files.items()}
    checked = 0
    for name in ("STUDIO_CLI.md", "STUDIO_PROJECT.md", "SDK_PACKAGE.md"):
        for target in re.findall(r"\]\(([^)\s]+)\)", files[name]):
            if target.startswith("http") or target.startswith("../"):
                continue
            path, _, anchor = target.partition("#")
            other = path[2:] if path.startswith("./") else (path or name)
            assert other in known, (name, target)
            if anchor:
                assert anchor in known[other], (name, target)
                checked += 1
    assert checked > 150
    # A section named in plain words, "step N of [Heading]", points at a list that long.
    for text in files.values():
        for n, heading in re.findall(r"steps? (\d+) of \[([^\]]+)\]", text):
            if heading == STEPS_HEADING:
                assert 1 <= int(n) <= 14


def steps_table():
    """The rows of the table of steps: (number, work, {command: cell}, fails-with cell)."""
    text = section(CLI, STEPS_HEADING, "##")
    rows = []
    for line in text.split("\n"):
        m = re.match(r"\| (\d+) \|", line)
        if m:
            cells = [c.strip() for c in line.strip("|").split("|")]
            assert len(cells) == 7, line
            rows.append((int(cells[0]), cells[1], dict(zip(("update", "build", "run", "test"),
                                                           cells[2:6])), cells[6]))
    return rows


def test_steps_table_gives_every_failure_its_exit_code():
    codes = error_codes()
    rows = steps_table()
    assert [n for n, *_ in rows] == list(range(1, 15))
    named = set()
    for n, work, cols, fails in rows:
        assert all(v for v in cols.values()), n
        groups = re.findall(r"((?:[^.]|\.(?! |$))*?), (\d+)(?: or (\d+))?\.?(?: |$)", fails)
        assert groups, (n, fails)
        for names, exit_code, other in groups:
            found = [c for c in re.findall(CODE_RE, names) if c in codes]
            families = re.findall(r"`([a-z]+):` code", names)    # a whole family, "A `test:` code"
            assert found or families, (n, names)
            for prefix in families:
                family = {c: e for c, e in codes.items() if c.startswith(prefix + ": ")}
                assert family, prefix
                wanted = set(family.values()) - ({1} if prefix == "test" else set())
                assert wanted == {int(exit_code)}, (n, prefix, wanted)
                named |= set(family) - {"test: failed"}
            for code in found:
                assert codes[code] == int(exit_code), (n, code)
                named.add(code)
            assert (other == "7") == ("test: failed" in found), (n, names)
    # Every code a project command can end with has its step. The others belong to
    # commands outside the table, or to no step.
    outside = {"new: name", "new: template", "new: exists", "templates: none", "templates: format",
               "templates: manifest", "templates: token", "firmware: hash", "internal",
               "card: failed", "boot: failed"}
    assert set(codes) - named == outside, sorted(set(codes) - named - outside)
    # No tool is installed before the lock is read or resolved: finding 1.
    step = {work.split(":")[0].split(",")[0].split(" ")[0]: n for n, work, _, _ in rows}
    install_tools = next(n for n, work, _, _ in rows if work.startswith("Install the tools"))
    read_lock = next(n for n, work, _, _ in rows if work.startswith("Read `robco.lock`"))
    resolve = next(n for n, work, _, _ in rows if work.startswith("Resolve"))
    write_lock = next(n for n, work, _, _ in rows if work.startswith("Write `robco.lock`"))
    build = next(n for n, work, _, _ in rows if work.startswith("Build the tape"))
    start = next(n for n, work, _, _ in rows if work.startswith("Start QEMU"))
    assert read_lock < resolve < install_tools < write_lock < build < start, step
    tools = rows[install_tools - 1][2]
    assert "qemu" not in tools["build"] and tools["update"] == "No"
    assert "qemu" in tools["run"] and "qemu" in tools["test"]
    # run and test state no order of their own: they point at the table.
    for heading in ("robco run", "robco test", "robco build"):
        text = section(CLI, heading, "##")
        assert "(#the-steps-of-update-build-run-and-test)" in text, heading
        assert "first installs" not in text and "does everything `robco build` does" not in text
    assert "the-steps-of-update-build-run-and-test" in section(PROJECT, "robco update")


STEP_RANK = {"resolve": 0, "download": 1, "verify": 1, "install": 1, "compile": 2, "link": 3,
             "objcopy": 4, "seal": 5, "card": 6, "boot": 7}


def test_step_lines_of_the_examples_follow_the_steps_table():
    seen = set()
    for run in json_line_runs():
        command = run[-1][1]["command"]
        steps = [o for _, o in run if o["kind"] == "step"]
        ranks = [STEP_RANK[o["step"]] for o in steps]
        assert ranks == sorted(ranks), (command, [o["step"] for o in steps])
        items = [o["item"] for o in steps if STEP_RANK[o["step"]] == 1]
        order = []
        for item in items:
            name = item.split("@")[0]
            kind = 0 if "/" not in item else 1 if name == "gcc" else 2
            assert name == "qemu" or kind < 2, item
            if not order or order[-1] != kind:
                order.append(kind)
        assert order == sorted(order), (command, items)    # packages, then gcc, then qemu
        names = {i.split("@")[0] for i in items}
        if command == "build":
            assert "qemu" not in names
        if command == "update":
            assert not names & {"gcc", "qemu"}
        if "resolve" in [o["step"] for o in steps] and command == "run":
            # The first run of a project: the resolution comes before the qemu install.
            assert "qemu" in names
            seen.add("fresh run")
        for o in steps:
            if o["state"] == "skip":
                assert o["step"] == "install", o
            if o["step"] == "boot":
                assert o["item"] in BOARDS, o
        seen.add(command)
    assert seen >= {"sdk install", "update", "build", "run", "test", "fresh run"}


BOARDS = ("raspi0", "raspi1ap", "raspi2b", "raspi3b")


def table_values(text, key):
    """The backticked words of the row of `key` in a key table."""
    row = next(r for r in text.split("\n") if r.startswith(f"| `{key}` |"))
    return set(re.findall(r"`([a-z_]+)`", row.split("|", 2)[2]))


def test_every_kind_and_value_of_an_example_is_defined():
    kinds = set(re.findall(r"^\| `([a-z]+)` \|", section(CLI, "Kinds"), re.M)) - {"kind"}
    assert kinds == set(LINE_KEYS) | {"result"}
    # Each kind has a table of its keys, in the order the test holds.
    for kind, heading in (("step", "step"), ("diagnostic", "diagnostic"), ("serial", "serial"),
                          ("error", "error"), ("verdict", "verdict"),
                          ("item", "robco sdk list")):
        text = section(CLI, heading, "###" if kind != "item" else "##")
        keys = re.findall(r"^\| `([a-z_]+)` \| (?:string|integer|boolean) \|", text, re.M)
        assert keys[:len(LINE_KEYS[kind])] == LINE_KEYS[kind], kind
    lines = section(CLI, "Lines of robco test")
    keys = [k for cell in re.findall(r"^\| ((?:`[a-z_]+`(?:, )?)+) \| (?:string|integer|boolean) \|",
                                     lines, re.M) for k in re.findall(r"`([a-z_]+)`", cell)]
    assert keys == (LINE_KEYS["scenario"] + LINE_KEYS["check"] + PIXEL_KEYS
                    + RESULT_ALWAYS_KEYS["test"])
    step_names = table_values(section(CLI, "step"), "step")
    assert step_names == STEPS == set(STEP_RANK)
    run_keys = section(CLI, "What ends a run")
    outcomes = {"matched", "ended", "timeout", "simulator", "guest", "not_run"}
    assert outcomes <= table_values(run_keys, "outcome")
    reasons = table_values(lines, "reason") - {"ok"}
    scenario_outcomes = table_values(lines, "outcome") - {"start", "done"}
    programs = table_values(section(CLI, "diagnostic"), "program")
    commands = {"sdk list", "sdk install", "new", "update", "build", "run", "test", "card check",
                "card boot", ""}
    verdict_states = {"held", "failed", "not run"}
    assert "`held`, `failed` or `not run`" in section(CLI, "verdict")
    exits = {"matched": {0}, "ended": {0, 1}, "timeout": {6}, "simulator": {7}, "guest": {8}}
    used = {"kind": set(), "outcome": set(), "command": set()}
    for run in json_line_runs():
        for raw, o in run:
            assert o["kind"] in kinds, raw
            used["kind"].add(o["kind"])
            if o["kind"] == "step":
                assert o["step"] in step_names, raw
            elif o["kind"] == "diagnostic":
                assert o["program"] in programs, raw
            elif o["kind"] == "verdict":
                assert o["state"] in verdict_states, raw
            elif o["kind"] == "check":
                assert o["reason"] in reasons | {""} and (o["reason"] == "") == o["ok"], raw
                assert o["action"] in ACTIONS, raw
            elif o["kind"] == "scenario":
                assert o["outcome"] in scenario_outcomes | {""} and o["board"] in BOARDS, raw
                assert (o["outcome"] == "") == (o["state"] == "start"), raw
            elif o["kind"] == "result":
                assert o["command"] in commands, raw
                used["command"].add(o["command"])
                if o["command"] == "run":
                    assert o["outcome"] in outcomes, raw
                    used["outcome"].add(o["outcome"])
                    if o["outcome"] == "not_run":
                        assert o["exit"] not in (0, 1, 6, 8), raw
                        assert (o["line"], o["tape_result"], o["tape_rc"], o["ms"]) == ("", "", 0, 0)
                    else:
                        assert o["exit"] in exits[o["outcome"]], raw
                    if o["outcome"] in ("timeout", "simulator"):
                        assert o["line"] == "" and o["tape_result"] == "", raw
    assert used["kind"] == kinds, "every kind has an example"
    assert used["command"] == commands, "every command has an example"
    assert used["outcome"] >= {"matched", "ended", "timeout", "not_run"}


def test_what_ends_a_run_agrees_with_the_code_tables():
    codes = error_codes()
    text = section(CLI, "What ends a run")
    rules = [[c.strip() for c in r.strip("|").split("|")]
             for r in text.split("\n") if re.match(r"\| \d \|", r)]
    rules = [r for r in rules if len(r) == 5]    # the table of rules, not the table about tapes
    assert [int(r[0]) for r in rules] == list(range(1, 9))
    seen = set()
    for order, rule, outcome, exit_code, error in rules[1:]:
        outcome = outcome.strip("`")
        found = re.findall(CODE_RE, error)
        assert (found == []) == (exit_code == "0"), order
        for code in found:
            assert codes[code] == int(exit_code), (order, code)
            seen.add(code)
        assert {"matched": "0", "guest": "8"}.get(outcome, exit_code) == exit_code, order
    events = re.findall(r"^\| [^|`]+ \| `(timeout|simulator)` \| (\d) \| `([a-z: ]+)` \|$", text, re.M)
    assert len(events) == 3
    for outcome, exit_code, code in events:
        assert codes[code] == int(exit_code)
        seen.add(code)
    # Every code of a run is reached by a rule or an event, but the one of a QEMU that
    # never started.
    run_codes = {c for c in codes if c.split(":")[0] in ("guest", "sim") or
                 c in ("run: unmatched", "run: tape", "run: timeout")}
    assert run_codes - seen == {"sim: start"}
    # The outcome table of "Exit codes" gives the same exit codes.
    table = CLI[CLI.index("| Outcome of `robco run --headless` |"):CLI.index("`robco test` counts runs.")]
    rows = [[c.strip() for c in r.strip("|").split("|")] for r in table.split("\n")
            if r.startswith("| ") and "Outcome of" not in r]
    assert len(rows) == 7
    for row in rows:
        for cell in row[1:]:
            if cell:
                m = re.fullmatch(r"(\d)(?:, `([a-z: ]+)`)?", cell)
                assert m, cell
                assert m[2] is None or codes[m[2]] == int(m[1]), cell
    assert "The runner ROM could not start the tape" not in CLI


def test_every_code_is_used_outside_its_table():
    codes = error_codes()
    table = CLI[CLI.index("### Error codes"):CLI.index("### Order of checks")]
    rest = CLI.replace(table, "") + PROJECT + PACKAGE
    used = set(re.findall(CODE_RE, rest))
    # The manifest codes are named in their short form in the table of the project spec.
    short = set(re.findall(r"^\| `([a-z ]+)` \|", section(PROJECT, "Errors", "##"), re.M))
    used |= {f"manifest: {c}" for c in short}
    assert set(codes) - used == set(), sorted(set(codes) - used)
    # And every exit code but 0 has at least one code.
    assert set(codes.values()) == set(range(1, 11))


def ticks(text):
    return re.findall(r"`([^`]+)`", text)


def char_range(cell):
    """The characters of one row such as "`A` to `Z`", or of a list of single characters."""
    m = re.fullmatch(r"`(.)` to `(.)`", cell)
    if m:
        return {chr(c) for c in range(ord(m[1]), ord(m[2]) + 1)}
    return set(ticks(cell))


def plain_chars():
    """The characters of a plain name, from the table of "Plain names"."""
    text = section(PACKAGE, "Plain names", "####")
    rows = re.findall(r"^\| (`.*`) \|$", text, re.M)
    chars = set().union(*(char_range(r) for r in rows))
    assert "every character is one of these 66" in text
    assert len(chars) == 66 and all(len(c) == 1 and c.isascii() for c in chars), sorted(chars)
    return chars


def device_names():
    """The ASCII device names of the table of "Portable names", in upper case."""
    text = section(PACKAGE, "Portable names", "####")
    table = text[text.index("| Device names |"):]
    names = set()
    for row in re.findall(r"^\| (`.*) \|$", table, re.M):
        for first in re.findall(r"`([A-Z]+)0` to `[A-Z]+9`", row):
            names |= {f"{first}{d}" for d in range(10)}
        names |= {n for n in ticks(row) if re.fullmatch(r"[A-Z]+", n)}
    assert {"CON", "NUL", "COM0", "LPT9"} <= names
    return names


def is_plain_name(name, chars, devices):
    stem = name.split(".")[0].rstrip(" ")
    return (bool(name) and set(name) <= chars and not name.endswith((".", " "))
            and stem.upper() not in devices)


def is_plain_path(path, chars, devices):
    return all(is_plain_name(c, chars, devices) for c in path.split("/"))


def test_plain_name_examples_follow_the_66_characters():
    chars, devices = plain_chars(), device_names()
    text = section(PACKAGE, "Plain names", "####")
    start = text.index("`lib`, `crt0.S`")
    good, rest = text[start:].split(" are plain names. ", 1)
    bad = rest.split(" are not.", 1)[0]
    for name in ticks(good):
        assert is_plain_name(name, chars, devices), f"{name} is said to be a plain name"
    for name in ticks(bad):
        assert not is_plain_name(name, chars, devices), f"{name} is said to be no plain name"


def layout_paths():
    """Every file path of the pipos layout, the templates layout and the examples."""
    layout = section(PACKAGE, "Layout of pipos")
    first, second = layout.split("The headers are the whole of")[:2]
    paths = set(re.findall(r"^\| `([^`]+)` \|", first, re.M)) - {"include/pipos/*.h"}
    paths |= {f"include/pipos/{h}" for h in re.findall(r"^\| `([a-z0-9]+\.h)` \|", second, re.M)}
    templates = section(PACKAGE, "Layout of templates")
    paths |= {p for p in re.findall(r"^\| `([^`]+)` \|", templates, re.M) if "<" not in p}
    sdk_jsons = [json.loads(b) for b in blocks(PACKAGE, "json") if '"built_from"' in b]
    assert {d["name"] for d in sdk_jsons} == {"pipos", "templates"}
    for doc in sdk_jsons:
        paths |= {f["path"] for f in doc["files"]}
        paths |= {p for entry in doc["licences"] for p in entry["paths"] if p}
    for t in package_json('"substitute"')["templates"]:
        paths |= {f["path"] for f in t["files"]} | {f"{t['id']}/{f['path']}" for f in t["files"]}
    flags = package_json('"cflags"')
    paths |= {flags["crt0"], *flags["libs"], *flags["include_dirs"], *flags["linker_scripts"].values()}
    return paths


def test_every_path_of_the_layouts_and_templates_is_plain():
    chars, devices = plain_chars(), device_names()
    paths = layout_paths()
    assert {"sdk.json", "templates.json", "holotape-c/template.robco", "lib/crt0.S"} <= paths
    for path in sorted(paths):
        assert is_plain_path(path, chars, devices), f"{path} is no plain path"


C_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
FLAG_SHAPES = {
    "Machine": r"-m[a-z0-9][a-z0-9=+._-]*",
    "Standard": r"-std=[a-z0-9+:]+",
    "Debug": r"-g(?:gdb)?[0-3]?|-gdwarf-[2-5]",
    "Warning": r"-W[a-z0-9][a-z0-9=+-]*|-w|-pedantic|-pedantic-errors",
    "Define": r"-D%s(?:=[A-Za-z0-9_.+-]*)?" % C_NAME,
    "Undefine": r"-U%s" % C_NAME,
    "Library": r"-l[a-z0-9][a-z0-9_+-]*",
}


def flag_tables():
    """The shapes, the feature list and the linker words of "What a tool accepts in flags.json"."""
    text = section(PACKAGE, "What a tool accepts in flags.json")
    shapes = {}
    for name, rule, allowed in re.findall(r"^\| ([A-Z][a-z]+) \| (.*) \| (`.*) \|$", text, re.M):
        shapes[name] = (rule, set(re.findall(r"`([a-z_]+)`", allowed)))
    features = text[text.index("The feature list."):text.index("The list is closed because GCC")]
    names = [n for row in re.findall(r"^\| [A-Z][a-z ]+ \| (`.*) \|$", features, re.M)
             for n in ticks(row)]
    assert len(names) == len(set(names)) == 49, len(names)
    words = text[text.index("The linker words:"):text.index("The list is closed because GNU ld")]
    linker = re.findall(r"^\| `(--[a-z-]+)` \|$", words, re.M)
    assert linker == ["--gc-sections", "--no-warn-rwx-segments"]
    return shapes, set(names), set(linker)


def flag_shapes():
    """{shape: (regex, fields)}, built from the table and the lists."""
    shapes, features, linker = flag_tables()
    assert set(shapes) == set(FLAG_SHAPES) | {"Feature", "Optimisation", "Word", "Linker"}, \
        sorted(shapes)
    out = {k: (v, shapes[k][1]) for k, v in FLAG_SHAPES.items()}
    out["Feature"] = ("-f(?:%s)" % "|".join(map(re.escape, features)), shapes["Feature"][1])
    for name in ("Optimisation", "Word"):
        listed = [w for w in ticks(shapes[name][0]) if w.startswith("-")]
        assert listed, name
        out[name] = ("|".join(map(re.escape, listed)), shapes[name][1])
    word = "|".join(map(re.escape, linker))
    out["Linker"] = (r"-Wl,(?:%s)(?:,(?:%s))*" % (word, word), shapes["Linker"][1])
    for name, (_, fields) in out.items():
        want = {"Linker": {"ldflags"}, "Library": {"system_libs"}}.get(name, {"cflags", "ldflags"})
        assert fields == want, f"shape {name} is allowed in {sorted(fields)}"
    return out


def test_flags_example_uses_only_the_shapes_features_and_linker_words():
    shapes = flag_shapes()
    flags = package_json('"cflags"')
    for field in ("cflags", "ldflags", "system_libs"):
        for flag in flags[field]:
            fits = [n for n, (rx, fields) in shapes.items() if field in fields and re.fullmatch(rx, flag)]
            assert fits, f"{field} flag {flag} fits no shape of its table"
    # A flag the text names as refused fits no shape.
    for flag in ("-fplugin=x", "-B", "-specs=x", "-Wl,-T", "-Wl,-Map=x", "-Wl,--output,NAME",
                 "-fopt-info=x"):
        assert not any(re.fullmatch(rx, flag) for rx, _ in shapes.values()), flag


def test_flags_example_other_fields_have_their_form():
    chars, devices = plain_chars(), device_names()
    flags = package_json('"cflags"')
    text = section(PACKAGE, "What a tool accepts in flags.json")
    row = next(r for r in text.split("\n") if r.startswith("| `crt0_defines`"))
    assert set(flags["crt0_defines"]) == {k for k in ticks(row) if re.fullmatch(r"holotape-[a-z]+|rom", k)}
    row = next(r for r in text.split("\n") if r.startswith("| `linker_scripts`"))
    assert set(flags["linker_scripts"]) == {"holotape", "rom"} <= set(ticks(row))
    value = r'[A-Za-z0-9_.+-]*|"[A-Za-z0-9_.+ -]*"'
    for key, defines in flags["crt0_defines"].items():
        for d in defines:
            assert re.fullmatch(r"%s=(?:%s)" % (C_NAME, value), d), f"crt0_defines.{key}: {d}"
    assert re.fullmatch(C_NAME, flags["abi_define"])
    for path in [flags["crt0"], *flags["libs"], *flags["include_dirs"],
                 *flags["linker_scripts"].values()]:
        assert is_plain_path(path, chars, devices), path
        assert not any(c.startswith("-") for c in path.split("/")), path


def test_version_line_follows_its_table():
    text = section(CLI, "robco --version", "##")
    keys = re.findall(r"^\| `([a-z_]+)` \| string \|", text, re.M)
    assert keys == ["version", "robco_core"]
    block = next(b for b in blocks(text, "text"))
    plain, line = block.rstrip("\n").split("\n")
    m = re.fullmatch(r"robco (\S+) robco-core (\S+)", plain)
    assert m, plain
    obj = json.loads(line)
    assert list(obj) == ["v", "kind"] + keys and obj["v"] == 1 and obj["kind"] == "version"
    assert (obj["version"], obj["robco_core"]) == (m[1], m[2])
    assert re.fullmatch(r"[!-~]{1,64}", m[1]) and re.fullmatch(r"[0-9a-f]{40}|unknown", m[2])
    # No other example writes a version line, and no kind table but this one names it.
    assert all(o["kind"] != "version" for run in json_line_runs() for _, o in run)
    assert "`robco --version` writes one more kind, `version`" in section(CLI, "Kinds")


def test_every_error_line_of_an_example_has_a_code_of_the_closed_table():
    codes = error_codes()
    assert "The table is closed." in section(CLI, "Error codes")
    found = 0
    for text in (CLI, PROJECT, PACKAGE):
        for block in blocks(text, "json"):
            for line in block.split("\n"):
                if '"kind":"error"' in line:
                    obj = json.loads(line)
                    assert obj["code"] in codes, f"{obj['code']} is no code of the table"
                    # test: failed gives 7 when QEMU failed, by the line under the table.
                    want = {codes[obj["code"]]} | ({7} if obj["code"] == "test: failed" else set())
                    assert obj["exit"] in want, line
                    found += 1
    assert found >= 5


def test_codes_of_robco_new_are_codes_of_the_closed_table():
    codes = error_codes()
    prefixes = {c.split(":")[0] for c in codes}
    text = CLI[CLI.index("## robco new\n"):CLI.index("## The steps of update, build, run and test")]
    assert "### What robco new leaves" in text
    seen = 0
    for row in re.findall(r"^\|.*\|$", text, re.M):
        for word in ticks(row):
            m = re.fullmatch(r"([a-z]+): ?([a-z][a-z ]*[a-z])?", word)
            if not m or m[1] not in CODE_PREFIXES:
                continue
            seen += 1
            if m[2]:
                assert word in codes, f"{word} in a table of robco new is no code"
            else:
                assert m[1] in prefixes, f"{word} in a table of robco new names no code"
    assert seen >= 20


def glob_match(pattern, path):
    return re.fullmatch("[^/]*".join(map(re.escape, pattern.split("*"))), path) is not None


def test_holotape_c_manifest_passes_the_rules_of_a_template_manifest():
    entry = package_json('"substitute"')["templates"][0]
    paths = [f["path"] for f in entry["files"]]
    subst = {f["path"]: f["substitute"] for f in entry["files"]}
    text = section(PACKAGE, "What the files of a template must hold", "####")
    assert "| `project.name` | Its value is exactly `@NAME@` |" in text
    assert "each `@NAME@` counted as 8 bytes toward the limit of 64" in text
    toml_text = next(b for b in blocks(PACKAGE, "toml") if "@NAME@" in b)
    assert subst["template.robco"] is True
    doc = tomllib.loads(toml_text)
    project = doc["project"]
    assert project["name"] == "@NAME@"
    title = project["title"].encode()
    assert all(0x20 <= b <= 0x7E for b in title)
    assert len(title) + title.count(b"@NAME@") * (8 - len("@NAME@")) <= 64
    assert project["kind"] == entry["kind"]
    for table, values in doc.items():
        for key, value in (values.items() if isinstance(values, dict) else [(table, values)]):
            if (table, key) not in (("project", "name"), ("project", "title")):
                assert "@" not in str(value), f"{table}.{key} holds a token"
    # The icon and the sources are rows of the file table.
    table = dict(re.findall(r"^\| `([^`]+)` \| (.*) \|$", section(PACKAGE, "The holotape-c template"),
                            re.M))
    assert set(table) == set(paths)
    assert project["icon"] in paths and project["icon"] in table, \
        f"icon {project['icon']} is no row of the file table"
    for pattern in doc["build"]["sources"]:
        matched = [p for p in paths if glob_match(pattern, p)]
        assert matched, f"source pattern {pattern} matches no path of the template"
        assert all(p.endswith(".c") for p in matched), matched
        assert all(p in table for p in matched)
    # Every path is plain and holds no token, and the scenario follows its rules.
    chars, devices = plain_chars(), device_names()
    for p in paths:
        assert is_plain_path(p, chars, devices) and "@" not in p
        assert not p.split("/")[0].lower() in ("robco.lock", "build"), p
    scenario = next(b for b in blocks(PACKAGE, "toml") if "[[step]]" in b)
    for step in check_scenario(tomllib.loads(scenario)):
        if "screen" in step:
            assert f"tests/golden/start/{step['screen']}.png" in paths


def table_rows(text, head):
    """The rows of the Markdown table that starts with the line `head`, as lists of cells."""
    rows = []
    for line in text.split(head + "\n", 1)[1].splitlines()[1:]:
        if not line.startswith("|"):
            break
        rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows


def test_flags_example_holds_the_keys_of_format_1():
    flags = package_json('"cflags"')
    text = section(PACKAGE, "What a tool accepts in flags.json")
    rows = table_rows(text, "| Object | Format 1 defines | A tool requires |")
    assert [r[0] for r in rows] == ["The object `linker_scripts`", "The object `crt0_defines`"]
    for obj, defines, requires in rows:
        key = ticks(obj)[0]
        assert set(flags[key]) == set(ticks(defines)), key
        assert set(ticks(requires)) < set(ticks(defines)), key
    assert "rom" not in ticks(rows[0][2]) + ticks(rows[1][2])


def test_rule_4_reads_a_star_as_underscore():
    chars, devices = plain_chars(), device_names()
    text = section(PROJECT, "Syntax")
    rows = table_rows(text, "| Pattern | Read as | Result |")
    assert len(rows) == 7
    assert "_" in chars and not any("_" in d for d in devices)
    for pattern, read_as, result in rows:
        pattern = ticks(pattern)[0]
        head, _, last = pattern.rpartition("/")
        if "*" in head:
            assert read_as == "" and result.startswith("`manifest: path`"), pattern
            continue
        assert ticks(read_as) == [last.replace("*", "_")], pattern
        ok = is_plain_path((head + "/" if head else "") + last.replace("*", "_"), chars, devices)
        assert ok == result.startswith("Fine"), pattern
        assert ok or result.startswith("`manifest: path`"), pattern


def test_golden_image_format_rows():
    text = section(CLI, "Golden images")
    rows = table_rows(text, "| Part | Rule |")
    parts = [r[0] for r in rows]
    assert parts == ["Signature and chunks", "`IHDR`", "`IDAT`", "Rows of pixels",
                     "`PLTE` and `tRNS`",
                     "Any other chunk whose name starts with a lower case letter",
                     "Any other chunk whose name starts with an upper case letter, "
                     "a second `IHDR` included"]
    rule = dict(rows)
    for fact in ("Bit depth 8", "Colour type 2", "Compression method 0, filter method 0",
                 "Interlace method 0 or 1", "A width of 640 and a height of 480",
                 "before it inflates anything"):
        assert fact in rule["`IHDR`"], fact
    assert "2^31" not in rule["`IHDR`"]
    assert "a filter type from 0 to 4" in rule["Rows of pixels"]
    assert rule["`PLTE` and `tRNS`"].startswith("Refused")
    assert rule[parts[5]].startswith("Passed over") and rule[parts[6]].startswith("Refused")
    assert "with interlace method 0" in text


def adam7_rows_and_bytes(w, h):
    """The rows and the inflated bytes of an interlaced RGB image of 8 bits per channel."""
    rows = size = 0
    for x0, y0, dx, dy in ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
                           (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)):
        pw, ph = (w - x0 + dx - 1) // dx, (h - y0 + dy - 1) // dy
        if pw and ph:
            rows, size = rows + ph, size + ph * (1 + 3 * pw)
    return rows, size


def test_golden_image_size_is_one_closed_pair():
    text = section(CLI, "The size of a golden image")
    sizes = table_rows(text, "| Width | Height | The screen |")
    assert [r[:2] for r in sizes] == [["640", "480"]]
    w, h = int(sizes[0][0]), int(sizes[0][1])
    # The pair is twice the logical surface of a tape, which PIPOS_ABI.md gives.
    abi = (SPEC / "PIPOS_ABI.md").read_text(encoding="utf-8")
    assert "uint16_t width;    /* 320 */" in abi and "uint16_t height;   /* 240 */" in abi
    assert (w, h) == (2 * 320, 2 * 240) and "320 by 240" in text
    # The header is checked before anything is inflated, and the counts follow the pair.
    checks = table_rows(text, "| Order | Check | Bound |")
    assert [r[0] for r in checks] == ["1", "2", "3"]
    assert "before it inflates a byte of `IDAT`" in checks[1][1] and checks[1][2] == "640 by 480"
    plain = h * (1 + 3 * w)
    rows, interlaced = adam7_rows_and_bytes(w, h)
    assert (plain, rows, interlaced) == (922080, 900, 922500)
    assert f"{plain:,} bytes, {h} rows of 1 + 3 x {w} bytes" in checks[2][2]
    assert f"{interlaced:,} bytes, {rows} rows in the seven passes" in checks[2][2]
    # Each party of the rule is named once.
    parties = [r[0] for r in table_rows(text, "| Party | What it must do |")]
    assert len(parties) == 4 and parties[1] == "The checker"
    assert any(p.startswith("`robco test`, and the check of a template") for p in parties)
    # A capture is held on its header, with a reason for each way to fail.
    capture = dict(table_rows(text, "| The header of the capture | The step |"))
    assert [("`simulator`" in v, "`size`" in v) for v in capture.values()] == [
        (True, False), (False, True), (False, False)]
    # The format table, the limits of an install and the template rows say the same size.
    golden = section(CLI, "Golden images")
    assert "| Size | 640 by 480 pixels" in golden
    limits = section(PACKAGE, "Limits")
    assert f"at most {interlaced:,}" in limits
    stated = table_rows(limits, "| A size that a file states | Read by | Bounded by |")
    assert len(stated) == 6 and all(len(r) == 3 and r[2] for r in stated)
    assert "640 by 480" in stated[2][2] and "32 by 32" in stated[4][2]


ENV_UNIX = ["PATH", "LC_ALL", "LANG", "TMPDIR"]
ENV_WINDOWS = ["PATH", "LC_ALL", "LANG", "TEMP", "TMP", "SystemRoot", "windir"]
ENV_GCC = ["GCC_EXEC_PREFIX", "COMPILER_PATH", "LIBRARY_PATH", "CPATH", "C_INCLUDE_PATH",
           "CPLUS_INCLUDE_PATH", "OBJC_INCLUDE_PATH", "DEPENDENCIES_OUTPUT",
           "SUNPRO_DEPENDENCIES", "SOURCE_DATE_EPOCH"]


def test_environment_tables_are_closed():
    heading = "The environment of a program the tool starts"
    text = section(CLI, heading, level="##")
    unix, windows = text.split("On Linux and macOS:\n\n")[1].split("On Windows:\n\n")
    head = "| Variable | Value | Why |"
    tables = {"unix": table_rows(unix, head), "windows": table_rows(windows, head)}
    assert [ticks(r[0]) for r in tables["unix"]] == [[v] for v in ENV_UNIX]
    assert [ticks(r[0]) for r in tables["windows"]] == [[v] for v in ENV_WINDOWS]
    for rows in tables.values():
        # Every row has a value and a reason, and the first three are the same on both.
        assert all(len(r) == 3 and r[1] and r[2] for r in rows)
        assert rows[0][1] == tables["unix"][0][1] and "`bin/`" in rows[0][1]
        assert [r[1] for r in rows[1:3]] == ["`C`", "`C`"]
        named = {v for r in rows for v in ticks(r[0])}
        assert not named & set(ENV_GCC)
        assert not named & {"DISPLAY", "WAYLAND_DISPLAY", "HOME", "LD_LIBRARY_PATH"}
    # The variables GCC acts on are named as the reason, and none is a row.
    intro = text.split("On Linux and macOS:")[0]
    assert set(ENV_GCC) <= set(ticks(intro))
    # A display variable stays unset, and no real start has shown the table.
    qemu = section(CLI, "QEMU and the tables")
    rows = table_rows(qemu, "| What a QEMU can take from the environment | Variables | "
                            "In the environment of QEMU | Why no start needs it |")
    assert [r[0] for r in rows] == ["A display", "Sound", "The configuration of the person",
                                    "Shared libraries"]
    assert all(r[2].startswith("Unset") for r in rows)
    assert "`DISPLAY`" in rows[0][1] and "-display none" in rows[0][3]
    assert "Not verified on a real start." in qemu
    # Both places that start a program link to the tables.
    anchor = "(#the-environment-of-a-program-the-tool-starts)"
    assert anchor in section(CLI, "robco build", level="##")
    assert anchor in section(CLI, "Starting QEMU")
    assert "STUDIO_CLI.md#the-environment-of-a-program-the-tool-starts" in section(
        PACKAGE, "What must be equal")


# Each text is a claim about RobCo-Studio that was false of its default
# branch when it was removed. It leaves the list when the tool holds the rule.
FALSE_STATES = [
    ("SDK_PACKAGE.md", "RobCo-Studio and the checker hold both classes as written"),
    ("SDK_PACKAGE.md", "RobCo-Studio and the checker hold all four rows"),
    ("SDK_PACKAGE.md", "RobCo-Studio makes both checks in every command"),
    ("SDK_PACKAGE.md", "RobCo-Studio reads both files at the install"),
    ("SDK_PACKAGE.md", "RobCo-Studio makes one check of `flags.json`, at the install"),
    ("SDK_PACKAGE.md", "RobCo-Studio holds both forms"),
    ("STUDIO_CLI.md", "RobCo-Studio makes this check with `project: path`"),
    ("STUDIO_PROJECT.md", "RobCo-Studio holds rules 1 to 7"),
    ("STUDIO_PROJECT.md", "RobCo-Studio refuses a leading zero"),
    ("STUDIO_PROJECT.md", "RobCo-Studio refuses the device names"),
    ("IMAGE_FORMAT.md", "State: it reads a width or a height as 1 to 9 ASCII digits"),
    ("README.md", "It checks a `*` of a pattern as `a`"),
]


@pytest.mark.parametrize("name,text", FALSE_STATES,
                         ids=[f"{n}-{i}" for i, (n, _) in enumerate(FALSE_STATES)])
def test_state_sentences_claim_nothing_the_tool_lacks(name, text):
    assert text not in (SPEC / name).read_text(encoding="utf-8")


def test_the_index_counts_the_checks_of_robco_new_as_the_spec_does():
    """The index row of what robco new leaves says the state line's count."""
    new = section((SPEC / "STUDIO_CLI.md").read_text(encoding="utf-8"), "robco new",
                  level="##")
    count = re.search(r"^State: RobCo-Studio makes (all \w+ checks)", new, re.M).group(1)
    index = (SPEC / "README.md").read_text(encoding="utf-8")
    row = next(r for r in index.splitlines() if r.startswith("| What `robco new` leaves"))
    assert f"RobCo-Studio makes {count}" in row


def test_the_state_of_what_robco_new_leaves_names_check_7_as_made():
    """The state line of what robco new leaves agrees with the one of robco new."""
    leaves = section((SPEC / "STUDIO_CLI.md").read_text(encoding="utf-8"),
                     "What robco new leaves", level="###")
    state = re.search(r"^State: .*$", leaves, re.M).group(0)
    assert "reads no `template.robco`" not in state
    assert "none of the checks of check 7" not in state
    assert "In check 7 it reads" in state


def test_the_state_of_the_files_of_a_template_names_two_rows_held():
    """The state line under who holds each rule says Studio holds two rows."""
    text = (SPEC / "SDK_PACKAGE.md").read_text(encoding="utf-8")
    start = text.index("Who holds each rule:")
    state = re.search(r"^State: .*$", text[start:], re.M).group(0)
    assert "nothing else of a template's files" not in state
    assert "does not hold the second row" not in state
    assert "RobCo-Studio holds the first two rows" in state


def test_the_index_says_where_the_states_were_read():
    index = (SPEC / "README.md").read_text(encoding="utf-8")
    pattern = re.compile(r"RobCo-Studio `[0-9a-f]{7}`.*Pip-OS `[0-9a-f]{7}`.*"
                         r"RobCo-Reel `[0-9a-f]{7}`")
    assert len([line for line in index.splitlines() if pattern.search(line)]) == 1


def test_card_examples_count_their_verdicts():
    """The result of a card command counts the verdict lines before it."""
    for run in json_line_runs():
        result = run[-1][1]
        if result.get("command") not in ("card check", "card boot"):
            continue
        states = [o["state"] for _, o in run if o["kind"] == "verdict"]
        assert (result["held"], result["failed"], result["not_run"]) == (
            states.count("held"), states.count("failed"), states.count("not run")), run[-1][0]


def holo_order(path):
    """The place of a path of /UOS/HOLO in the lines of robco card check."""
    parts = path[len("/UOS/HOLO/"):].split("/")
    if len(parts) == 1:
        return (0, b"", parts[0].encode())
    return (1, parts[0].encode(), parts[1].encode())


def test_terminal_card_example_holds_a_tape_folder_in_order():
    """The terminal example lists the files of /UOS/HOLO, loose ones first, then each folder."""
    runs = [run for run in json_line_runs()
            if run[-1][1].get("command") == "card check" and run[-1][1]["chain"] == "terminal"]
    assert runs
    for run in runs:
        for check in ("image", "item"):
            paths = [o["subject"] for _, o in run if o["kind"] == "verdict"
                     and o["check"] == check and o["subject"].startswith("/UOS/HOLO/")]
            assert paths == sorted(paths, key=holo_order), check
            assert any(p.count("/") == 3 for p in paths), check
            assert any(p.count("/") == 4 and p.endswith("/TAPE.HTP") for p in paths), check
        details = {o["subject"]: o["detail"] for _, o in run
                   if o["kind"] == "verdict" and o["check"] == "item"}
        for path, detail in details.items():
            kind = "label" if path.count("/") == 4 and path.endswith("/TAPE.HTP") else "text"
            assert detail.startswith(f"kind {kind}, "), path
    rule = section(CLI, "Checks of a card", "###")
    assert "files right inside `/UOS/HOLO` first, then each tape folder" in rule
