"""Boot examples/controls with GPIO levels driven through qtest: four dials and a push.

The guest samples on its 100 Hz tick with a 20 ms debounce, as
examples/input does. Each turn is judged as in test_input_gpio.py.
The expander tests attach QEMU's pca9554 model at 0x20 and drive its
lines with harness/pigpiox.py: the mode switch on lines 0 to 4, the
flashlight on 5 and power on 6. The guest reads the port every 20 ms
with a 40 ms debounce.
"""

import re
import time

from harness import hosttiming
from harness.boot import boot
from harness.pigpio import PiGpio, slip
from harness.pigpiox import PiGpiox, device_args
# timed() reads the guest's "ticks" command through ticks().
from test_input_gpio import EVENT_WAIT_S, JITTER_TRIES, judged, settle, ticks, timed  # noqa: F401

PUSH = 16
DIALS = [(23, 24), (17, 27), (5, 6), (22, 26)]
ALL_DIAL_PINS = [pin for pair in DIALS for pin in pair]
STATE_S = 0.030
TIMEOUT = 60


def markers(vm, name):
    return [m for m in vm.markers() if m.get("stage") == "controls" and m.get("ev") == name]


def gpio_events(vm):
    return [(m["type"], m["code"], int(m["value"]))
            for m in markers(vm, "event") if m["src"] == "gpio"]


def totals(vm):
    """The four dial totals from the guest's "totals" command."""
    reply = vm.script("totals")
    m = re.search(r"dial0=(-?\d+) dial1=(-?\d+) dial2=(-?\d+) dial3=(-?\d+) dropped=\d+",
                  " ".join(reply.lines))
    assert m, reply
    return [int(v) for v in m.groups()]


def start(vm, status):
    vm.wait_for(re.compile(r"@RC stage=controls ev=ready\n"), timeout=TIMEOUT)
    vm.wait_for("ready\n", timeout=TIMEOUT, port=1)
    gpio = markers(vm, "gpio")
    assert len(gpio) == 1 and gpio[0]["status"] == status, vm.serial
    return PiGpio(vm, vm.qmp.machine)


def wait_events(vm, n, done):
    deadline = time.monotonic() + EVENT_WAIT_S
    while not done(gpio_events(vm)[n:]) and time.monotonic() < deadline:
        time.sleep(0.02)
    settle()
    return gpio_events(vm)[n:]


def turn(vm, io, dial, detents):
    """Turns one dial and returns (change of the four totals, GPIO events of the run).

    Retried, then skipped, while a tick gap could hide a state: the run
    counts when no tick was missed and every gap was shorter than a
    state, less what the host cut from it.
    """
    pin_a, pin_b = DIALS[dial]
    for _ in range(JITTER_TRIES):
        n, t0 = len(gpio_events(vm)), totals(vm)

        def run():
            io.turn(pin_a, pin_b, detents, STATE_S)
            deadline = time.monotonic() + EVENT_WAIT_S
            while totals(vm)[dial] - t0[dial] != detents and time.monotonic() < deadline:
                time.sleep(0.02)
            settle()
            return [t - s for t, s in zip(totals(vm), t0)], gpio_events(vm)[n:]

        missed, gap, _, (got, ev) = timed(vm, run)
        _, short = slip(io.log)
        if judged(missed, gap < STATE_S - short):
            return got, ev
    hosttiming.skip(f"a tick gap of {gap * 1000:.1f} ms, a state cut by "
                    f"{short * 1000:.1f} ms, {missed} ticks missed")


def no_exception(vm):
    assert not [m for m in vm.markers() if m.get("ev") == "exception"], vm.serial


def test_controls_push_held_at_start(board, example_image):
    """The push held at power-on: the dials rest high, so the guard passes."""
    with boot(example_image("controls"), board, serial2=True, qtest=True,
              gpio_high=ALL_DIAL_PINS) as vm:
        io = start(vm, "active")
        init = markers(vm, "init")
        assert len(init) == 1, vm.serial
        assert [init[0][k] for k in ("dial0", "dial1", "dial2", "dial3", "gpio", "script")] \
            == ["0"] * 6, vm.serial
        ev = wait_events(vm, 0, lambda e: len(e) >= 1)
        assert ev[:1] == [("key", "dial_push", 1)], vm.serial
        io.set(PUSH, 1)
        ev = wait_events(vm, 0, lambda e: ("key", "dial_push", 0) in e)
        assert ev == [("key", "dial_push", 1), ("key", "dial_push", 0)], vm.serial
        got, ev = turn(vm, io, 0, 1)
        assert (got, ev) == ([1, 0, 0, 0], [("dial", "0", 1)]), vm.serial
        no_exception(vm)


def test_controls_all_low_disables(board, example_image):
    """Every line low, as in QEMU with nothing driven: the guard stops the backend."""
    with boot(example_image("controls"), board, serial2=True, qtest=True) as vm:
        start(vm, "disabled_stuck")
        assert totals(vm) == [0, 0, 0, 0]
        settle()
        assert gpio_events(vm) == [], vm.serial
        no_exception(vm)


def test_controls_four_dials_turn_alone(board, example_image):
    """Each dial moves its own total and no other."""
    with boot(example_image("controls"), board, serial2=True, qtest=True,
              gpio_high=ALL_DIAL_PINS + [PUSH]) as vm:
        io = start(vm, "active")
        for dial in range(4):
            for detents in (2, -1):
                got, ev = turn(vm, io, dial, detents)
                want = [detents if d == dial else 0 for d in range(4)]
                sign = 1 if detents > 0 else -1
                assert (got, ev) == (want, [("dial", str(dial), sign)] * abs(detents)), \
                    (dial, detents, vm.serial)
        no_exception(vm)


def switch0(vm):
    """The first field of the guest's "state" answer: (status, "switch0=<n>")."""
    reply = vm.script("state")
    return reply.status, [line.split()[0] for line in reply.lines]


def script_events(vm):
    return [(m["type"], m["code"], int(m["value"]))
            for m in markers(vm, "event") if m["src"] == "script"]


def wait_script(vm, n):
    deadline = time.monotonic() + TIMEOUT
    while len(script_events(vm)) < n and time.monotonic() < deadline:
        time.sleep(0.02)
    time.sleep(0.3)
    return script_events(vm)


def test_controls_script_switch(board, example_image):
    """switch <i> <pos> pushes a SWITCH event and keeps the position; dial <i> <n> turns any dial."""
    with boot(example_image("controls"), board, serial2=True) as vm:
        start(vm, "disabled_stuck")
        assert switch0(vm) == ("ok", ["switch0=-1"]), vm.serial2
        assert vm.script("switch 0 2").status == "ok", vm.serial2
        assert wait_script(vm, 1) == [("switch", "0", 2)], vm.serial
        assert switch0(vm) == ("ok", ["switch0=2"]), vm.serial2
        assert vm.script("switch 0 2").status == "ok", vm.serial2
        assert wait_script(vm, 2) == [("switch", "0", 2)] * 2, vm.serial
        assert vm.script("switch 0 31").status == "ok", vm.serial2
        assert switch0(vm) == ("ok", ["switch0=31"]), vm.serial2
        bad = [("switch", "err bad switch"), ("switch 1 0", "err bad switch"),
               ("switch x 0", "err bad switch"), ("switch 0", "err bad position"),
               ("switch 0 32", "err bad position"), ("switch 0 -1", "err bad position"),
               ("switch 0 +1", "err bad position"), ("switch 0 x", "err bad position"),
               ("switch 0 1 2", "err bad position")]
        for line, answer in bad:
            assert vm.script(line) == (answer, []), (line, vm.serial2)
        assert switch0(vm) == ("ok", ["switch0=31"]), vm.serial2
        assert wait_script(vm, 3) == [("switch", "0", 2)] * 2 + [("switch", "0", 31)], vm.serial
        assert vm.script("dial 2 +1").status == "ok", vm.serial2
        assert vm.script("dial 3 -2").status == "ok", vm.serial2
        assert totals(vm) == [0, 0, 1, -2], vm.serial2
        no_exception(vm)


SWITCH_LINES = [0, 1, 2, 3, 4]
XNAMES = {"light": 5, "power": 6}
NOTHING_S = 0.3
STATUS_S = 5.0


def xpad_events(vm):
    """Events from the expander: (type, code, value, down), down None for a switch."""
    return [(m["type"], m["code"], int(m["value"]),
             int(m["down"]) if "down" in m else None)
            for m in markers(vm, "event") if m["src"] == "gpiox"]


def wait_xpad(vm, n, done):
    """Waits up to EVENT_WAIT_S until done(expander events since index n) holds."""
    deadline = time.monotonic() + EVENT_WAIT_S
    while not done(xpad_events(vm)[n:]) and time.monotonic() < deadline:
        time.sleep(0.02)
    return xpad_events(vm)[n:]


def nothing_new(vm, n):
    """Waits NOTHING_S and returns the expander events since index n."""
    time.sleep(NOTHING_S)
    return xpad_events(vm)[n:]


def state(vm):
    """The guest's "state" answer as a dict of its fields."""
    reply = vm.script("state")
    assert reply.status == "ok" and len(reply.lines) == 1, reply
    return dict(field.split("=", 1) for field in reply.lines[0].split())


def wait_status(vm, status):
    """Polls "state" until xpad=<status>, at most STATUS_S. Returns (fields, seconds)."""
    t0 = time.monotonic()
    while True:
        st = state(vm)
        if st["xpad"] == status or time.monotonic() - t0 > STATUS_S:
            return st, time.monotonic() - t0
        time.sleep(0.02)


def boot_xpad(example_image, board, pos=None, low=(), xpad=True):
    """Boots the example with the nine GPIO lines high and, with xpad, the expander.

    pos puts the switch at a position and low pulls lines low before the
    guest starts.
    """
    def hook(q):
        io = PiGpiox(q)
        if pos is not None:
            io.select(SWITCH_LINES, pos)
        for pin in low:
            io.set(pin, 0)

    extra = {"extra_args": device_args(), "pre_start": hook} if xpad else {}
    return boot(example_image("controls"), board, serial2=True, qtest=True,
                gpio_high=ALL_DIAL_PINS + [PUSH], **extra)


def xpad_ready(vm, pos=None):
    """Waits for ev=ready on both ports and returns the ev=xpad marker and the line helper.

    With pos, also waits for the switch event of the start, which the
    guest prints after ev=ready.
    """
    start(vm, "active")
    xpad = markers(vm, "xpad")
    assert len(xpad) == 1, vm.serial
    if pos is not None:
        assert wait_xpad(vm, 0, lambda e: len(e) >= 1) == [("switch", "0", pos, None)], \
            vm.serial
    return xpad[0], PiGpiox(vm, names=XNAMES)


def xpad_fields(m):
    return [m[k] for k in ("i2c", "attach", "start", "status", "switch")]


def tap_key(vm, io, name):
    """Press, wait for the press, release, wait for the release. Returns the events."""
    n = len(xpad_events(vm))
    io.press(name)
    wait_xpad(vm, n, lambda e: ("key", name, 1, 1) in e)
    io.release(name)
    return wait_xpad(vm, n, lambda e: ("key", name, 0, 0) in e)


def test_controls_xpad_position_at_start(board, example_image):
    """The switch position set before power-on is known when the backend starts."""
    with boot_xpad(example_image, board, pos=3) as vm:
        xpad, _ = xpad_ready(vm)
        assert xpad_fields(xpad) == ["0", "0", "0", "active", "3"], vm.serial
        assert nothing_new(vm, 0) == [("switch", "0", 3, None)], vm.serial
        no_exception(vm)


def test_controls_xpad_switch_moves(board, example_image):
    """A new position gives one event; no line, two lines and the same position give none."""
    with boot_xpad(example_image, board, pos=0) as vm:
        _, io = xpad_ready(vm, 0)
        n = len(xpad_events(vm))
        io.select(SWITCH_LINES, 2)
        assert wait_xpad(vm, n, lambda e: len(e) >= 1) == [("switch", "0", 2, None)], vm.serial
        assert nothing_new(vm, n + 1) == [], vm.serial
        assert state(vm)["switch0"] == "2"
        io.select(SWITCH_LINES, None)
        assert nothing_new(vm, n + 1) == [], vm.serial
        assert state(vm)["switch0"] == "2"
        io.set(1, 0)
        io.set(3, 0)
        assert nothing_new(vm, n + 1) == [], vm.serial
        io.select(SWITCH_LINES, 2)
        assert nothing_new(vm, n + 1) == [], vm.serial
        io.select(SWITCH_LINES, 4)
        assert wait_xpad(vm, n + 1, lambda e: len(e) >= 1) == [("switch", "0", 4, None)], \
            vm.serial
        assert nothing_new(vm, n + 2) == [], vm.serial
        no_exception(vm)


def test_controls_xpad_buttons(board, example_image):
    """The flashlight and power buttons give a press and a release each."""
    with boot_xpad(example_image, board, pos=0) as vm:
        _, io = xpad_ready(vm, 0)
        for name in ("light", "power"):
            n = len(xpad_events(vm))
            tap_key(vm, io, name)
            assert nothing_new(vm, n) == [("key", name, 1, 1), ("key", name, 0, 0)], vm.serial
        no_exception(vm)


def test_controls_xpad_button_low_at_start(board, example_image):
    """A button held at power-on gives no press until its line has read open once."""
    with boot_xpad(example_image, board, pos=0, low=[XNAMES["power"]]) as vm:
        _, io = xpad_ready(vm, 0)
        n = len(xpad_events(vm))
        assert nothing_new(vm, n) == [], vm.serial
        io.release("power")
        time.sleep(0.2)
        assert xpad_events(vm)[n:] == [], vm.serial
        tap_key(vm, io, "power")
        assert nothing_new(vm, n) == [("key", "power", 1, 1), ("key", "power", 0, 0)], \
            vm.serial
        no_exception(vm)


def test_controls_xpad_absent(board, example_image):
    """No expander: the start fails cleanly and the dials still work."""
    with boot_xpad(example_image, board, xpad=False) as vm:
        xpad, io = xpad_ready(vm)
        assert xpad_fields(xpad) == ["0", "-32", "-8", "absent", "-1"], vm.serial
        st = state(vm)
        assert (st["xpad"], st["lost"]) == ("absent", "0"), st
        gpio = PiGpio(vm, vm.qmp.machine)
        got, ev = turn(vm, gpio, 0, 1)
        assert (got, ev) == ([1, 0, 0, 0], [("dial", "0", 1)]), vm.serial
        assert xpad_events(vm) == [], vm.serial
        no_exception(vm)


def test_controls_xpad_lost_and_back(board, example_image):
    """The chip stops answering, then answers again.

    QEMU's model cannot go silent, so the guest detaches the chip with
    "xdetach": every read then fails with GPIOX_ERR_DETACHED where a dead
    chip gives GPIOX_ERR_BUS. The backend treats every failed read alike,
    and the host test covers the bus error. "xattach" attaches it again.
    """
    with boot_xpad(example_image, board, pos=0) as vm:
        _, io = xpad_ready(vm, 0)
        n = len(xpad_events(vm))
        io.press("light")
        wait_xpad(vm, n, lambda e: ("key", "light", 1, 1) in e)
        n = len(xpad_events(vm))

        assert vm.script("xdetach") == ("ok", ["rc=0"]), vm.serial2
        st, lost_s = wait_status(vm, "lost")
        print(f"xpad=lost after {lost_s:.3f} s")
        assert (st["xpad"], st["lost"], st["switch0"]) == ("lost", "1", "0"), st
        # The event line may still be on its way when "state" answers.
        wait_xpad(vm, n, lambda e: len(e) >= 1)
        assert nothing_new(vm, n) == [("key", "light", 0, 0)], vm.serial
        n = len(xpad_events(vm))

        io.select(SWITCH_LINES, 3)
        io.press("light")
        assert nothing_new(vm, n) == [], vm.serial

        assert vm.script("xattach") == ("ok", ["rc=0"]), vm.serial2
        st, back_s = wait_status(vm, "active")
        print(f"xpad=active after {back_s:.3f} s")
        assert st["xpad"] == "active", st
        wait_xpad(vm, n, lambda e: len(e) >= 1)
        assert nothing_new(vm, n) == [("switch", "0", 3, None)], vm.serial
        n = len(xpad_events(vm))

        io.release("light")
        time.sleep(0.2)
        tap_key(vm, io, "light")
        assert nothing_new(vm, n) == [("key", "light", 1, 1), ("key", "light", 0, 0)], \
            vm.serial
        no_exception(vm)
