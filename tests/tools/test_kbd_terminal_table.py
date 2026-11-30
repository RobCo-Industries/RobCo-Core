"""The terminal's layout in kbd_terminal.c keeps one line per key."""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

LINE = re.compile(r'^\s*K\(\s*(\d+),\s*"((?:[^"\\]|\\.)*)",[^\n]*\)\s*\\$')


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def test_one_line_per_key():
    lines = read("src", "lib", "kbd_terminal.c").splitlines()
    starts = [l for l in lines if l.lstrip().startswith("K(")]
    keys = []
    for l in starts:
        m = LINE.match(l)
        assert m, "not one key on this line: " + l
        assert l.count("K(") == 1, "two keys on one line: " + l
        keys.append(int(m.group(1)))
    assert len(keys) == 65
    assert len(set(keys)) == 65
    assert keys == sorted(keys)
    assert all(k % 10 != 0 for k in keys)
