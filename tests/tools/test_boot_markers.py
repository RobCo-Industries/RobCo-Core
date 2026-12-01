"""The marker tables in BOOT_PROTOCOL.md match each other and the code.

The Events table matches what examples/chain1 and chain2 print. Every table
that names a stage for an event, here and in SDK_PACKAGE.md, finds that stage
in the `Printed by` column. The table of the state at entry agrees with the
board table of the test harness and with the registers of a handoff.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = ROOT / "docs/spec/BOOT_PROTOCOL.md"
PACKAGE = ROOT / "docs/spec/SDK_PACKAGE.md"
SOURCES = [ROOT / "examples/chain1/main.c", ROOT / "examples/chain2/main.c"]

# Events the chain examples print that the spec lists.
CHAIN_EVENTS = ("boot", "handoff", "mount", "load", "fallback", "error", "jump", "ready",
                "shell", "halt")


def spec_keys():
    """{event: [keys]} from the Events table."""
    text = SPEC.read_text()
    table = text[text.index("### Events"):text.index("| Stage | Must emit |")]
    keys = {}
    for m in re.finditer(r"^\| `(\w+)` \| ([^|]*)\|", table, re.M):
        cell = m.group(2).strip().strip("`")
        keys[m.group(1)] = [k.split("=")[0] for k in cell.split()] if cell else []
    return keys


def printed():
    """{event: [format strings]} from the k_printf calls of the chain examples."""
    out = {}
    for src in SOURCES:
        text = re.sub(r'"\s*\n\s*"', "", src.read_text())  # join split string literals
        text = re.sub(r'"\s*[A-Z][A-Z0-9_]*\s*"', "X", text)  # and macros between them
        for m in re.finditer(r'ev=(\w+)([^"]*)', text):
            out.setdefault(m.group(1), []).append(m.group(2))
    return out


def test_chain_events_are_specified():
    keys = spec_keys()
    for ev in printed():
        if ev in CHAIN_EVENTS:
            assert ev in keys, f"ev={ev} is printed but not in the spec"


def test_spec_keys_are_printed():
    """Some line of each event prints every key the spec lists for it."""
    keys = spec_keys()
    got = printed()
    for ev in CHAIN_EVENTS:
        assert ev in keys, ev
        assert ev in got, f"ev={ev} is specified but neither chain example prints it"
        assert any(all(re.search(rf"\b{k}=", f) for k in keys[ev]) for f in got[ev]), \
            f"no ev={ev} line prints all of {keys[ev]}"


def section(text, heading):
    """The text from `heading` to the next heading of the same level or above."""
    level = heading.split(" ")[0]
    start = text.index(heading + "\n")
    ends = [text.find("\n" + "#" * n + " ", start + 1) for n in range(1, len(level) + 1)]
    return text[start:min((e for e in ends if e != -1), default=len(text))]


def stage_names():
    """The `@RC` names of Stage ids, and the runner ROM."""
    ids = section(SPEC.read_text(), "### Stage ids")
    names = set(re.findall(r"^\| \d+ \| [^|]+ \| `(\w+)` \|$", ids, re.M))
    assert {"bios", "pipos", "deitrix"} <= names
    return names | {"runner"}


def printed_by():
    """{event: {stage}} from the `Printed by` column of the Events table."""
    text = section(SPEC.read_text(), "### Events")
    text = text[:text.index("| Stage | Must emit |")]
    stages = stage_names()
    out = {}
    for row in re.findall(r"^\| `\w+` \|.*$", text, re.M):
        cells = re.split(r"(?<!\\)\|", row)
        ev, cell = cells[1].strip().strip("`"), cells[3]
        assert ev not in out, f"event {ev} has two rows"
        out[ev] = set(re.findall(r"`(\w+)`", cell)) & stages
        assert out[ev], f"event {ev} has no stage in Printed by"
    assert len(out) >= 50, len(out)
    return out


def events_of(cell):
    """The event names of a cell, without their keys: `ready rom=1` gives ready."""
    return [w.split()[0] for w in re.findall(r"`([a-z_]+(?: [a-z_]+=\S+)?)`", cell)
            if "=" not in w.split()[0]]


def test_every_event_a_stage_must_emit_has_that_stage_in_printed_by():
    by = printed_by()
    text = section(SPEC.read_text(), "### Events")
    table = text[text.index("| Stage | Must emit |"):]
    rows = re.findall(r"^\| ((?:`\w+`(?:, )?)+) \| (.*) \|$", table, re.M)
    assert len(rows) == 6, rows
    for stages, cell in rows:
        for stage in re.findall(r"`(\w+)`", stages):
            for ev in events_of(cell):
                assert ev in by, f"Must emit of {stage}: {ev} is no row of Events"
                assert stage in by[ev], f"Must emit of {stage}: {ev} lacks {stage} in Printed by"



def events_row(event):
    """The row of `event` in the Events table."""
    text = section(SPEC.read_text(), "### Events")
    text = text[:text.index("| Stage | Must emit |")]
    rows = re.findall(rf"^\| `{event}` \|.*$", text, re.M)
    assert len(rows) == 1, f"{event}: {len(rows)} rows"
    return rows[0]


def test_keyboard_is_printed_by_the_five_terminal_images():
    assert printed_by()["keyboard"] == {"bios", "bootagent", "maint", "diag", "uos"}


def test_countdown_is_printed_by_the_agent_and_by_uos():
    assert printed_by()["countdown"] == {"bootagent", "uos"}


def test_the_events_section_says_what_it_leaves_out():
    text = section(SPEC.read_text(), "### Events")
    assert "Events that this table does not list belong" in text


def test_ready_names_the_screen_of_uos():
    row = events_row("ready")
    for word in ("`screen`", "`login`"):
        assert word in row, f"ready lacks {word}"


def test_rom_is_a_row_with_the_keys_pipos_prints():
    assert printed_by().get("rom") == {"pipos"}, "rom is no row of pipos"
    assert spec_keys()["rom"] == ["rc", "name", "version", "size", "crc"]
    assert "rom" in events_of(section(SPEC.read_text(), "### Events").split(
        "| `pipos` |")[-1].splitlines()[0])


def test_uos_prints_one_ready_per_boot():
    """UOS prints `ready screen=login` or `ready screen=first`, never both."""
    row = events_row("ready")
    assert "second `ready`" not in row, "ready says UOS prints a second ready"
    assert "one `ready`" in row, "ready does not say UOS prints one ready"


def test_login_has_a_line_per_attempt_and_a_line_per_state():
    row = events_row("login")
    for word in ("`result`", "`ok`", "`bad`", "`state`"):
        assert word in row, f"login lacks {word}"


def test_cmd_is_two_lines_at_least():
    row = events_row("cmd")
    for word in ("`state`", "start", "end"):
        assert word in row, f"cmd lacks {word}"
    assert "One after every command" not in row


def test_cmd_output_lists_every_value_uos_prints():
    """UOS write_output() prints written, kept, toobig or failed."""
    row = events_row("cmd")
    m = re.search(r"`output` is ([^.]*)\.", row)
    assert m, "cmd names no values of output"
    assert set(re.findall(r"`(\w+)`", m[1])) == {"written", "kept", "toobig", "failed"}


def test_ready_login_may_wait_for_a_covering_screen():
    """UOS prints ready screen=login before the login shows when a screen covers the banner."""
    row = events_row("ready")
    assert "covers the banner" in row, "ready does not say the login may wait"


def test_ready_rtc_differs_by_screen():
    """On screen=first rtc is the clock read, on screen=login the chip detection."""
    row = events_row("ready")
    assert "clock chip answered" not in row, "ready says rtc=1 means a chip answered"
    assert "read the clock" in row and "detected" in row, "ready lacks the two rtc sources"


def test_uaf_names_the_refused_result():
    """UOS shuaf.c prints uaf result=written or result=refused why=lastadmin."""
    row = events_row("uaf")
    for word in ("`written`", "`refused`", "`lastadmin`"):
        assert word in row, f"uaf lacks {word}"


def test_nightly_steps_are_rows_with_their_keys():
    import importlib.util
    path = ROOT / "tools/nightly/boot_card.py"
    spec = importlib.util.spec_from_file_location("nightly_boot_card", path)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    by = printed_by()
    checked = 0
    for chain, steps in tool.CHAINS.items():
        for what, stage, ev, keys in steps:
            if stage is None:
                continue
            assert stage in by.get(ev, ()), f"{chain}, {what}: {stage} does not print {ev}"
            row = events_row(ev)
            for key in keys:
                assert f"`{key}" in row, f"{chain}, {what}: the {ev} row names no {key}"
            checked += 1
    assert checked >= 10, checked


def test_third_stage_section_says_what_exists():
    text = section(SPEC.read_text(), "## Third-stage markers")
    assert "They are being implemented" not in text


def test_deitrix_is_no_row_and_its_ready_line_is_named():
    assert not any("deitrix" in stages for stages in printed_by().values())
    text = section(SPEC.read_text(), "### Events")
    table = text[text.index("| Stage | Must emit |"):]
    rows = re.findall(r"^\| ((?:`\w+`(?:, )?)+) \|", table, re.M)
    assert rows and not any("`deitrix`" in row for row in rows), rows
    assert "`deitrix: ready`" in text


def test_the_index_names_the_five_stage_commits():
    index = (ROOT / "docs/spec/README.md").read_text()
    lines = section(index, "## What the code implements").splitlines()
    names = ("RETROS-BIOS", "MFBootAgent", "UOS", "Pip-OS", "Deitrix")
    found = [line for line in lines
             if all(re.search(rf"\b{n} `[0-9a-f]{{7}}`", line) for n in names)]
    assert len(found) == 1, found


def test_holo_kill_names_the_mode_reason():
    row = events_row("holo_kill")
    for word in ("`mode`", "`eject`"):
        assert word in row, f"holo_kill lacks {word}"


def test_shell_request_names_the_keyboard_source():
    row = events_row("shell_request")
    for word in ("`console`", "`keyboard`", "`maint`"):
        assert word in row, f"shell_request lacks {word}"


def test_every_events_row_has_four_cells():
    text = section(SPEC.read_text(), "### Events")
    text = text[:text.index("| Stage | Must emit |")]
    rows = re.findall(r"^\| `\w+` \|.*$", text, re.M)
    assert rows
    for row in rows:
        cells = re.split(r"(?<!\\)\|", row)[1:-1]
        assert len(cells) == 4, f"{len(cells)} cells: {row[:60]}"


def test_whose_line_tables_name_only_stages_that_print_the_event():
    by = printed_by()
    stages = stage_names()
    text = section(SPEC.read_text(), "### Whose line a marker is")
    transfers = text[text.index("| Transfer | Kind |"):text.index("The runner ROM adds")]
    cases = text[text.index("| Case | Lines |"):text.index("A reader keeps every line.")]
    checked = 0
    for row in re.findall(r"^\| .* \|$", transfers, re.M)[2:]:
        for cell in row.strip("|").split("|")[2:]:
            m = re.fullmatch(r" ((?:`\w+`(?:, | or )?)+): (.*) ", cell)
            if not m:
                continue
            for stage in set(re.findall(r"`(\w+)`", m[1])) & stages:
                # The first sentence lists the lines. A later one may name a call.
                for ev in events_of(m[2].split(". ")[0]):
                    assert stage in by.get(ev, ()), f"transfer table: {stage} prints {ev}"
                    checked += 1
    for row in re.findall(r"^\| .* \|$", cases, re.M)[2:]:
        for sentence in row.split("|")[2].split(". "):
            m = re.match(r" ?`(\w+)` prints (.*)", sentence)
            if not m or m[1] not in stages:
                continue
            for ev in events_of(m[2]):
                assert m[1] in by.get(ev, ()), f"case table: {m[1]} prints {ev}"
                checked += 1
    assert checked >= 20, checked


def test_every_kernel_event_of_the_package_spec_is_a_row_of_events():
    by = printed_by()
    text = PACKAGE.read_text()
    events = set(re.findall(r"\bev=(\w+)", text))
    assert {"rom_exit", "holo_start", "holo_kill", "run", "done"} <= events
    for ev in events:
        assert ev in by, f"SDK_PACKAGE.md names ev={ev}, which is no row of Events"
    for stage, ev in re.findall(r"@RC stage=(\w+) ev=(\w+)", text):
        assert stage in by[ev], f"SDK_PACKAGE.md prints ev={ev} under {stage}"


def state_rows():
    """{property: [cells]} of the table of State at entry."""
    text = section(SPEC.read_text(), "### State at entry")
    rows = {}
    for row in re.findall(r"^\| .* \|$", text, re.M):
        cells = [c.strip() for c in row.strip("|").split(" | ")]
        if len(cells) == 5:
            rows[cells[0].strip("`")] = cells[1:]
    assert "Processor mode" in rows and "r3" in rows
    return rows


def test_stub_column_agrees_with_the_board_table():
    from harness.boot import BOARDS
    rows = state_rows()
    assert rows["Property"][1] == "Firmware entry, by the stub of the tests"
    mode = rows["Processor mode"][1]
    named = {}
    for sentence in mode.split(". "):
        word = "hyp" if "HYP" in sentence.split(" on ")[0] else "svc"
        for board in re.findall(r"`(raspi\w+)`", sentence):
            named.setdefault(board, word)
    assert named == {b: v.auto_mode for b, v in BOARDS.items()}, f"Processor mode: {named}"
    ids = {int(x, 16) for x in re.findall(r"`(0x[0-9A-Fa-f]+)`", rows["r1"][1])}
    assert ids == {v.mach_id for v in BOARDS.values()}, f"r1: {sorted(map(hex, ids))}"


def numbers(cell):
    return set(re.findall(r"`(0x[0-9A-Fa-f]+|\d+)`", cell))


def test_handoff_registers_agree_with_registers_at_entry():
    rows = state_rows()
    assert rows["Property"][2].startswith("Handoff")
    text = section(SPEC.read_text(), "## Registers at entry")
    regs = dict(re.findall(r"^\| (r[0-3]) \| (.*) \|$", text, re.M))
    assert sorted(regs) == ["r0", "r1", "r2", "r3"]
    for reg, value in regs.items():
        assert numbers(rows[reg][2]) == numbers(value), \
            f"{reg}: State at entry says {rows[reg][2]!r}, Registers at entry {value!r}"
