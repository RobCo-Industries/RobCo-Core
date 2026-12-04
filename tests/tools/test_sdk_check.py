"""Unit tests for tools/sdk_check.py, the SDK package checker.

They need no build: each case writes a pipos package of small stand-in
files in the pytest temp folder, checks that it passes, then breaks one rule
and checks that the checker names it. The package has the bytes that Pip-OS
tools/sdk_package.py build writes for the same files.
"""

import contextlib
import copy
import hashlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "sdk_check.py")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sdk_check as pkg  # noqa: E402

FORBID = "/home/builder-x7/work"
SPEC = os.path.join(ROOT, "docs", "spec")


def spec_json(name, key):
    """The first JSON example of docs/spec/<name> that holds `key`, as bytes."""
    with open(os.path.join(SPEC, name), encoding="utf-8") as f:
        text = f.read()
    for block in text.split("```json\n")[1:]:
        body = block.split("```", 1)[0]
        if key in body:
            return body.encode()
    raise AssertionError(f"{name} has no JSON example with {key}")


# The examples of SDK_PACKAGE.md and TESTING.md, as Pip-OS and RobCo-Core
# write them.
FLAGS = spec_json("SDK_PACKAGE.md", '"cflags"')
BOOT = spec_json("TESTING.md", '"boards"')


def run(*args):
    """pkg.main(args) in this process: (status, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = pkg.main([str(a) for a in args])
    return status, out.getvalue(), err.getvalue()


def layout_paths():
    return list(pkg.LAYOUT) + [f"include/pipos/{h}" for h in pkg.HEADERS]


def zip_info(name):
    """An entry as the package builder writes it: stored, dated 1980-01-01,
    mode 0644."""
    info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info


FIRMWARE = {
    "repo": "raspberrypi/firmware",
    "tag": "1.20250430",
    "commit": "4" * 40,
    "base_url": "https://example.invalid/firmware/" + "4" * 40 + "/boot",
    "files": [{"name": n, "sha256": c * 64} for n, c in
              (("bootcode.bin", "5"), ("start.elf", "6"), ("fixup.dat", "7"))],
}


@pytest.fixture
def package(tmp_path):
    """A good pipos-1.4.0.zip of stand-in files, with the licences list and
    the three licence texts of SDK_PACKAGE.md "Licences of pipos"."""
    data = {p: f"content of {p}\n".encode() for p in layout_paths()}
    data["flags.json"], data["boot.json"] = FLAGS, BOOT
    order = sorted(data, key=str.encode)
    doc = {
        "format": 1,
        "name": "pipos",
        "version": "1.4.0",
        "abi": "1.4",
        "built_from": [{"repo": "Pip-OS", "commit": "1" * 40},
                       {"repo": "RobCo-Core", "commit": "2" * 40}],
        "formats": {"rimg": 1, "flags": 1, "boot": 1, "runner": 1},
        "requires": [],
        "tools": [{"name": "gcc", "version": "15.2.1-1.1"},
                  {"name": "qemu", "version": "10.1.2"}],
        "firmware": FIRMWARE,
        "licences": copy.deepcopy(pkg.PIPOS_LICENCES),
        "files": [{"path": p, "size": len(data[p]),
                   "sha256": hashlib.sha256(data[p]).hexdigest()} for p in order],
    }
    (tmp_path / "out").mkdir()
    path = str(tmp_path / "out" / "pipos-1.4.0.zip")
    manifest = (json.dumps(doc, indent=2) + "\n").encode()
    with zipfile.ZipFile(path, "w") as z:
        for name, body in [("sdk.json", manifest)] + [(p, data[p]) for p in order]:
            z.writestr(zip_info(name), body)
    return path


def entries(path):
    with zipfile.ZipFile(path) as z:
        return [(i, z.read(i)) for i in z.infolist()]


def rewrite(path, items):
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, data)


def manifest(items):
    return json.loads(dict((i.filename, d) for i, d in items)["sdk.json"])


def set_manifest(items, doc):
    return [(i, json.dumps(doc).encode() if i.filename == "sdk.json" else d) for i, d in items]


def add(items, name, data, mode=0o100644, listed=True):
    info = zip_info(name)
    info.external_attr = mode << 16
    items = items + [(info, data)]
    if listed:
        doc = manifest(items)
        doc["files"].append({"path": name, "size": len(data),
                             "sha256": hashlib.sha256(data).hexdigest()})
        doc["files"].sort(key=lambda e: e["path"].encode())
        items = set_manifest(items, doc)
    return items


def check(path, *forbid, users=()):
    args = [path]
    for f in forbid:
        args += ["--forbid", f]
    for u in users:
        args += ["--user", u]
    status, out, _ = run(*args)
    return status, out


def replace_file(items, name, data):
    """items with entry `name` set to `data` and its sdk.json entry updated."""
    items = [(i, data if i.filename == name else d) for i, d in items]
    doc = manifest(items)
    for f in doc["files"]:
        if f["path"] == name:
            f["size"], f["sha256"] = len(data), hashlib.sha256(data).hexdigest()
    return set_manifest(items, doc)


def assert_fails(path, text, *forbid, users=()):
    status, out = check(path, *forbid, users=users)
    assert status == 1, out
    assert text in out, out


def test_good_package_passes(package):
    status, out = check(package, FORBID)
    assert status == 0, out
    assert out == f"ok: {package}: 27 files, every rule holds\n"


def test_runs_as_a_program(package):
    r = subprocess.run([sys.executable, "-I", TOOL, package, "--kind", "templates"],
                       capture_output=True, text=True, timeout=60,
                       env={"PATH": os.environ.get("PATH", "")})
    # The name picks the kind. --kind only states what the caller expects.
    assert r.returncode == 1, r.stdout
    assert r.stdout == "FAIL: sdk.json: name is not templates, the kind --kind asks for\n"


def test_kind_that_matches_the_name_passes(package):
    status, out, _ = run(package, "--kind", "pipos")
    assert status == 0, out


def test_errors_on_stderr_carry_the_tool_name(package):
    status, _, err = run(package, "--forbid", "ab")
    assert status == 1 and err.startswith("sdk_check: forbidden text 'ab'"), err


# ---- check: one break per rule ---------------------------------------------------------

def test_unlisted_file(package):
    rewrite(package, add(entries(package), "include/pipos/extra.h", b"x", listed=False))
    assert_fails(package, "include/pipos/extra.h: in the archive and not listed")


def test_listed_file_missing(package):
    items = [(i, d) for i, d in entries(package) if i.filename != "docs/API.md"]
    rewrite(package, items)
    assert_fails(package, "docs/API.md: listed in sdk.json files and not in the archive")


def test_files_out_of_order(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"][0], doc["files"][1] = doc["files"][1], doc["files"][0]
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "is not after")


def test_file_listed_twice(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"].insert(1, doc["files"][0])
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "is not after")


def test_wrong_hash(package):
    items = [(i, b"changed\n" if i.filename == "lib/rom.ld" else d) for i, d in entries(package)]
    rewrite(package, items)
    assert_fails(package, "lib/rom.ld: SHA-256")


def test_wrong_size(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"][0]["size"] += 1
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json says")


def test_upper_case_hash(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"][0]["sha256"] = doc["files"][0]["sha256"].upper()
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "lower case SHA-256")


def test_symbolic_link(package):
    rewrite(package, add(entries(package), "include/pipos/link.h", b"abi.h",
                         mode=stat.S_IFLNK | 0o777))
    assert_fails(package, "include/pipos/link.h: the entry is a symbolic link")


def test_device_entry(package):
    rewrite(package, add(entries(package), "include/pipos/dev.h", b"",
                         mode=stat.S_IFCHR | 0o644))
    assert_fails(package, "not a regular file or a folder")


def test_folder_whose_name_lacks_a_slash(package):
    rewrite(package, add(entries(package), "include/pipos/sub", b"",
                         mode=stat.S_IFDIR | 0o755, listed=False))
    assert_fails(package, "include/pipos/sub: the entry is a folder whose name lacks /")


# SDK_PACKAGE.md "The archive", Entries: a type that an entry states agrees
# with its name. (system, attributes, name, failure or None)
TYPE_ROWS = [
    (3, (stat.S_IFREG | 0o644) << 16, "include/pipos/sub/", "is a regular file whose name ends with /"),
    (3, (stat.S_IFDIR | 0o755) << 16, "include/pipos/sub", "is a folder whose name lacks /"),
    (3, (stat.S_IFDIR | 0o755) << 16, "include/pipos/sub/", None),
    (3, 0o644 << 16, "include/pipos/sub/", None),
    (0, 0x10, "include/pipos/sub", "is a folder whose name lacks /"),
    (0, 0x20, "include/pipos/sub/", "is a regular file whose name ends with /"),
    (0, 0x10, "include/pipos/sub/", None),
    (0, 0, "include/pipos/sub/", None),
    (0, 0x30, "include/pipos/sub/", None),
]


@pytest.mark.parametrize("system,attr,name,text", TYPE_ROWS)
def test_stated_type_agrees_with_the_name(package, system, attr, name, text):
    info = zip_info(name)
    info.create_system, info.external_attr = system, attr
    rewrite(package, entries(package) + [(info, b"")])
    status, out = check(package)
    if text is None:
        assert "the entry" not in out, out
    else:
        assert f"FAIL: {name}: the entry {text}" in out, out


def test_empty_name(package):
    info = zip_info("x")
    info.filename = "/"
    rewrite(package, entries(package) + [(info, b"")])
    assert_fails(package, "'/': the name is empty")


def test_names_that_differ_only_in_case(package):
    rewrite(package, add(entries(package), "include/pipos/PIP.h", b"x"))
    assert_fails(package, "differs only in case from include/pipos/pip.h")


# SDK_PACKAGE.md "Names that differ only in case": the four rows of its
# table, then the edges on each side.
CASE_ROWS = [
    (["lib/Crt0.S", "lib/crt0.S"], True),
    (["Lib/a.h", "lib/b.h"], True),
    (["docs", "Docs/API.md"], True),
    (["lib/a.h", "lib/b.h"], False),
    (["x/Lib/a.h", "x/lib/b.h"], True),
    (["lib/b.h", "Lib/a.h"], True),
    (["Docs/API.md", "docs"], True),
    (["lib/a.h", "lib.h"], False),
    (["lib/a.h", "libs/A.h"], False),
]


@pytest.mark.parametrize("paths,twin", CASE_ROWS)
def test_case_rule_covers_every_component(paths, twin):
    assert bool(list(pkg.case_twins(paths))) == twin


@pytest.mark.parametrize("name", ["Include/pipos/x.h", "include/Pipos/x.h", "INCLUDE/"])
def test_folders_that_differ_only_in_case_in_the_archive(package, name):
    data = b"" if name.endswith("/") else b"x"
    rewrite(package, add(entries(package), name, data, listed=not name.endswith("/")))
    out = check(package)[1]
    assert "differs only in case from include" in out, out


def test_listed_folders_that_differ_only_in_case(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"].append({"path": "Lib/x.a", "size": 1, "sha256": "0" * 64})
    doc["files"].sort(key=lambda e: e["path"].encode())
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: files: lib/libpip.a: lib differs only in case from Lib "
                 "of Lib/x.a")


def test_same_name_twice(package):
    items = entries(package)
    dup = [(zip_info("lib/rom.ld"), b"x")]
    with pytest.warns(UserWarning):
        rewrite(package, items + dup)
    assert_fails(package, "lib/rom.ld: the name comes twice")


@pytest.mark.parametrize("name,why", [
    ("../evil.h", "has an empty, . or .. component"),
    ("include//x.h", "has an empty, . or .. component"),
    ("include/./x.h", "has an empty, . or .. component"),
    ("C:x.h", "starts with a drive letter"),
    ("include\\x.h", "uses \\ as a separator"),
])
def test_bad_names(package, name, why):
    rewrite(package, add(entries(package), name, b"x", listed=False))
    assert_fails(package, why)


@pytest.mark.parametrize("name,why", [
    ("include/pipos/a:b.h", 'holds one of < > : " / \\ | ? *'),
    ("include/pipos/a<b.h", "holds one of"),
    ("include/pipos/a>b.h", "holds one of"),
    ('include/pipos/a"b.h', "holds one of"),
    ("include/pipos/a|b.h", "holds one of"),
    ("include/pipos/a?b.h", "holds one of"),
    ("include/pipos/a*b.h", "holds one of"),
    ("include/pipos/x.h.", "ends with a dot or a space"),
    ("include/pipos/x.h ", "ends with a dot or a space"),
    ("docs/x./API.md", "ends with a dot or a space"),
    ("include/pipos/CON", "is a device name of Windows"),
    ("include/pipos/nul.h", "is a device name of Windows"),
    ("include/pipos/Com1.txt", "is a device name of Windows"),
    ("include/pipos/com0.h", "is a device name of Windows"),
    ("include/pipos/LPT0", "is a device name of Windows"),
    ("lpt9/x.h", "is a device name of Windows"),
    ("include/pipos/aux .h", "is a device name of Windows"),
    ("include/pipos/a\x1fb.h", "holds a control character"),
    ("include/pipos/a\x7fb.h", "holds a control character"),
    ("include/pipos/my file.c", "outside the 66 of a plain name"),
    ("include/pipos/a~b.h", "outside the 66 of a plain name"),
    ("include/pipos/a@b.h", "outside the 66 of a plain name"),
])
def test_names_that_are_not_plain(package, name, why):
    rewrite(package, add(entries(package), name, b"x", listed=False))
    assert_fails(package, why)


@pytest.mark.parametrize("name", ["include/pipos/console.h", "include/pipos/com10.h",
                                  "include/pipos/null.h", "include/pipos/lpt10.h",
                                  "include/pipos/a.b.h", "include/pipos/v1.0+git.h",
                                  "include/pipos/.hidden.h", "include/pipos/A_Z-09.h"])
def test_plain_names_pass(package, name):
    rewrite(package, add(entries(package), name, b"x"))
    status, out = check(package)
    assert status == 0, out


# SDK_PACKAGE.md "Plain names" and "Portable names": the examples of the
# spec, on each side of the rule.
@pytest.mark.parametrize("part,ok", [
    ("lib", True), ("crt0.S", True), ("LicenseRef-FatFs.txt", True), (".gitignore", True),
    ("1.0+git", True), ("null", True), ("console.c", True), ("com10", True),
    ("my file.c", False), ("caf\u00e9.c", False), ("aux.c", False), ("a.", False),
    ("nul", False), ("Nul.txt", False), ("COM1.tar.gz", False), ("con .h", False),
    ("COM0", False), ("LPT0.x", False), ("COM\u00b9", False), ("lpt\u00b3.c", False),
    ("", False), ("a~b", False), ("a/b", False),
])
def test_plain_name_rule(part, ok):
    assert (pkg.plain_problem(part) is None) == ok


@pytest.mark.parametrize("a,b,same", [
    ("README", "Readme", True), ("lib/Crt0.S", "lib/crt0.S", True), ("a", "a", True),
    ("\u00c9", "\u00e9", False), ("\u0130", "i", False), ("\u212a", "k", False),
    ("ss", "\u00df", False), ("a_", "A-", False),
])
def test_case_folds_a_to_z_only(a, b, same):
    assert pkg.same_but_case(a, b) == same


def set_flag_bits(path, name, value):
    """Sets the general purpose flags of entry `name` in both headers."""
    patch_local_header(path, name, 6, value.to_bytes(2, "little"))
    patch_central(path, name, 8, value.to_bytes(2, "little"))


def replace_bytes(path, old, new):
    with open(path, "rb") as f:
        raw = f.read()
    assert len(old) == len(new) and raw.count(old) == 2
    with open(path, "wb") as f:
        f.write(raw.replace(old, new))


def test_name_with_a_byte_outside_ascii(package):
    rewrite(package, add(entries(package), "include/pipos/aQ.h", b"x", listed=False))
    replace_bytes(package, b"include/pipos/aQ.h", b"include/pipos/a\xff.h")
    assert_fails(package, "the name holds a byte outside ASCII")


def test_name_marked_utf8_that_is_not(package):
    rewrite(package, add(entries(package), "include/pipos/aQ.h", b"x", listed=False))
    set_flag_bits(package, "include/pipos/aQ.h", 0x800)
    replace_bytes(package, b"include/pipos/aQ.h", b"include/pipos/a\xff.h")
    assert_fails(package, "has a name that is not UTF-8")


@pytest.mark.parametrize("flag", [0, 0x800])
def test_utf8_name_is_refused_with_or_without_the_mark(package, flag):
    name = "include/pipos/\u00e9.h"
    rewrite(package, add(entries(package), name, b"x"))
    set_flag_bits(package, name, flag)
    assert_fails(package, "'include/pipos/\u00e9.h': the name holds a byte outside ASCII")


@pytest.mark.parametrize("name", [".robco-archive", ".ROBCO-ARCHIVE"])
def test_entry_named_like_the_install_record(package, name):
    rewrite(package, add(entries(package), name, b"x", listed=False))
    assert_fails(package, f"{name}: an entry named .robco-archive")


def test_file_that_is_also_a_folder(package):
    rewrite(package, add(entries(package), "DOCS/api.md/x.txt", b"x", listed=False))
    assert_fails(package, "DOCS/api.md/x.txt: DOCS/api.md is a file of the archive")


@pytest.mark.parametrize("extra,ok", [(0, True), (1, False)])
def test_manifest_size_limit(package, extra, ok):
    items = entries(package)
    body = json.dumps(manifest(items)).encode()
    body += b" " * ((4 << 20) - len(body) + extra)
    rewrite(package, [(i, body if i.filename == "sdk.json" else d) for i, d in items])
    status, out = check(package)
    if ok:
        assert status == 0, out
    else:
        assert status == 1 and f"sdk.json: states {(4 << 20) + 1} bytes" in out, out


def test_listed_path_breaks_the_name_rules(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"].append({"path": "include/pipos/a:b.h", "size": 1, "sha256": "0" * 64})
    doc["files"].sort(key=lambda e: e["path"].encode())
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: files: 'include/pipos/a:b.h': the path has the part")


def test_listed_paths_that_differ_only_in_case(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"].append({"path": "include/pipos/PIP.h", "size": 1, "sha256": "0" * 64})
    doc["files"].sort(key=lambda e: e["path"].encode())
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: files: include/pipos/pip.h differs only in case from "
                 "include/pipos/PIP.h")


def test_no_pipos_h(package):
    rewrite(package, add(entries(package), "include/pipos/pipos.h", b"x"))
    assert_fails(package, "include/pipos/pipos.h: the pipos layout has no file of this name")


def test_old_licence_list_fails(package):
    # The list Pip-OS writes today: MIT alone.
    edit(package, lambda d: d.update(licences=[{"paths": [""], "spdx": "MIT"}]))
    assert_fails(package, 'sdk.json: licences is not the list of "Licences of pipos"')


@pytest.mark.parametrize("change", [
    lambda d: d["licences"].reverse(),
    lambda d: d["licences"][1]["paths"].reverse(),
    lambda d: d["licences"][1].update(
        spdx="LicenseRef-Fixedsys-Excelsior AND MIT AND LicenseRef-FatFs"),
], ids=["entries", "paths", "identifiers"])
def test_pipos_licences_compare_as_sets(package, change):
    status, out = check(edit(package, change))
    assert status == 0, out


def set_licence(i, **kw):
    return lambda d: d["licences"][i].update(**kw)


LICENCE_ROWS = [
    ("prefix ends with /", set_licence(1, paths=["boot/PIPOS.IMG", "boot/"]),
     "licences: the prefix 'boot/' ends with /"),
    ("prefix twice in one entry", set_licence(1, paths=["boot/PIPOS.IMG", "boot/PIPOS.IMG"]),
     "licences: the prefix 'boot/PIPOS.IMG' comes twice"),
    ("prefix twice in the list", set_licence(1, paths=["", "boot/pipos.elf"]),
     "licences: the prefix '' comes twice"),
    ("prefix covers nothing", set_licence(1, paths=["boot/PIPOS.IMG", "boot/pipos"]),
     "licences: the prefix 'boot/pipos' covers no path of files"),
    ("prefix of a name only", set_licence(1, paths=["boot/PIPOS.IMG", "boot/pipos.el"]),
     "licences: the prefix 'boot/pipos.el' covers no path of files"),
    ("a file no prefix covers", set_licence(0, paths=["boot", "include", "lib", "LICENSES",
                                                      "boot.json", "flags.json"]),
     "licences: no prefix covers docs/API.md"),
    ("OR", set_licence(0, spdx="MIT OR Apache-2.0"),
     "licences[0]: spdx 'MIT OR Apache-2.0' is not one or more identifiers"),
    ("and in lower case", set_licence(0, spdx="MIT and X"), "licences[0]: spdx 'MIT and X'"),
    ("two spaces", set_licence(0, spdx="MIT  AND X"), "licences[0]: spdx 'MIT  AND X'"),
    ("AND at the end", set_licence(0, spdx="MIT AND"), "licences[0]: spdx 'MIT AND'"),
    ("parentheses", set_licence(0, spdx="(MIT)"), "licences[0]: spdx '(MIT)'"),
    ("WITH", set_licence(0, spdx="GPL-3.0 WITH GCC-exception-3.1"), "licences[0]: spdx"),
    ("empty", set_licence(0, spdx=""), "licences[0]: spdx ''"),
    ("identifier 65", set_licence(0, spdx="L" * 65), "licences[0]: spdx"),
    ("identifier twice", set_licence(0, spdx="MIT AND MIT"), "licences[0]: spdx names MIT twice"),
    ("no text", set_licence(0, spdx="MIT AND LicenseRef-Other"),
     "licences: names LicenseRef-Other, and files lists no LICENSES/LicenseRef-Other.txt"),
    ("GPL", set_licence(1, spdx="GPL-2.0-only"),
     "licences[1]: GPL-2.0-only is a GPL licence"),
    ("LGPL", set_licence(1, spdx="MIT AND LGPL-2.1"), "licences[1]: LGPL-2.1 is a GPL licence"),
    ("AGPL", set_licence(1, spdx="AGPL-3.0-or-later"),
     "licences[1]: AGPL-3.0-or-later is a GPL licence"),
    ("gpl in lower case", set_licence(1, spdx="gpl-2.0"), "licences[1]: gpl-2.0 is a GPL"),
    ("pipos list differs", set_licence(1, spdx="MIT AND LicenseRef-FatFs"),
     'licences is not the list of "Licences of pipos"'),
    ("pipos list has one more entry",
     lambda d: d["licences"].append({"paths": ["lib"], "spdx": "MIT"}),
     'licences is not the list of "Licences of pipos"'),
    ("no paths", set_licence(1, paths=[]), "licences is not a list of paths and spdx"),
]


@pytest.mark.parametrize("change,text", [(c, t) for _, c, t in LICENCE_ROWS],
                         ids=[n for n, _, _ in LICENCE_ROWS])
def test_licence_rules(package, change, text):
    assert_fails(edit(package, change), f"FAIL: sdk.json: {text}")


@pytest.mark.parametrize("prefix,path,ok", [
    ("", "a/b", True), ("lib", "lib", True), ("lib", "lib/libpip.a", True),
    ("lib", "libs/x", False), ("lib", "library.h", False), ("lib/a", "lib", False),
])
def test_prefix_covers_whole_files_and_folders(prefix, path, ok):
    assert pkg.covers(prefix, path) == ok


def test_licence_text_must_be_listed(package):
    items = [(i, d) for i, d in entries(package)
             if i.filename != "LICENSES/LicenseRef-FatFs.txt"]
    doc = manifest(items)
    doc["files"] = [f for f in doc["files"] if f["path"] != "LICENSES/LicenseRef-FatFs.txt"]
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: licences: names LicenseRef-FatFs, and files lists no "
                 "LICENSES/LicenseRef-FatFs.txt")


def test_absolute_name(package):
    info = zip_info("x.h")
    info.filename = "/x.h"
    rewrite(package, entries(package) + [(info, b"x")])
    assert_fails(package, "the name is absolute")


def test_other_compression(package):
    info = zip_info("include/pipos/bz.h")
    info.compress_type = zipfile.ZIP_BZIP2
    rewrite(package, add(entries(package), "include/pipos/bz.h", b"x"))
    items = [(info if i.filename == "include/pipos/bz.h" else i, d) for i, d in entries(package)]
    rewrite(package, items)
    assert_fails(package, "is not stored or deflate")


def test_firmware_file(package):
    rewrite(package, add(entries(package), "boot/start.elf", b"x"))
    assert_fails(package, "boot/start.elf: a Pi firmware file is never part of a package")


@pytest.mark.parametrize("name", ["pipos-9.9.9.zip", "pipos-1.4.0.ZIP", "pipos.zip",
                                  "Pipos-1.4.0.zip", "pipos-1.4.0.zip.zip"])
def test_file_name_is_not_name_and_version(package, tmp_path, name):
    other = tmp_path / "renamed"
    other.mkdir()
    os.rename(package, other / name)
    assert_fails(str(other / name), f"{name}: the file name is not <name>-<version>.zip"
                 " of its sdk.json, pipos-1.4.0.zip")


def test_file_name_follows_the_manifest(package):
    items = entries(package)
    doc = manifest(items)
    doc["version"], doc["abi"] = "1.5.0", "1.5"
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "pipos-1.4.0.zip: the file name is not <name>-<version>.zip"
                 " of its sdk.json, pipos-1.5.0.zip")


def test_no_manifest(package):
    rewrite(package, [(i, d) for i, d in entries(package) if i.filename != "sdk.json"])
    assert_fails(package, "sdk.json: not at the archive root")


def test_manifest_listed_in_files(package):
    items = entries(package)
    doc = manifest(items)
    doc["files"].insert(0, {"path": "SDK.JSON", "size": 0, "sha256": "0" * 64})
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "files lists SDK.JSON, the manifest")


def test_layout_file_missing(package):
    items = [(i, d) for i, d in entries(package) if i.filename != "boot/fwstub.bin"]
    doc = manifest(items)
    doc["files"] = [f for f in doc["files"] if f["path"] != "boot/fwstub.bin"]
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "boot/fwstub.bin: the pipos layout needs it")


def test_file_outside_layout(package):
    rewrite(package, add(entries(package), "boot/extra.bin", b"x"))
    assert_fails(package, "boot/extra.bin: not a file of the pipos layout")


def test_new_header_is_allowed(package):
    rewrite(package, add(entries(package), "include/pipos/later.h", b"x"))
    assert check(package)[0] == 0


@pytest.mark.parametrize("field,value,text", [
    ("abi", "1.3", "abi is not the first two parts"),
    ("version", "1.04.0", "version is not X.Y.Z"),
    ("formats", {"rimg": 1, "flags": 1, "boot": 1}, "formats is not"),
    ("tools", [{"name": "qemu", "version": "1"}, {"name": "gcc", "version": "1"}],
     "tools is not gcc then qemu"),
    ("built_from", [{"repo": "Pip-OS", "commit": "ABC"}], "built_from is not"),
    ("requires", {}, "requires is not an array"),
    ("licences", [], "licences is not"),
    ("licences", [{"paths": [""], "spdx": "MIT"}], "licences is not the list"),
    ("firmware", {"repo": "raspberrypi/firmware"}, "firmware is not"),
])
def test_manifest_breaks(package, field, value, text):
    items = entries(package)
    doc = manifest(items)
    doc[field] = value
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, text)


# Values of the right JSON type that break the form of their field. Each
# row breaks one part of one rule of check_manifest.
VALUE_ROWS = [
    (("format",), 2, "format is not 1"),
    (("format",), 0, "format is not 1"),
    (("name",), "templates", "abi must be absent in a templates package"),
    (("name",), "Pipos", "name is not pipos"),
    (("version",), "1.4.65536", "version is not X.Y.Z"),
    (("version",), "1.4", "version is not X.Y.Z"),
    (("built_from",), [], "built_from is not"),
    (("built_from", 0, "repo"), "", "built_from is not"),
    (("built_from", 0, "commit"), "A" * 40, "built_from is not"),
    (("formats", "rimg"), 2, "formats is not"),
    (("formats", "templates"), 1, "formats is not"),
    (("tools", 0, "version"), "", "tools is not"),
    (("tools", 0, "version"), "15.2.1 1.1", "tools is not"),
    (("tools", 0, "version"), 'a"b', "tools is not"),
    (("tools", 0, "version"), "a\\b", "tools is not"),
    (("tools", 0, "version"), "1" * 65, "tools is not"),
    (("tools", 0, "version"), "1.0/2", "tools is not"),
    (("tools", 0, "version"), "a:b", "tools is not"),
    (("tools", 0, "version"), "1.0~rc1", "tools is not"),
    (("tools", 0, "version"), "10.1.", "tools is not"),
    (("tools", 1, "version"), "aux", "tools is not"),
    (("firmware", "tag"), "", "firmware is not"),
    (("firmware", "tag"), "1" * 65, "firmware is not"),
    (("firmware", "tag"), "1.2026 0915", "firmware is not"),
    (("firmware", "tag"), "v1~2", "firmware is not"),
    (("firmware", "tag"), "1.2026091\u00e9", "firmware is not"),
    (("tools",), [{"name": "gcc", "version": "1"}], "tools is not"),
    (("firmware", "repo"), "raspberrypi/other", "firmware is not"),
    (("firmware", "commit"), "A" * 40, "firmware is not"),
    (("firmware", "commit"), "1" * 39, "firmware is not"),
    (("firmware", "files", 0, "name"), "start.elf", "firmware is not"),
    (("firmware", "files", 0, "name"), "kernel.img", "firmware is not"),
    (("firmware", "files", 0, "sha256"), "A" * 64, "firmware is not"),
    (("licences", 0, "spdx"), "", "licences is not"),
    (("files", 0, "size"), -1, "files[0] is not"),
]


@pytest.mark.parametrize("where,value,text", VALUE_ROWS,
                         ids=[f"{'.'.join(map(str, w))}={json.dumps(v)}"
                              for w, v, _ in VALUE_ROWS])
def test_manifest_value_breaks(package, where, value, text):
    items = entries(package)
    doc = manifest(items)
    at = doc
    for k in where[:-1]:
        at = at[k]
    at[where[-1]] = value
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, f"sdk.json: {text}")


@pytest.mark.parametrize("where,value", [
    (("tools", 0, "version"), "1" * 64), (("tools", 0, "version"), "1"),
    (("tools", 0, "version"), "15.2.1-1.1+git_x"), (("firmware", "tag"), "1" * 64),
    (("firmware", "tag"), "1.20260915"),
])
def test_tool_version_and_tag_edges_pass(package, where, value):
    items = entries(package)
    doc = manifest(items)
    at = doc
    for k in where[:-1]:
        at = at[k]
    at[where[-1]] = value
    rewrite(package, set_manifest(items, doc))
    status, out = check(package)
    assert status == 0, out


def test_licence_prefix_is_a_plain_path(package):
    items = entries(package)
    doc = manifest(items)
    doc["licences"][0]["paths"].append("docs/my notes")
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: licences: the prefix 'docs/my notes' has the part "
                 "'my notes', which holds a character outside the 66 of a plain name")


def edit(package, change):
    items = entries(package)
    doc = manifest(items)
    change(doc)
    rewrite(package, set_manifest(items, doc))
    return package


# SDK_PACKAGE.md "sdk.json" and "Which package carries which field": the
# forms of built_from, requires, formats and firmware.base_url, with the
# edge on each side.
FORM_ROWS = [
    ("built_from Pip-OS alone", lambda d: d["built_from"].pop(),
     "built_from is not Pip-OS and RobCo-Core, one entry each with its commit"),
    ("built_from with Reel", lambda d: d["built_from"].append({"repo": "RobCo-Reel",
                                                                "commit": "3" * 40}),
     "built_from is not Pip-OS and RobCo-Core"),
    ("built_from repo twice", lambda d: d["built_from"].append({"repo": "Pip-OS",
                                                                 "commit": "3" * 40}),
     "built_from names Pip-OS twice"),
    ("built_from repo with a space", lambda d: d["built_from"][0].update(repo="Pip OS"),
     "built_from is not a list of repo and 40-digit commit"),
    ("built_from repo 65", lambda d: d["built_from"][0].update(repo="a" * 65),
     "built_from is not a list of repo"),
    ("requires itself", lambda d: d.update(requires=[{"name": "pipos", "abi": "1.4"}]),
     "requires names pipos, the package itself"),
    ("requires twice", lambda d: d.update(requires=[{"name": "gfx", "abi": "1.0"},
                                                    {"name": "gfx", "abi": "1.1"}]),
     "requires names gfx twice"),
    ("requires bad name", lambda d: d.update(requires=[{"name": "Gfx", "abi": "1.0"}]),
     "requires[0] is not a package name and an abi"),
    ("requires bad abi", lambda d: d.update(requires=[{"name": "gfx", "abi": "1.03"}]),
     "requires[0] is not a package name and an abi"),
    ("requires no abi", lambda d: d.update(requires=[{"name": "gfx"}]),
     "requires[0] is not a package name and an abi"),
    ("formats lacks rimg", lambda d: d["formats"].pop("rimg"),
     "formats is not right: rimg is missing, and a pipos package carries it"),
    ("formats with templates", lambda d: d["formats"].update(templates=1),
     "formats is not right: templates is a format a pipos package does not carry"),
    ("formats unknown", lambda d: d["formats"].update(zz=1),
     "formats is not right: 'zz' is not a format this checker knows"),
    ("formats rimg 2", lambda d: d["formats"].update(rimg=2),
     "formats is not right: rimg is 2, and this checker knows 1"),
    ("formats rimg 0", lambda d: d["formats"].update(rimg=0),
     "formats is not right: rimg is not an integer from 1"),
    ("base_url http", lambda d: d["firmware"].update(base_url="http://example.invalid/boot"),
     "firmware is not"),
    ("base_url bare", lambda d: d["firmware"].update(base_url="https://"),
     "firmware is not"),
    ("base_url slash", lambda d: d["firmware"].update(base_url="https://example.invalid/"),
     "firmware is not"),
    ("base_url space", lambda d: d["firmware"].update(base_url="https://a b"),
     "firmware is not"),
    ("base_url not ascii", lambda d: d["firmware"].update(base_url="https://caf\u00e9"),
     "firmware is not"),
]


@pytest.mark.parametrize("change,text", [(c, t) for _, c, t in FORM_ROWS],
                         ids=[n for n, _, _ in FORM_ROWS])
def test_manifest_forms(package, change, text):
    assert_fails(edit(package, change), f"FAIL: sdk.json: {text}")


@pytest.mark.parametrize("change", [
    lambda d: d["built_from"].reverse(),
    lambda d: d["built_from"][0].update(repo="Pip-OS"),
    lambda d: d.pop("requires"),
    lambda d: d.update(requires=[{"name": "gfx", "abi": "1.0"}, {"name": "net", "abi": "0.65535"}]),
    lambda d: d["firmware"].update(base_url="https://a"),
    lambda d: d["firmware"]["files"].reverse(),
], ids=["built_from in any order", "built_from as written", "requires absent",
        "requires two packages", "base_url short", "firmware files in any order"])
def test_manifest_forms_that_pass(package, change):
    status, out = check(edit(package, change))
    assert status == 0, out


@pytest.mark.parametrize("value", [b"-0", b"-1", b"1.0", b"1e0", b"18446744073709551616"])
def test_integer_forms(package, value):
    items = entries(package)
    body = dict((i.filename, d) for i, d in items)["sdk.json"]
    size = manifest(items)["files"][0]["size"]
    body = body.replace(b'"size": %d' % size, b'"size": ' + value, 1)
    rewrite(package, [(i, body if i.filename == "sdk.json" else d) for i, d in items])
    assert_fails(package, "sdk.json: files[0] is not")


@pytest.mark.parametrize("text,value", [
    ("0", 0), ("18446744073709551615", (1 << 64) - 1), ("18446744073709551616", None),
    ("9" * 5000, None), ("-1", None),
])
def test_json_integer_is_bounded_before_conversion(text, value):
    got = pkg.parse_int(text)
    assert (got if pkg.is_int(got) else None) == value


@pytest.mark.parametrize("version", ["9" * 5000 + ".0.0", "1.0." + "9" * 5000])
def test_long_version_part_is_one_failure(package, version):
    items = entries(package)
    doc = manifest(items)
    doc["version"] = version
    rewrite(package, set_manifest(items, doc))
    status, out = check(package)
    assert status == 1 and "sdk.json: version is not X.Y.Z" in out, out
    assert "Traceback" not in out


def test_long_format_is_one_failure(package):
    items = entries(package)
    body = dict((i.filename, d) for i, d in items)["sdk.json"]
    body = body.replace(b'"format": 1', b'"format": ' + b"9" * 5000, 1)
    rewrite(package, [(i, body if i.filename == "sdk.json" else d) for i, d in items])
    status, out = check(package)
    assert status == 1 and "sdk.json: format is not 1" in out, out


def test_largest_integer_is_an_integer():
    assert pkg.is_int((1 << 64) - 1) and not pkg.is_int(1 << 64) and not pkg.is_int(-1)


@pytest.mark.parametrize("body,text", [
    (b'{"format": 1, "format": 1}', "sdk.json: the key 'format' comes twice in one object"),
    (b'{"files": [{"path": "a", "path": "b"}]}', "sdk.json: the key 'path' comes twice"),
    (b'{"format": NaN}', "sdk.json: not UTF-8 JSON"),
])
def test_json_forms(package, body, text):
    rewrite(package, [(i, body if i.filename == "sdk.json" else d)
                      for i, d in entries(package)])
    assert_fails(package, text)


@pytest.mark.parametrize("name", ["boot/START.ELF", "docs/Fixup.Dat", "BootCode.bin"])
def test_firmware_file_in_any_case(package, name):
    rewrite(package, add(entries(package), name, b"x"))
    assert_fails(package, f"{name}: a Pi firmware file is never part of a package")


def test_firmware_file_dropped(package):
    items = entries(package)
    doc = manifest(items)
    doc["firmware"]["files"].pop()
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: firmware is not")


@pytest.mark.parametrize("body,text", [
    (b"[]", "sdk.json: the top value is not an object"),
    (b"{not json", "sdk.json: not UTF-8 JSON"),
    (b'{"name": "\xff"}', "sdk.json: not UTF-8 JSON"),
])
def test_manifest_that_does_not_parse(package, body, text):
    rewrite(package, [(i, body if i.filename == "sdk.json" else d)
                      for i, d in entries(package)])
    assert_fails(package, text)


def test_missing_field(package):
    items = entries(package)
    doc = manifest(items)
    del doc["firmware"]
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: firmware is missing")


def test_build_folder_in_a_file(package):
    items = [(i, d + FORBID.encode() if i.filename == "lib/libpip.a" else d)
             for i, d in entries(package)]
    doc = manifest(items)
    for f in doc["files"]:
        if f["path"] == "lib/libpip.a":
            data = dict((i.filename, d) for i, d in items)["lib/libpip.a"]
            f["size"], f["sha256"] = len(data), hashlib.sha256(data).hexdigest()
    rewrite(package, set_manifest(items, doc))
    assert check(package)[0] == 0
    assert_fails(package, f"lib/libpip.a: holds {FORBID!r}", FORBID)


def test_host_name_in_the_manifest(package):
    items = entries(package)
    doc = manifest(items)
    doc["licences"][0]["note"] = "built on pkghost-42"
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "sdk.json: holds 'pkghost-42'", "pkghost-42")


@pytest.mark.parametrize("forbid,users", [([""], []), (["abc"], []), ([], ["ab"])])
def test_short_forbid_text_is_an_error(package, forbid, users):
    args = [package] + [a for f in forbid for a in ("--forbid", f)] \
        + [a for u in users for a in ("--user", u)]
    status, out, err = run(*args)
    assert status == 1 and "shorter than 4 characters" in err, (out, err)
    assert "ok:" not in out


# A runner on GitHub is named runner, and sdk.json holds the format key
# "runner" and the path boot/RUNNER.ROM. Only the forms that name the
# machine are refused.
def test_user_named_like_the_content_passes(package):
    items = entries(package)
    assert b'"runner": 1' in dict((i.filename, d) for i, d in items)["sdk.json"]
    status, out = check(package, "/home/runner", users=["runner"])
    assert status == 0, out


@pytest.mark.parametrize("planted", [
    "/home/runner/x", "/Users/runner/x", "C:\\Users\\runner\\x", "runner@fv-az1",
])
def test_user_in_a_machine_form_fails(package, planted):
    rewrite(package, replace_file(entries(package), "docs/API.md",
                                  b"built in " + planted.encode() + b"\n"))
    assert check(package)[0] == 0
    assert_fails(package, "docs/API.md: holds", users=["runner"])


# A hit names the whole printable run around it, so a CI log shows the
# path that got in, and one text given twice is reported once.
def test_hit_shows_the_printable_run_around_it(package):
    path = b"/home/runner/work/_temp/gcc/xpack/arm-none-eabi/include"
    rewrite(package, replace_file(entries(package), "docs/API.md",
                                  b"\x00\x01" + path + b"\x00tail"))
    status, out = check(package, "/home/runner", users=["runner"])
    assert status == 1, out
    assert f"in {path.decode()!r}" in out, out
    assert out.count("docs/API.md: holds '/home/runner'") == 1, out


def test_hit_in_a_long_run_is_cut(package):
    data = b"a" * 500 + b"/home/runner/x" + b"b" * 500
    rewrite(package, replace_file(entries(package), "docs/API.md", data))
    status, out = check(package, "/home/runner/x")
    assert status == 1, out
    assert "in '..." + "a" * 80 + "/home/runner/x" + "b" * 80 + "...'" in out, out


# ---- check: an entry that cannot be read ----------------------------------------------

def patch_local_header(path, name, offset, value):
    """Writes `value` into the local header of entry `name` at `offset`."""
    with zipfile.ZipFile(path) as z:
        at = z.getinfo(name).header_offset
    with open(path, "r+b") as f:
        f.seek(at + offset)
        f.write(value)


def patch_central(path, name, offset, value):
    """Writes `value` into the central directory record of `name` at `offset`."""
    with open(path, "rb") as f:
        raw = f.read()
    rec = raw.rfind(b"PK\x01\x02", 0, raw.rfind(name.encode()))
    raw = raw[:rec + offset] + value + raw[rec + offset + len(value):]
    with open(path, "wb") as f:
        f.write(raw)


def assert_unreadable(path, name, *forbid):
    status, out = check(path, *forbid)
    assert status == 1, out
    assert f"FAIL: {name}: cannot be read:" in out, out


def test_unsupported_method(package):
    # Method 99 in both headers: ZipFile.read raises NotImplementedError.
    patch_local_header(package, "docs/API.md", 8, (99).to_bytes(2, "little"))
    patch_central(package, "docs/API.md", 10, (99).to_bytes(2, "little"))
    assert_unreadable(package, "docs/API.md", FORBID)
    assert "docs/API.md: compression 99" in check(package)[1]


def test_wrong_crc(package):
    patch_local_header(package, "lib/rom.ld", 14, b"\0\0\0\0")
    patch_central(package, "lib/rom.ld", 16, b"\0\0\0\0")
    assert_unreadable(package, "lib/rom.ld", FORBID)


def test_encrypted_entry(package):
    flags = (1).to_bytes(2, "little")
    patch_local_header(package, "lib/crt0.S", 6, flags)
    patch_central(package, "lib/crt0.S", 8, flags)
    assert_unreadable(package, "lib/crt0.S", FORBID)


def test_unreadable_manifest(package):
    patch_local_header(package, "sdk.json", 14, b"\0\0\0\0")
    patch_central(package, "sdk.json", 16, b"\0\0\0\0")
    assert_unreadable(package, "sdk.json")


def test_every_unreadable_entry_is_named(package):
    for n in ("lib/rom.ld", "docs/API.md"):
        patch_local_header(package, n, 14, b"\0\0\0\0")
        patch_central(package, n, 16, b"\0\0\0\0")
    out = check(package)[1]
    assert "FAIL: lib/rom.ld: cannot be read" in out and "FAIL: docs/API.md: cannot be read" in out


@pytest.mark.parametrize("data", [b"no", b"", b"PK\x03\x04" + bytes(40)])
def test_not_a_zip(tmp_path, data):
    p = tmp_path / "x.zip"
    p.write_bytes(data)
    assert_fails(str(p), "not a zip archive", FORBID)


# The wrong types the sdk.json reader of RobCo Studio refuses. In Python a JSON
# true is an int to isinstance and 1.0 == 1, so each needs its own refusal.
NOT_INT = [True, 1.0, "1", None, [], {}]
NOT_STR = [7, 1.5, True, None, [], {}]
NOT_LIST = [7, "x", True, None, {}]
NOT_DICT = [7, "x", True, None, []]
TYPE_ROWS = (
    [(("format",), v, "format is not 1") for v in NOT_INT]
    + [(("formats", k), v, "formats is not") for k in ("rimg", "flags", "boot", "runner")
       for v in NOT_INT]
    + [(("formats",), v, "formats is not") for v in NOT_DICT]
    + [(("files", 0, "size"), v, "files[0] is not") for v in NOT_INT]
    + [(("files", 0, "sha256"), v, "files[0] is not") for v in NOT_STR]
    + [(("files", 0, "path"), v, "files[0] is not") for v in NOT_STR]
    + [(("files",), v, "files is not an array") for v in NOT_LIST]
    + [(("files", 0), v, "files[0] is not") for v in NOT_DICT]
    + [(("name",), v, "name is not") for v in NOT_STR]
    + [(("version",), v, "version is not") for v in NOT_STR]
    + [(("abi",), v, "abi is not") for v in NOT_STR]
    + [(("built_from",), v, "built_from is not") for v in NOT_LIST]
    + [(("built_from", 0), v, "built_from is not") for v in NOT_DICT]
    + [(("built_from", 0, f), v, "built_from is not") for f in ("repo", "commit")
       for v in NOT_STR]
    + [(("requires",), v, "requires is not") for v in NOT_LIST]
    + [(("tools",), v, "tools is not") for v in NOT_LIST]
    + [(("tools", 0), v, "tools is not") for v in NOT_DICT]
    + [(("tools", 0, f), v, "tools is not") for f in ("name", "version") for v in NOT_STR]
    + [(("firmware",), v, "firmware is not") for v in NOT_DICT]
    + [(("firmware", f), v, "firmware is not") for f in ("repo", "tag", "commit", "base_url")
       for v in NOT_STR]
    + [(("firmware", "files"), v, "firmware is not") for v in NOT_LIST]
    + [(("firmware", "files", 0), v, "firmware is not") for v in NOT_DICT]
    + [(("firmware", "files", 0, f), v, "firmware is not") for f in ("name", "sha256")
       for v in NOT_STR]
    + [(("licences",), v, "licences is not") for v in NOT_LIST]
    + [(("licences", 0), v, "licences is not") for v in NOT_DICT]
    + [(("licences", 0, "spdx"), v, "licences is not") for v in NOT_STR]
    + [(("licences", 0, "paths"), v, "licences is not") for v in NOT_LIST]
    + [(("licences", 0, "paths", 0), v, "licences is not") for v in NOT_STR]
)


@pytest.mark.parametrize("where,value,text", TYPE_ROWS,
                         ids=[f"{'.'.join(map(str, w))}={json.dumps(v)}"
                              for w, v, _ in TYPE_ROWS])
def test_wrong_json_type(package, where, value, text):
    items = entries(package)
    doc = manifest(items)
    at = doc
    for k in where[:-1]:
        at = at[k]
    at[where[-1]] = value
    rewrite(package, set_manifest(items, doc))
    status, out = check(package)
    assert status == 1, out
    assert "Traceback" not in out
    assert f"sdk.json: {text}" in out, out


# ---- text from the archive that is not UTF-8 ---------------------------------------

def check_in_child(path):
    """The checker run as a program, so a crash in print shows too: (status, out)."""
    r = subprocess.run([sys.executable, "-I", TOOL, str(path)],
                       capture_output=True, text=True, timeout=60,
                       env={"PATH": os.environ.get("PATH", ""), "PYTHONIOENCODING": "utf-8"})
    return r.returncode, r.stdout + r.stderr


def put_surrogate(doc, where):
    """doc with an unpaired surrogate written into the field `where`."""
    bad = "\ud800"
    if where == "path":
        doc["files"][-1]["path"] = "include/pipos/" + bad + ".h"
    elif where == "name":
        doc["name"] = bad
    elif where == "version":
        doc["version"] = "1.4." + bad
    elif where == "spdx":
        doc["licences"][0]["spdx"] = "MIT" + bad
    elif where == "licence path":
        doc["licences"][0]["paths"].append(bad)
    elif where == "key":
        doc[bad] = 1
    return doc


@pytest.mark.parametrize("where", ["path", "name", "version", "spdx", "licence path", "key"])
def test_unpaired_surrogate_in_manifest(package, where):
    items = entries(package)
    # json.dumps writes the surrogate as the escape "\ud800", as an attacker would.
    rewrite(package, set_manifest(items, put_surrogate(manifest(items), where)))
    status, out = check_in_child(package)
    assert status == 1, out
    assert "Traceback" not in out, out
    assert "FAIL: sdk.json: the string" in out and "unpaired surrogate" in out, out


# ---- short host and user names -----------------------------------------------------

def test_short_texts_stay_an_error_by_hand(package):
    status, _, err = run(package, "--forbid", "pi")
    assert status == 1
    assert "shorter than 4 characters" in err


@pytest.mark.parametrize("args, skipped", [
    (["--forbid", "pi"], ["'pi'"]),
    (["--user", "me"], ["'me@'"]),
])
def test_skip_short_notes_and_passes(package, args, skipped):
    status, out, err = run(package, *args, "--skip-short")
    assert status == 0, out + err
    for s in skipped:
        assert f"note: not searching for {s}: shorter than 4 characters" in out, out


def test_skip_short_still_searches_the_long_forms(package):
    # /home/pi is long enough, so --user pi still finds it.
    rewrite(package, replace_file(entries(package), "lib/libpip.a",
                                  b"content of lib/libpip.a\n/home/pi/x"))
    status, out, _ = run(package, "--user", "pi", "--skip-short")
    assert status == 1, out
    assert "holds '/home/pi'" in out, out


# ---- flags.json and boot.json ------------------------------------------------------

def with_json(package, name, change):
    """The package with its flags.json or boot.json changed by `change`."""
    items = entries(package)
    doc = json.loads(dict((i.filename, d) for i, d in items)[name])
    change(doc)
    rewrite(package, replace_file(items, name, json.dumps(doc).encode()))
    return package


def set_list(field, value):
    return lambda d: d.update({field: value})


@pytest.mark.parametrize("flag", ["-f" + f for f in pkg.FEATURES] + [
    "-mcpu=arm1176jzf-s", "-m0", "-std=gnu11", "-std=c++:x", "-O", "-Ofast", "-g", "-g3",
    "-ggdb", "-ggdb0", "-gdwarf-2", "-gdwarf-5", "-Wall", "-Wno-unused-parameter",
    "-Wl", "-w", "-pedantic-errors", "-nolibc", "-static", "-DX", "-DX=", "-D_x=1.0+git-a",
    "-U_X1",
])
def test_flags_in_the_closed_lists_pass(package, flag):
    status, out = check(with_json(package, "flags.json", set_list("cflags", [flag])))
    assert status == 0, out


def test_feature_list_has_49_names():
    assert len(set(pkg.FEATURES)) == len(pkg.FEATURES) == 49


@pytest.mark.parametrize("field,flag", [
    ("cflags", "-fplugin=x.so"), ("cflags", "-fopt-info=FILE"), ("cflags", "-B/opt/x"),
    ("cflags", "-specs=x"), ("cflags", "-fno-builtin-memcpy"), ("cflags", "-fPIc"),
    ("cflags", "-Wl,--gc-sections"), ("cflags", "-lgcc"), ("cflags", "-Wa,-x"),
    ("cflags", "-Wp,-x"), ("cflags", "-W"), ("cflags", "-WAll"), ("cflags", "-gdwarf-6"),
    ("cflags", "-gdwarf-1"), ("cflags", "-g4"), ("cflags", "-O4"), ("cflags", "-m"),
    ("cflags", "-mA"), ("cflags", "-mé"), ("cflags", "-std="), ("cflags", "-DX=a b"),
    ("cflags", "-D1X"), ("cflags", "-DX=\"a\""), ("cflags", "-U"), ("cflags", "-M"),
    ("cflags", "-o"), ("cflags", ""), ("cflags", "-I/usr/include"), ("cflags", "-include"),
    ("ldflags", "-Wl,-T,x.ld"), ("ldflags", "-Wl,-Map=x.map"), ("ldflags", "-Wl,--output,x"),
    ("ldflags", "-Wl,"), ("ldflags", "-Wl,--gc-sections,"), ("ldflags", "-T"),
    ("system_libs", "-O2"), ("system_libs", "-L/x"), ("system_libs", "-l"),
    ("system_libs", "-lGCC"), ("system_libs", "-l-gcc"),
])
def test_flags_outside_the_closed_lists(package, field, flag):
    with_json(package, "flags.json", lambda d: d[field].append(flag))
    assert_fails(package, f"FAIL: flags.json: {field}: {flag!r} has no shape that "
                 f"{field} allows")


@pytest.mark.parametrize("flags", [["-Wl,--gc-sections,--no-warn-rwx-segments"],
                                   ["-Wl,--no-warn-rwx-segments"]])
def test_linker_words_pass_in_ldflags(package, flags):
    status, out = check(with_json(package, "flags.json", set_list("ldflags", flags)))
    assert status == 0, out


@pytest.mark.parametrize("libs", [["-lgcc"], ["-lm", "-lc_nano", "-lstdc++"], []])
def test_system_libs_pass(package, libs):
    status, out = check(with_json(package, "flags.json", set_list("system_libs", libs)))
    assert status == 0, out


FLAGS_ROWS = [
    ("format 2", lambda d: d.update(format=2), "format is not 1"),
    ("format string", lambda d: d.update(format="1"), "format is not 1"),
    ("no cflags", lambda d: d.pop("cflags"), "cflags is missing"),
    ("cflags not strings", lambda d: d.update(cflags=[1]), "cflags is not an array of strings"),
    ("include dir option", lambda d: d.update(include_dirs=["-isystem"]),
     "include_dirs[0]: '-isystem' is not a package path: it has a component that starts "
     "with -"),
    ("include dir up", lambda d: d.update(include_dirs=["../x"]),
     "include_dirs[0]: '../x' is not a package path: it has an empty, . or .. component"),
    ("include dir absolute", lambda d: d.update(include_dirs=["/usr/include"]),
     "include_dirs[0]: '/usr/include' is not a package path"),
    ("include dir empty", lambda d: d.update(include_dirs=[""]),
     "include_dirs[0]: '' is not a package path: it is empty"),
    ("include dir slash", lambda d: d.update(include_dirs=["include/"]),
     "include_dirs[0]: 'include/' is not a package path"),
    ("lib with space", lambda d: d.update(libs=["lib/lib pip.a"]),
     "libs[0]: 'lib/lib pip.a' is not a package path"),
    ("lib under a dash folder", lambda d: d.update(libs=["lib/-x/libpip.a"]),
     "libs[0]: 'lib/-x/libpip.a' is not a package path"),
    ("no rom script", lambda d: d["linker_scripts"].pop("rom"), "linker_scripts.rom is missing"),
    ("extra script", lambda d: d["linker_scripts"].update(journal="lib/j.ld"),
     "linker_scripts.journal is not a key format 1 defines"),
    ("script path", lambda d: d["linker_scripts"].update(holotape="C:x.ld"),
     "linker_scripts.holotape: 'C:x.ld' is not a package path"),
    ("crt0 not string", lambda d: d.update(crt0=["lib/crt0.S"]), "crt0 is not a string"),
    ("crt0 option", lambda d: d.update(crt0="-crt0.S"), "crt0: '-crt0.S' is not a package path"),
    ("no crt0", lambda d: d.pop("crt0"), "crt0 is missing"),
    ("no game defines", lambda d: d["crt0_defines"].pop("holotape-game"),
     "crt0_defines.holotape-game is missing"),
    ("define with space", lambda d: d["crt0_defines"].update(rom=["X=a b"]),
     "crt0_defines.rom: 'X=a b' is not NAME=VALUE"),
    ("define quote inside", lambda d: d["crt0_defines"].update(rom=['X="a"b"']),
     "crt0_defines.rom: 'X=\"a\"b\"' is not NAME=VALUE"),
    ("define bad name", lambda d: d["crt0_defines"].update(rom=["1X=1"]),
     "crt0_defines.rom: '1X=1' is not NAME=VALUE"),
    ("define no value", lambda d: d["crt0_defines"].update(rom=["X"]),
     "crt0_defines.rom: 'X' is not NAME=VALUE"),
    ("abi_define", lambda d: d.update(abi_define="PIPOS-ABI"), "abi_define is not a C name"),
    ("no abi_define", lambda d: d.pop("abi_define"), "abi_define is missing"),
]


@pytest.mark.parametrize("change,text", [(c, t) for _, c, t in FLAGS_ROWS],
                         ids=[n for n, _, _ in FLAGS_ROWS])
def test_flags_json_rules(package, change, text):
    assert_fails(with_json(package, "flags.json", change), f"FAIL: flags.json: {text}")


@pytest.mark.parametrize("change", [
    lambda d: d["crt0_defines"].update(rom=['X="ROBCO 78"', "Y=", 'Z=""']),
    lambda d: d.update(later=["-fplugin=x"]),
    lambda d: d.update(include_dirs=["include", "include/pipos"]),
], ids=["define values", "unknown field ignored", "two include folders"])
def test_flags_json_that_passes(package, change):
    status, out = check(with_json(package, "flags.json", change))
    assert status == 0, out


def test_flags_json_key_twice(package):
    body = FLAGS.replace(b'"format": 1,', b'"format": 1, "format": 1,', 1)
    rewrite(package, replace_file(entries(package), "flags.json", body))
    assert_fails(package, "FAIL: flags.json: the key 'format' comes twice in one object")


@pytest.mark.parametrize("name", ["flags.json", "boot.json"])
@pytest.mark.parametrize("extra,ok", [(0, True), (1, False)])
def test_flags_and_boot_size_limit(package, name, extra, ok):
    body = FLAGS if name == "flags.json" else BOOT
    body += b" " * ((4 << 20) - len(body) + extra)
    rewrite(package, replace_file(entries(package), name, body))
    status, out = check(package)
    if ok:
        assert status == 0, out
    else:
        assert f"FAIL: {name}: sdk.json says {(4 << 20) + 1} bytes, over the limit of " \
               f"{4 << 20} bytes, so it is not read" in out, out


def test_entry_longer_than_listed_is_cut(package):
    items = entries(package)
    doc = manifest(items)
    for f in doc["files"]:
        if f["path"] == "docs/API.md":
            f["size"] -= 1
    rewrite(package, set_manifest(items, doc))
    assert_fails(package, "FAIL: docs/API.md: holds more than the")


BOOT_ROWS = [
    ("format 2", lambda d: d.update(format=2), "format is not 1"),
    ("format 0", lambda d: d.update(format=0), "format is not 1"),
    ("no common", lambda d: d.pop("common"), "common is missing"),
    ("sd not strings", lambda d: d.update(sd="-drive"), "sd is not an array of strings"),
    ("other placeholder", lambda d: d["common"].append("{kernel}"),
     "common: '{kernel}' holds a { that starts no placeholder"),
    ("brace alone", lambda d: d["common"].append("a{b"), "common: 'a{b' holds a {"),
    ("sd in common", lambda d: d["common"].append("file={sd}"),
     "common: 'file={sd}' uses {sd} outside sd"),
    ("sd in a mode", lambda d: d["boards"]["raspi0"]["modes"]["svc"].append("{sd}"),
     "boards.raspi0.modes.svc: '{sd}' uses {sd} outside sd"),
    ("brace in machine", lambda d: d["boards"]["raspi0"].update(machine="{stub}"),
     "boards.raspi0.machine holds a {, and a reader fills nothing in it"),
    ("brace in qemu", lambda d: d["boards"]["raspi0"].update(qemu="qemu-{x}"),
     "boards.raspi0.qemu holds a {"),
    ("default mode not listed", lambda d: d["boards"]["raspi0"].update(default_mode="hyp"),
     "boards.raspi0.default_mode 'hyp' names no mode of the board"),
    ("no modes", lambda d: d["boards"]["raspi0"].pop("modes"), "boards.raspi0.modes is missing"),
    ("mode not a list", lambda d: d["boards"]["raspi0"]["modes"].update(svc="x"),
     "boards.raspi0.modes.svc is not an array of strings"),
    ("no boards", lambda d: d.pop("boards"), "boards is missing"),
    ("board not object", lambda d: d["boards"].update(raspi0=[]), "boards.raspi0 is not an object"),
]


@pytest.mark.parametrize("change,text", [(c, t) for _, c, t in BOOT_ROWS],
                         ids=[n for n, _, _ in BOOT_ROWS])
def test_boot_json_rules(package, change, text):
    assert_fails(with_json(package, "boot.json", change), f"FAIL: boot.json: {text}")


def test_boot_json_two_placeholders_pass(package):
    change = lambda d: d["boards"]["raspi0"]["modes"]["svc"].__setitem__(
        1, "loader,file={stub},addr=0x0,force-raw=on")
    status, out = check(with_json(package, "boot.json", change))
    assert status == 0, out


def at(*path):
    """A function that sets the value at `path` of a boot.json doc."""
    def go(value):
        def change(d):
            for k in path[:-1]:
                d = d[k]
            d[path[-1]] = value
        return change
    return go


def drop(*path):
    def change(d):
        for k in path[:-1]:
            d = d[k]
        d.pop(path[-1])
    return change


def extra(*path):
    def change(d):
        for k in path:
            d = d[k]
        d["later"] = 1
    return change


B0 = ("boards", "raspi0")
M0 = B0 + ("modes", "svc")
# Each field of BOOT_TABLE: (path, its name in a FAIL line, a wrong type,
# a value outside its set, whether it is required, the object that holds it).
BOOT_FIELDS = [
    (("format",), "format", "1", 2, True, ()),
    (("common",), "common", "-display", ["-S"], True, ()),
    (("sd",), "sd", [1], ["-drive", "if=sd,file={sd}"], True, ()),
    (("boards",), "boards", [], None, True, ()),
    (B0 + ("qemu",), "boards.raspi0.qemu", 1, "/bin/sh", True, B0),
    (B0 + ("machine",), "boards.raspi0.machine", 1, "virt", True, B0),
    (B0 + ("default_mode",), "boards.raspi0.default_mode", 1, "usr", True, B0),
    (B0 + ("modes",), "boards.raspi0.modes", [], None, True, B0),
    (M0, "boards.raspi0.modes.svc", "x", ["-kernel", "{image}"], True, B0 + ("modes",)),
]


@pytest.mark.parametrize("path,name,bad_type,bad_value,required,holder", BOOT_FIELDS,
                         ids=[f[1] for f in BOOT_FIELDS])
def test_boot_json_table(package, path, name, bad_type, bad_value, required, holder):
    status, out = check(package)
    assert status == 0, out
    good = entries(package)

    def fresh():
        rewrite(package, good)
        return package

    cases = [at(*path)(bad_type)]
    if bad_value is not None:
        cases.append(at(*path)(bad_value))
    if required:
        cases.append(drop(*path))
    for change in cases:
        status, out = check(with_json(fresh(), "boot.json", change))
        assert status == 1 and f"FAIL: boot.json: {name}" in out, out
    prefix = ".".join(holder) + "." if holder else ""
    status, out = check(with_json(fresh(), "boot.json", extra(*holder)))
    assert status == 1 and f"FAIL: boot.json: {prefix}later is not a key" in out, out


BOOT_VALUE_ROWS = [
    ("qemu aarch64 passes", B0 + ("qemu",), "qemu-system-aarch64", None),
    ("qemu other program", B0 + ("qemu",), "qemu-system-x86_64",
     "boards.raspi0.qemu 'qemu-system-x86_64' is not one of"),
    ("qemu with a path", B0 + ("qemu",), "/usr/bin/qemu-system-arm",
     "boards.raspi0.qemu '/usr/bin/qemu-system-arm' is not one of"),
    ("machine not the key", B0 + ("machine",), "raspi2b",
     "boards.raspi0.machine 'raspi2b' is not the board's key"),
    ("hyp on raspi0", B0 + ("modes", "hyp"), [], "boards.raspi0.modes.hyp: the board has no hyp"),
    ("common option twice passes", ("common",), ["-display", "none", "-display", "none"], None),
    ("common value", ("common",), ["-display", "gtk"],
     "common[1]: 'gtk' is not a value of -display"),
    ("common no value", ("common",), ["-monitor"], "common[0]: -monitor has no value"),
    ("sd other file", ("sd",), ["-drive", "if=sd,format=raw,file=/etc/passwd"],
     "sd[1]: 'if=sd,format=raw,file=/etc/passwd' is not a value of -drive"),
    ("mode other option", M0, ["-kernel", "x"], "boards.raspi0.modes.svc[0]: '-kernel'"),
    ("mode other device", M0, ["-device", "virtio-net"],
     "boards.raspi0.modes.svc[1]: 'virtio-net' is not a value of -device"),
    ("mode stub elsewhere", M0, ["-device", "loader,file={stub},addr=0x8000,force-raw=on"],
     "boards.raspi0.modes.svc[1]: "),
    ("mode host file", M0, ["-device", "loader,file=/x,addr=0x0,force-raw=on"],
     "boards.raspi0.modes.svc[1]: "),
    ("mode odd address", M0, ["-device", "loader,addr=0x7f02,data=0x00000000,data-len=4"],
     "boards.raspi0.modes.svc[1]: "),
    ("mode core 4", M0, ["-device", "loader,addr=0x80000,cpu-num=4"],
     "boards.raspi0.modes.svc[1]: "),
    ("mode word passes", M0, ["-device", "loader,addr=0x7f00,data=0x00000001,data-len=4"], None),
    ("board not known", ("boards", "virt"), {}, "boards.virt is not a board of"),
]


@pytest.mark.parametrize("path,value,text", [r[1:] for r in BOOT_VALUE_ROWS],
                         ids=[r[0] for r in BOOT_VALUE_ROWS])
def test_boot_json_values(package, path, value, text):
    status, out = check(with_json(package, "boot.json", at(*path)(value)))
    if text is None:
        assert status == 0, out
    else:
        assert status == 1 and f"FAIL: boot.json: {text}" in out, out


def test_boot_json_from_the_harness_passes(package):
    """The file make boot-json writes, from the harness's own function."""
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    try:
        from harness import bootjson
    finally:
        sys.path.pop(0)
    body = bootjson.dumps().encode()
    rewrite(package, replace_file(entries(package), "boot.json", body))
    status, out = check(package)
    assert status == 0, out


# TESTING.md "What a tool accepts in boot.json": the parts of a value, as
# BOOT_ARGS spells them, and the lists of the argument table.
BOOT_PARTS = {"<address>": "[0-9a-f]{0,7}[048c]", "<word>": "[0-9a-f]{8}", "<core>": "[0-3]"}
BOOT_LISTS = {"common": "common", "sd": "sd", "A mode": "mode"}


def boot_spec_rows(head):
    """The rows of one table of "What a tool accepts in boot.json", by its head row."""
    with open(os.path.join(SPEC, "TESTING.md"), encoding="utf-8") as f:
        text = f.read().split("#### What a tool accepts in boot.json\n", 1)[1]
    text = text.split("\n### ", 1)[0]
    assert head in text, head
    rows = []
    for line in text.split(head, 1)[1].splitlines()[2:]:
        if not line.startswith("|"):
            break
        rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows


def boot_spec_forms():
    """The argument table of the spec as {list: {option: [pattern, ...]}}, with
    [None] for an option without a value."""
    forms = {}
    for where, option, value in boot_spec_rows("| List | Option | Value |"):
        pattern = None
        if value != "No value":
            pattern = value.strip("`").replace("{", r"\{").replace("}", r"\}")
            for part, form in BOOT_PARTS.items():
                pattern = pattern.replace(part, form)
        forms.setdefault(BOOT_LISTS[where.strip("`")], {}).setdefault(
            option.strip("`"), []).append(pattern)
    return forms


def test_boot_json_spec_tables_are_the_checkers():
    """The names, the arguments and the parts of the spec equal BOOT_TABLE's
    sets and BOOT_ARGS, pattern for pattern."""
    names = dict(boot_spec_rows("| Value | Closed set |"))
    assert set(names) == {"A key of `boards`", "`machine`", "`qemu`", "A key of `modes`",
                          "A board with `hyp`", "`default_mode`"}

    def first(key):
        return tuple(re.findall(r"`([^`]+)`", names[key].split(". ")[0]))

    assert first("A key of `boards`") == pkg.BOOT_BOARDS
    assert first("`qemu`") == pkg.BOOT_QEMU
    assert first("A key of `modes`") == first("`default_mode`") == pkg.BOOT_MODES
    assert first("A board with `hyp`") == pkg.BOOT_HYP_BOARDS
    assert pkg.BOOT_TABLE["board"]["machine"][1] == pkg.BOOT_BOARDS
    assert {r[0].strip("`") for r in boot_spec_rows("| Part | Form |")} == set(BOOT_PARTS)
    forms = boot_spec_forms()
    assert set(forms) == set(pkg.BOOT_ARGS)
    for key, options in pkg.BOOT_ARGS.items():
        assert set(forms[key]) == set(options), key
        for option, value in options.items():
            if value is None:
                assert forms[key][option] == [None], option
            else:
                assert "|".join(forms[key][option]) == value.pattern, option
    # Each refused example that is an option and its value matches no row.
    refused = 0
    for cell, _ in boot_spec_rows("| In the file | Why |"):
        m = re.fullmatch(r"`(-[a-z-]+)`, then `([^`]+)`", cell)
        if m:
            patterns = [p for o in forms.values() for p in o.get(m[1], []) if p]
            assert patterns and not any(re.fullmatch(p, m[2]) for p in patterns), cell
            refused += 1
    assert refused == 6


def test_boot_json_from_the_harness_uses_every_form_of_the_spec():
    """Every argument the harness writes, for every board and mode, matches
    one row of the spec's table, and no row goes unused."""
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    try:
        from harness import bootjson
    finally:
        sys.path.pop(0)
    forms = boot_spec_forms()
    doc = bootjson.build()
    used = set()

    def hold(args, key, where):
        i = 0
        while i < len(args):
            patterns = forms[key].get(args[i])
            assert patterns, (where, args[i])
            if patterns == [None]:
                used.add((key, args[i], None))
                i += 1
                continue
            hit = [p for p in patterns if re.fullmatch(p, args[i + 1])]
            assert len(hit) == 1, (where, args[i + 1])
            used.add((key, args[i], hit[0]))
            i += 2

    hold(doc["common"], "common", "common")
    hold(doc["sd"], "sd", "sd")
    assert tuple(doc["boards"]) == pkg.BOOT_BOARDS
    for name, board in doc["boards"].items():
        assert board["machine"] == name and board["qemu"] in pkg.BOOT_QEMU
        want = pkg.BOOT_MODES if name in pkg.BOOT_HYP_BOARDS else ("svc",)
        assert tuple(board["modes"]) == want, name
        for mode, args in board["modes"].items():
            hold(args, "mode", f"{name} {mode}")
    assert used == {(key, option, p) for key, options in forms.items()
                    for option, patterns in options.items() for p in patterns}


# SDK_PACKAGE.md "The package checker": the closed table of what the checker
# refuses and a tool installs. Each row, by its first four words, names the
# test that holds it, as "file::function". A new row without a test fails.
CLOSED_ROWS = {
    "A package that is": "test_sdk_check_templates.py::test_unknown_name_names_the_kinds",
    "A file name other": "test_sdk_check.py::test_file_name_is_not_name_and_version",
    "A key that comes": "test_sdk_check.py::test_json_forms",
    "A pipos package whose": "test_sdk_check.py::test_manifest_forms",
    "A file beyond the": "test_sdk_check.py::test_file_outside_layout",
    "A key of linker_scripts": "test_sdk_check.py::test_flags_json_rules",
    "A header named include/pipos/pipos.h": "test_sdk_check.py::test_no_pipos_h",
    "A boot.json key that": "test_sdk_check.py::test_boot_json_table",
    "A licence prefix that": "test_sdk_check.py::test_licence_rules",
    "A firmware file name,": "test_sdk_check.py::test_firmware_file",
    "A holotape-c template that":
        "test_sdk_check_templates.py::test_holotape_c_file_not_byte_for_byte",
    "A template.robco or a": "test_sdk_check_templates.py::test_template_manifest_rules",
    "A scenario file or": "test_sdk_check_templates.py::test_scenario_rules",
}


def closed_table_rows():
    with open(os.path.join(SPEC, "SDK_PACKAGE.md"), encoding="utf-8") as f:
        text = f.read()
    head = "| The checker refuses, and a tool installs | Rule |"
    assert head in text
    rows = []
    for line in text.split(head, 1)[1].splitlines()[2:]:
        if not line.startswith("|"):
            break
        cell = line.split("|")[1].replace("`", "").split()
        rows.append(" ".join(cell[:4]))
    return rows


def test_every_row_of_the_closed_table_has_a_test():
    rows = closed_table_rows()
    assert sorted(rows) == sorted(CLOSED_ROWS)
    for target in CLOSED_ROWS.values():
        name, func = target.split("::")
        with open(os.path.join(ROOT, "tests", "tools", name), encoding="utf-8") as f:
            assert f"\ndef {func}(" in f.read(), target


# ---- bounds on the work of one archive -----------------------------------------------

def nested(levels):
    """A JSON value of arrays nested `levels` deep."""
    return json.loads("[" * levels + "]" * levels)


# SDK_PACKAGE.md "JSON forms": a file nests at most 32 levels, the top
# object counted. Each file gets an unknown field whose value is the rest.
@pytest.mark.parametrize("name", ["sdk.json", "flags.json", "boot.json"])
@pytest.mark.parametrize("depth", [32, 33])
def test_json_nesting_limit(package, name, depth):
    items = entries(package)
    doc = json.loads(dict((i.filename, d) for i, d in items)[name])
    doc["x"] = nested(depth - 1)
    data = json.dumps(doc).encode()
    items = set_manifest(items, doc) if name == "sdk.json" else replace_file(items, name, data)
    rewrite(package, items)
    status, out = check(package)
    line = f"FAIL: {name}: objects and arrays nest deeper than 32 levels"
    if depth == 32:
        assert line not in out, out
        if name != "boot.json":
            assert status == 0, out
    else:
        assert status == 1 and line in out, out
        assert sum(x.startswith(f"FAIL: {name}") for x in out.splitlines()) == 1, out


def test_deep_json_in_a_string_counts_nothing():
    assert not pkg.json_depth_over(b'{"a": "' + b"[" * 100 + b'\\"' + b"{" * 100 + b'"}')
    assert pkg.json_depth_over(b'{"a\\\\": ' + b"[" * 40 + b"]" * 40 + b"}")


def test_a_fault_of_the_checker_is_one_line(package, monkeypatch):
    def broken(data, fail):
        raise KeyError("made up")
    monkeypatch.setattr(pkg, "check_flags", broken)
    status, out, err = run(package)
    assert status == 1 and err == "", err
    assert out == ("FAIL: flags.json: the checker itself failed while reading it, a fault "
                   "of sdk_check.py and not of the package: KeyError: 'made up'\n"), out


def test_keyboard_interrupt_passes_the_last_guard(package, monkeypatch):
    def stop(data, fail):
        raise KeyboardInterrupt
    monkeypatch.setattr(pkg, "check_flags", stop)
    with pytest.raises(KeyboardInterrupt):
        run(package)


# No check scans a list once per item of the archive. Each test feeds one
# kind of site 50,000 items, made in memory, and must end within 2 seconds.
N = 50000


def timed(f):
    import time
    start = time.monotonic()
    f()
    took = time.monotonic() - start
    assert took < 2, f"took {took:.1f} s"


def test_names_that_come_twice_cost_one_pass():
    """built_from, requires, spdx identifiers and JSON keys."""
    lines = []
    doc = {"format": 1, "name": "pipos", "version": "1.4.0", "abi": "1.4",
           "built_from": [{"repo": f"r{i}", "commit": "1" * 40} for i in range(N)] * 2,
           "requires": [{"name": f"p{i}", "abi": "1.0"} for i in range(N)] * 2,
           "licences": [{"paths": [""], "spdx": " AND ".join(f"L{i}" for i in range(N)) * 2}],
           "files": []}
    keys = b"{" + b",".join(b'"k%d": 1, "k%d": 1' % (i, i) for i in range(N)) + b"}"
    timed(lambda: (pkg.check_manifest(doc, lines.append),
                   pkg.load_json(keys, "sdk.json", lines.append)))
    assert sum("built_from names" in x for x in lines) == N
    assert sum("requires names" in x for x in lines) == N
    assert sum("comes twice in one object" in x for x in lines) == N


def test_licence_prefixes_against_files_cost_one_walk():
    lines = []
    paths = [f"d{i}/f.c" for i in range(N)]
    lic = [{"paths": [f"d{i}" for i in range(N)] + ["none"], "spdx": "MIT"}]
    timed(lambda: pkg.check_licences(lic, paths + ["LICENSES/MIT.txt"], None, lines.append))
    assert lines == ["sdk.json: licences: the prefix 'none' covers no path of files",
                     "sdk.json: licences: no prefix covers LICENSES/MIT.txt"]


def test_paths_cost_one_walk_of_their_components():
    """The case rule, a file that is a folder of another entry, and one path
    of 50,000 components."""
    paths = {f"a/b{i}": 1 for i in range(N)}
    paths.update({f"A/c{i}": 1 for i in range(N)})
    deep = "/".join(["a"] * N)
    lines = []
    timed(lambda: lines.extend(pkg.case_twins(paths)))
    assert len(lines) == N
    timed(lambda: lines.extend(pkg.case_twins({deep: 1, deep.upper(): 1})))
    assert len(lines) == N + 1


def test_archive_entries_cost_one_pass(tmp_path):
    """The entry names against files of sdk.json, and a file that is the
    folder of another entry."""
    path = tmp_path / "pipos-1.4.0.zip"
    doc = {"files": [{"path": f"f{i:05}", "size": 0,
                      "sha256": hashlib.sha256(b"").hexdigest()} for i in range(N)]}
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zip_info("sdk.json"), json.dumps(doc))
        for i in range(N):
            z.writestr(zip_info(f"f{i:05}"), b"")
        z.writestr(zip_info("f00000/x"), b"")
    status, out = [], []
    timed(lambda: status.append(check(path)))
    out = status[0][1]
    assert "FAIL: f00000/x: f00000 is a file of the archive" in out, out
