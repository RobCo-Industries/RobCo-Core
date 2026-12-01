"""Boot examples/kbd: the keyboard input backend with no keypad scanner.

QEMU has no model of the chip, so the start finds it absent and every
key comes from a "kbd <key> <1|0>" line on the script channel. The line
goes through the real layout and the keymap. Lines that must keep a
guest-time gap go out in one send: the guest reads the next line as
soon as a "wait" ends, so no check depends on host timing.
"""

import re
import time

from harness.boot import boot

READY = re.compile(r"@RC stage=kbd ev=ready\n")
TIMEOUT = 60
NOTHING_S = 0.3


def markers(vm, name):
    return [m for m in vm.markers() if m.get("stage") == "kbd" and m.get("ev") == name]


def kbd_events(vm):
    return [(m["type"], m["code"], int(m["value"]))
            for m in markers(vm, "event") if m["src"] == "kbd"]


def replies(vm):
    return [line for line in vm.lines(port=1) if line.startswith(("ok", "err"))]


def no_exception(vm):
    assert not [m for m in vm.markers() if m.get("ev") == "exception"], vm.serial


def start(vm):
    vm.wait_for(READY, timeout=TIMEOUT)
    vm.wait_for("ready\n", timeout=TIMEOUT, port=1)


def send_lines(vm, lines):
    """Sends the lines in one write and returns their answers."""
    n = len(replies(vm))
    vm.send("".join(line + "\n" for line in lines), port=1)
    deadline = time.monotonic() + TIMEOUT
    while len(replies(vm)) < n + len(lines):
        assert time.monotonic() < deadline, vm.serial2
        time.sleep(0.02)
    return replies(vm)[n:]


def type_lines(vm, lines):
    """Sends the lines, checks each answers ok, waits NOTHING_S and returns the new events."""
    n = len(kbd_events(vm))
    assert send_lines(vm, lines) == ["ok"] * len(lines), vm.serial2
    time.sleep(NOTHING_S)
    return kbd_events(vm)[n:]


def state(vm):
    reply = vm.script("state")
    assert reply.status == "ok" and len(reply.lines) == 1, reply
    return reply.lines[0]


def test_kbd_absent_in_bounded_time(board, example_image):
    with boot(example_image("kbd"), board, serial2=True) as vm:
        start(vm)
        kbd = markers(vm, "kbd")
        assert len(kbd) == 1, vm.serial
        got = [kbd[0][k] for k in ("i2c", "attach", "start", "status")]
        assert got == ["0", "-41", "-8", "absent"], vm.serial
        assert int(kbd[0]["ms"]) < 1000, vm.serial
        assert state(vm) == "kbd=absent lock=0", vm.serial2
        no_exception(vm)


def test_kbd_types_through_the_layout(board, example_image):
    with boot(example_image("kbd"), board, serial2=True) as vm:
        start(vm)
        assert type_lines(vm, ["kbd 22 1"]) == [("char", "97", 0)], vm.serial
        assert type_lines(vm, ["kbd 22 0"]) == [], vm.serial
        assert type_lines(vm, ["kbd 31 1", "kbd 22 1", "kbd 22 0", "kbd 31 0"]) \
            == [("char", "65", 0)], vm.serial
        assert type_lines(vm, ["kbd 64 1", "kbd 64 0"]) \
            == [("key", "select", 1), ("key", "select", 0)], vm.serial
        assert type_lines(vm, ["kbd 66 1", "kbd 19 1", "kbd 19 0", "kbd 66 0"]) \
            == [("key", "up", 1), ("key", "up", 0)], vm.serial
        assert type_lines(vm, ["kbd 65 1", "kbd 34 1", "kbd 34 0", "kbd 65 0"]) \
            == [("char", "3", 0)], vm.serial
        no_exception(vm)


def test_kbd_release_first_sends_nothing(board, example_image):
    with boot(example_image("kbd"), board, serial2=True) as vm:
        start(vm)
        assert type_lines(vm, ["kbd 22 0", "kbd 45 0"]) == [], vm.serial
        no_exception(vm)


def test_kbd_lock(board, example_image):
    with boot(example_image("kbd"), board, serial2=True) as vm:
        start(vm)
        assert type_lines(vm, ["kbd 21 1", "kbd 21 0"]) == [], vm.serial
        assert state(vm) == "kbd=absent lock=1", vm.serial2
        assert type_lines(vm, ["kbd 22 1", "kbd 22 0"]) == [("char", "65", 0)], vm.serial
        no_exception(vm)


def test_kbd_named_key_repeats_and_a_character_does_not(board, example_image):
    with boot(example_image("kbd"), board, serial2=True) as vm:
        start(vm)
        got = type_lines(vm, ["kbd 45 1", "wait 800", "kbd 45 0"])
        assert got[0] == ("key", "back", 1) and got[-1] == ("key", "back", 0), got
        assert 1 <= len(got) - 2 <= 4, got
        assert all(e == ("key", "back", 2) for e in got[1:-1]), got
        assert type_lines(vm, ["kbd 22 1", "wait 800", "kbd 22 0"]) == [("char", "97", 0)], \
            vm.serial
        no_exception(vm)


def test_kbd_characters_repeat_with_the_flag(board, example_image):
    image = example_image("kbd", "chars", "-DKBD_DEMO_REPEAT_CHARS=1")
    with boot(image, board, serial2=True) as vm:
        start(vm)
        got = type_lines(vm, ["kbd 22 1", "wait 800", "kbd 22 0"])
        assert got[0] == ("char", "97", 0), got
        assert len(got) >= 2 and all(e == ("char", "97", 2) for e in got[1:]), got
        no_exception(vm)


def test_kbd_line_errors(board, example_image):
    with boot(example_image("kbd"), board, serial2=True) as vm:
        start(vm)
        bad = [("kbd 0 1", "err bad key"), ("kbd 81 1", "err bad key"),
               ("kbd x 1", "err bad key"), ("kbd 300 1", "err bad key"),
               ("kbd 22 2", "err bad value"), ("kbd 22", "err bad value")]
        for line, answer in bad:
            assert vm.script(line) == (answer, []), (line, vm.serial2)
        time.sleep(NOTHING_S)
        assert kbd_events(vm) == [], vm.serial
        no_exception(vm)


def test_kbd_line_without_a_keyboard(board, example_image):
    with boot(example_image("input"), board, serial2=True) as vm:
        vm.wait_for(re.compile(r"@RC stage=input ev=ready\n"), timeout=TIMEOUT)
        vm.wait_for("ready\n", timeout=TIMEOUT, port=1)
        assert vm.script("kbd 22 1") == ("err no keyboard", []), vm.serial2
        no_exception(vm)
