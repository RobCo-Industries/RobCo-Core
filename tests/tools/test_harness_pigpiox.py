"""The pca9554 line helpers and the boot() pre_start hook. No QEMU needed."""

import socket

from harness import boot as boot_mod
from harness import pigpio
from harness.pigpiox import PiGpiox, device_args, device_path, one_of


def test_device_args_and_path():
    assert device_args() == ["-device", "pca9554,bus=i2c-bus.1,address=0x20,id=xpad"]
    assert device_args(0x27, "gx1") == ["-device", "pca9554,bus=i2c-bus.1,address=0x27,id=gx1"]
    assert device_path() == "/machine/peripheral/xpad"
    assert device_path("gx1") == "/machine/peripheral/gx1"


def test_one_of_releases_the_others_first():
    assert one_of([0, 1, 2, 3, 4], 3) == [(0, 1), (1, 1), (2, 1), (4, 1), (3, 0)]
    assert one_of([4, 5, 6], 0) == [(5, 1), (6, 1), (4, 0)]


def test_one_of_none_releases_every_line():
    assert one_of([0, 1, 2], None) == [(0, 1), (1, 1), (2, 1)]


class FakeQemu:
    def __init__(self):
        self.calls = []

    def set_irq_in(self, path, num, level):
        self.calls.append((path, num, level))


class FakeVm:
    def __init__(self, q):
        self.qmp = q


def test_pigpiox_writes():
    q = FakeQemu()
    io = PiGpiox(FakeVm(q), names={"light": 5, "power": 6})
    p = "/machine/peripheral/xpad"
    io.press("light")
    io.release("power")
    io.set(2, 0)
    assert q.calls == [(p, 5, 0), (p, 6, 1), (p, 2, 0)]
    q.calls = []
    io.port(0b1000_0101, 0b0000_0100)
    assert q.calls == [(p, 0, 0), (p, 2, 1), (p, 7, 0)]
    q.calls = []
    io.select([0, 1, 2], 1)
    assert q.calls == [(p, 0, 1), (p, 2, 1), (p, 1, 0)]


def test_pigpiox_active_high_and_id():
    q = FakeQemu()
    io = PiGpiox(q, dev_id="gx1", active_low=False)
    io.press(3)
    io.release(3)
    io.tap(4, 0)
    p = "/machine/peripheral/gx1"
    assert q.calls == [(p, 3, 1), (p, 3, 0), (p, 4, 1), (p, 4, 0)]


class FakeProc:
    returncode = None
    pid = -1

    def poll(self):
        return self.returncode


class HookQemu:
    """Stands in for Qemu inside boot(): records writel, the hook and cont in one list."""
    log = []

    def __init__(self, *a, **k):
        self.proc = FakeProc()
        self.extra = []

    def _sock(self, name):
        return name

    def start(self):
        return self

    def writel(self, addr, val):
        HookQemu.log.append(("writel", addr, val))

    def execute(self, cmd, **kw):
        HookQemu.log.append(("execute", cmd))
        return {}

    def start_keepalive(self, interval):
        pass

    def close(self):
        pass


def test_boot_pre_start_order(monkeypatch):
    monkeypatch.setattr(boot_mod, "Qemu", HookQemu)
    monkeypatch.setattr(boot_mod, "boot_args", lambda *a: [])
    monkeypatch.setattr(boot_mod, "_connect_unix", lambda *a: socket.socketpair()[0])

    def hook(q):
        HookQemu.log.append(("hook", q))

    HookQemu.log = []
    with boot_mod.boot("x.img", "raspi0", qtest=True, gpio_high=[17], pre_start=hook,
                       keepalive=False, elf=""):
        pass
    log = HookQemu.log
    assert len(log) == 3, log
    assert log[0] == ("writel",) + pigpio.level_writes("raspi0", 17, 1)
    assert log[1][0] == "hook" and isinstance(log[1][1], HookQemu)
    assert log[2] == ("execute", "cont")

    HookQemu.log = []
    with boot_mod.boot("x.img", "raspi0", qtest=True, gpio_high=[17],
                       keepalive=False, elf=""):
        pass
    assert [e[0] for e in HookQemu.log] == ["writel", "execute"]
