"""Unit tests for the templates kind of tools/sdk_check.py.

Each case writes a small templates package in the pytest temp folder, in
the layout of RobCo-Core's docs/spec/SDK_PACKAGE.md "The templates
package", checks that it passes, then breaks one rule and checks that the
checker names it.
"""

import contextlib
import copy
import hashlib
import io
import json
import os
import struct
import sys
import zipfile
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sdk_check as pkg  # noqa: E402

COMMIT = "3" * 40


def png(w=640, h=480, depth=8, colour=2, interlace=0, extra=(), raw=None):
    """A PNG of w x h black pixels, or of the given filtered rows `raw`."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    if raw is None:
        raw = b"".join(b"\0" + bytes(3 * w) for _ in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, depth, colour, 0, 0, interlace)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + b"".join(chunk(k, b) for k, b in extra)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


# The good golden image, 640 by 480, built once: its rows are about 922 KB.
PNG = png()
# One plain row of a 640 by 480 image: filter type 0 and 640 black pixels.
ROW = b"\0" + bytes(3 * 640)
# The rows of an interlaced 640 by 480 image: seven passes, as (pixels, rows).
ADAM7 = ((80, 60), (80, 60), (160, 60), (160, 120), (320, 120), (320, 240), (640, 240))
INTERLACED_RAW = b"".join(b"\0" + bytes(3 * pw) for pw, ph in ADAM7 for _ in range(ph))


OTHER_TOML = (b'format = 1\n\n[project]\nname = "@NAME@"\nversion = "1.0.0"\n'
              b'kind = "holotape"\nsubtype = "game"\n\n[target]\nplatform = "pipos"\n'
              b'abi = "1.4"\n\n[build]\nsources = ["a.c"]\n')


def good_files():
    """The files of a good package but sdk.json, by path."""
    files = {
        "LICENSES/MIT.txt": b"MIT License\n",
        "holotape-c/icon.pbm": b"P1\n32 32\n" + b"0" * 1024 + b"\n",
        "holotape-c/template.robco": pkg.HOLOTAPE_C_BYTES["template.robco"],
        "holotape-c/src/main.c": b"/* SPDX-License-Identifier: MIT */\n#include <pipos/pip.h>\n",
        "holotape-c/tests/golden/start/ready.png": PNG,
        "holotape-c/tests/start.toml": pkg.HOLOTAPE_C_BYTES["tests/start.toml"],
    }
    return files


def good_index():
    return {"format": 1, "templates": [copy.deepcopy(pkg.HOLOTAPE_C)]}


def good_doc():
    return {
        "format": 1,
        "name": "templates",
        "version": "0.1.0",
        "built_from": [{"repo": "RobCo-Reel", "commit": COMMIT}],
        "formats": {"templates": 1, "project": 1, "scenario": 1},
        "requires": [],
        "licences": [{"paths": [""], "spdx": "MIT"}],
    }


def write(tmp, files=None, index=None, doc=None, name="templates-0.1.0.zip", raw_index=None):
    """A package of `files` plus templates.json from `index` (or the bytes
    raw_index) and sdk.json from `doc`, with `files` listed. Returns its path."""
    files = dict(good_files() if files is None else files)
    if raw_index is not None:
        files["templates.json"] = raw_index
    elif index is not False:
        files["templates.json"] = json.dumps(good_index() if index is None else index).encode()
    doc = good_doc() if doc is None else doc
    order = sorted(files, key=lambda p: p.encode())
    doc["files"] = [{"path": p, "size": len(files[p]),
                     "sha256": hashlib.sha256(files[p]).hexdigest()} for p in order]
    out = tmp / name
    with zipfile.ZipFile(out, "w") as z:
        for p, data in [("sdk.json", json.dumps(doc).encode())] + [(p, files[p]) for p in order]:
            info = zipfile.ZipInfo(p, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data)
    return out


def check(path, *extra):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        status = pkg.main([str(path), *extra])
    return status, out.getvalue()


def assert_fails(path, text, *extra):
    status, out = check(path, *extra)
    assert status == 1, out
    assert f"FAIL: {text}" in out, out
    return out


# ---- the package as a whole ----------------------------------------------------------

def test_good_package_passes(tmp_path):
    status, out = check(write(tmp_path))
    assert status == 0, out
    assert out.startswith("ok:")


def test_requires_may_be_absent(tmp_path):
    doc = good_doc()
    del doc["requires"]
    status, out = check(write(tmp_path, doc=doc))
    assert status == 0, out


def test_unknown_name_names_the_kinds(tmp_path):
    doc = good_doc()
    doc["name"] = "deitrix"
    out = assert_fails(write(tmp_path, doc=doc, name="deitrix-0.1.0.zip"),
                       "sdk.json: name is not pipos or templates, the kinds this checker knows")
    assert "templates.json" not in out


def test_kind_does_not_stand_in_for_an_unknown_name(tmp_path):
    doc = good_doc()
    doc["name"] = "deitrix"
    out = assert_fails(write(tmp_path, doc=doc, name="deitrix-0.1.0.zip"),
                       "sdk.json: name is not templates, the kind --kind asks for",
                       "--kind", "templates")
    assert "sdk.json: name is not pipos or templates" in out and "templates.json" not in out


def test_kind_forced_against_the_name(tmp_path):
    path = write(tmp_path)
    out = assert_fails(path, "sdk.json: name is not pipos, the kind --kind asks for",
                       "--kind", "pipos")
    # The templates rules still apply, not the pipos ones.
    assert out.count("FAIL") == 1 and "abi is missing" not in out, out
    status, out = check(path, "--kind", "templates")
    assert status == 0, out


@pytest.mark.parametrize("field,value", [
    ("abi", "0.1"),
    ("tools", [{"name": "gcc", "version": "1"}, {"name": "qemu", "version": "1"}]),
    ("firmware", {}),
])
def test_pipos_field_must_be_absent(tmp_path, field, value):
    doc = good_doc()
    doc[field] = value
    assert_fails(write(tmp_path, doc=doc), f"sdk.json: {field} must be absent in a templates package")


@pytest.mark.parametrize("formats", [
    {"templates": 1, "project": 1},
    {"templates": 1, "project": 1, "scenario": 2},
    {"templates": 1, "project": 1, "scenario": 1, "rimg": 1},
])
def test_formats(tmp_path, formats):
    doc = good_doc()
    doc["formats"] = formats
    assert_fails(write(tmp_path, doc=doc), "sdk.json: formats is not right")


def test_requires_not_empty(tmp_path):
    doc = good_doc()
    doc["requires"] = [{"name": "pipos", "abi": "1.4"}]
    assert_fails(write(tmp_path, doc=doc), "sdk.json: requires is not empty")


@pytest.mark.parametrize("built_from", [
    [{"repo": "Pip-OS", "commit": COMMIT}],
    [{"repo": "RobCo-Reel", "commit": COMMIT}, {"repo": "RobCo-Core", "commit": COMMIT}],
])
def test_built_from_is_reel(tmp_path, built_from):
    doc = good_doc()
    doc["built_from"] = built_from
    assert_fails(write(tmp_path, doc=doc), "sdk.json: built_from is not RobCo-Reel, one entry each with its commit")


def test_built_from_reel_twice(tmp_path):
    doc = good_doc()
    doc["built_from"].append({"repo": "RobCo-Reel", "commit": "4" * 40})
    assert_fails(write(tmp_path, doc=doc), "sdk.json: built_from names RobCo-Reel twice")


@pytest.mark.parametrize("formats,text", [
    ({"templates": 1, "project": 1, "scenario": 1, "rimg": 1},
     "rimg is a format a templates package does not carry"),
    ({"templates": 1, "project": 1}, "scenario is missing, and a templates package carries it"),
])
def test_formats_known_and_missing(tmp_path, formats, text):
    doc = good_doc()
    doc["formats"] = formats
    assert_fails(write(tmp_path, doc=doc), f"sdk.json: formats is not right: {text}")


def test_licence_not_mit(tmp_path):
    doc = good_doc()
    doc["licences"] = [{"paths": [""], "spdx": "Apache-2.0"}]
    assert_fails(write(tmp_path, doc=doc),
                 "sdk.json: licences is not MIT for every path of a templates package")


def test_licence_leaves_a_path_out(tmp_path):
    doc = good_doc()
    doc["licences"] = [{"paths": ["holotape-c", "LICENSES"], "spdx": "MIT"}]
    assert_fails(write(tmp_path, doc=doc), "sdk.json: licences: no prefix covers templates.json")


@pytest.mark.parametrize("licences,text", [
    ([{"paths": [""], "spdx": "MIT AND LicenseRef-X"}],
     "licences is not MIT for every path of a templates package"),
    ([{"paths": [""], "spdx": "MIT"}, {"paths": ["holotape-c/src"], "spdx": "GPL-3.0-only"}],
     "licences[1]: GPL-3.0-only is a GPL licence"),
    ([{"paths": ["holotape"], "spdx": "MIT"}, {"paths": [""], "spdx": "MIT"}],
     "licences: the prefix 'holotape' covers no path of files"),
])
def test_templates_licence_rules(tmp_path, licences, text):
    doc = good_doc()
    doc["licences"] = licences
    assert_fails(write(tmp_path, doc=doc), f"sdk.json: {text}")


def test_licence_per_prefix_passes(tmp_path):
    doc = good_doc()
    doc["licences"] = [{"paths": ["holotape-c", "LICENSES", "templates.json"], "spdx": "MIT"}]
    status, out = check(write(tmp_path, doc=doc))
    assert status == 0, out


def test_rules_of_every_package_still_apply(tmp_path):
    path = write(tmp_path, name="templates-0.2.0.zip")
    assert_fails(path, "templates-0.2.0.zip: the file name is not <name>-<version>.zip")


# ---- layout of templates -------------------------------------------------------------

@pytest.mark.parametrize("path", ["LICENSES/MIT.txt"])
def test_licence_file_missing(tmp_path, path):
    files = good_files()
    del files[path]
    assert_fails(write(tmp_path, files=files),
                 f"{path}: the templates layout needs it and sdk.json does not list it")


def test_index_missing(tmp_path):
    assert_fails(write(tmp_path, index=False),
                 "templates.json: the templates layout needs it and sdk.json does not list it")


@pytest.mark.parametrize("path", ["README.md", "LICENSES/GPL.txt", "Holotape-c/x.c", "other/x.c"])
def test_file_outside_layout(tmp_path, path):
    files = good_files()
    files[path] = b"x"
    assert_fails(write(tmp_path, files=files), f"{path}: not a file of the templates layout")


def test_unlisted_file_under_a_template(tmp_path):
    files = good_files()
    files["holotape-c/src/extra.c"] = b"int x;\n"
    assert_fails(write(tmp_path, files=files),
                 "holotape-c/src/extra.c: under holotape-c/ and not listed in its files")


def test_listed_file_missing(tmp_path):
    files = good_files()
    del files["holotape-c/icon.pbm"]
    assert_fails(write(tmp_path, files=files),
                 "templates.json: holotape-c/icon.pbm: listed and the package does not hold it")


# ---- templates.json ------------------------------------------------------------------

@pytest.mark.parametrize("raw,text", [
    (b"{not json", "templates.json: not UTF-8 JSON"),
    (b'{"format": "\xff"}', "templates.json: not UTF-8 JSON"),
    (b"[]", "templates.json: the top value is not an object"),
    (b'{"format": 1, "templates": [], "x": "\\ud800"}', "templates.json: the string"),
])
def test_index_that_does_not_parse(tmp_path, raw, text):
    assert_fails(write(tmp_path, raw_index=raw), text)


def second(tid="other"):
    return {"id": tid, "title": "Other", "description": "Another one.", "kind": "holotape",
            "files": [{"path": "a.c", "substitute": False},
                      {"path": "template.robco", "substitute": True}]}


def files_with_second(tid="other"):
    files = good_files()
    files[f"{tid}/a.c"] = b"int a;\n"
    files[f"{tid}/template.robco"] = OTHER_TOML
    return files


INDEX_ROWS = [
    ("extra top field", lambda d: d.update(x=1), "templates.json: field 'x' is not one the spec defines"),
    ("format 2", lambda d: d.update(format=2), "templates.json: format is not 1"),
    ("format true", lambda d: d.update(format=True), "templates.json: format is not 1"),
    ("no format", lambda d: d.pop("format"), "templates.json: format is not 1"),
    ("no templates", lambda d: d.update(templates=[]),
     "templates.json: templates is not an array of one or more templates"),
    ("template not object", lambda d: d["templates"].append(3),
     "templates.json: templates[1] is not an object"),
    ("extra template field", lambda d: d["templates"][0].update(x=1),
     "templates.json: templates[0]: field 'x' is not one the spec defines"),
    ("id upper case", lambda d: d["templates"][0].update(id="Holotape-c"),
     "templates.json: templates[0]: id is not 1 to 32"),
    ("id digit first", lambda d: d["templates"][0].update(id="1tape"),
     "templates.json: templates[0]: id is not 1 to 32"),
    ("id too long", lambda d: d["templates"][0].update(id="a" * 33),
     "templates.json: templates[0]: id is not 1 to 32"),
    ("title empty", lambda d: d["templates"][0].update(title=""),
     "templates.json: holotape-c: title is not 1 to 64 bytes from 0x20 to 0x7E"),
    ("title long", lambda d: d["templates"][0].update(title="t" * 65),
     "templates.json: holotape-c: title is not 1 to 64 bytes from 0x20 to 0x7E"),
    ("title not ascii", lambda d: d["templates"][0].update(title="Holotape é"),
     "templates.json: holotape-c: title is not 1 to 64 bytes from 0x20 to 0x7E"),
    ("description long", lambda d: d["templates"][0].update(description="d" * 201),
     "templates.json: holotape-c: description is not 1 to 200 bytes from 0x20 to 0x7E"),
    ("no description", lambda d: d["templates"][0].pop("description"),
     "templates.json: holotape-c: description is not 1 to 200 bytes from 0x20 to 0x7E"),
    ("kind not string", lambda d: d["templates"][0].update(kind=1),
     "templates.json: holotape-c: kind is not holotape"),
    ("kind rom", lambda d: d["templates"][0].update(kind="rom"),
     "templates.json: holotape-c: kind is not holotape"),
    ("files not array", lambda d: d["templates"][0].update(files={}),
     "templates.json: holotape-c: files is not an array"),
    ("file without substitute", lambda d: d["templates"][0]["files"][0].pop("substitute"),
     "templates.json: holotape-c: files[0] is not a path and a boolean substitute"),
    ("substitute not boolean", lambda d: d["templates"][0]["files"][0].update(substitute=0),
     "templates.json: holotape-c: files[0] is not a path and a boolean substitute"),
    ("extra file field", lambda d: d["templates"][0]["files"][0].update(mode=1),
     "templates.json: holotape-c: files[0]: field 'mode' is not one the spec defines"),
    ("files out of order", lambda d: d["templates"][0]["files"].reverse(),
     "templates.json: holotape-c: files: tests/golden/start/ready.png is not after tests/start.toml"),
    ("holotape-c entry differs", lambda d: d["templates"][0].update(title="Other title"),
     "templates.json: holotape-c: the entry is not the one SDK_PACKAGE.md gives"),
]


@pytest.mark.parametrize("change,text", [(c, t) for _, c, t in INDEX_ROWS],
                         ids=[n for n, _, _ in INDEX_ROWS])
def test_index_breaks(tmp_path, change, text):
    index = good_index()
    change(index)
    assert_fails(write(tmp_path, index=index), text)


@pytest.mark.parametrize("path,why", [
    ("../a.c", "has an empty, . or .. component"),
    ("src//a.c", "has an empty, . or .. component"),
    ("/a.c", "is absolute"),
    ("C:a.c", "starts with a drive letter"),
    ("src\\a.c", "uses \\ as a separator"),
    ("@NAME@.c", "has the part '@NAME@.c', which holds a character outside the 66"),
    ("src/my file.c", "has the part 'my file.c', which holds a character outside the 66"),
    ("src/caf\u00e9.c", "has the part 'caf\u00e9.c', which holds a character outside the 66"),
    ("src/aux.c", "has the part 'aux.c', which is a device name of Windows"),
    ("src/COM0.c", "has the part 'COM0.c', which is a device name of Windows"),
    ("src/a.", "has the part 'a.', which ends with a dot or a space"),
])
def test_template_path_rules(tmp_path, path, why):
    index = good_index()
    index["templates"].append(second())
    index["templates"][1]["files"] = [{"path": path, "substitute": False},
                                      {"path": "template.robco", "substitute": True}]
    assert_fails(write(tmp_path, files=files_with_second(), index=index),
                 f"templates.json: other: files: {path!r}: the path {why}")


def test_template_paths_differ_only_in_case(tmp_path):
    index = good_index()
    index["templates"].append(second())
    index["templates"][1]["files"] = [{"path": "A.c", "substitute": False},
                                      {"path": "a.c", "substitute": False},
                                      {"path": "template.robco", "substitute": True}]
    files = files_with_second()
    files["other/A.c"] = b"x"
    out = assert_fails(write(tmp_path, files=files, index=index),
                       "templates.json: other: files: a.c differs only in case from A.c")
    assert "sdk.json: files: other/a.c differs only in case" in out


def test_template_folders_differ_only_in_case(tmp_path):
    index = good_index()
    index["templates"].append(second())
    index["templates"][1]["files"] = [{"path": "Src/a.c", "substitute": False},
                                      {"path": "a.c", "substitute": False},
                                      {"path": "src/b.c", "substitute": False},
                                      {"path": "template.robco", "substitute": True}]
    files = files_with_second()
    files["other/Src/a.c"] = files["other/src/b.c"] = b"x"
    assert_fails(write(tmp_path, files=files, index=index),
                 "templates.json: other: files: src/b.c: src differs only in case from Src "
                 "of Src/a.c")


def test_template_folder_beside_licenses(tmp_path):
    index = good_index()
    t = second("licenses")
    index["templates"].append(t)
    out = assert_fails(write(tmp_path, files=files_with_second("licenses"), index=index),
                       "licenses/a.c: licenses differs only in case from LICENSES of "
                       "LICENSES/MIT.txt")
    assert "sdk.json: files: licenses/a.c: licenses differs only in case" in out, out


def test_second_template_passes(tmp_path):
    index = good_index()
    index["templates"].append(second())
    status, out = check(write(tmp_path, files=files_with_second(), index=index))
    assert status == 0, out


def test_templates_out_of_order(tmp_path):
    index = good_index()
    index["templates"].insert(0, second("zeta"))
    assert_fails(write(tmp_path, files=files_with_second("zeta"), index=index),
                 "templates.json: holotape-c is not after zeta in byte order of id")


def test_template_id_twice(tmp_path):
    index = good_index()
    index["templates"].append(copy.deepcopy(pkg.HOLOTAPE_C))
    assert_fails(write(tmp_path, index=index),
                 "templates.json: holotape-c is not after holotape-c in byte order of id")


# ---- tokens and the files of holotape-c ----------------------------------------------

def test_other_token_in_a_substituted_file(tmp_path):
    files = good_files()
    files["holotape-c/template.robco"] += b"# @TITLE@\n"
    out = assert_fails(write(tmp_path, files=files),
                       "holotape-c/template.robco: holds the token @TITLE@, and only @NAME@ is replaced")
    assert out.count("@TITLE@") == 1


def test_token_in_a_copied_file_passes(tmp_path):
    files = good_files()
    files["holotape-c/src/main.c"] += b"/* @TITLE@ */\n"
    status, out = check(write(tmp_path, files=files))
    assert status == 0, out


@pytest.mark.parametrize("path", ["template.robco", "tests/start.toml"])
def test_holotape_c_file_not_byte_for_byte(tmp_path, path):
    files = good_files()
    files[f"holotape-c/{path}"] = files[f"holotape-c/{path}"].replace(b"\n", b"\r\n")
    assert_fails(write(tmp_path, files=files),
                 f"holotape-c/{path}: not the file SDK_PACKAGE.md gives byte for byte")


# ---- folder entries --------------------------------------------------------------------

def add_dirs(path, *dirs):
    """Append empty folder entries to the archive at `path`."""
    import zipfile
    with zipfile.ZipFile(path, "a") as z:
        for d in dirs:
            z.writestr(zipfile.ZipInfo(d), b"")
    return path


def test_folders_of_the_layout_pass(tmp_path):
    path = add_dirs(write(tmp_path), "LICENSES/", "holotape-c/", "holotape-c/src/",
                    "holotape-c/tests/golden/")
    status, out = check(path)
    assert status == 0, out


@pytest.mark.parametrize("folder", ["unlisted/", "holotape-c/docs/", "LICENSES/x/", "other/"])
def test_folder_outside_the_layout(tmp_path, folder):
    assert_fails(add_dirs(write(tmp_path), folder),
                 f"{folder}: a folder outside the templates layout")


# ---- path rules and limits -------------------------------------------------------------

@pytest.mark.parametrize("path,why", [
    ("robco.lock", "starts with robco.lock, a name only the tool writes in a project"),
    ("ROBCO.LOCK", "starts with ROBCO.LOCK"),
    ("build/x.c", "starts with build"),
    ("Build/x", "starts with Build"),
    ("build", "starts with build"),
    ("-x.c", "has a component that starts with -"),
    ("src/-a.c", "has a component that starts with -"),
])
def test_reserved_and_option_paths(tmp_path, path, why):
    index = good_index()
    index["templates"].append(second())
    index["templates"][1]["files"].insert(0, {"path": path, "substitute": False})
    index["templates"][1]["files"].sort(key=lambda f: f["path"].encode())
    files = files_with_second()
    files[f"other/{path}"] = b"x"
    assert_fails(write(tmp_path, files=files, index=index),
                 f"templates.json: other: files: {path!r}: the path {why}")


@pytest.mark.parametrize("path", ["builds/x.c", "src/build", "robco.lock.c", "a-b.c"])
def test_paths_near_the_reserved_names_pass(tmp_path, path):
    index = good_index()
    index["templates"].append(second())
    index["templates"][1]["files"].append({"path": path, "substitute": False})
    index["templates"][1]["files"].sort(key=lambda f: f["path"].encode())
    files = files_with_second()
    files[f"other/{path}"] = b"x"
    status, out = check(write(tmp_path, files=files, index=index))
    assert status == 0, out


@pytest.mark.parametrize("manifest", [None, "Template.robco", "src/template.robco",
                                      "robco.toml", "Robco.toml", "src/robco.toml"])
def test_template_robco_is_required(tmp_path, manifest):
    index = good_index()
    index["templates"].append(second())
    files = files_with_second()
    del files["other/template.robco"]
    index["templates"][1]["files"] = [{"path": "a.c", "substitute": False}]
    if manifest:
        index["templates"][1]["files"].append({"path": manifest, "substitute": True})
        index["templates"][1]["files"].sort(key=lambda f: f["path"].encode())
        files[f"other/{manifest}"] = OTHER_TOML
    assert_fails(write(tmp_path, files=files, index=index),
                 "templates.json: other: files does not list template.robco at the root")


@pytest.mark.parametrize("path", ["a.robco", "B.ROBCO", "src/x.Robco", "d/e/f.rObCo",
                                  "src/template.robco", "Template.robco"])
def test_second_robco_file_is_refused(tmp_path, path):
    """SDK_PACKAGE.md "templates.json", reserved names: no path but
    template.robco has a last component that ends in .robco, in any case."""
    index = good_index()
    index["templates"].append(second())
    index["templates"][1]["files"].append({"path": path, "substitute": False})
    index["templates"][1]["files"].sort(key=lambda f: f["path"].encode())
    files = files_with_second()
    files[f"other/{path}"] = b"x"
    assert_fails(write(tmp_path, files=files, index=index),
                 f"templates.json: other: files: {path!r}: the path ends in .robco, "
                 "and only the manifest template.robco at the root may")


def test_robco_folder_is_no_manifest_name(tmp_path):
    """Only the last component counts: a folder named x.robco is fine."""
    index = good_index()
    index["templates"].append(second())
    index["templates"][1]["files"].append({"path": "x.robco/a.c", "substitute": False})
    index["templates"][1]["files"].sort(key=lambda f: f["path"].encode())
    files = files_with_second()
    files["other/x.robco/a.c"] = b"x"
    status, out = check(write(tmp_path, files=files, index=index))
    assert status == 0, out


@pytest.mark.parametrize("extra,ok", [(0, True), (1, False)])
def test_templates_json_limit(tmp_path, extra, ok):
    raw = json.dumps(good_index()).encode()
    raw += b" " * ((1 << 20) - len(raw) + extra)
    status, out = check(write(tmp_path, raw_index=raw))
    if ok:
        assert status == 0, out
    else:
        assert f"FAIL: templates.json: sdk.json says {(1 << 20) + 1} bytes, over the limit " \
               f"of {1 << 20} bytes, so it is not read" in out, out


@pytest.mark.parametrize("extra,ok", [(0, True), (1, False)])
def test_template_file_limit(tmp_path, monkeypatch, extra, ok):
    monkeypatch.setattr(pkg, "TEMPLATE_FILE_MAX", 2000)
    files = good_files()
    files["holotape-c/src/main.c"] += b" " * (2000 - len(files["holotape-c/src/main.c"]) + extra)
    status, out = check(write(tmp_path, files=files))
    assert (status == 0) == ok, out
    if not ok:
        assert "FAIL: holotape-c/src/main.c: sdk.json says 2001 bytes, over the limit" in out


@pytest.mark.parametrize("top,ok", [(5, True), (4, False)])
def test_template_count_limit(tmp_path, monkeypatch, top, ok):
    monkeypatch.setattr(pkg, "TEMPLATE_FILES_MAX", top)
    status, out = check(write(tmp_path))
    assert (status == 0) == ok, out
    if not ok:
        assert "FAIL: holotape-c/: holds 5 files, over the limit of 4, so none is read" in out
        assert "FAIL: templates.json: holotape-c: files lists 5 files, over the limit" in out


@pytest.mark.parametrize("delta,ok", [(0, True), (-1, False)])
def test_template_bytes_limit(tmp_path, monkeypatch, delta, ok):
    total = sum(len(d) for p, d in good_files().items() if p.startswith("holotape-c/"))
    monkeypatch.setattr(pkg, "TEMPLATE_BYTES_MAX", total + delta)
    status, out = check(write(tmp_path))
    assert (status == 0) == ok, out
    if not ok:
        assert f"FAIL: holotape-c/: sdk.json says {total} bytes in all" in out


@pytest.mark.parametrize("field,value,ok", [
    ("title", "t" * 64, True), ("title", " ~", True), ("title", "a\x7f", False),
    ("title", "a\x1f", False), ("description", "d" * 200, True), ("description", "", False),
    ("description", "d\n", False),
])
def test_title_and_description_bytes(tmp_path, field, value, ok):
    index = good_index()
    index["templates"].append(second())
    index["templates"][1][field] = value
    status, out = check(write(tmp_path, files=files_with_second(), index=index))
    assert (status == 0) == ok, out


def test_format_equals_formats_templates(tmp_path):
    doc = good_doc()
    doc["formats"]["templates"] = 2
    assert_fails(write(tmp_path, doc=doc),
                 "templates.json: format is not templates in formats of sdk.json")


# ---- what the files of a template must hold --------------------------------------------

def other(tmp_path, toml=OTHER_TOML, extra=None, substitute=True):
    """The package with a second template whose template.robco is `toml`, plus
    the files `extra`, {path: (bytes, substitute)}."""
    index = good_index()
    t = second()
    t["files"] = [{"path": "a.c", "substitute": False},
                  {"path": "template.robco", "substitute": substitute}]
    files = files_with_second()
    files["other/template.robco"] = toml
    for p, (data, sub) in (extra or {}).items():
        t["files"].append({"path": p, "substitute": sub})
        files[f"other/{p}"] = data
    t["files"].sort(key=lambda f: f["path"].encode())
    index["templates"].append(t)
    return write(tmp_path, files=files, index=index)


def toml_with(old, new):
    assert old in OTHER_TOML
    return OTHER_TOML.replace(old, new, 1)


ICON_P4 = b"P4\n32 32\n" + bytes(128)

MANIFEST_ROWS = [
    ("name", toml_with(b'name = "@NAME@"', b'name = "PIPES"'),
     "project.name is not exactly @NAME@"),
    ("no name", toml_with(b'name = "@NAME@"\n', b""), "project.name is missing"),
    ("title long", toml_with(b'version', b'title = "' + b"t" * 57 + b'@NAME@"\nversion'),
     "project.title is not 0 to 64 bytes"),
    ("title tab", toml_with(b'version', b'title = "a\\tb"\nversion'),
     "project.title is not 0 to 64 bytes"),
    ("title not string", toml_with(b'version', b"title = 1\nversion"),
     "project.title is not a string"),
    ("version Y", toml_with(b'"1.0.0"', b'"1.256.0"'), "project.version is not X.Y.Z"),
    ("version two parts", toml_with(b'"1.0.0"', b'"1.0"'), "project.version is not X.Y.Z"),
    ("version token", toml_with(b'"1.0.0"', b'"@NAME@"'), "project.version is not X.Y.Z"),
    ("version int", toml_with(b'"1.0.0"', b"100"), "project.version is not a string"),
    ("kind rom", toml_with(b'kind = "holotape"', b'kind = "rom"'),
     "project.kind is not holotape, the kind of the template in templates.json"),
    ("no subtype", toml_with(b'subtype = "game"\n', b""), "project.subtype is not game or utility"),
    ("subtype tool", toml_with(b'"game"', b'"tool"'), "project.subtype is not game or utility"),
    ("icon not listed", toml_with(b'subtype = "game"', b'subtype = "game"\nicon = "icon.pbm"'),
     "project.icon icon.pbm is not a path of the template"),
    ("icon path", toml_with(b'subtype = "game"', b'subtype = "game"\nicon = "../icon.pbm"'),
     "project.icon '../icon.pbm' has an empty, . or .. component"),
    ("icon backslash", toml_with(b'subtype = "game"', b'subtype = "game"\nicon = "a\\\\b.pbm"'),
     "project.icon 'a\\\\b.pbm' holds \\"),
    ("platform", toml_with(b'"pipos"', b'"uos"'), "target.platform is not pipos"),
    ("abi zero", toml_with(b'"1.4"', b'"1.04"'), "target.abi is not MAJOR.MINOR"),
    ("abi major", toml_with(b'"1.4"', b'"%d.0"' % (max(map(int, pkg.target_abi_majors())) + 1)),
     "target.abi is not MAJOR.MINOR"),
    ("no target", toml_with(b'[target]\nplatform = "pipos"\nabi = "1.4"\n', b""),
     "target.platform is missing"),
    ("backend make", toml_with(b"[build]\n", b'[build]\nbackend = "make"\n'),
     'unknown key build.backend = "make"'),
    ("backend int", toml_with(b"[build]\n", b"[build]\nbackend = 1\n"),
     "build.backend is not a string"),
    ("no sources", toml_with(b'sources = ["a.c"]', b"sources = []"),
     "build.sources holds 0 patterns, 1 to 256 allowed"),
    ("257 sources", toml_with(b'sources = ["a.c"]', b"sources = [" + b'"a.c",' * 257 + b"]"),
     "build.sources holds 257 patterns"),
    ("source matches nothing", toml_with(b'["a.c"]', b'["b.c"]'),
     "build.sources pattern 'b.c' matches no path of the template"),
    ("source matches template.robco", toml_with(b'["a.c"]', b'["*"]'),
     "build.sources pattern '*' matches template.robco, which is no .c file"),
    ("default sources", toml_with(b'sources = ["a.c"]\n', b""),
     "build.sources pattern 'src/*.c' matches no path of the template"),
    ("source with space", toml_with(b'["a.c"]', b'["my *.c"]'),
     "build.sources pattern 'my *.c' has the part 'my _.c'"),
    ("device stem pattern", toml_with(b'["a.c"]', b'["aux.*"]'),
     "build.sources pattern 'aux.*' has the part 'aux._'"),
    ("unknown key", toml_with(b'subtype = "game"', b'subtype = "game"\ntitel = "x"'),
     "unknown key project.titel"),
    ("unknown table", OTHER_TOML + b"\n[asset]\nx = 1\n", "unknown key asset"),
    ("format 2", toml_with(b"format = 1", b"format = 2"), "format 2 is not one this checker knows"),
    ("no format", toml_with(b"format = 1\n", b""), "format is not a positive integer"),
    ("TOML 1.1 form", toml_with(b'[target]\nplatform = "pipos"\nabi = "1.4"\n',
                                b'target = {\n  platform = "pipos",\n  abi = "1.4",\n}\n'),
     "not TOML in UTF-8"),
    ("not UTF-8", OTHER_TOML + b"# \xff\n", "not TOML in UTF-8"),
]


@pytest.mark.parametrize("toml,text", [(t, x) for _, t, x in MANIFEST_ROWS],
                         ids=[n for n, _, _ in MANIFEST_ROWS])
def test_template_manifest_rules(tmp_path, toml, text):
    assert_fails(other(tmp_path, toml), f"other/template.robco: {text}")


@pytest.mark.parametrize("toml", [
    toml_with(b'version', b'title = "' + b"t" * 56 + b'@NAME@"\nversion'),
    toml_with(b'version', b'title = ""\nversion'),
    toml_with(b'"1.0.0"', b'"65535.255.255"'),
    toml_with(b'"1.0.0"', b'"1.02.3"'),
    toml_with(b'"1.4"', b'"1.65535"'),
    toml_with(b'["a.c"]', b'["*.c"]'),
    toml_with(b'["a.c"]', b"[" + b'"a.c",' * 256 + b"]"),
    toml_with(b"[build]\n", b'[build]\nbackend = "robco"\n'),
    toml_with(b'["a.c"]', b'["a*"]'),
], ids=["title 64 with the name", "empty title", "largest version", "leading zero",
        "largest abi minor", "star", "256 patterns", "backend robco", "star at the end"])
def test_template_manifests_that_pass(tmp_path, toml):
    status, out = check(other(tmp_path, toml))
    assert status == 0, out


# STUDIO_PROJECT.md "Syntax", rule 4 and the wildcard: the patterns of its
# table, then the edges on each side.
@pytest.mark.parametrize("pattern,ok", [
    ("src/*.c", True), ("con*.c", True), ("*ux.c", True), ("aux.*", False), ("*.", False),
    ("my *.c", False), ("s*/main.c", False),
    ("*", True), ("aux*", True), ("*aux", True), ("con.*", False), ("**.c", True),
    ("a.*.", False), ("lpt1*", True), ("lpt1.*", False),
])
def test_pattern_reads_star_as_underscore(pattern, ok):
    assert (pkg.manifest_path_problem(pattern, pattern=True) is None) == ok


# A number of thousands of digits gives one failure line, never a
# traceback. int() refuses more than 4300 digits from Python 3.11.
BIG = b"9" * 5000


@pytest.mark.parametrize("toml,text", [
    (toml_with(b'"1.0.0"', b'"' + BIG + b'.0.0"'), "project.version is not X.Y.Z"),
    (toml_with(b'"1.0.0"', b'"1.' + BIG + b'.0"'), "project.version is not X.Y.Z"),
    (toml_with(b'"1.0.0"', b'"1.0.' + b"0" * 5000 + b'256"'), "project.version is not X.Y.Z"),
    (toml_with(b'"1.0.0"', b'"' + b"0" * 5000 + b'65535.0.' + b"0" * 5000 + b'255"'), None),
    (toml_with(b'"1.0.0"', b'"' + b"0" * 5000 + b'.0.0"'), None),
    (toml_with(b"format = 1", b"format = " + BIG), "other/template.robco: "),
    (OTHER_TOML + b"# " + BIG + b"\n", None),
])
def test_long_numbers_in_a_template_manifest(tmp_path, toml, text):
    status, out = check(other(tmp_path, toml))
    if text is None:
        assert status == 0, out
    else:
        assert status == 1 and out.count("FAIL:") == 1 and text in out, out


def test_long_number_in_a_scenario(tmp_path):
    files = good_files()
    files["holotape-c/tests/start.toml"] = b"format = 1\ntimeout_ms = " + BIG + b"\n"
    status, out = check(write(tmp_path, files=files))
    assert status == 1 and "FAIL: holotape-c/tests/start.toml: " in out, out


@pytest.mark.parametrize("icon,ok", [
    (ICON_P4, True), (bytes(128), True), (b"P1\n32 32\n" + b"0" * 1024, True),
    (b"P1\n+32 32\n" + b"0" * 1024, False), (b"P4\n32 31\n" + bytes(124), False),
    (b"P1\n32 32\n" + b"0" * 1023, False), (b"GIF89a", False),
])
def test_template_icon_rules(tmp_path, icon, ok):
    toml = toml_with(b'subtype = "game"', b'subtype = "game"\nicon = "icon.pbm"')
    status, out = check(other(tmp_path, toml, {"icon.pbm": (icon, False)}))
    assert (status == 0) == ok, out
    if not ok:
        assert "FAIL: other/icon.pbm: breaks the icon rules" in out, out


# SDK_PACKAGE.md "What the files of a template must hold", the filled
# readings: template.robco as it stands, then with N and with NNNNNNNN.
FILLED_ROWS = [
    ("escaped token", toml_with(b'name = "@NAME@"', b'name = "\\u0040NAME@"'),
     "with the name N: project.name is not N, the name put in"),
    ("literal string", toml_with(b'name = "@NAME@"', b"name = '@NAME@'"), None),
    ("token in a comment", OTHER_TOML + b"# @NAME@ was here\n", None),
    ("title with two tokens", toml_with(b"version", b'title = "@NAME@ @NAME@"\nversion'), None),
    ("title of 64 with the longest name",
     toml_with(b"version", b'title = "' + b"t" * 56 + b'@NAME@"\nversion'), None),
    ("escaped token in the title",
     toml_with(b"version", b'title = "' + b"t" * 56 + b'\\u0040NAME@"\nversion'), None),
    ("token in a key", toml_with(b'subtype = "game"', b'subtype = "game"\n"@NAME@" = 1'),
     "unknown key project.@NAME@"),
]


@pytest.mark.parametrize("toml,text", [(t, x) for _, t, x in FILLED_ROWS],
                         ids=[n for n, _, _ in FILLED_ROWS])
def test_template_manifest_filled_readings(tmp_path, toml, text):
    status, out = check(other(tmp_path, toml))
    if text is None:
        assert status == 0, out
    else:
        assert f"FAIL: other/template.robco: {text}" in out, out
        assert out.count("FAIL:") == 1, out


# SDK_PACKAGE.md "What the files of a template must hold": the closed table
# of which files may be substitute files.
@pytest.mark.parametrize("path,substitute,text", [
    ("template.robco", True, None),
    ("template.robco", False, "template.robco: substitute is false"),
    ("icon.pbm", False, None),
    ("icon.pbm", True, "template.robco: project.icon icon.pbm has substitute true"),
    ("tests/golden/start/ready.png", False, None),
    ("tests/golden/start/ready.png", True,
     "tests/start.toml: names the golden image tests/golden/start/ready.png, which has "
     "substitute true"),
    ("src/main.c", True, None),
    ("tests/start.toml", True, None),
])
def test_which_files_may_be_substitute_files(tmp_path, path, substitute, text):
    index = good_index()
    for f in index["templates"][0]["files"]:
        if f["path"] == path:
            f["substitute"] = substitute
    status, out = check(write(tmp_path, index=index))
    if text is None:
        # A holotape-c that is not the spec's still fails, by its own line.
        assert "substitute" not in out, out
    else:
        assert f"FAIL: holotape-c/{text}" in out, out


def test_robco_toml_not_substituted(tmp_path):
    assert_fails(other(tmp_path, substitute=False),
                 "other/template.robco: substitute is false, and the manifest of a template is "
                 "substituted")


def scenario(body):
    return b"format = 1\n\n" + body


GOLDEN = {"tests/golden/s/ready.png": (PNG, False)}

SCENARIO_ROWS = [
    ("Start.toml", scenario(b'[[step]]\nexit = 0\n'),
     "other/tests/Start.toml: a .toml file in tests/ whose name is not"),
    ("a.b.toml", scenario(b'[[step]]\nexit = 0\n'), "other/tests/a.b.toml: a .toml file"),
    ("s.toml", b'format = 2\n[[step]]\nexit = 0\n', "format 2 is not one this checker knows"),
    ("s.toml", b'[[step]]\nexit = 0\n', "format is not a positive integer"),
    ("s.toml", scenario(b'board = "x"\n[[step]]\nexit = 0\n'), "unknown key board"),
    ("s.toml", scenario(b'[[step]]\nwait = 1\n'), "unknown key step.wait"),
    ("s.toml", scenario(b'timeout_ms = 999\n[[step]]\nexit = 0\n'),
     "timeout_ms is not from 1000 to 3600000"),
    ("s.toml", scenario(b'timeout_ms = 3600001\n[[step]]\nexit = 0\n'),
     "timeout_ms is not from 1000 to 3600000"),
    ("s.toml", scenario(b'timeout_ms = "1"\n[[step]]\nexit = 0\n'), "timeout_ms is not an integer"),
    ("s.toml", scenario(b''), "step is missing or empty"),
    ("s.toml", scenario(b'[[step]]\ntap = "up"\n' * 257), "step holds 257 steps"),
    ("s.toml", scenario(b'[[step]]\ntimeout_ms = 5\n'), "step[0] holds no action key"),
    ("s.toml", scenario(b'[[step]]\ntap = "up"\nexit = 0\n'), "step[0] holds 2 action keys"),
    ("s.toml", scenario(b'[[step]]\ntap = "up"\ntimeout_ms = 5\n'),
     "step[0]: timeout_ms is not allowed in a tap step"),
    ("s.toml", scenario(b'[[step]]\nexit = 0\n[[step]]\ntap = "up"\n'),
     "step[0]: an exit step is not the last step"),
    ("s.toml", scenario(b'[[step]]\nexpect = 1\n'), "step[0]: expect has the wrong type"),
    ("s.toml", scenario(b'[[step]]\ndial = "1"\n'), "step[0]: dial has the wrong type"),
    ("s.toml", scenario(b'[[step]]\nexit = true\n'), "step[0]: exit has the wrong type"),
    ("s.toml", scenario(b'[[step]]\nexpect = ""\n'), "a value of the expect step"),
    ("s.toml", scenario(b'[[step]]\nexpect = "' + b"x" * 201 + b'"\n'),
     "a value of the expect step"),
    ("s.toml", scenario(b'[[step]]\nexpect = "a\\tb"\n'), "a value of the expect step"),
    ("s.toml", scenario(b'[[step]]\nexpect = "a\\u007fb"\n'), "a value of the expect step"),
    ("s.toml", scenario(b'[[step]]\nexpect = "a"\ntimeout_ms = 600001\n'),
     "a value of the expect step"),
    ("s.toml", scenario(b'[[step]]\npress = "enter"\n'), "a value of the press step"),
    ("s.toml", scenario(b'[[step]]\ndial = 0\n'), "a value of the dial step"),
    ("s.toml", scenario(b'[[step]]\ndial = 1000001\n'), "a value of the dial step"),
    ("s.toml", scenario(b'[[step]]\nsleep_ms = 0\n'), "a value of the sleep_ms step"),
    ("s.toml", scenario(b'[[step]]\nsleep_ms = 60001\n'), "a value of the sleep_ms step"),
    ("s.toml", scenario(b'[[step]]\nscreen = "Ready"\n'), "a value of the screen step"),
    ("s.toml", scenario(b'[[step]]\nexit = 256\n'), "a value of the exit step"),
    ("s.toml", scenario(b'[[step]]\nscreen = "gone"\n'),
     "names the golden image tests/golden/s/gone.png, which is not a path of the template"),
]


@pytest.mark.parametrize("name,body,text", SCENARIO_ROWS,
                         ids=[f"{i}-{t[:30]}" for i, (_, _, t) in enumerate(SCENARIO_ROWS)])
def test_scenario_rules(tmp_path, name, body, text):
    out = assert_fails(other(tmp_path, extra={f"tests/{name}": (body, False), **GOLDEN}), "")
    assert text in out, out


@pytest.mark.parametrize("body,substitute", [
    (scenario(b'timeout_ms = 1000\n[[step]]\nexpect = "' + b"x" * 200 + b'"\n'), False),
    (scenario(b'[[step]]\nexpect = "' + b"x" * 192 + b'@NAME@"\n'), True),
    (scenario(b'[[step]]\nexpect = "caf\xc3\xa9"\ntimeout_ms = 600000\n'), False),
    (scenario(b'[[step]]\ntap = "up"\n' * 255 + b'[[step]]\nexit = 255\n'), False),
    (scenario(b'[[step]]\ndial = -1000000\n[[step]]\nsleep_ms = 60000\n'
              b'[[step]]\nscreen = "ready"\n[[step]]\nscreen = "ready"\n'
              b'[[step]]\nrelease = "dial_push"\n'), False),
], ids=["expect 200", "token counts 8", "utf-8 text", "256 steps", "every action"])
def test_scenarios_that_pass(tmp_path, body, substitute):
    status, out = check(other(tmp_path, extra={"tests/s.toml": (body, substitute), **GOLDEN}))
    assert status == 0, out


def test_token_counts_eight_bytes_in_a_substituted_scenario(tmp_path):
    body = scenario(b'[[step]]\nexpect = "' + b"x" * 193 + b'@NAME@"\n')
    status, out = check(other(tmp_path, extra={"tests/s.toml": (body, False)}))
    assert status == 0, out
    out = assert_fails(other(tmp_path, extra={"tests/s.toml": (body, True)}),
                       "other/tests/s.toml: step[0]: a value of the expect step")


@pytest.mark.parametrize("path", ["tests/notes.txt", "tests/lib/a.toml", "tests.toml"])
def test_other_files_under_tests_have_no_rule(tmp_path, path):
    status, out = check(other(tmp_path, extra={path: (b"not toml = = =", False)}))
    assert status == 0, out


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


GOLDEN_ROWS = [
    ("not png", b"GIF89a", "no PNG signature"),
    ("rgba", png(colour=6, raw=b"\0" + bytes(4)), "bit depth 8 and colour type 6, not 8 and 2"),
    ("16 bits", png(depth=16), "bit depth 16 and colour type 2"),
    ("palette", png(colour=3), "bit depth 8 and colour type 3"),
    ("grey", png(colour=0), "bit depth 8 and colour type 0"),
    ("PLTE", png(extra=[(b"PLTE", bytes(3))]), "a PLTE chunk"),
    ("tRNS", png(extra=[(b"tRNS", bytes(6))]), "a tRNS chunk"),
    ("unknown critical", png(extra=[(b"ABCD", b"")]), "an unknown critical chunk"),
    ("bad crc", PNG[:-1] + bytes([PNG[-1] ^ 1]), "the CRC of a b'IEND' chunk is wrong"),
    ("short pixels", png(raw=ROW * 479), "the pixel data is shorter"),
    ("long pixels", png(raw=ROW * 480 + b"\0"), "the pixel data is longer"),
    ("trailing bytes", PNG + b"x", "bytes follow IEND"),
    ("no IEND", PNG[:-12], "no IEND chunk"),
    ("filter 5", png(raw=ROW * 240 + b"\5" + bytes(3 * 640) + ROW * 239),
     "a row starts with the filter type 5, not 0 to 4"),
    ("filter 255 first", png(raw=b"\xff" + bytes(3 * 640) + ROW * 479),
     "a row starts with the filter type 255"),
    ("filter 5 last interlaced row",
     png(interlace=1, raw=INTERLACED_RAW[:-len(ROW)] + b"\5" + bytes(3 * 640)),
     "a row starts with the filter type 5"),
    ("bad zlib", PNG[:33] + chunk(b"IDAT", b"xx") + chunk(b"IEND", b""),
     "the pixel data does not inflate"),
]


@pytest.mark.parametrize("data,text", [(d, t) for _, d, t in GOLDEN_ROWS],
                         ids=[n for n, _, _ in GOLDEN_ROWS])
def test_golden_image_rules(tmp_path, data, text):
    files = good_files()
    files["holotape-c/tests/golden/start/ready.png"] = data
    assert_fails(write(tmp_path, files=files),
                 f"holotape-c/tests/golden/start/ready.png: not a golden image: {text}")


@pytest.mark.parametrize("data", [
    PNG, png(interlace=1, raw=INTERLACED_RAW),
    png(extra=[(b"tEXt", b"k\0v")]),
    png(raw=b"".join(bytes([i % 5]) + bytes(3 * 640) for i in range(480))),
], ids=["plain", "interlaced", "text chunk", "filters 0 to 4"])
def test_golden_images_that_pass(tmp_path, data):
    files = good_files()
    files["holotape-c/tests/golden/start/ready.png"] = data
    status, out = check(write(tmp_path, files=files))
    assert status == 0, out


@pytest.mark.parametrize("w,h,raw", [
    (1, 1, None), (4, 3, None), (320, 240, None), (641, 480, None), (640, 481, None),
    (480, 640, None), (0, 480, b""), ((1 << 31) - 1, (1 << 31) - 1, b"abc"),
], ids=["1x1", "4x3", "320x240", "641x480", "640x481", "480x640", "0x480", "2^31-1"])
def test_golden_image_of_another_size(tmp_path, w, h, raw):
    files = good_files()
    files["holotape-c/tests/golden/start/ready.png"] = png(w=w, h=h, raw=raw)
    assert_fails(write(tmp_path, files=files),
                 "holotape-c/tests/golden/start/ready.png: not a golden image: "
                 f"the size is {w} by {h}, not 640 by 480")


def test_the_size_is_checked_before_anything_inflates(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("inflated")
    monkeypatch.setattr(pkg.zlib, "decompressobj", boom)
    assert pkg.png_problem(png(w=1, h=1)) == "the size is 1 by 1, not 640 by 480"
    with pytest.raises(AssertionError, match="inflated"):
        pkg.png_problem(PNG)


def test_golden_sizes_are_the_table_of_the_spec():
    text = open(os.path.join(ROOT, "docs", "spec", "STUDIO_CLI.md"), encoding="utf-8").read()
    head = "| Width | Height | The screen |"
    rows = text[text.index(head):].split("\n")[2:]
    pairs = []
    for r in rows:
        if not r.startswith("|"):
            break
        cells = [c.strip() for c in r.strip("|").split("|")]
        pairs.append((int(cells[0]), int(cells[1])))
    assert tuple(pairs) == pkg.GOLDEN_SIZES


def example_major():
    """The major of the holotape-c template that the checker holds."""
    toml = pkg.HOLOTAPE_C_BYTES["template.robco"]
    return toml.split(b'abi = "')[1].split(b".")[0].decode()


def with_major(tmp_path, major):
    """The package with a second template whose target has `major`."""
    return other(tmp_path, toml_with(b'abi = "1.4"', b'abi = "' + major.encode() + b'.0"'))


def test_a_template_may_target_the_major_of_the_image_tools(tmp_path):
    status, out = check(with_major(tmp_path, str(pkg.rimg.ABI_MAJOR["ROBCO78"])))
    assert status == 0, out


def test_the_example_template_still_passes(tmp_path):
    status, out = check(write(tmp_path))
    assert status == 0, out


def test_target_majors_come_from_the_image_tools_and_the_example():
    assert pkg.target_abi_majors() == {str(pkg.rimg.ABI_MAJOR["ROBCO78"]), example_major()}


def test_one_major_when_the_two_agree(tmp_path, monkeypatch):
    before = str(pkg.rimg.ABI_MAJOR["ROBCO78"])
    monkeypatch.setitem(pkg.rimg.ABI_MAJOR, "ROBCO78", int(example_major()))
    assert pkg.target_abi_majors() == {example_major()}
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    status, out = check(write(tmp_path / "a"))
    assert status == 0, out
    if before != example_major():
        assert_fails(with_major(tmp_path / "b", before),
                     "other/template.robco: target.abi is not MAJOR.MINOR")


# ---- the package as RobCo-Reel builds it ---------------------------------------------

def reel_json(doc):
    """json_bytes() of RobCo-Reel tools/templates_package.py."""
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def test_package_as_reel_writes_it_passes(tmp_path):
    """The archive of RobCo-Reel tools/templates_package.py, made the same way:
    templates.json and sdk.json by its json_bytes(), the formats in its order,
    the files from what git tracks under templates/holotape-c/, and the zip
    writer of Pip-OS tools/sdk_package.py: sdk.json first, then every entry
    in byte order, stored, dated 1980-01-01, mode 0644. The icon has the
    comment lines of RobCo-Reel's own icon."""
    icon = (b"P1\n# SPDX-License-Identifier: MIT\n# A holotape cassette, 32x32.\n32 32\n"
            + b"".join(b"01" * 16 + b"\n" for _ in range(32)))
    tracked = {
        "icon.pbm": icon,
        "template.robco": pkg.HOLOTAPE_C_BYTES["template.robco"],
        "src/main.c": b"/* SPDX-License-Identifier: MIT */\n#include <pipos/pip.h>\n",
        "tests/golden/start/ready.png": png(w=640, h=480),
        "tests/start.toml": pkg.HOLOTAPE_C_BYTES["tests/start.toml"],
    }
    index = {"format": 1, "templates": [{
        "id": "holotape-c", "title": "Holotape in C",
        "description": "A holotape in C that draws one screen and ends when you push the list knob.",
        "kind": "holotape",
        "files": [{"path": p, "substitute": p == "template.robco"} for p in sorted(tracked)]}]}
    data = {"LICENSES/MIT.txt": b"MIT License\n\nCopyright (c) 2026 RobCo Industries\n",
            "templates.json": reel_json(index)}
    data.update({f"holotape-c/{p}": b for p, b in tracked.items()})
    order = sorted(data, key=lambda p: p.encode("utf-8"))
    manifest = reel_json({
        "format": 1, "name": "templates", "version": "0.1.0",
        "built_from": [{"repo": "RobCo-Reel", "commit": COMMIT}],
        "formats": {"project": 1, "scenario": 1, "templates": 1},
        "requires": [],
        "licences": [{"paths": [""], "spdx": "MIT"}],
        "files": [{"path": p, "size": len(data[p]),
                   "sha256": hashlib.sha256(data[p]).hexdigest()} for p in order]})
    out = tmp_path / "templates-0.1.0.zip"
    with zipfile.ZipFile(out, "w") as z:
        for name, body in [("sdk.json", manifest)] + [(p, data[p]) for p in order]:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, body)
    status, text = check(out, "--kind", "templates")
    assert status == 0, text
    assert text == f"ok: {out}: 8 files, every rule holds\n"


# ---- bounds on the work of one archive -----------------------------------------------

@pytest.mark.parametrize("depth", [32, 33])
def test_templates_json_nesting_limit(tmp_path, depth):
    # The top object, templates, the entry, its files and one file make five
    # levels, and the path holds the rest.
    index = good_index()
    index["templates"][0]["files"][0]["path"] = json.loads("[" * (depth - 5) + "]" * (depth - 5))
    status, out = check(write(tmp_path, index=index))
    line = "FAIL: templates.json: objects and arrays nest deeper than 32 levels"
    if depth == 32:
        assert line not in out, out
    else:
        assert status == 1 and out.count("FAIL:") == 1 and line in out, out


# tomllib reads arrays and inline tables by recursion. A deep file is one
# failure line, never a traceback.
@pytest.mark.parametrize("value", [b"[" * 5000 + b"]" * 5000,
                                   b"{a = " * 5000 + b"1" + b"}" * 5000])
def test_deep_toml_is_one_line(tmp_path, value):
    status, out = check(other(tmp_path, OTHER_TOML + b"x = " + value + b"\n"))
    assert status == 1 and out.count("FAIL:") == 1, out
    assert ("FAIL: other/template.robco: arrays or inline tables nest deeper than the TOML "
            "parser reads") in out, out


def test_source_patterns_cost_one_find_per_piece():
    """256 patterns of many stars against 4096 long names of one folder,
    which a regular expression takes to backtrack, and 50,000 names in
    other folders that a pattern does not read."""
    import time
    names = {f"src/{'a' * 300}{i}.c": False for i in range(4096)}
    names.update({f"d{i}/a.c": False for i in range(50000)})
    names["template.robco"] = True
    pattern = "src/" + "*a" * 12 + "*b.c"
    toml = (b'format = 1\n[project]\nname = "@NAME@"\nversion = "1.0.0"\nkind = "holotape"\n'
            b'subtype = "game"\n[target]\nplatform = "pipos"\nabi = "1.4"\n[build]\nsources = ['
            + b",".join(b'"%s%d"' % (pattern.encode(), i) for i in range(256)) + b"]\n")
    lines = []
    start = time.monotonic()
    pkg.check_template_manifest("t", "holotape", toml, names, {}, lines.append)
    took = time.monotonic() - start
    assert took < 2, f"took {took:.1f} s"
    assert len(lines) == 256 and "matches no path" in lines[0], lines[:2]


def test_the_checker_holds_the_template_bytes_of_the_spec():
    """SDK_PACKAGE.md "The holotape-c template" gives template.robco and
    tests/start.toml byte for byte, for ABI 1.0."""
    import re
    with open(os.path.join(ROOT, "docs", "spec", "SDK_PACKAGE.md"), encoding="utf-8") as f:
        text = f.read()
    part = text.split("### The holotape-c template", 1)[1].split("\n### ", 1)[0]
    toml = [b.encode() for b in re.findall(r"```toml\n(.*?)```", part, re.S)]
    assert toml == [pkg.HOLOTAPE_C_BYTES["template.robco"], pkg.HOLOTAPE_C_BYTES["tests/start.toml"]]
    index = re.findall(r"```json\n(.*?)```", part, re.S)
    assert [json.loads(index[0])["templates"]] == [[pkg.HOLOTAPE_C]]
    assert b'\ntap = "dial_push"\n' in pkg.HOLOTAPE_C_BYTES["tests/start.toml"]
    assert b'\nabi = "1.0"\n' in pkg.HOLOTAPE_C_BYTES["template.robco"]
    assert "ABI := 1.0" in text and "ABI := 1.4" not in text
