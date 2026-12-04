#!/usr/bin/env python3
"""Checks an SDK package archive against docs/spec/SDK_PACKAGE.md.

    sdk_check.py ZIP [--kind KIND] [--forbid TEXT]... [--user NAME]...
        [--skip-short]

It applies the rules of every package, then the rules of the package's
kind: pipos or templates, picked by the name in sdk.json. --kind states the
kind the caller expects, and a name that differs is one more failure: it
never makes the checker read a package as another kind. For pipos it reads
flags.json and boot.json. For templates it reads templates.json and the
files of every template: template.robco, each tests/<name>.toml scenario file
and the golden images they name.

It searches every file, sdk.json included, for each --forbid text, such as
the build folder or the host name, and for each --user name in the forms a
tool writes it: /home/NAME, /Users/NAME, \\Users\\NAME and NAME@.
It refuses a text under 4 characters, unless --skip-short is given: then it
says in one line that it does not search for that text and goes on. A host
or user name such as pi is fine and too short to search for. It prints one
FAIL line per broken rule, an unreadable entry included, and exits 1 when
there is one.

A repository that pins RobCo-Core runs it as
external/robco-core/tools/sdk_check.py, or imports it and calls
main([ZIP, ...]). Pip-OS tools/sdk_package.py builds the pipos package.

Stdlib only. It reads TOML with tomllib, so a templates package needs
Python 3.11 or later, or tomli on Python 3.9 and 3.10.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
import zipfile
import zlib

# tools/rimg.py, beside this file, reads an icon by the rules of
# IMAGE_FORMAT.md. It is loaded by its path, so python3 -I runs the checker.
_spec = importlib.util.spec_from_file_location(
    "rimg", os.path.join(os.path.dirname(os.path.abspath(__file__)), "rimg.py"))
rimg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rimg)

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


# A bound that says: do not read this file.
SKIP = -1


class Error(Exception):
    """A refusal of check, with its message."""


# The file the checker reads now, for the line of main when the checker
# itself fails.
_reading = [None]


def reading(name):
    _reading[0] = name


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def bounded_int(text, top):
    """The value of a run of ASCII digits when it is at most `top`, else None.
    Leading zeros are dropped, then the length is checked before int() runs,
    so a run of thousands of digits costs no time and raises nothing."""
    if not text or not all("0" <= c <= "9" for c in text):
        return None
    digits = text.lstrip("0") or "0"
    if len(digits) > len(str(top)):
        return None
    n = int(digits)
    return n if n <= top else None


def part_ok(s):
    return bounded_int(s, 65535) is not None


# JSON types as SDK_PACKAGE.md names them. In Python a JSON true is an int to
# isinstance and 1.0 == 1, so an integer is an int that is not a bool.
def is_int(v):
    """SDK_PACKAGE.md "JSON forms": digits only, from 0 to 2^64 - 1."""
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= INT_MAX


class SignedNumber:
    """A JSON number written with a sign, such as -1 or -0, or one over
    2^64 - 1: no integer."""

    def __init__(self, text):
        self.text = text


def parse_int(text):
    n = None if text.startswith("-") else bounded_int(text, INT_MAX)
    return SignedNumber(text) if n is None else n


def no_constant(text):
    raise ValueError(f"{text} is not JSON")


# SDK_PACKAGE.md "JSON forms": objects and arrays nest at most this deep.
JSON_DEPTH_MAX = 32
# A whole string with its escapes, a quote that starts no whole string, or
# a bracket. Each byte of UTF-8 text outside ASCII is 0x80 or more, so no
# such byte matches here.
JSON_TOKEN_RE = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*"|"|[\[\]{}]', re.DOTALL)


def json_depth_over(data, top=JSON_DEPTH_MAX):
    """True when the objects and arrays of the JSON text `data` nest deeper
    than `top`. One pass over the bytes skips each string, so no parser sees
    a deep file. A quote that starts no whole string ends the pass: the
    parser refuses the file for it."""
    depth = 0
    for m in JSON_TOKEN_RE.finditer(data):
        t = m.group()
        if t in (b"[", b"{"):
            depth += 1
            if depth > top:
                return True
        elif t in (b"]", b"}"):
            depth -= 1
        elif t == b'"':
            break
    return False


def load_json(data, where, fail):
    """The JSON value of a file, or None after a failure line. It refuses a
    file nested deeper than JSON_DEPTH_MAX before it parses it, and a key
    that comes twice in one object, by SDK_PACKAGE.md "JSON forms"."""
    reading(where)
    if json_depth_over(data):
        fail(f"{where}: objects and arrays nest deeper than {JSON_DEPTH_MAX} levels")
        return None
    twice = {}

    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                twice[k] = None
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


def case_twins(paths):
    """SDK_PACKAGE.md "Names that differ only in case", in every component.
    Each path stands for itself and for each folder above it, whether or not
    the folder has a path of its own. Yields (path, text) for each path that
    has a twin among the paths before it, once per path."""
    # A tree of folded components. Each node is [spelling, owner, children],
    # so the walk costs the length of each path once.
    root = {}
    for p in paths:
        node = root
        parts = p.split("/")
        for i, c in enumerate(parts):
            entry = node.setdefault(fold(c), [c, p, {}])
            if entry[0] != c:
                owner = entry[1]
                other = "/".join(owner.split("/")[:i + 1])
                part = "/".join(parts[:i + 1])
                if part == p and other == owner:
                    yield p, f"{p} differs only in case from {other}"
                else:
                    yield p, f"{p}: {part} differs only in case from {other} of {owner}"
                break
            node = entry[2]


def path_tree(paths, key=None):
    """A tree of the components of `paths`, each passed through `key`. A
    node is a dict of its children, and holds None when a path ends there."""
    root = {}
    for p in paths:
        node = root
        for c in p.split("/"):
            node = node.setdefault(key(c) if key else c, {})
        node[None] = p
    return root


def tree_nodes(tree, path, key=None):
    """The node of each component of `path` in `tree`, in turn, up to the
    first component the tree does not hold."""
    node = tree
    for c in path.split("/"):
        node = node.get(key(c) if key else c)
        if node is None:
            return
        yield node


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


# The directory attribute of an entry made on DOS.
DOS_DIR = 0x10


def entry_kind(info):
    """'file', 'dir', or why the entry is neither. SDK_PACKAGE.md "The
    archive": an entry made on Unix states its type in its mode bits, and one
    made on DOS with attributes that are not all 0 in its directory
    attribute. A stated type agrees with the name."""
    mode = info.external_attr >> 16
    slash = info.filename.endswith("/")
    if info.create_system == 3 and stat.S_IFMT(mode):
        if stat.S_ISLNK(mode):
            return "is a symbolic link"
        if not stat.S_ISDIR(mode) and not stat.S_ISREG(mode):
            return "is not a regular file or a folder"
        folder = stat.S_ISDIR(mode)
    elif info.create_system == 0 and info.external_attr & 0xFF:
        folder = bool(info.external_attr & DOS_DIR)
    else:
        folder = slash
    if folder and not slash:
        return "is a folder whose name lacks /"
    if slash and not folder:
        return "is a regular file whose name ends with /"
    return "dir" if slash else "file"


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
    function (listed, data_of, dirs, fail, doc) for the files of the
    archive. bounds: a function (listed, fail) -> {path: the most bytes the
    checker reads of it, or SKIP}."""

    def __init__(self, name, required, forbidden, formats, requires_empty,
                 built_from, licences, layout, bounds):
        self.name, self.required, self.forbidden = name, required, forbidden
        self.formats, self.requires_empty = formats, requires_empty
        self.built_from, self.licences, self.layout = built_from, licences, layout
        self.bounds = bounds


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
    # Each set and tree is built once, so no check scans a list per item.
    seen, named = set(), {}
    tree = path_tree(paths) if paths is not None else None
    for i, e in enumerate(lic):
        for q in e["paths"]:
            why = "ends with /" if q.endswith("/") else plain_path_problem(q) if q else None
            if why:
                fail(f"sdk.json: licences: the prefix {q!r} {why}")
            elif q in seen:
                fail(f"sdk.json: licences: the prefix {q!r} comes twice")
            elif paths is not None and not (
                    paths if q == "" else
                    sum(1 for _ in tree_nodes(tree, q)) == q.count("/") + 1):
                fail(f"sdk.json: licences: the prefix {q!r} covers no path of files")
            seen.add(q)
        ids = e["spdx"].split(AND)
        if not all(SPDX_ID_RE.fullmatch(x) for x in ids):
            fail(f"sdk.json: licences[{i}]: spdx {e['spdx']!r} is not one or more "
                 "identifiers joined by ' AND '")
            continue
        counts = {}
        for x in ids:
            counts[x] = counts.get(x, 0) + 1
        for x, n in counts.items():
            if n > 1:
                fail(f"sdk.json: licences[{i}]: spdx names {x} twice")
        for x in ids:
            if fold(x).startswith(GPL_PREFIXES):
                fail(f"sdk.json: licences[{i}]: {x} is a GPL licence, and no file of a "
                     "package that a tape links is under the GPL")
            named[x] = None
    if paths is not None:
        prefixes = path_tree(q for q in seen if q)
        for p in paths:
            if "" not in seen and not any(None in node for node in tree_nodes(prefixes, p)):
                fail(f"sdk.json: licences: no prefix covers {p}")
        listed = set(paths)
        for x in named:
            text = f"LICENSES/{x}.txt"
            if text not in listed:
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


def pipos_bounds(listed, fail):
    return {FLAGS_JSON: FLAGS_MAX, BOOT_JSON: BOOT_MAX}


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


# TESTING.md "boot.json", as a table. Each object has its keys, the type of
# each value and its closed set or form. A key outside a table fails: a
# package carries the file its writer makes, and a tool runs what it reads.
BOOT_BOARDS = ("raspi0", "raspi1ap", "raspi2b", "raspi3b")
BOOT_HYP_BOARDS = ("raspi2b", "raspi3b")
BOOT_QEMU = ("qemu-system-arm", "qemu-system-aarch64")
BOOT_MODES = ("svc", "hyp")

# The arguments a list may hold, as {option: the form of its value, or None
# for an option without one}. Each form is a full match. {stub} stands only
# in the loader of the stub, {image} only in the loader of the image and {sd}
# only in the drive of sd. The form of a mode still lets a package write any
# 32-bit word at any 4-aligned address under 4 GiB and start cores 0 to 3 at
# 0x80000. It names no host file but the stub and the image.
BOOT_ARGS = {
    "common": {"-display": re.compile(r"none"), "-monitor": re.compile(r"none"),
               "-no-user-config": None},
    "sd": {"-drive": re.compile(r"if=sd,format=raw,file=\{sd\}")},
    "mode": {"-device": re.compile(
        r"loader,file=\{stub\},addr=0x0,force-raw=on"
        r"|loader,file=\{image\},addr=0x8000,force-raw=on"
        r"|loader,addr=0x[0-9a-f]{0,7}[048c],data=0x[0-9a-f]{8},data-len=4"
        r"|loader,addr=0x80000,cpu-num=[0-3]")},
}

# {key: (type, the closed set or the next table, required)}. "args" is an
# array of strings held by BOOT_ARGS.
BOOT_TABLE = {
    "top": {"format": ("integer", (1,), True),
            "common": ("args", "common", True),
            "sd": ("args", "sd", True),
            "boards": ("object", "boards", True)},
    "board": {"qemu": ("string", BOOT_QEMU, True),
              "machine": ("string", BOOT_BOARDS, True),
              "default_mode": ("string", BOOT_MODES, True),
              "modes": ("object", "modes", True)},
    "modes": {"svc": ("args", "mode", True),
              "hyp": ("args", "mode", False)},
}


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


def boot_args_problems(where, v, form, fail):
    """An argument list of boot.json against its form in BOOT_ARGS."""
    if not is_list(v) or not all(is_str(x) for x in v):
        fail(f"boot.json: {where} is not an array of strings")
        return
    for x in v:
        why = placeholder_problem(x, form == "sd")
        if why:
            fail(f"boot.json: {where}: {x!r} {why}")
    options = BOOT_ARGS[form]
    i = 0
    while i < len(v):
        opt = v[i]
        if opt not in options:
            fail(f"boot.json: {where}[{i}]: {opt!r} is not an option {where} allows")
            i += 1
            continue
        value = options[opt]
        if value is not None:
            if i + 1 >= len(v):
                fail(f"boot.json: {where}[{i}]: {opt} has no value")
            elif not value.fullmatch(v[i + 1]):
                fail(f"boot.json: {where}[{i + 1}]: {v[i + 1]!r} is not a value of {opt} "
                     f"that {where} allows")
            i += 1
        i += 1


def check_boot_object(where, obj, table, fail):
    """One object of boot.json against its table: keys, types, sets."""
    rules = BOOT_TABLE[table]
    for k in obj:
        if k not in rules:
            fail(f"boot.json: {where}{k} is not a key format 1 defines")
    for k, (kind, rule, required) in rules.items():
        if k not in obj:
            if required:
                fail(f"boot.json: {where}{k} is missing")
            continue
        v = obj[k]
        if kind == "args":
            boot_args_problems(where + k, v, rule, fail)
        elif kind == "object" and not is_dict(v):
            fail(f"boot.json: {where}{k} is not an object")
        elif kind == "integer" and (not is_int(v) or v not in rule):
            fail(f"boot.json: {where}{k} is not 1")
        elif kind == "string":
            if not is_str(v):
                fail(f"boot.json: {where}{k} is not a string")
            elif "{" in v and k != "default_mode":
                fail(f"boot.json: {where}{k} holds a {{, and a reader fills nothing in it")
            elif v not in rule:
                fail(f"boot.json: {where}{k} {v!r} is not one of {', '.join(rule)}")


def check_boot(data, fail):
    """TESTING.md "boot.json": the fields of its tables by BOOT_TABLE and
    BOOT_ARGS, the rules a reader follows, and the one rule of the writer
    that the file shows: {sd} only in sd."""
    doc = load_json(data, BOOT_JSON, fail)
    if doc is None:
        return
    if not is_dict(doc):
        fail("boot.json: the top value is not an object")
        return
    if not is_int(doc.get("format")) or doc["format"] != 1:
        fail("boot.json: format is not 1")
        return
    check_boot_object("", doc, "top", fail)
    boards = doc.get("boards")
    if not is_dict(boards):
        return
    for b, e in boards.items():
        where = f"boards.{b}"
        if b not in BOOT_BOARDS:
            fail(f"boot.json: {where} is not a board of {', '.join(BOOT_BOARDS)}")
            continue
        if not is_dict(e):
            fail(f"boot.json: {where} is not an object")
            continue
        check_boot_object(where + ".", e, "board", fail)
        if is_str(e.get("machine")) and e["machine"] in BOOT_BOARDS and e["machine"] != b:
            fail(f"boot.json: {where}.machine {e['machine']!r} is not the board's key")
        modes = e.get("modes")
        if not is_dict(modes):
            continue
        check_boot_object(where + ".modes.", modes, "modes", fail)
        if "hyp" in modes and b not in BOOT_HYP_BOARDS:
            fail(f"boot.json: {where}.modes.hyp: the board has no hyp mode")
        dm = e.get("default_mode")
        if is_str(dm) and dm in BOOT_MODES and dm not in modes:
            fail(f"boot.json: {where}.default_mode {dm!r} names no mode of the board")


def pipos_layout(listed, data_of, dirs, fail, doc):
    """SDK_PACKAGE.md "Layout of pipos", then flags.json and boot.json. The
    layout states files only, so folder entries are left to the archive
    rules."""
    if FLAGS_JSON in data_of:
        reading(FLAGS_JSON)
        check_flags(data_of[FLAGS_JSON], fail)
    if BOOT_JSON in data_of:
        reading(BOOT_JSON)
        check_boot(data_of[BOOT_JSON], fail)
    reading(MANIFEST)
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
    seen = set()
    for i, e in enumerate(req):
        if not is_dict(e) or not is_str(e.get("name")) \
                or not PACKAGE_NAME_RE.fullmatch(e["name"]) or not abi_ok(e.get("abi")):
            fail(f"sdk.json: requires[{i}] is not a package name and an abi MAJOR.MINOR")
            continue
        if e["name"] == name:
            fail(f"sdk.json: requires names {name}, the package itself")
        elif e["name"] in seen:
            fail(f"sdk.json: requires names {e['name']} twice")
        seen.add(e["name"])


def abi_ok(v):
    """MAJOR.MINOR, each from 0 to 65535 with no leading zero."""
    return is_str(v) and re.fullmatch(rf"{PART}\.{PART}", v) is not None \
        and all(part_ok(p) for p in v.split("."))


def check_manifest(doc, fail, expected=None):
    """The fields of sdk.json: those of every package, then those of its kind.
    SDK_PACKAGE.md "The package checker": the kind is picked by name.
    `expected` is the kind of --kind, and a name that differs fails.
    Returns (files, kind), each None when it cannot be read."""
    if not is_dict(doc):
        fail("sdk.json: the top value is not an object")
        return None, None
    kind = KINDS.get(doc.get("name")) if is_str(doc.get("name")) else None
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
    if expected and (kind is None or kind.name != expected):
        fail(f"sdk.json: name is not {expected}, the kind --kind asks for")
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
        counts = {}
        for e in bf:
            counts[e["repo"]] = counts.get(e["repo"], 0) + 1
        for r, n in counts.items():
            if n > 1:
                fail(f"sdk.json: built_from names {r} twice")
        if kind and sorted(counts) != sorted(kind.built_from):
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
        if prev is not None and prev.encode("utf-8") >= p.encode("utf-8"):
            fail(f"sdk.json: files: {p} is not after {prev} in byte order")
        prev = p
        if same_but_case(p, MANIFEST):
            fail(f"sdk.json: files lists {p}, the manifest")
        out[p] = e
    for _, text in case_twins(out):
        fail(f"sdk.json: files: {text}")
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
    "description": "A holotape in C that draws one screen and ends when you push the list knob.",
    "kind": "holotape",
    "files": [
        {"path": "icon.pbm", "substitute": False},
        {"path": "src/main.c", "substitute": False},
        {"path": "template.robco", "substitute": True},
        {"path": "tests/golden/start/ready.png", "substitute": False},
        {"path": "tests/start.toml", "substitute": False},
    ],
}
HOLOTAPE_C_BYTES = {
    "template.robco": b'format = 1\n\n[project]\nname = "@NAME@"\ntitle = "@NAME@"\n'
                  b'version = "0.1.0"\nkind = "holotape"\nsubtype = "utility"\n'
                  b'icon = "icon.pbm"\n\n[target]\nplatform = "pipos"\nabi = "1.0"\n\n'
                  b'[build]\nbackend = "robco"\nsources = ["src/*.c"]\n',
    "tests/start.toml": b'format = 1\n\n[[step]]\nexpect = "tape: ready"\n\n[[step]]\n'
                        b'screen = "ready"\n\n[[step]]\ntap = "dial_push"\n\n[[step]]\nexit = 0\n',
}


def templates_licences(lic):
    """SDK_PACKAGE.md "The templates package": MIT in every entry."""
    if any(e["spdx"] != "MIT" for e in lic):
        return "licences is not MIT for every path of a templates package"
    return None


# SDK_PACKAGE.md "templates.json": the first component of a template path
# is none of these, compared in lower case. Only the tool writes them.
RESERVED = ("robco.lock", "build")
TEMPLATE_MANIFEST = "template.robco"
# The extension of a manifest. No other path of a template ends in it.
MANIFEST_EXT = ".robco"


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
    if any(c.startswith("-") for c in path.split("/")):
        return "has a component that starts with -"
    if fold(path.split("/")[0]) in RESERVED:
        return f"starts with {path.split('/')[0]}, a name only the tool writes in a project"
    if path != TEMPLATE_MANIFEST and fold(path.split("/")[-1]).endswith(MANIFEST_EXT):
        return f"ends in {MANIFEST_EXT}, and only the manifest {TEMPLATE_MANIFEST} at the root may"
    return None


def printable_ok(v, top):
    """1 to `top` bytes, each from 0x20 to 0x7E."""
    return is_str(v) and 1 <= len(v) <= top and all(" " <= c <= "~" for c in v)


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
    if not printable_ok(t.get("title"), 64):
        fail(f"{where}: title is not 1 to 64 bytes from 0x20 to 0x7E")
    if not printable_ok(t.get("description"), 200):
        fail(f"{where}: description is not 1 to 200 bytes from 0x20 to 0x7E")
    if t.get("kind") != "holotape":
        fail(f"{where}: kind is not holotape")
    files = t.get("files")
    if not is_list(files):
        fail(f"{where}: files is not an array")
        return None
    if len(files) > TEMPLATE_FILES_MAX:
        fail(f"{where}: files lists {len(files)} files, over the limit of "
             f"{TEMPLATE_FILES_MAX}, so its files are not read")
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
        if prev is not None and prev.encode("utf-8") >= p.encode("utf-8"):
            fail(f"{where}: files: {p} is not after {prev} in byte order")
        prev = p
        out[p] = f["substitute"]
    for _, text in case_twins(out):
        fail(f"{where}: files: {text}")
    if TEMPLATE_MANIFEST not in out:
        fail(f"{where}: files does not list {TEMPLATE_MANIFEST} at the root of the template")
    if tid == HOLOTAPE_C["id"] and t != HOLOTAPE_C:
        fail(f"{where}: the entry is not the one SDK_PACKAGE.md gives for holotape-c")
    return out


def check_templates_index(data, formats, fail):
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
    elif not is_dict(formats) or formats.get("templates") != doc["format"]:
        fail("templates.json: format is not templates in formats of sdk.json")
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


# SDK_PACKAGE.md "Limits of a templates package".
TEMPLATES_INDEX_MAX = 1 << 20
TEMPLATE_FILE_MAX = 16 << 20
TEMPLATE_FILES_MAX = 4096
TEMPLATE_BYTES_MAX = 64 << 20


def templates_bounds(listed, fail):
    """The most bytes the checker reads of each file, by the limits. A
    template over its count or its bytes is not read at all."""
    out = {TEMPLATES_INDEX: TEMPLATES_INDEX_MAX}
    groups = {}
    for p, e in listed.items():
        top, slash, _ = p.partition("/")
        if slash and top != "LICENSES":
            groups.setdefault(top, []).append(p)
            out[p] = TEMPLATE_FILE_MAX
    for top, paths in groups.items():
        total = sum(listed[p]["size"] for p in paths)
        if len(paths) > TEMPLATE_FILES_MAX:
            fail(f"{top}/: holds {len(paths)} files, over the limit of {TEMPLATE_FILES_MAX}, "
                 "so none is read")
        elif total > TEMPLATE_BYTES_MAX:
            fail(f"{top}/: sdk.json says {total} bytes in all, over the limit of "
                 f"{TEMPLATE_BYTES_MAX}, so none is read")
        else:
            continue
        for p in paths:
            out[p] = SKIP
    return out


def templates_layout(listed, data_of, dirs, fail, doc):
    """SDK_PACKAGE.md "Layout of templates", "templates.json", "Tokens",
    "What the files of a template must hold" and "The holotape-c template"."""
    for p in (TEMPLATES_LICENCE, TEMPLATES_INDEX):
        if p not in listed:
            fail(f"{p}: the templates layout needs it and sdk.json does not list it")
    ids = None
    if TEMPLATES_INDEX in data_of:
        ids = check_templates_index(data_of[TEMPLATES_INDEX], doc.get("formats"), fail)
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
    # A tree of the allowed files: a folder is allowed when its walk ends on
    # a node with children, so no path is joined once per component.
    allowed = path_tree([TEMPLATES_LICENCE] + [f"{t}/{q}" for t, fs in (ids or {}).items()
                                               for q in fs])
    for d in sorted(dirs, key=lambda q: q.encode("utf-8")):
        nodes = list(tree_nodes(allowed, d))
        if d not in (ids or ()) and not (len(nodes) == d.count("/") + 1
                                         and any(k is not None for k in nodes[-1])):
            fail(f"{d}/: a folder outside the templates layout")
    if ids is None:
        return
    for tid, files in ids.items():
        held = {}
        for path in files:
            full = f"{tid}/{path}"
            if full not in listed:
                fail(f"templates.json: {full}: listed and the package does not hold it")
            elif full in data_of:
                held[path] = data_of[full]
        # A template over its count has its line from check_template, and
        # its files are not read, so its patterns match nothing either.
        if len(files) <= TEMPLATE_FILES_MAX:
            check_template_files(tid, files, held, fail)


# ---- what the files of a template must hold ------------------------------------------

# SDK_PACKAGE.md "What the files of a template must hold" reads template.robco
# and the scenario files as TOML. The standard library has tomllib from
# Python 3.11. On 3.9 and 3.10 the checker takes tomli, the same parser,
# when it is installed, and otherwise fails each such file with one line.
# tomllib reads TOML 1.0. The files of a template use only the forms that
# TOML 1.0 and 1.1 share, by STUDIO_PROJECT.md, so a file that only a 1.1
# parser reads is refused.
try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

NAME_TOKEN = "@NAME@"
# The longest project name, which a token stands for in a byte count.
NAME_MAX = 8
SCENARIO_NAME_RE = re.compile(r"[a-z0-9_-]{1,32}")
KEY_NAMES = ("up", "down", "left", "right", "select", "back", "dial_push")
# Action key -> may the step hold timeout_ms.
ACTIONS = {"expect": True, "press": False, "release": False, "tap": False, "dial": False,
           "sleep_ms": False, "screen": False, "exit": True}
MANIFEST_KEYS = {"project": ("name", "title", "version", "kind", "subtype", "icon"),
                 "target": ("platform", "abi"),
                 "build": ("backend", "sources")}
DEFAULT_SOURCES = ["src/*.c"]
SOURCES_MAX = 256
PROJECT_VERSION_RE = re.compile(r"([0-9]+)\.([0-9]+)\.([0-9]+)")


def read_toml(full, data, fail):
    """The TOML table of a file of a template, or None after a failure line."""
    reading(full)
    if tomllib is None:
        fail(f"{full}: cannot be read: this Python has no TOML parser, "
             "so use Python 3.11 or later, or install tomli")
        return None
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        fail(f"{full}: not TOML in UTF-8: {e}")
        return None
    except ValueError as e:
        # tomllib raises a plain ValueError for an integer of more digits
        # than int() takes, from Python 3.11.
        fail(f"{full}: a value the TOML parser cannot convert: {e}")
        return None
    except RecursionError:
        # tomllib reads nested arrays and inline tables by recursion, and a
        # few thousand levels pass Python's limit. The file is refused, as
        # one that the parser cannot read.
        fail(f"{full}: arrays or inline tables nest deeper than the TOML parser reads")
        return None


def is_toml_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def manifest_path_problem(path, pattern=False):
    """Rules 1 to 4 of STUDIO_PROJECT.md "Syntax". In a pattern, the last
    component is read with _ in the place of each *."""
    if path.startswith("/") or (len(path) >= 2 and path[0].isalpha() and path[1] == ":"):
        return "is not relative"
    if "\\" in path:
        return "holds \\"
    parts = path.split("/")
    if any(c in ("", ".", "..") for c in parts):
        return "has an empty, . or .. component"
    if pattern:
        parts = parts[:-1] + [parts[-1].replace("*", "_")]
    for c in parts:
        why = plain_problem(c)
        if why:
            return f"has the part {c!r}, which {why}"
    return None


def glob_match(pieces, name):
    """Whether `name` is the texts `pieces` with any run of characters
    between each two. The first piece starts the name and the last ends it.
    Each middle piece is taken at its first place, which is right for a
    pattern of * alone, so the cost is one find per piece and no regular
    expression backtracks."""
    if len(pieces) == 1:
        return name == pieces[0]
    first, last = pieces[0], pieces[-1]
    if len(name) < len(first) + len(last) or not name.startswith(first) \
            or not name.endswith(last):
        return False
    at, end = len(first), len(name) - len(last)
    for x in pieces[1:-1]:
        at = name.find(x, at, end)
        if at < 0:
            return False
        at += len(x)
    return True


def by_folder(paths):
    """{folder: [last component]} of `paths`, the folder "" for the root."""
    out = {}
    for p in paths:
        head, _, last = p.rpartition("/")
        out.setdefault(head, []).append(last)
    return out


def pattern_matches(pattern, folders):
    """The paths a source pattern matches: * is any run of characters
    other than /, in the last component only. `folders` is by_folder() of
    the paths, so a pattern reads only the names of its own folder."""
    head, _, last = pattern.rpartition("/")
    pieces = last.split("*")
    return [f"{head}/{n}" if head else n for n in folders.get(head, ())
            if glob_match(pieces, n)]


def target_abi_majors():
    """The majors a template may target, as text. The first is the major
    the image tools of this repository seal a tape with. The second is the
    major of the holotape-c template of SDK_PACKAGE.md, which this checker
    holds byte for byte. They are one major, except while the examples of
    the specs still show an older one."""
    example = re.search(rb'^abi = "([0-9]+)\.', HOLOTAPE_C_BYTES[TEMPLATE_MANIFEST], re.M)
    return {str(rimg.ABI_MAJOR["ROBCO78"]), example[1].decode()}


def check_template_manifest(tid, kind, data, paths, held, fail, filled=None):
    """template.robco, the manifest of a template, in the six steps of STUDIO_CLI.md "Order of
    checks". With filled None, it reads the bytes before any substitution,
    with the differences of SDK_PACKAGE.md "How the manifest of a template is
    read". With a name, it reads the bytes as robco new writes them for that
    name, by the plain rules: one of "the filled readings"."""
    full = f"{tid}/{TEMPLATE_MANIFEST}"
    if filled is not None:
        data = data.replace(NAME_TOKEN.encode(), filled.encode())
        outer = fail

        def fail(text):
            outer(text.replace(f"{full}: ", f"{full}: with the name {filled}: ", 1))
    doc = read_toml(full, data, fail)
    if doc is None:
        return
    fmt = doc.get("format")
    if not is_toml_int(fmt) or fmt < 1:
        fail(f"{full}: format is not a positive integer")
        return
    if fmt != 1:
        fail(f"{full}: format {fmt} is not one this checker knows")
        return
    unknown = False
    for k, v in doc.items():
        if k == "format":
            continue
        if k not in MANIFEST_KEYS:
            fail(f"{full}: unknown key {k}")
            unknown = True
        elif is_dict(v):
            for kk, vv in v.items():
                if kk not in MANIFEST_KEYS[k]:
                    fail(f"{full}: unknown key {k}.{kk}")
                    unknown = True
                elif (k, kk) == ("build", "backend") and is_str(vv) and vv != "robco":
                    fail(f"{full}: unknown key build.backend = {json.dumps(vv)}")
                    unknown = True
    if unknown:
        return

    def table(name):
        t = doc.get(name, {})
        if not is_dict(t):
            fail(f"{full}: {name} is not a table")
            return None
        return t

    project, target, build = table("project"), table("target"), table("build")
    if project is not None:
        name = project.get("name")
        if "name" not in project:
            fail(f"{full}: project.name is missing")
        elif filled is None and name != NAME_TOKEN:
            fail(f"{full}: project.name is not exactly {NAME_TOKEN}")
        elif filled is not None and name != filled:
            fail(f"{full}: project.name is not {filled}, the name put in: the file does "
                 f"not write {NAME_TOKEN} as its six bytes")
        title = project.get("title")
        if "title" in project:
            if not is_str(title):
                fail(f"{full}: project.title is not a string")
            elif not all(" " <= c <= "~" for c in title) \
                    or len(title) + (filled is None) * title.count(NAME_TOKEN) \
                    * (NAME_MAX - len(NAME_TOKEN)) > 64:
                fail(f"{full}: project.title is not 0 to 64 bytes from 0x20 to 0x7E, "
                     f"with each {NAME_TOKEN} counted as {NAME_MAX} bytes")
        version = project.get("version")
        if "version" not in project:
            fail(f"{full}: project.version is missing")
        elif not is_str(version):
            fail(f"{full}: project.version is not a string")
        else:
            m = PROJECT_VERSION_RE.fullmatch(version)
            if not m or bounded_int(m[1], 65535) is None or bounded_int(m[2], 255) is None \
                    or bounded_int(m[3], 255) is None:
                fail(f"{full}: project.version is not X.Y.Z with X to 65535, Y and Z to 255")
        if "kind" not in project:
            fail(f"{full}: project.kind is missing")
        elif not is_str(project["kind"]):
            fail(f"{full}: project.kind is not a string")
        elif project["kind"] != kind:
            fail(f"{full}: project.kind is not {kind}, the kind of the template in "
                 "templates.json")
        if project.get("kind") == "holotape" and project.get("subtype") not in ("game", "utility"):
            fail(f"{full}: project.subtype is not game or utility")
        icon = project.get("icon")
        if "icon" in project:
            if not is_str(icon):
                fail(f"{full}: project.icon is not a string")
                icon = None
            else:
                why = manifest_path_problem(icon)
                if why:
                    fail(f"{full}: project.icon {icon!r} {why}")
                    icon = None
    if target is not None:
        if "platform" not in target:
            fail(f"{full}: target.platform is missing")
        elif target["platform"] != "pipos":
            fail(f"{full}: target.platform is not pipos")
        if "abi" not in target:
            fail(f"{full}: target.abi is missing")
        elif not abi_ok(target["abi"]) or target["abi"].split(".")[0] not in target_abi_majors():
            majors = " or ".join(sorted(target_abi_majors(), key=int))
            fail(f"{full}: target.abi is not MAJOR.MINOR with no leading zero and a major "
                 f"of {majors}")
    sources = None
    if build is not None:
        if "backend" in build and not is_str(build["backend"]):
            fail(f"{full}: build.backend is not a string")
        sources = build.get("sources", DEFAULT_SOURCES)
        if not is_list(sources) or not all(is_str(x) for x in sources):
            fail(f"{full}: build.sources is not an array of strings")
            sources = None
        elif not 1 <= len(sources) <= SOURCES_MAX:
            fail(f"{full}: build.sources holds {len(sources)} patterns, 1 to {SOURCES_MAX} allowed")
            sources = None
        else:
            for x in sources:
                why = manifest_path_problem(x, pattern=True)
                if why:
                    fail(f"{full}: build.sources pattern {x!r} {why}")
                    sources = None
    # Step 6: the files of the template stand for the project folder.
    if project is not None and is_str(icon):
        if icon not in paths:
            fail(f"{full}: project.icon {icon} is not a path of the template")
        elif paths[icon]:
            fail(f"{full}: project.icon {icon} has substitute true, and an icon is copied "
                 "byte for byte")
        elif icon in held:
            reading(f"{tid}/{icon}")
            try:
                rimg.parse_icon(held[icon])
            except rimg.RimgError as e:
                fail(f"{tid}/{icon}: breaks the icon rules: {rimg.ERR_NAMES[e.code]}: {e}")
    folders = by_folder(paths)
    for x in sources or ():
        found = pattern_matches(x, folders)
        if not found:
            fail(f"{full}: build.sources pattern {x!r} matches no path of the template")
        for p in found:
            if not p.endswith(".c"):
                fail(f"{full}: build.sources pattern {x!r} matches {p}, which is no .c file")


def check_scenario(tid, path, data, substitute, paths, held, fail):
    """A scenario file of a template, by STUDIO_CLI.md "Scenario files", then
    the golden image of each screen step, by "Golden images"."""
    full = f"{tid}/{path}"
    name = path[len("tests/"):-len(".toml")]
    if not SCENARIO_NAME_RE.fullmatch(name):
        fail(f"{full}: a .toml file in tests/ whose name is not 1 to 32 of a-z, 0-9, _ and -")
        return
    doc = read_toml(full, data, fail)
    if doc is None:
        return
    fmt = doc.get("format")
    if not is_toml_int(fmt) or fmt < 1:
        fail(f"{full}: format is not a positive integer")
        return
    if fmt != 1:
        fail(f"{full}: format {fmt} is not one this checker knows")
        return
    steps = doc.get("step")
    bad = [k for k in doc if k not in ("format", "timeout_ms", "step")]
    if is_list(steps):
        bad += [f"step.{k}" for s in steps if is_dict(s) for k in s
                if k not in ACTIONS and k != "timeout_ms"]
    for k in bad:
        fail(f"{full}: unknown key {k}")
    if bad:
        return
    if "timeout_ms" in doc:
        t = doc["timeout_ms"]
        if not is_toml_int(t):
            fail(f"{full}: timeout_ms is not an integer")
        elif not 1000 <= t <= 3600000:
            fail(f"{full}: timeout_ms is not from 1000 to 3600000")
    if not is_list(steps) or not steps:
        fail(f"{full}: step is missing or empty")
        return
    if len(steps) > 256:
        fail(f"{full}: step holds {len(steps)} steps, over the limit of 256")
        return
    screens = []
    for i, s in enumerate(steps):
        where = f"{full}: step[{i}]"
        if not is_dict(s):
            fail(f"{where} is not a table")
            continue
        acts = [k for k in s if k in ACTIONS]
        if not acts:
            fail(f"{where} holds no action key")
            continue
        if len(acts) > 1:
            fail(f"{where} holds {len(acts)} action keys: {', '.join(acts)}")
            continue
        act = acts[0]
        v = s[act]
        if "timeout_ms" in s and not ACTIONS[act]:
            fail(f"{where}: timeout_ms is not allowed in a {act} step")
            continue
        if act == "exit" and i != len(steps) - 1:
            fail(f"{where}: an exit step is not the last step")
            continue
        want_str = act in ("expect", "press", "release", "tap", "screen")
        if want_str and not is_str(v) or not want_str and not is_toml_int(v) \
                or "timeout_ms" in s and not is_toml_int(s["timeout_ms"]):
            fail(f"{where}: {act} has the wrong type")
            continue
        if act == "expect":
            size = len(v.encode("utf-8"))
            if substitute:
                size += v.count(NAME_TOKEN) * (NAME_MAX - len(NAME_TOKEN))
            ok = 1 <= size <= 200 and all(" " <= c != "\x7f" for c in v)
        elif act in ("press", "release", "tap"):
            ok = v in KEY_NAMES
        elif act == "dial":
            ok = v != 0 and -1000000 <= v <= 1000000
        elif act == "sleep_ms":
            ok = 1 <= v <= 60000
        elif act == "screen":
            ok = SCENARIO_NAME_RE.fullmatch(v) is not None
        else:
            ok = 0 <= v <= 255
        if ok and "timeout_ms" in s:
            ok = 1 <= s["timeout_ms"] <= 600000
        if not ok:
            fail(f"{where}: a value of the {act} step is outside its limits")
        elif act == "screen":
            screens.append(v)
    for g in dict.fromkeys(screens):
        golden = f"tests/golden/{name}/{g}.png"
        if golden not in paths:
            fail(f"{full}: names the golden image {golden}, which is not a path of the "
                 "template")
        elif paths[golden]:
            fail(f"{full}: names the golden image {golden}, which has substitute true, and "
                 "a golden image is copied byte for byte")
        elif golden in held:
            reading(f"{tid}/{golden}")
            why = png_problem(held[golden])
            if why:
                fail(f"{tid}/{golden}: not a golden image: {why}")


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# The sizes of a golden image, by STUDIO_CLI.md "The size of a golden image".
GOLDEN_SIZES = ((640, 480),)


def png_problem(data):
    """Why bytes are not a PNG of STUDIO_CLI.md "Golden images", or None:
    8 bits per channel, colour type 2, no alpha and no palette, and a size
    of GOLDEN_SIZES. It makes the three checks of "The size of a golden
    image" in their order: the length of each chunk against the file, the
    size of IHDR before it inflates a byte, then the pixel data inflated to
    its exact length."""
    if not data.startswith(PNG_SIGNATURE):
        return "no PNG signature"
    at, chunks = len(PNG_SIGNATURE), []
    while at < len(data):
        if at + 12 > len(data):
            return "a chunk is cut"
        n = int.from_bytes(data[at:at + 4], "big")
        kind = data[at + 4:at + 8]
        if n > len(data) - at - 12:
            return "a chunk is longer than the file"
        body = data[at + 8:at + 8 + n]
        if zlib.crc32(kind + body) != int.from_bytes(data[at + 8 + n:at + 12 + n], "big"):
            return f"the CRC of a {kind!r} chunk is wrong"
        chunks.append((kind, body))
        at += 12 + n
        if kind == b"IEND":
            break
    if at != len(data):
        return "bytes follow IEND"
    if not chunks or chunks[0][0] != b"IHDR" or len(chunks[0][1]) != 13:
        return "IHDR is not the first chunk"
    if chunks[-1][0] != b"IEND":
        return "no IEND chunk"
    hdr = chunks[0][1]
    w, h = int.from_bytes(hdr[0:4], "big"), int.from_bytes(hdr[4:8], "big")
    depth, colour, method, filt, interlace = hdr[8:13]
    if (w, h) not in GOLDEN_SIZES:
        sizes = ", ".join(f"{a} by {b}" for a, b in GOLDEN_SIZES)
        return f"the size is {w} by {h}, not {sizes}"
    if depth != 8 or colour != 2:
        return f"bit depth {depth} and colour type {colour}, not 8 and 2"
    if method != 0 or filt != 0 or interlace not in (0, 1):
        return "an unknown compression, filter or interlace method"
    kinds = [k for k, _ in chunks]
    for k in kinds[1:-1]:
        if k in (b"IHDR", b"IEND"):
            return f"a second {k.decode()} chunk"
        if k in (b"PLTE", b"tRNS"):
            return f"a {k.decode()} chunk, and the image has no palette and no alpha"
        if k != b"IDAT" and not k[0:1].islower():
            return f"an unknown critical chunk {k!r}"
    idat = [i for i, k in enumerate(kinds) if k == b"IDAT"]
    if not idat or idat != list(range(idat[0], idat[-1] + 1)):
        return "the IDAT chunks are missing or not consecutive"
    # The rows of each pass, as (bytes of a row, count). One pass when the
    # image is not interlaced.
    if interlace == 0:
        passes = [(1 + 3 * w, h)]
    else:
        passes = []
        for x0, y0, dx, dy in ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
                               (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)):
            pw, ph = (w - x0 + dx - 1) // dx, (h - y0 + dy - 1) // dy
            if pw and ph:
                passes.append((1 + 3 * pw, ph))
    want = sum(n * rows for n, rows in passes)
    # Each row starts with a filter type from 0 to 4. `row` is the offset of
    # the next row start in the inflated data.
    d, at, left = zlib.decompressobj(), [0, 0], list(passes)

    def take(out):
        """Why the next inflated bytes `out` break a row, or None."""
        got, row = at
        if got + len(out) > want:
            return "the pixel data is longer than the size says"
        # The row starts of one pass in `out` are one slice with a step, so
        # a chunk of tiny rows costs no loop in Python per row.
        while left and row < got + len(out):
            n, rows = left[0]
            k = min(rows, (got + len(out) - row + n - 1) // n)
            starts = out[row - got:row - got + (k - 1) * n + 1:n]
            if max(starts) > 4:
                bad = next(b for b in starts if b > 4)
                return f"a row starts with the filter type {bad}, not 0 to 4"
            row += k * n
            left[0] = (n, rows - k)
            if not left[0][1]:
                left.pop(0)
        at[:] = [got + len(out), row]
        return None

    try:
        for i in idat:
            buf = chunks[i][1]
            while buf:
                why = take(d.decompress(buf, 1 << 16))
                if why:
                    return why
                buf = d.unconsumed_tail
        why = take(d.flush())
        if why:
            return why
    except zlib.error as e:
        return f"the pixel data does not inflate: {e}"
    if at[0] != want or not d.eof:
        return "the pixel data is shorter than the size says"
    return None


def check_template_files(tid, files, held, fail):
    """SDK_PACKAGE.md "What the files of a template must hold", in the order
    of "The one check": the tokens of each file, template.robco, then each
    scenario file with its golden images. Also the two files of holotape-c
    that the spec gives byte for byte."""
    for path, substitute in files.items():
        data = held.get(path)
        if data is None:
            continue
        if substitute:
            for tok in dict.fromkeys(TOKEN_RE.findall(data)):
                if tok != NAME_TOKEN.encode():
                    fail(f"{tid}/{path}: holds the token {tok.decode()}, and only "
                         f"{NAME_TOKEN} is replaced")
        if tid == HOLOTAPE_C["id"] and path in HOLOTAPE_C_BYTES \
                and data != HOLOTAPE_C_BYTES[path]:
            fail(f"{tid}/{path}: not the file SDK_PACKAGE.md gives byte for byte")
    if files.get(TEMPLATE_MANIFEST) is False:
        fail(f"{tid}/{TEMPLATE_MANIFEST}: substitute is false, and the manifest of a "
             "template is substituted")
    if TEMPLATE_MANIFEST in held:
        # The first reading, then the two filled readings, with the shortest
        # and the longest name. A filled reading runs only after a clean
        # first reading, so one broken rule gives one line.
        seen = []

        def note(text):
            seen.append(text)
            fail(text)

        check_template_manifest(tid, "holotape", held[TEMPLATE_MANIFEST], files, held, note)
        for name in ("N", "N" * NAME_MAX):
            if not seen:
                check_template_manifest(tid, "holotape", held[TEMPLATE_MANIFEST], files,
                                        held, note, filled=name)
    for path, substitute in files.items():
        parts = path.split("/")
        if len(parts) == 2 and parts[0] == "tests" and parts[1].endswith(".toml") \
                and path in held:
            check_scenario(tid, path, held[path], substitute, files, held, fail)


KINDS = {
    "pipos": Kind("pipos", required=("abi", "tools", "firmware"), forbidden=(),
                  formats=FORMATS, requires_empty=False, built_from=("Pip-OS", "RobCo-Core"),
                  licences=pipos_licences, layout=pipos_layout, bounds=pipos_bounds),
    "templates": Kind("templates", required=(), forbidden=("abi", "tools", "firmware"),
                      formats=TEMPLATES_FORMATS, requires_empty=True,
                      built_from=("RobCo-Reel",), licences=templates_licences,
                      layout=templates_layout, bounds=templates_bounds),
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
    reading(args.zip)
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
            if key in seen:
                fail(f"{n}: the name comes twice")
            seen[key] = n
            # SDK_PACKAGE.md "The archive", the record: an install writes
            # RECORD at the root of the installed folder.
            if same_but_case(key, RECORD):
                fail(f"{n}: an entry named {RECORD} would clash with the install record")
            if kind == "file":
                names.append(n)
            base = key.rsplit("/", 1)[-1]
            if fold(base) in FIRMWARE_FILES:
                fail(f"{n}: a Pi firmware file is never part of a package")
        for _, text in case_twins(seen):
            fail(text)
        name_set = set(names)
        # A file cannot also be the folder of another entry. The files form
        # a tree of folded components, and each key walks it once.
        files_of = path_tree((k for k in seen if not seen[k].endswith("/")
                              and seen[k] in name_set), key=fold)
        for key in seen:
            depth = key.count("/")
            for i, node in enumerate(tree_nodes(files_of, key, key=fold)):
                if i < depth and None in node:
                    parent = "/".join(key.split("/")[:i + 1])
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
            if n in name_set and n not in info_of:
                info_of[n] = info
        data_of = {}

        def read(n, limit):
            """At most limit + 1 bytes of entry n, or None after a failure."""
            reading(n)
            try:
                with z.open(info_of[n]) as f:
                    data_of[n] = f.read(limit + 1)
            except READ_ERRORS as e:
                fail(f"{n}: cannot be read: {type(e).__name__}: {e}")

        listed, kind, doc = None, None, None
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
            bounds = kind.bounds(listed, fail) if kind else {}
            for n in names:
                if n == MANIFEST:
                    continue
                if n not in listed:
                    fail(f"{n}: in the archive and not listed in sdk.json files")
                    continue
                size = listed[n]["size"]
                top = bounds.get(n)
                if top == SKIP:
                    continue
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
                if p not in name_set:
                    fail(f"{p}: listed in sdk.json files and not in the archive")
            if kind is not None:
                dirs = [n.rstrip("/") for n in seen.values() if n.endswith("/")]
                kind.layout(listed, data_of, dirs, fail, doc)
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
                    help="the kind the package must be: a name in sdk.json that differs fails")
    ap.add_argument("--skip-short", action="store_true",
                    help="leave out a text under 4 characters with a note, not an error")
    args = ap.parse_args(argv)
    try:
        return check(args)
    except Error as e:
        print(f"sdk_check: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        # The last guard: no archive ends the checker with a traceback. The
        # line says the fault is the checker's, so it hides no bug of its own.
        # KeyboardInterrupt is no Exception, so it passes through.
        where = _reading[0] or args.zip
        print(f"FAIL: {where}: the checker itself failed while reading it, a fault of "
              f"sdk_check.py and not of the package: {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
