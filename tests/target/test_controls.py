"""Boot examples/controls with GPIO levels driven through qtest: four dials and a push.

The guest samples on its 100 Hz tick with a 20 ms debounce, as
examples/input does. Each turn is judged as in test_input_gpio.py.
"""

import re
import time

from harness import hosttiming
from harness.boot import boot
from harness.pigpio import PiGpio, slip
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
        assert vm.script("state") == ("ok", ["switch0=-1"]), vm.serial2
        assert vm.script("switch 0 2").status == "ok", vm.serial2
        assert wait_script(vm, 1) == [("switch", "0", 2)], vm.serial
        assert vm.script("state") == ("ok", ["switch0=2"]), vm.serial2
        assert vm.script("switch 0 2").status == "ok", vm.serial2
        assert wait_script(vm, 2) == [("switch", "0", 2)] * 2, vm.serial
        assert vm.script("switch 0 31").status == "ok", vm.serial2
        assert vm.script("state") == ("ok", ["switch0=31"]), vm.serial2
        bad = [("switch", "err bad switch"), ("switch 1 0", "err bad switch"),
               ("switch x 0", "err bad switch"), ("switch 0", "err bad position"),
               ("switch 0 32", "err bad position"), ("switch 0 -1", "err bad position"),
               ("switch 0 +1", "err bad position"), ("switch 0 x", "err bad position"),
               ("switch 0 1 2", "err bad position")]
        for line, answer in bad:
            assert vm.script(line) == (answer, []), (line, vm.serial2)
        assert vm.script("state") == ("ok", ["switch0=31"]), vm.serial2
        assert wait_script(vm, 3) == [("switch", "0", 2)] * 2 + [("switch", "0", 31)], vm.serial
        assert vm.script("dial 2 +1").status == "ok", vm.serial2
        assert vm.script("dial 3 -2").status == "ok", vm.serial2
        assert totals(vm) == [0, 0, 1, -2], vm.serial2
        no_exception(vm)
