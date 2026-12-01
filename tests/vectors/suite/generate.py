#!/usr/bin/env python3
"""Write the suite manifest test vectors. See releases/README.md.

    generate.py [OUT_DIR]

OUT_DIR defaults to the folder of this script. Each vector is the base
manifest below with one change. A plain vector goes through
json.dumps(data, indent=2) and a line feed, as manifest.py new writes it.
A raw vector is bytes that json.dumps cannot produce.
tests/tools/test_release_manifest_vectors.py runs this into a temporary
folder and fails when any file differs from the committed one.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

NAMES = ("RobCo-Core", "RETROS-BIOS", "MFBootAgent", "UOS", "Pip-OS", "Deitrix")


def base():
    return {
        "suite": "suite-2026.12",
        "repositories": {name: {"version": "0.1.0", "commit": str(i + 1) * 40}
                         for i, name in enumerate(NAMES)},
    }


def dump(data, ascii_only=True):
    return (json.dumps(data, indent=2, ensure_ascii=ascii_only) + "\n").encode("utf-8")


BASE = dump(base())


def change(fn):
    """A plain vector: the base, changed by fn."""
    data = base()
    fn(data)
    return dump(data)


def unicode_change(fn):
    """A plain vector with non-ASCII text written as itself, in UTF-8."""
    data = base()
    fn(data)
    return dump(data, ascii_only=False)


def raw_replace(old, new):
    """A raw vector: the base text with one replacement."""
    assert BASE.count(old) == 1, old
    return BASE.replace(old, new)


def setter(*path):
    """fn that sets the value at path, or drops the key when value is DROP."""
    *keys, last = path[:-1]
    value = path[-1]

    def fn(data):
        node = data
        for k in keys:
            node = node[k]
        if value is DROP:
            del node[last]
        else:
            node[last] = value
    return fn


DROP = object()


def uos(key, value):
    return setter("repositories", "UOS", key, value)


def key_order(data):
    repos = data.pop("repositories")
    suite = data.pop("suite")
    data["repositories"] = {k: repos[k] for k in reversed(NAMES)}
    data["suite"] = suite


def rename_uos(data):
    repos = data["repositories"]
    data["repositories"] = {("uos" if k == "UOS" else k): v for k, v in repos.items()}


def add_repository(data):
    data["repositories"]["RobCo-Studio"] = {"version": "0.1.0", "commit": "8" * 40}


def every_commit_short(data):
    for entry in data["repositories"].values():
        entry["commit"] = entry["commit"][:39]


def two_in_one(data):
    data["repositories"]["UOS"].update(version="0.1", commit="4" * 39)


def no_repositories_bad_suite(data):
    del data["repositories"]
    data["suite"] = "suite-2026.13"


# (name, bytes, expect, problems or None), in the order of vectors.ini.
VECTORS = [
    ("ok_first", BASE, "ok", None),
    ("ok_second_in_month", change(setter("suite", "suite-2026.12.1")), "ok", None),
    ("ok_tenth_in_month", change(setter("suite", "suite-2026.12.10")), "ok", None),
    ("ok_key_order", change(key_order), "ok", None),
    ("ok_compact", json.dumps(base(), separators=(",", ":")).encode(), "ok", None),
    ("ok_escaped_key", raw_replace(b'"suite":', b'"\\u0073uite":'), "ok", None),
    ("shape_not_object", b"[]\n", "refused", 1),
    ("shape_unknown_key", change(setter("notes", "")), "refused", 1),
    ("shape_suite_missing", change(setter("suite", DROP)), "refused", 1),
    ("shape_suite_number", change(setter("suite", 2026)), "refused", 1),
    ("shape_suite_month_00", change(setter("suite", "suite-2026.00")), "refused", 1),
    ("shape_suite_month_13", change(setter("suite", "suite-2026.13")), "refused", 1),
    ("shape_suite_short_year", change(setter("suite", "suite-026.12")), "refused", 1),
    ("shape_suite_n_zero", change(setter("suite", "suite-2026.12.0")), "refused", 1),
    ("shape_suite_n_leading_zero", change(setter("suite", "suite-2026.12.01")), "refused", 1),
    ("shape_suite_upper", change(setter("suite", "Suite-2026.12")), "refused", 1),
    ("shape_suite_trailing_space", change(setter("suite", "suite-2026.12 ")), "refused", 1),
    ("shape_repositories_missing", change(setter("repositories", DROP)), "refused", 1),
    ("shape_repositories_list", change(setter("repositories", [])), "refused", 1),
    ("shape_repositories_missing_bad_suite", change(no_repositories_bad_suite), "refused", 2),
    ("shape_unknown_repository", change(add_repository), "refused", 1),
    ("shape_repository_missing", change(setter("repositories", "UOS", DROP)), "refused", 1),
    ("shape_repository_lower_case", change(rename_uos), "refused", 2),
    ("shape_entry_not_object", change(setter("repositories", "UOS", "0.1.0")), "refused", 1),
    ("shape_entry_unknown_key", change(uos("tag", "v0.1.0")), "refused", 1),
    ("shape_version_missing", change(uos("version", DROP)), "refused", 1),
    ("shape_version_two_parts", change(uos("version", "0.1")), "refused", 1),
    ("shape_version_four_parts", change(uos("version", "0.1.0.0")), "refused", 1),
    ("shape_version_leading_zero", change(uos("version", "0.01.0")), "refused", 1),
    ("shape_version_v", change(uos("version", "v0.1.0")), "refused", 1),
    ("shape_version_number", change(uos("version", 1)), "refused", 1),
    ("shape_commit_missing", change(uos("commit", DROP)), "refused", 1),
    ("shape_commit_short", change(uos("commit", "4" * 39)), "refused", 1),
    ("shape_commit_long", change(uos("commit", "4" * 41)), "refused", 1),
    ("shape_commit_upper", change(uos("commit", "A" * 40)), "refused", 1),
    ("shape_commit_not_hex", change(uos("commit", "4" * 39 + "g")), "refused", 1),
    ("shape_two_in_one_entry", change(two_in_one), "refused", 2),
    ("shape_every_entry_bad", change(every_commit_short), "refused", 6),
    ("syntax_empty", b"", "refused", None),
    ("syntax_not_json", b"suite-2026.12\n", "refused", None),
    ("syntax_trailing", BASE + b"x", "refused", None),
    ("syntax_bom", b"\xef\xbb\xbf" + BASE, "refused", None),
    ("syntax_not_utf8", raw_replace(b'"suite-2026.12"', b'"\xffuite-2026.12"'), "refused", None),
    ("syntax_nan", raw_replace(b'"suite": "suite-2026.12"', b'"suite": NaN'), "refused", None),
    ("digits_suite_year",
     unicode_change(setter("suite", "suite-٢٠٢٦.12")), "refused", 1),
    ("digits_suite_n", unicode_change(setter("suite", "suite-2026.12.1１")), "refused", 1),
    ("digits_version", unicode_change(uos("version", "0.1١.0")), "refused", 1),
    ("twice_top_key",
     raw_replace(b"\n  }\n}\n", b'\n  },\n  "suite": "suite-2026.12"\n}\n'), "refused", None),
    ("twice_repository",
     raw_replace(b"\n    }\n  }\n}\n", b'\n    },\n    "UOS": {\n      "version": "0.1.0",\n'
                 b'      "commit": "' + b"7" * 40 + b'"\n    }\n  }\n}\n'), "refused", None),
    ("twice_entry_key",
     raw_replace(b'"commit": "' + b"4" * 40 + b'"',
                 b'"commit": "' + b"4" * 40 + b'",\n      "commit": "' + b"4" * 40 + b'"'),
     "refused", None),
    ("twice_escaped",
     raw_replace(b"\n  }\n}\n", b'\n  },\n  "\\u0073uite": "suite-2026.12"\n}\n'),
     "refused", None),
    ("ok_version_at_limit",
     change(setter("repositories", "RobCo-Core", "version", "65535.255.255")), "ok", None),
    ("limit_major", change(uos("version", "65536.0.0")), "refused", 1),
    ("limit_minor", change(uos("version", "0.256.0")), "refused", 1),
    ("limit_patch", change(uos("version", "0.0.256")), "refused", 1),
    ("limit_long", change(uos("version", "0.1." + "9" * 30)), "refused", 1),
    ("limit_digits", change(uos("version", "0.1." + "9" * 5000)), "refused", 1),
]


def index():
    lines = ["# Suite manifest vectors. Written by generate.py, do not edit.",
             "# See releases/README.md, section Vectors."]
    for name, _, expect, problems in VECTORS:
        lines += ["", f"[vector {name}]", f"input = {name}.json", f"expect = {expect}"]
        if problems is not None:
            lines.append(f"problems = {problems}")
    return ("\n".join(lines) + "\n").encode()


def main(argv):
    out = argv[1] if len(argv) > 1 else HERE
    os.makedirs(out, exist_ok=True)
    files = {f"{name}.json": data for name, data, _, _ in VECTORS}
    files["vectors.ini"] = index()
    for name, data in files.items():
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
