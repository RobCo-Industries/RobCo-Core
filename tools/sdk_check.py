#!/usr/bin/env python3
"""Checks an SDK package archive against docs/spec/SDK_PACKAGE.md.

    sdk_check.py ZIP [--kind KIND] [--forbid TEXT]... [--user NAME]...
        [--skip-short]

It applies the rules of every package, then the rules of the package's
kind: pipos or templates, chosen by the name in sdk.json or forced with
--kind. It searches every file, sdk.json included, for each --forbid text,
such as the build folder or the host name, and for each --user name in the
forms a tool writes it: /home/NAME, /Users/NAME, \\Users\\NAME and NAME@.
It refuses a text under 4 characters, unless --skip-short is given: then it
says in one line that it does not search for that text and goes on. A host
or user name such as pi is fine and too short to search for. It prints one
FAIL line per broken rule, an unreadable entry included, and exits 1 when
there is one.

A repository that pins RobCo-Core runs it as
external/robco-core/tools/sdk_check.py, or imports it and calls
main([ZIP, ...]). Pip-OS tools/sdk_package.py builds the pipos package.

Stdlib only.
"""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import zipfile
import zlib

MANIFEST = "sdk.json"
FORMATS = {"rimg": 1, "flags": 1, "boot": 1, "runner": 1}
FIRMWARE_FILES = ("bootcode.bin", "start.elf", "fixup.dat")
FIRMWARE_REPO = "raspberrypi/firmware"
# SDK_PACKAGE.md "Layout of pipos": every file but sdk.json and the headers.
LAYOUT = (
    "LICENSES/LicenseRef-FatFs.txt",
    "LICENSES/LicenseRef-Fixedsys-Excelsior.txt",
    "LICENSES/MIT.txt",
    "boot.json",
    "boot/PIPOS.CFG",
    "boot/PIPOS.IMG",
    "boot/RUNNER.ROM",
    "boot/config.txt",
    "boot/fwstub.bin",
    "boot/pipos.elf",
    "docs/API.md",
    "flags.json",
    "lib/crt0.S",
    "lib/holotape.ld",
    "lib/libpip.a",
    "lib/rom.ld",
)
HEADERS = ("abi.h", "crc32.h", "crt0.h", "heap.h", "ini.h", "pip.h",
           "printf.h", "selftest.h", "string.h", "syscall.h")
HEADER_RE = re.compile(r"include/pipos/[^/]+\.h")

# A forbidden text shorter than this would match by chance, so check refuses it.
FORBID_MIN = 4
# The forms a tool writes a user name in: a home folder on Linux, macOS and
# Windows, and user@host. The bare name is not searched: a common word such
# as runner is also a name of the package's own content.
USER_FORMS = ("/home/{}", "/Users/{}", "\\Users\\{}", "{}@")
# What ZipFile.read raises on an entry it cannot read: an unknown method,
# a bad CRC, encryption, a cut or corrupt stream.
READ_ERRORS = (zipfile.BadZipFile, NotImplementedError, RuntimeError, zlib.error,
               EOFError, OSError, ValueError)

# The bit of a zip entry that marks its name as UTF-8.
UTF8_FLAG = 0x800
# The file RobCo Studio adds to an installed package folder.
RECORD = ".robco-archive"
# The largest sdk.json RobCo Studio reads, 4 MiB.
MANIFEST_MAX = 4 << 20

HEX40 = re.compile(r"[0-9a-f]{40}")
PACKAGE_NAME_RE = re.compile(r"[a-z][a-z0-9-]{0,31}")
REPO_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
# SDK_PACKAGE.md "URLs and paths in an index": https:// and one or more
# characters from U+0021 to U+007E.
HTTPS_RE = re.compile(r"https://[\x21-\x7e]+")
# The seven format names of SDK_PACKAGE.md "sdk.json".
KNOWN_FORMATS = ("rimg", "flags", "boot", "runner", "templates", "project", "scenario")
INT_MAX = (1 << 64) - 1
HEX64 = re.compile(r"[0-9a-f]{64}")
PART = r"(0|[1-9][0-9]{0,4})"
VERSION_RE = re.compile(rf"{PART}\.{PART}\.{PART}")


class Error(Exception):
    """A refusal of check, with its message."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def part_ok(s):
    return int(s) <= 65535


# JSON types as SDK_PACKAGE.md names them. In Python a JSON true is an int to
# isinstance and 1.0 == 1, so an integer is an int that is not a bool.
def is_int(v):
    """SDK_PACKAGE.md "JSON forms": digits only, from 0 to 2^64 - 1."""
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= INT_MAX


class SignedNumber:
    """A JSON number written with a sign, such as -1 or -0: no integer."""

    def __init__(self, text):
        self.text = text


def parse_int(text):
    return SignedNumber(text) if text.startswith("-") else int(text)


def no_constant(text):
    raise ValueError(f"{text} is not JSON")


def load_json(data, where, fail):
    """The JSON value of a file, or None after a failure line. It refuses a
    key that comes twice in one object, by SDK_PACKAGE.md "JSON forms"."""
    twice = []

    def pairs(items):
        out = {}
        for k, v in items:
            if k in out and k not in twice:
                twice.append(k)
            out[k] = v
        return out

    try:
        doc = json.loads(data.decode("utf-8"), object_pairs_hook=pairs,
                         parse_int=parse_int, parse_constant=no_constant)
    except (UnicodeDecodeError, ValueError) as e:
        fail(f"{where}: not UTF-8 JSON: {e}")
        return None
    bad = surrogate_in(doc)
    if bad is not None:
        fail(f"{where}: the string {ascii(bad)} holds an unpaired surrogate, "
             "which is not UTF-8")
        return None
    for k in twice:
        fail(f"{where}: the key {k!r} comes twice in one object")
    return doc


def is_str(v):
    return isinstance(v, str)


def surrogate_in(v):
    """The first string in the JSON value v, a key included, that holds an
    unpaired surrogate such as "\\ud800", or None. JSON parsing accepts one,
    and it has no UTF-8 form, so it is not text."""
    if isinstance(v, str):
        try:
            v.encode("utf-8")
        except UnicodeEncodeError:
            return v
        return None
    if isinstance(v, dict):
        v = [x for kv in v.items() for x in kv]
    if isinstance(v, list):
        for x in v:
            found = surrogate_in(x)
            if found is not None:
                return found
    return None


def is_list(v):
    return isinstance(v, list)


def is_dict(v):
    return isinstance(v, dict)



# ---- check -------------------------------------------------------------------------

# SDK_PACKAGE.md "Names that differ only in case": A to Z become a to z,
# and no other character changes.
FOLD = {c: c + 32 for c in range(ord("A"), ord("Z") + 1)}


def fold(s):
    return s.translate(FOLD)


def same_but_case(a, b):
    """True when a and b are equal once A to Z are folded, equal texts included."""
    return fold(a) == fold(b)


def name_problem(name):
    """Why an entry name breaks the name rules, or None."""
    body = name[:-1] if name.endswith("/") else name
    if not body:
        return "is empty"
    if "\\" in body:
        return "uses \\ as a separator"
    if body.startswith("/"):
        return "is absolute"
    if len(body) >= 2 and body[0].isascii() and body[0].isalpha() and body[1] == ":":
        return "starts with a drive letter"
    return plain_path_problem(body)


def plain_path_problem(path):
    """Why a path is not a plain path of SDK_PACKAGE.md "Plain names", or None."""
    if any(c in ("", ".", "..") for c in path.split("/")):
        return "has an empty, . or .. component"
    for part in path.split("/"):
        why = plain_problem(part)
        if why:
            return f"has the part {part!r}, which {why}"
    return None


# SDK_PACKAGE.md "Portable names" and "Plain names".
NOT_PORTABLE = set('<>:"/\\|?*')
SUPERSCRIPTS = ("\u00b9", "\u00b2", "\u00b3")
DEVICES = {"con", "prn", "aux", "nul"} | {
    f"{d}{n}" for d in ("com", "lpt") for n in list("0123456789") + list(SUPERSCRIPTS)}
PLAIN = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-+")


def portable_problem(part):
    """Why one part of a name is not a portable name, or None."""
    if not part:
        return "is empty"
    if any(ord(c) < 0x20 or 0x7f <= ord(c) <= 0x9f for c in part):
        return "holds a control character"
    if any(c in NOT_PORTABLE for c in part):
        return 'holds one of < > : " / \\ | ? *'
    if part.endswith((".", " ")):
        return "ends with a dot or a space"
    if fold(part.split(".", 1)[0].rstrip(" ")) in DEVICES:
        return "is a device name of Windows"
    return None


def plain_problem(part):
    """Why one part of a name is not a plain name, or None."""
    why = portable_problem(part)
    if why:
        return why
    if any(c not in PLAIN for c in part):
        return "holds a character outside the 66 of a plain name"
    return None


def plain_name_ok(v, top=64):
    """A tool version or a firmware tag: a plain name of 1 to `top` characters."""
    return is_str(v) and 1 <= len(v) <= top and plain_problem(v) is None


def entry_kind(info):
    """'file', 'dir', or why the entry is neither."""
    mode = info.external_attr >> 16
    if info.create_system == 3 and stat.S_IFMT(mode):
        if stat.S_ISLNK(mode):
            return "is a symbolic link"
        if stat.S_ISDIR(mode):
            return "dir" if info.filename.endswith("/") else "is a folder whose name lacks /"
        if not stat.S_ISREG(mode):
            return "is not a regular file or a folder"
    if info.filename.endswith("/"):
        return "dir"
    return "file"


# SDK_PACKAGE.md "sdk.json" in table order. A kind adds required fields to
# COMMON_REQUIRED and may forbid others, by "Which package carries which field".
FIELDS = ("format", "name", "version", "abi", "built_from", "formats", "requires",
          "tools", "firmware", "licences", "files")
COMMON_REQUIRED = ("format", "name", "version", "built_from", "formats", "licences", "files")


class Kind:
    """The rules of one package kind, on top of the rules of every package.

    required, forbidden: sdk.json fields. formats: the exact formats object.
    requires_empty: requires, when present, must be empty. built_from:
    the repositories it names, one entry each. licences: a
    function (entries, listed paths) -> a failure text or None. layout: a
    function (listed, data_of, dirs, fail) for the files of the archive. limit:
    a function (path) -> the most bytes the checker reads of it, or None."""

    def __init__(self, name, required, forbidden, formats, requires_empty,
                 built_from, licences, layout, limit):
        self.name, self.required, self.forbidden = name, required, forbidden
        self.formats, self.requires_empty = formats, requires_empty
        self.built_from, self.licences, self.layout = built_from, licences, layout
        self.limit = limit


# SDK_PACKAGE.md "Licences". An identifier is 1 to 64 of these characters.
# The checker cannot hold one to the SPDX list, which it does not carry.
SPDX_ID_RE = re.compile(r"[A-Za-z0-9.+-]{1,64}")
AND = " AND "
# "What a package must never contain": the identifiers of the GPL family,
# by prefix and in any case.
GPL_PREFIXES = ("gpl", "lgpl", "agpl")


def covers(prefix, path):
    """A prefix covers the path itself and every path under it as a folder."""
    return prefix == "" or path == prefix or path.startswith(prefix + "/")


def as_set(lic):
    """A licences list as a set of (prefixes, identifiers), each a set."""
    return {(frozenset(e["paths"]), frozenset(e["spdx"].split(AND))) for e in lic}


def check_licences(lic, paths, kind, fail):
    """SDK_PACKAGE.md "Licences": the form of the list, its prefixes, its
    expressions and their texts, then the list of the kind. `paths` are the
    paths of files, or None when files cannot be read. The check reads what
    sdk.json states. It cannot read the licence of a file's bytes."""
    if not is_list(lic) or not lic or not all(
            is_dict(e) and is_str(e.get("spdx")) and is_list(e.get("paths"))
            and e["paths"] and all(is_str(q) for q in e["paths"]) for e in lic):
        fail("sdk.json: licences is not a list of paths and spdx")
        return
    seen, named = [], []
    for i, e in enumerate(lic):
        for q in e["paths"]:
            why = "ends with /" if q.endswith("/") else plain_path_problem(q) if q else None
            if why:
                fail(f"sdk.json: licences: the prefix {q!r} {why}")
            elif q in seen:
                fail(f"sdk.json: licences: the prefix {q!r} comes twice")
            elif paths is not None and not any(covers(q, p) for p in paths):
                fail(f"sdk.json: licences: the prefix {q!r} covers no path of files")
            seen.append(q)
        ids = e["spdx"].split(AND)
        if not all(SPDX_ID_RE.fullmatch(x) for x in ids):
            fail(f"sdk.json: licences[{i}]: spdx {e['spdx']!r} is not one or more "
                 "identifiers joined by ' AND '")
            continue
        for x in dict.fromkeys(x for x in ids if ids.count(x) > 1):
            fail(f"sdk.json: licences[{i}]: spdx names {x} twice")
        for x in ids:
            if fold(x).startswith(GPL_PREFIXES):
                fail(f"sdk.json: licences[{i}]: {x} is a GPL licence, and no file of a "
                     "package that a tape links is under the GPL")
            if x not in named:
                named.append(x)
    if paths is not None:
        for p in paths:
            if not any(covers(q, p) for q in seen):
                fail(f"sdk.json: licences: no prefix covers {p}")
        for x in named:
            text = f"LICENSES/{x}.txt"
            if text not in paths:
                fail(f"sdk.json: licences: names {x}, and files lists no {text}")
    if kind:
        why = kind.licences(lic)
        if why:
            fail(f"sdk.json: {why}")


# SDK_PACKAGE.md "Licences of pipos", compared as sets.
PIPOS_LICENCES = [
    {"paths": [""], "spdx": "MIT"},
    {"paths": ["boot/PIPOS.IMG", "boot/pipos.elf"],
     "spdx": "MIT AND LicenseRef-FatFs AND LicenseRef-Fixedsys-Excelsior"},
]


def pipos_licences(lic):
    if len(lic) != len(PIPOS_LICENCES) or as_set(lic) != as_set(PIPOS_LICENCES):
        return "licences is not the list of \"Licences of pipos\" in SDK_PACKAGE.md"
    return None


# ---- flags.json and boot.json of the pipos kind -------------------------------------

FLAGS_JSON = "flags.json"
BOOT_JSON = "boot.json"
# SDK_PACKAGE.md "Limits": flags.json and boot.json hold at most 4 MiB each.
FLAGS_MAX = BOOT_MAX = 4 << 20


def pipos_limit(path):
    return FLAGS_MAX if path in (FLAGS_JSON, BOOT_JSON) else None


# SDK_PACKAGE.md "What a tool accepts in flags.json": the closed lists.
FEATURES = (
    "freestanding", "builtin", "no-builtin",
    "function-sections", "data-sections", "common", "no-common", "merge-constants",
    "no-merge-constants", "zero-initialized-in-bss", "no-zero-initialized-in-bss",
    "toplevel-reorder", "no-toplevel-reorder", "ident", "no-ident",
    "omit-frame-pointer", "no-omit-frame-pointer", "short-enums", "no-short-enums",
    "strict-aliasing", "no-strict-aliasing", "wrapv", "signed-char", "unsigned-char",
    "inline", "no-inline", "inline-functions", "no-inline-functions",
    "delete-null-pointer-checks", "no-delete-null-pointer-checks",
    "no-tree-loop-distribute-patterns",
    "exceptions", "no-exceptions", "unwind-tables", "no-unwind-tables",
    "asynchronous-unwind-tables", "no-asynchronous-unwind-tables",
    "stack-protector", "stack-protector-strong", "stack-protector-all", "no-stack-protector",
    "pic", "PIC", "no-pic", "pie", "PIE", "no-pie",
    "visibility=hidden", "visibility=default",
)
LINKER_WORDS = ("--gc-sections", "--no-warn-rwx-segments")
C_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
C_NAME_RE = re.compile(C_NAME)
# The shapes a flag of cflags or ldflags may have, each matched as a whole.
FLAG_SHAPES = [re.compile(r) for r in (
    r"-m[a-z0-9][a-z0-9=+._-]*",
    r"-std=[a-z0-9+:]+",
    r"-O|-O0|-O1|-O2|-O3|-Os|-Og|-Oz|-Ofast",
    r"-g[0-3]?|-ggdb[0-3]?|-gdwarf-[2-5]",
    r"-W[a-z0-9][a-z0-9=+-]*|-w|-pedantic|-pedantic-errors",
    r"-nostdlib|-nostartfiles|-nodefaultlibs|-nostdinc|-nolibc|-static",
    rf"-D{C_NAME}(=[A-Za-z0-9_.+-]*)?",
    rf"-U{C_NAME}",
)]
LIBRARY_RE = re.compile(r"-l[a-z0-9][a-z0-9_+-]*")
DEFINE_RE = re.compile(rf'{C_NAME}=([A-Za-z0-9_.+-]*|"[A-Za-z0-9_.+ -]*")')
LINKER_SCRIPTS = ("holotape", "rom")
CRT0_DEFINES = ("holotape-game", "holotape-utility", "rom")


def flag_ok(flag, field):
    """Whether a flag of cflags, ldflags or system_libs has a shape that
    its field allows."""
    if field == "system_libs":
        return LIBRARY_RE.fullmatch(flag) is not None
    if flag.startswith("-f") and flag[2:] in FEATURES:
        return True
    if any(r.fullmatch(flag) for r in FLAG_SHAPES):
        return True
    if field == "ldflags" and flag.startswith("-Wl,"):
        return all(w in LINKER_WORDS for w in flag[4:].split(","))
    return False


def package_path_problem(path):
    """Why a value is not a package path, or None: a plain path in which no
    component starts with -."""
    why = plain_path_problem(path) if path else "is empty"
    if why:
        return why
    if any(c.startswith("-") for c in path.split("/")):
        return "has a component that starts with -"
    return None


def check_flags(data, fail):
    """SDK_PACKAGE.md "flags.json" and "What a tool accepts in flags.json",
    each field in the order of its table. A field the spec does not define
    is ignored, as a tool ignores it."""
    doc = load_json(data, FLAGS_JSON, fail)
    if doc is None:
        return
    if not is_dict(doc):
        fail("flags.json: the top value is not an object")
        return
    if not is_int(doc.get("format")) or doc["format"] != 1:
        fail("flags.json: format is not 1")
        return

    def strings(field):
        v = doc.get(field)
        if field not in doc:
            fail(f"flags.json: {field} is missing")
        elif not is_list(v) or not all(is_str(x) for x in v):
            fail(f"flags.json: {field} is not an array of strings")
        else:
            return v
        return None

    def mapping(field, keys):
        v = doc.get(field)
        if field not in doc:
            fail(f"flags.json: {field} is missing")
            return None
        if not is_dict(v):
            fail(f"flags.json: {field} is not an object")
            return None
        for k in keys:
            if k not in v:
                fail(f"flags.json: {field}.{k} is missing")
        for k in v:
            if k not in keys:
                fail(f"flags.json: {field}.{k} is not a key format 1 defines")
        return v

    def path_value(where, value):
        if not is_str(value):
            fail(f"flags.json: {where} is not a string")
            return
        why = package_path_problem(value)
        if why:
            fail(f"flags.json: {where}: {value!r} is not a package path: it {why}")

    for field in ("cflags", "include_dirs", "ldflags", "linker_scripts", "crt0",
                  "crt0_defines", "libs", "system_libs", "abi_define"):
        if field in ("cflags", "ldflags", "system_libs"):
            for flag in strings(field) or ():
                if not flag_ok(flag, field):
                    fail(f"flags.json: {field}: {flag!r} has no shape that {field} allows")
        elif field in ("include_dirs", "libs"):
            for i, value in enumerate(strings(field) or ()):
                path_value(f"{field}[{i}]", value)
        elif field == "linker_scripts":
            for k, value in (mapping(field, LINKER_SCRIPTS) or {}).items():
                path_value(f"{field}.{k}", value)
        elif field == "crt0":
            if field not in doc:
                fail("flags.json: crt0 is missing")
            else:
                path_value(field, doc[field])
        elif field == "crt0_defines":
            for k, value in (mapping(field, CRT0_DEFINES) or {}).items():
                if not is_list(value) or not all(is_str(x) for x in value):
                    fail(f"flags.json: {field}.{k} is not an array of strings")
                    continue
                for d in value:
                    if not DEFINE_RE.fullmatch(d):
                        fail(f"flags.json: {field}.{k}: {d!r} is not NAME=VALUE in the "
                             "closed form")
        elif field == "abi_define":
            v = doc.get(field)
            if field not in doc:
                fail("flags.json: abi_define is missing")
            elif not is_str(v) or not C_NAME_RE.fullmatch(v):
                fail("flags.json: abi_define is not a C name")


# TESTING.md "boot.json": the three placeholders a reader fills.
PLACEHOLDERS = ("{stub}", "{image}", "{sd}")


def placeholder_problem(text, sd_allowed):
    """Why a string of an argument list breaks the placeholder rules, or None."""
    at = text.find("{")
    while at >= 0:
        ph = next((p for p in PLACEHOLDERS if text.startswith(p, at)), None)
        if ph is None:
            return "holds a { that starts no placeholder of {stub}, {image} and {sd}"
        if ph == "{sd}" and not sd_allowed:
            return "uses {sd} outside sd"
        at = text.find("{", at + len(ph))
    return None


def check_boot(data, fail):
    """TESTING.md "boot.json": the fields of its tables and the rules a
    reader follows, and the one rule of the writer that the file shows:
    {sd} only in sd. A field the spec does not define is ignored."""
    doc = load_json(data, BOOT_JSON, fail)
    if doc is None:
        return
    if not is_dict(doc):
        fail("boot.json: the top value is not an object")
        return
    if not is_int(doc.get("format")) or doc["format"] != 1:
        fail("boot.json: format is not 1")
        return

    def args(where, v, sd_allowed):
        if not is_list(v) or not all(is_str(x) for x in v):
            fail(f"boot.json: {where} is not an array of strings")
            return
        for x in v:
            why = placeholder_problem(x, sd_allowed)
            if why:
                fail(f"boot.json: {where}: {x!r} {why}")

    for field in ("common", "sd"):
        if field not in doc:
            fail(f"boot.json: {field} is missing")
        else:
            args(field, doc[field], field == "sd")
    boards = doc.get("boards")
    if "boards" not in doc:
        fail("boot.json: boards is missing")
        return
    if not is_dict(boards):
        fail("boot.json: boards is not an object")
        return
    for b, e in boards.items():
        where = f"boot.json: boards.{b}"
        if not is_dict(e):
            fail(f"{where} is not an object")
            continue
        for k in ("qemu", "machine", "default_mode"):
            if k not in e:
                fail(f"{where}.{k} is missing")
            elif not is_str(e[k]):
                fail(f"{where}.{k} is not a string")
            elif k != "default_mode" and "{" in e[k]:
                fail(f"{where}.{k} holds a {{, and a reader fills nothing in it")
        modes = e.get("modes")
        if "modes" not in e:
            fail(f"{where}.modes is missing")
            continue
        if not is_dict(modes):
            fail(f"{where}.modes is not an object")
            continue
        for m, v in modes.items():
            args(f"boards.{b}.modes.{m}", v, False)
        if is_str(e.get("default_mode")) and e["default_mode"] not in modes:
            fail(f"{where}.default_mode {e['default_mode']!r} names no mode of the board")


def pipos_layout(listed, data_of, dirs, fail):
    """SDK_PACKAGE.md "Layout of pipos", then flags.json and boot.json. The
    layout states files only, so folder entries are left to the archive
    rules."""
    if FLAGS_JSON in data_of:
        check_flags(data_of[FLAGS_JSON], fail)
    if BOOT_JSON in data_of:
        check_boot(data_of[BOOT_JSON], fail)
    want = set(LAYOUT) | {f"include/pipos/{h}" for h in HEADERS}
    for p in sorted(want - set(listed)):
        fail(f"{p}: the pipos layout needs it and sdk.json does not list it")
    for p in sorted(set(listed) - want):
        if p == "include/pipos/pipos.h":
            fail(f"{p}: the pipos layout has no file of this name")
        elif not HEADER_RE.fullmatch(p):
            fail(f"{p}: not a file of the pipos layout")


def check_formats(formats, kind, fail):
    """SDK_PACKAGE.md "sdk.json", formats: exactly the names of the kind,
    each 1 for this spec."""
    if not is_dict(formats):
        fail("sdk.json: formats is not an object")
        return
    for k, v in formats.items():
        if not is_int(v) or v < 1:
            fail(f"sdk.json: formats is not right: {k} is not an integer from 1")
        elif k in KNOWN_FORMATS and v != 1:
            fail(f"sdk.json: formats is not right: {k} is {v}, and this checker knows 1")
        if k not in KNOWN_FORMATS:
            fail(f"sdk.json: formats is not right: {k!r} is not a format this checker knows")
        elif kind and k not in kind.formats:
            fail(f"sdk.json: formats is not right: {k} is a format a {kind.name} "
                 "package does not carry")
    if kind:
        for k in kind.formats:
            if k not in formats:
                fail(f"sdk.json: formats is not right: {k} is missing, and a {kind.name} "
                     "package carries it")


def check_requires(req, name, kind, fail):
    """SDK_PACKAGE.md "sdk.json", requires: package names and ABIs, never
    the package itself, no name twice. A templates package has none."""
    if not is_list(req):
        fail("sdk.json: requires is not an array")
        return
    if kind and kind.requires_empty and req:
        fail("sdk.json: requires is not empty")
        return
    seen = []
    for i, e in enumerate(req):
        if not is_dict(e) or not is_str(e.get("name")) \
                or not PACKAGE_NAME_RE.fullmatch(e["name"]) or not abi_ok(e.get("abi")):
            fail(f"sdk.json: requires[{i}] is not a package name and an abi MAJOR.MINOR")
            continue
        if e["name"] == name:
            fail(f"sdk.json: requires names {name}, the package itself")
        elif e["name"] in seen:
            fail(f"sdk.json: requires names {e['name']} twice")
        seen.append(e["name"])


def abi_ok(v):
    """MAJOR.MINOR, each from 0 to 65535 with no leading zero."""
    return is_str(v) and re.fullmatch(rf"{PART}\.{PART}", v) is not None \
        and all(part_ok(p) for p in v.split("."))


def check_manifest(doc, fail, forced=None):
    """The fields of sdk.json: those of every package, then those of its kind.
    The kind is `forced`, or the one named by name. Returns (files, kind),
    each None when it cannot be read."""
    if not is_dict(doc):
        fail("sdk.json: the top value is not an object")
        return None, None
    key = forced or (doc.get("name") if is_str(doc.get("name")) else None)
    kind = KINDS.get(key)
    required = COMMON_REQUIRED + (kind.required if kind else ())
    for k in FIELDS:
        if k in required and k not in doc:
            fail(f"sdk.json: {k} is missing")
    if kind:
        for k in FIELDS:
            if k in kind.forbidden and k in doc:
                fail(f"sdk.json: {k} must be absent in a {kind.name} package")
    if not is_int(doc.get("format")) or doc["format"] != 1:
        fail("sdk.json: format is not 1")
    if kind is None:
        fail(f"sdk.json: name is not {' or '.join(KINDS)}, the kinds this checker knows")
    elif not is_str(doc.get("name")) or doc["name"] != kind.name:
        fail(f"sdk.json: name is not {kind.name}")
    version = doc.get("version")
    if not is_str(version) or not VERSION_RE.fullmatch(version) \
            or not all(part_ok(p) for p in version.split(".")):
        fail("sdk.json: version is not X.Y.Z with no leading zero")
    elif kind and "abi" in kind.required and (
            not is_str(doc.get("abi")) or doc["abi"] != ".".join(version.split(".")[:2])):
        fail("sdk.json: abi is not the first two parts of version")
    bf = doc.get("built_from")
    if not is_list(bf) or not bf or not all(
            is_dict(e) and is_str(e.get("repo")) and REPO_RE.fullmatch(e["repo"])
            and is_str(e.get("commit")) and HEX40.fullmatch(e["commit"]) for e in bf):
        fail("sdk.json: built_from is not a list of repo and 40-digit commit")
    else:
        repos = [e["repo"] for e in bf]
        for r in dict.fromkeys(r for r in repos if repos.count(r) > 1):
            fail(f"sdk.json: built_from names {r} twice")
        if kind and sorted(set(repos)) != sorted(kind.built_from):
            fail(f"sdk.json: built_from is not {' and '.join(kind.built_from)}, "
                 "one entry each with its commit")
    check_formats(doc.get("formats"), kind, fail)
    if "requires" in doc:
        check_requires(doc["requires"], doc.get("name"), kind, fail)
    if kind and "tools" in kind.required:
        tools = doc.get("tools")
        if not is_list(tools) or [t.get("name") if is_dict(t) else None
                                  for t in tools] != ["gcc", "qemu"] or not all(
                plain_name_ok(t.get("version")) for t in tools):
            fail("sdk.json: tools is not gcc then qemu, each with a version")
    if kind and "firmware" in kind.required:
        fw = doc.get("firmware")
        if not is_dict(fw) or not is_str(fw.get("repo")) or fw["repo"] != FIRMWARE_REPO \
                or not plain_name_ok(fw.get("tag")) or not is_str(fw.get("base_url")) \
                or not HTTPS_RE.fullmatch(fw["base_url"]) or fw["base_url"].endswith("/") \
                or not is_str(fw.get("commit")) or not HEX40.fullmatch(fw["commit"]) \
                or not is_list(fw.get("files")) \
                or sorted(f.get("name") if is_dict(f) and is_str(f.get("name")) else ""
                          for f in fw["files"]) != sorted(FIRMWARE_FILES) \
                or not all(is_str(f.get("sha256")) and HEX64.fullmatch(f["sha256"])
                           for f in fw["files"]):
            fail("sdk.json: firmware is not the pins of bootcode.bin, start.elf and fixup.dat")
    files = doc.get("files")
    paths = [e["path"] for e in files if is_dict(e) and is_str(e.get("path"))] \
        if is_list(files) else None
    check_licences(doc.get("licences"), paths, kind, fail)
    if not is_list(files):
        fail("sdk.json: files is not an array")
        return None, kind
    out, prev = {}, None
    for i, e in enumerate(files):
        if not is_dict(e) or not is_str(e.get("path")) \
                or not is_int(e.get("size")) \
                or e["size"] < 0 or not is_str(e.get("sha256")) \
                or not HEX64.fullmatch(e["sha256"]):
            fail(f"sdk.json: files[{i}] is not a path, a size and a lower case SHA-256")
            continue
        p = e["path"]
        why = name_problem(p) if not p.endswith("/") else "ends with /"
        if why:
            fail(f"sdk.json: files: {p!r}: the path {why}")
        twin = next((q for q in out if q != p and same_but_case(q, p)), None)
        if twin is not None:
            fail(f"sdk.json: files: {p} differs only in case from {twin}")
        if prev is not None and prev.encode("utf-8") >= p.encode("utf-8"):
            fail(f"sdk.json: files: {p} is not after {prev} in byte order")
        prev = p
        if same_but_case(p, MANIFEST):
            fail(f"sdk.json: files lists {p}, the manifest")
        out[p] = e
    return out, kind


# ---- the templates kind ------------------------------------------------------------

# SDK_PACKAGE.md "The templates package" and "Layout of templates".
TEMPLATES_INDEX = "templates.json"
TEMPLATES_LICENCE = "LICENSES/MIT.txt"
TEMPLATES_FORMATS = {"templates": 1, "project": 1, "scenario": 1}
TEMPLATE_ID_RE = re.compile(r"[a-z][a-z0-9-]{0,31}")
TOKEN_RE = re.compile(rb"@[A-Z_]+@")
# "The holotape-c template": its entry in templates.json and the two files
# the spec gives byte for byte.
HOLOTAPE_C = {
    "id": "holotape-c",
    "title": "Holotape in C",
    "description": "A holotape in C that draws one screen and waits for SELECT.",
    "kind": "holotape",
    "files": [
        {"path": "icon.pbm", "substitute": False},
        {"path": "robco.toml", "substitute": True},
        {"path": "src/main.c", "substitute": False},
        {"path": "tests/golden/start/ready.png", "substitute": False},
        {"path": "tests/start.toml", "substitute": False},
    ],
}
HOLOTAPE_C_BYTES = {
    "robco.toml": b'format = 1\n\n[project]\nname = "@NAME@"\ntitle = "@NAME@"\n'
                  b'version = "0.1.0"\nkind = "holotape"\nsubtype = "utility"\n'
                  b'icon = "icon.pbm"\n\n[target]\nplatform = "pipos"\nabi = "1.4"\n\n'
                  b'[build]\nbackend = "robco"\nsources = ["src/*.c"]\n',
    "tests/start.toml": b'format = 1\n\n[[step]]\nexpect = "tape: ready"\n\n[[step]]\n'
                        b'screen = "ready"\n\n[[step]]\ntap = "select"\n\n[[step]]\nexit = 0\n',
}


def templates_licences(lic):
    """SDK_PACKAGE.md "The templates package": MIT in every entry."""
    if any(e["spdx"] != "MIT" for e in lic):
        return "licences is not MIT for every path of a templates package"
    return None


def template_path_problem(path):
    """Why a template file path breaks the path rules of templates.json, or None."""
    if "\\" in path:
        return "uses \\ as a separator"
    if path.startswith("/"):
        return "is absolute"
    if len(path) >= 2 and path[0].isascii() and path[0].isalpha() and path[1] == ":":
        return "starts with a drive letter"
    why = plain_path_problem(path)
    if why:
        return why
    if TOKEN_RE.search(path.encode("utf-8", "replace")):
        return "holds a token"
    return None


def ascii_len_ok(v, top):
    return is_str(v) and v.isascii() and 1 <= len(v) <= top


def check_template(i, t, fail):
    """One entry of templates.json. Returns its files as {path: substitute},
    or None when the entry cannot be used."""
    where = f"templates.json: templates[{i}]"
    if not is_dict(t):
        fail(f"{where} is not an object")
        return None
    for k in t:
        if k not in ("id", "title", "description", "kind", "files"):
            fail(f"{where}: field {k!r} is not one the spec defines")
    tid = t.get("id")
    if not is_str(tid) or not TEMPLATE_ID_RE.fullmatch(tid):
        fail(f"{where}: id is not 1 to 32 of a-z, 0-9 and -, starting with a letter")
        return None
    where = f"templates.json: {tid}"
    if not ascii_len_ok(t.get("title"), 64):
        fail(f"{where}: title is not ASCII of 1 to 64 bytes")
    if not ascii_len_ok(t.get("description"), 200):
        fail(f"{where}: description is not ASCII of 1 to 200 bytes")
    if t.get("kind") != "holotape":
        fail(f"{where}: kind is not holotape")
    files = t.get("files")
    if not is_list(files):
        fail(f"{where}: files is not an array")
        return None
    out, prev = {}, None
    for j, f in enumerate(files):
        if not is_dict(f) or not is_str(f.get("path")) \
                or not isinstance(f.get("substitute"), bool):
            fail(f"{where}: files[{j}] is not a path and a boolean substitute")
            continue
        for k in f:
            if k not in ("path", "substitute"):
                fail(f"{where}: files[{j}]: field {k!r} is not one the spec defines")
        p = f["path"]
        why = template_path_problem(p)
        if why:
            fail(f"{where}: files: {p!r}: the path {why}")
        twin = next((q for q in out if q != p and same_but_case(q, p)), None)
        if twin is not None:
            fail(f"{where}: files: {p} differs only in case from {twin}")
        if prev is not None and prev.encode("utf-8") >= p.encode("utf-8"):
            fail(f"{where}: files: {p} is not after {prev} in byte order")
        prev = p
        out[p] = f["substitute"]
    if tid == HOLOTAPE_C["id"] and t != HOLOTAPE_C:
        fail(f"{where}: the entry is not the one SDK_PACKAGE.md gives for holotape-c")
    return out


def check_templates_index(data, fail):
    """templates.json. Returns {id: {path: substitute}} of the usable
    templates, or None when the file cannot be read."""
    doc = load_json(data, TEMPLATES_INDEX, fail)
    if doc is None:
        return None
    if not is_dict(doc):
        fail("templates.json: the top value is not an object")
        return None
    for k in doc:
        if k not in ("format", "templates"):
            fail(f"templates.json: field {k!r} is not one the spec defines")
    if not is_int(doc.get("format")) or doc["format"] != 1:
        fail("templates.json: format is not 1")
    ts = doc.get("templates")
    if not is_list(ts) or not ts:
        fail("templates.json: templates is not an array of one or more templates")
        return None
    out, prev = {}, None
    for i, t in enumerate(ts):
        files = check_template(i, t, fail)
        tid = t.get("id") if is_dict(t) else None
        if not is_str(tid):
            continue
        if prev is not None and prev.encode("utf-8") >= tid.encode("utf-8"):
            fail(f"templates.json: {tid} is not after {prev} in byte order of id")
        prev = tid
        if files is not None and tid not in out:
            out[tid] = files
    return out


def templates_layout(listed, data_of, dirs, fail):
    """SDK_PACKAGE.md "Layout of templates", "templates.json", "Tokens" and
    "The holotape-c template"."""
    for p in (TEMPLATES_LICENCE, TEMPLATES_INDEX):
        if p not in listed:
            fail(f"{p}: the templates layout needs it and sdk.json does not list it")
    ids = None
    if TEMPLATES_INDEX in data_of:
        ids = check_templates_index(data_of[TEMPLATES_INDEX], fail)
    for p in sorted(listed, key=lambda q: q.encode("utf-8")):
        if p in (TEMPLATES_LICENCE, TEMPLATES_INDEX):
            continue
        top, slash, rest = p.partition("/")
        if not slash or not TEMPLATE_ID_RE.fullmatch(top) \
                or (ids is not None and top not in ids):
            fail(f"{p}: not a file of the templates layout")
        elif ids is not None and top in ids and rest not in ids[top]:
            fail(f"{p}: under {top}/ and not listed in its files in templates.json")
    # "The archive holds nothing else": a folder entry is allowed only as a
    # folder of an allowed file or as the <id>/ of a listed template.
    allowed = set(ids or ())
    for p in [TEMPLATES_LICENCE] + [f"{t}/{q}" for t, fs in (ids or {}).items() for q in fs]:
        parts = p.split("/")
        allowed.update("/".join(parts[:i]) for i in range(1, len(parts)))
    for d in sorted(dirs, key=lambda q: q.encode("utf-8")):
        if d not in allowed:
            fail(f"{d}/: a folder outside the templates layout")
    if ids is None:
        return
    for tid, files in ids.items():
        for path, substitute in files.items():
            full = f"{tid}/{path}"
            if full not in listed:
                fail(f"templates.json: {full}: listed and the package does not hold it")
                continue
            data = data_of.get(full)
            if data is None:
                continue
            if substitute:
                for tok in dict.fromkeys(TOKEN_RE.findall(data)):
                    if tok != b"@NAME@":
                        fail(f"{full}: holds the token {tok.decode()}, and only @NAME@ "
                             "is replaced")
            if tid == HOLOTAPE_C["id"] and path in HOLOTAPE_C_BYTES \
                    and data != HOLOTAPE_C_BYTES[path]:
                fail(f"{full}: not the file SDK_PACKAGE.md gives byte for byte")


KINDS = {
    "pipos": Kind("pipos", required=("abi", "tools", "firmware"), forbidden=(),
                  formats=FORMATS, requires_empty=False, built_from=("Pip-OS", "RobCo-Core"),
                  licences=pipos_licences, layout=pipos_layout, limit=pipos_limit),
    "templates": Kind("templates", required=(), forbidden=("abi", "tools", "firmware"),
                      formats=TEMPLATES_FORMATS, requires_empty=True,
                      built_from=("RobCo-Reel",), licences=templates_licences,
                      layout=templates_layout, limit=lambda path: None),
}


def check_file_name(path, doc, fail):
    """SDK_PACKAGE.md "The archive": the file is named <name>-<version>.zip,
    with the name and the version of its sdk.json."""
    if not is_dict(doc):
        return
    name, version = doc.get("name"), doc.get("version")
    want = f"{name}-{version}.zip" if is_str(name) and is_str(version) else None
    got = os.path.basename(path)
    if got != want:
        fail(f"{got}: the file name is not <name>-<version>.zip of its sdk.json"
             + (f", {want}" if want else ""))


def forbidden_texts(args):
    """The texts the search looks for: each --forbid, and each --user in the
    forms of USER_FORMS. A text shorter than FORBID_MIN raises Error, or with
    --skip-short is left out with one line that says so."""
    texts = list(args.forbid)
    for user in args.user:
        texts += [form.format(user) for form in USER_FORMS]
    long_enough = []
    for t in texts:
        if len(t) >= FORBID_MIN:
            long_enough.append(t)
        elif args.skip_short:
            print(f"note: not searching for {t!r}: shorter than {FORBID_MIN} characters, "
                  "it would match by chance")
        else:
            raise Error(f"forbidden text {t!r} is shorter than {FORBID_MIN} characters, "
                        "so the search would not mean anything")
    texts = long_enough
    # The same text twice, such as --forbid $HOME and the home folder of
    # --user, would report each hit twice.
    return list(dict.fromkeys(texts))


# A hit is shown with the printable run of bytes around it, at most this
# many bytes on each side, so a log names the whole path that got in.
RUN_SIDE = 80


def printable_run(data, at, length):
    """The run of printable ASCII bytes that holds data[at:at + length],
    cut to RUN_SIDE bytes on each side, as text. A cut end gets '...'."""
    start = at
    while start > 0 and at - start < RUN_SIDE and 0x20 <= data[start - 1] < 0x7f:
        start -= 1
    end = at + length
    while end < len(data) and end - at - length < RUN_SIDE and 0x20 <= data[end] < 0x7f:
        end += 1
    text = data[start:end].decode("utf-8", "replace")
    if start > 0 and 0x20 <= data[start - 1] < 0x7f:
        text = "..." + text
    if end < len(data) and 0x20 <= data[end] < 0x7f:
        text += "..."
    return text


def check(args):
    forbid = forbidden_texts(args)
    problems = []
    fail = problems.append
    try:
        z = zipfile.ZipFile(args.zip)
    except UnicodeDecodeError as e:
        print(f"FAIL: {args.zip}: an entry marked UTF-8 has a name that is not UTF-8, "
              f"and a name must be ASCII: {e}")
        return 1
    except (OSError, zipfile.BadZipFile) as e:
        print(f"FAIL: {args.zip}: not a zip archive: {e}")
        return 1
    with z:
        # SDK_PACKAGE.md "The archive": the bytes of a name are ASCII,
        # whatever the entry's flags say. A name with any other byte is
        # refused, and shown as UTF-8 where it can be read so.
        entries = []
        for info in z.infolist():
            n = info.filename
            raw = n.encode("utf-8" if info.flag_bits & UTF8_FLAG else "cp437")
            if not raw.isascii():
                n = raw.decode("utf-8", "backslashreplace")
                fail(f"{n!r}: the name holds a byte outside ASCII")
            entries.append((info, n))
        names, seen = [], {}
        for info, n in entries:
            why = name_problem(n)
            if why:
                fail(f"{n!r}: the name {why}")
            if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                fail(f"{n}: compression {info.compress_type} is not stored or deflate")
            kind = entry_kind(info)
            if kind not in ("file", "dir"):
                fail(f"{n}: the entry {kind}")
            key = n.rstrip("/")
            for other in seen:
                if other == key:
                    fail(f"{n}: the name comes twice")
                elif same_but_case(other, key):
                    fail(f"{n}: differs only in case from {seen[other]}")
            seen[key] = n
            # The spec does not state this yet: RobCo Studio writes RECORD
            # into the installed folder, so it refuses an entry of that name.
            if same_but_case(key, RECORD):
                fail(f"{n}: an entry named {RECORD} would clash with the install record")
            if kind == "file":
                names.append(n)
            base = key.rsplit("/", 1)[-1]
            if fold(base) in FIRMWARE_FILES:
                fail(f"{n}: a Pi firmware file is never part of a package")
        # A file cannot also be the folder of another entry.
        files_of = {k for k in seen if not seen[k].endswith("/") and seen[k] in names}
        for key in seen:
            parts = key.split("/")
            for i in range(1, len(parts)):
                parent = "/".join(parts[:i])
                if any(same_but_case(f, parent) for f in files_of):
                    fail(f"{seen[key]}: {parent} is a file of the archive")
                    break
        # Each file entry is read once, and never past a bound that comes
        # from a checked value: the limit of sdk.json, then the size that
        # files states, then any lower limit of the kind. A file that is not
        # listed has no bound, so it is not read. One that cannot be read is
        # a failure with its name, and its bytes are neither hashed nor
        # searched.
        info_of = {}
        for info, n in entries:
            if n in names and n not in info_of:
                info_of[n] = info
        data_of = {}

        def read(n, limit):
            """At most limit + 1 bytes of entry n, or None after a failure."""
            try:
                with z.open(info_of[n]) as f:
                    data_of[n] = f.read(limit + 1)
            except READ_ERRORS as e:
                fail(f"{n}: cannot be read: {type(e).__name__}: {e}")

        listed, kind = None, None
        if MANIFEST not in names:
            fail("sdk.json: not at the archive root")
        elif info_of[MANIFEST].file_size > MANIFEST_MAX:
            fail(f"sdk.json: states {info_of[MANIFEST].file_size} bytes, over the limit of "
                 f"{MANIFEST_MAX} bytes")
        else:
            read(MANIFEST, MANIFEST_MAX)
            if MANIFEST in data_of:
                doc = load_json(data_of[MANIFEST], MANIFEST, fail)
                if doc is not None:
                    listed, kind = check_manifest(doc, fail, args.kind)
                    check_file_name(args.zip, doc, fail)
        if listed is not None:
            for n in names:
                if n == MANIFEST:
                    continue
                if n not in listed:
                    fail(f"{n}: in the archive and not listed in sdk.json files")
                    continue
                size = listed[n]["size"]
                top = kind.limit(n) if kind else None
                if top is not None and size > top:
                    fail(f"{n}: sdk.json says {size} bytes, over the limit of {top} bytes, "
                         "so it is not read")
                    continue
                read(n, size)
                if n not in data_of:
                    continue
                data = data_of[n]
                if len(data) > size:
                    fail(f"{n}: holds more than the {size} bytes sdk.json says")
                    del data_of[n]
                    continue
                if len(data) != size:
                    fail(f"{n}: size {len(data)}, sdk.json says {size}")
                if sha256(data) != listed[n]["sha256"]:
                    fail(f"{n}: SHA-256 {sha256(data)}, sdk.json says {listed[n]['sha256']}")
            for p in listed:
                if p not in names:
                    fail(f"{p}: listed in sdk.json files and not in the archive")
            if kind is not None:
                dirs = [n.rstrip("/") for n in seen.values() if n.endswith("/")]
                kind.layout(listed, data_of, dirs, fail)
        for n, data in data_of.items():
            for f in forbid:
                at = data.find(f.encode("utf-8"))
                if at >= 0:
                    fail(f"{n}: holds {f!r} of the build machine at offset {at}, "
                         f"in {printable_run(data, at, len(f.encode('utf-8')))!r}")
    for p in problems:
        print(f"FAIL: {p}")
    if not problems:
        print(f"ok: {args.zip}: {len(names)} files, every rule holds")
    return 1 if problems else 0

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("zip")
    ap.add_argument("--forbid", action="append", default=[],
                    help="a text no file may hold, such as a folder or the host name")
    ap.add_argument("--user", action="append", default=[],
                    help="a user name, searched as a home folder and as name@")
    ap.add_argument("--kind", choices=sorted(KINDS),
                    help="check as this kind of package, not the one sdk.json names")
    ap.add_argument("--skip-short", action="store_true",
                    help="leave out a text under 4 characters with a note, not an error")
    args = ap.parse_args(argv)
    try:
        return check(args)
    except Error as e:
        # The prefix stays the one of Pip-OS tools/sdk_package.py, so its
        # callers and logs see the same bytes.
        print(f"sdk_package: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
