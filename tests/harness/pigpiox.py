"""Drive the input lines of QEMU's pca9554 model from outside a running guest.

The model's GPIO inputs pull a line low with level 0 and release it with
level 1. An undriven input reads 1 (canary V17). A level set before the
guest starts stays when it runs (canary V24), so boot(..., pre_start=fn)
can set the lines the guest reads first.

    def hook(q):
        PiGpiox(q).select([0, 1, 2, 3, 4], 3)

    with boot(img, board, qtest=True, extra_args=device_args(),
              pre_start=hook) as vm:
        io = PiGpiox(vm, names={"light": 5})
        io.tap("light", 0.1)

device_args(), device_path() and one_of() are pure and need no QEMU.
"""

import time


def device_args(addr=0x20, dev_id="xpad"):
    """QEMU arguments that put one pca9554 model on I2C bus 1."""
    return ["-device", f"pca9554,bus=i2c-bus.1,address={addr:#x},id={dev_id}"]


def device_path(dev_id="xpad"):
    """QOM path of that device."""
    return f"/machine/peripheral/{dev_id}"


def one_of(lines, pos):
    """(pin, level) writes that put a one-of-N switch on `lines` at `pos`.

    `lines` lists the pins of the positions in order. Every other line
    goes to 1 first, then the line of `pos` goes to 0, so no moment has
    two lines low. pos=None sets every line to 1: a switch between two
    positions.
    """
    lines = list(lines)
    sel = None if pos is None else lines[pos]
    out = [(pin, 1) for pin in lines if pin != sel]
    if sel is not None:
        out.append((sel, 0))
    return out


class PiGpiox:
    """Input lines of one pca9554 model through qtest. Needs boot(..., qtest=True).

    `target` is a Vm from boot() or a Qemu. `names` maps button names to
    pins for press() and tap(). Buttons are active low unless active_low
    is False.
    """

    def __init__(self, target, dev_id="xpad", names=None, active_low=True):
        self.q = getattr(target, "qmp", target)
        self.path = device_path(dev_id)
        self.names = dict(names or {})
        self.active_low = active_low

    def _pin(self, pin):
        return self.names[pin] if isinstance(pin, str) else pin

    def set(self, pin, level):
        self.q.set_irq_in(self.path, self._pin(pin), level)

    def press(self, pin):
        self.set(pin, 0 if self.active_low else 1)

    def release(self, pin):
        self.set(pin, 1 if self.active_low else 0)

    def tap(self, pin, hold_s):
        """Press, hold for hold_s seconds, release."""
        self.press(pin)
        time.sleep(hold_s)
        self.release(pin)

    def port(self, mask, bits):
        """Set each pin in `mask` to its bit in `bits`, lowest pin first."""
        for pin in range(8):
            if mask >> pin & 1:
                self.set(pin, bits >> pin & 1)

    def select(self, lines, pos):
        """Put a one-of-N switch on `lines` at `pos`, as one_of() orders it."""
        for pin, level in one_of([self._pin(p) for p in lines], pos):
            self.set(pin, level)
