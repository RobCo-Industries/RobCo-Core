"""Unit tests for tools/rimg.py on synthetic images built in memory."""

import os
import re
import struct
import subprocess
import sys
import zlib

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "rimg.py")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import rimg  # noqa: E402

BRANCH = 0xEA000016  # b 0x60


def make_image(magic=b"BOOT\0\0\0\0", load_addr=0x8000, size=0x100, mem_size=None,
               subtype=7, abi=2 << 16, flags=0, hdr_version=1, hdr_size=64,
               reserved=0, file_size=None, name=b"test"):
    data = bytearray(size)
    struct.pack_into("<I", data, 0, BRANCH)
    struct.pack_into(rimg.HDR_FMT, data, 0x20, magic, hdr_version, hdr_size, flags,
                     load_addr, size if file_size is None else file_size,
                     size + 0x1000 if mem_size is None else mem_size, 0, abi, 0x10203,
                     subtype, name, reserved)
    for i in range(0x60, size):
        data[i] = i & 0xFF
    return data


def sealed(**kw):
    data = make_image(**kw)
    struct.pack_into("<I", data, 0x3C, rimg.image_crc(data, len(data)))
    return bytes(data)


def run(*args):
    return subprocess.run([sys.executable, TOOL, *map(str, args)],
                          capture_output=True, text=True)


def write(tmp_path, data, name="img"):
    p = tmp_path / name
    p.write_bytes(data)
    return p


def test_crc_check_value():
    assert zlib.crc32(b"123456789") == 0xCBF43926


def test_crc_ignores_its_own_field():
    data = sealed()
    patched = bytearray(data)
    struct.pack_into("<I", patched, 0x3C, 0x12345678)
    assert rimg.image_crc(patched, len(patched)) == rimg.image_crc(data, len(data))


def test_seal_in_place_then_verify(tmp_path):
    p = write(tmp_path, make_image())
    assert run("seal", p).returncode == 0
    r = run("verify", p)
    assert (r.returncode, r.stdout.strip()) == (0, "ok")


def test_seal_fixes_zero_file_size(tmp_path):
    p = write(tmp_path, make_image(file_size=0))
    assert run("seal", p).returncode == 0
    h = rimg.parse_header(p.read_bytes())
    assert h["file_size"] == 0x100
    assert run("verify", p).returncode == 0


def test_seal_rejects_other_file_size(tmp_path):
    p = write(tmp_path, make_image(file_size=0x200))
    before = p.read_bytes()
    r = run("seal", p)
    assert r.returncode == 1
    assert "size" in r.stderr
    assert p.read_bytes() == before


def test_seal_output_and_fields(tmp_path):
    p = write(tmp_path, make_image())
    out = tmp_path / "out.img"
    assert run("seal", p, "-o", out, "--name", "chain", "--image-version", "1.2.3").returncode == 0
    h = rimg.parse_header(out.read_bytes())
    assert h["name"].rstrip(b"\0") == b"chain"
    assert h["image_version"] == 0x010203
    assert h["crc32"] == rimg.image_crc(out.read_bytes(), 0x100)
    assert rimg.parse_header(p.read_bytes())["crc32"] == 0


def test_seal_rejects_non_branch(tmp_path):
    data = make_image()
    struct.pack_into("<I", data, 0, 0xE1A00000)  # mov r0, r0
    assert run("seal", write(tmp_path, data)).returncode == 1


def test_seal_rejects_bounds(tmp_path):
    assert run("seal", write(tmp_path, make_image(load_addr=0x9000))).returncode == 1


def test_info(tmp_path):
    p = write(tmp_path, sealed())
    r = run("info", p)
    assert r.returncode == 0
    kv = dict(line.split("=", 1) for line in r.stdout.splitlines())
    for key in rimg.FIELDS:
        assert key in kv
    assert kv["magic"] == "BOOT"
    assert kv["load_addr"] == "0x8000"
    assert kv["file_size"] == "0x100"
    assert kv["subtype"] == "0x7"
    assert kv["name"] == "test"
    assert kv["crc_ok"] == "1"
    bad = bytearray(p.read_bytes())
    bad[0x80] ^= 1
    r = run("info", write(tmp_path, bad, "bad"))
    assert r.returncode == 0
    assert "crc_ok=0" in r.stdout.splitlines()


def corrupt_payload():
    data = bytearray(sealed())
    data[0x90] ^= 0x40
    return bytes(data)


def short_file():
    return sealed()[:0x40]


def rom_major_2():
    """A sealed ROM with META, built for ABI major 2."""
    return sealed(magic=b"ROM1\0\0\0\0", subtype=0, abi=2 << 16, flags=1, size=0x200,
                  load_addr=0x400000)


def data_bytes(subtype=3, payload=b"\x80" * 8000, load_addr=0, mem_delta=0,
               data_offset=0x140, data_size=None, fmt=0, flags=0, rate=8000,
               reserved=b"", abi=1 << 16, extra=b""):
    """A sealed data item built by hand: stub, header, blank META, data block, payload."""
    size = 0x140 + len(payload) + len(extra)
    data = bytearray(size)
    struct.pack_into("<I", data, 0, 0xEAFFFFFE)
    struct.pack_into(rimg.HDR_FMT, data, 0x20, b"ROBCO78\0", 1, 64, 1, load_addr, size,
                     size + mem_delta, 0, abi, 0, subtype, b"item", 0)
    struct.pack_into("<IIHHI16s", data, 0x120, data_offset,
                     len(payload) if data_size is None else data_size, fmt, flags, rate,
                     reserved)
    data[0x140:] = payload + extra
    struct.pack_into("<I", data, 0x3C, rimg.image_crc(data, size))
    return bytes(data)


def data_corrupt():
    data = bytearray(data_bytes())
    data[0x200] ^= 1
    return bytes(data)


def data_short():
    return sealed(magic=b"ROBCO78\0", subtype=3, abi=1 << 16, flags=1, size=0x130,
                  load_addr=0)


# (id, image bytes, extra verify args, expected code). One case per error code.
CASES = [
    ("ok", lambda: sealed(), [], rimg.OK),
    ("io", short_file, [], rimg.E_IO),
    ("magic", lambda: sealed(magic=b"BOGUS\0\0\0"), [], rimg.E_MAGIC),
    ("magic_not_expected", lambda: sealed(), ["--magic", "ROM1"], rimg.E_MAGIC),
    ("version", lambda: sealed(hdr_version=2), [], rimg.E_VERSION),
    ("hdr_size", lambda: sealed(hdr_size=60), [], rimg.E_VERSION),
    ("flags", lambda: sealed(flags=2), [], rimg.E_VERSION),
    ("reserved", lambda: sealed(reserved=1), [], rimg.E_VERSION),
    ("size_fat", lambda: sealed(), ["--fat-size", "0x200"], rimg.E_SIZE),
    ("size_header", lambda: sealed(file_size=0x80), [], rimg.E_SIZE),
    ("size_meta", lambda: sealed(magic=b"ROM1\0\0\0\0", flags=1, size=0x100), [],
     rimg.E_SIZE),
    ("version_meta_boot", lambda: sealed(flags=1), [], rimg.E_VERSION),
    ("version_meta_rom", lambda: sealed(magic=b"ROM1\0\0\0\0", subtype=0, abi=1 << 16,
                                        load_addr=0x400000), [], rimg.E_VERSION),
    ("bounds_subtype", lambda: sealed(subtype=1), [], rimg.E_BOUNDS),
    ("bounds_data_holo", lambda: sealed(magic=b"ROBCO78\0", subtype=2, abi=1 << 16, flags=1,
                                        size=0x200, load_addr=0x800000), [], rimg.E_BOUNDS),
    ("bounds_load_addr", lambda: sealed(load_addr=0x9000), [], rimg.E_BOUNDS),
    ("bounds_mem_small", lambda: sealed(mem_size=0x80), [], rimg.E_BOUNDS),
    ("bounds_slot_end", lambda: sealed(mem_size=0xF8001), [], rimg.E_BOUNDS),
    ("bounds_slot_arg", lambda: sealed(), ["--slot-base", "0x200000",
                                           "--slot-size", "0x200000"], rimg.E_BOUNDS),
    ("abi", lambda: sealed(abi=1 << 16), [], rimg.E_ABI),
    ("abi_arg", lambda: sealed(), ["--abi-major", "3"], rimg.E_ABI),
    ("abi_rom_major_2", lambda: rom_major_2(), [], rimg.E_ABI),
    ("abi_rom_major_2_asked", lambda: rom_major_2(), ["--abi-major", "2"], rimg.OK),
    ("crc", corrupt_payload, [], rimg.E_CRC),
    *[(f"ok_data_kind_{k}", lambda k=k: data_bytes(subtype=k), [], rimg.OK) for k in range(2, 6)],
    ("size_data_short", lambda: data_short(), [], rimg.E_SIZE),
    ("bounds_data_load_addr", lambda: data_bytes(load_addr=0x800000), [], rimg.E_BOUNDS),
    ("bounds_data_mem_size", lambda: data_bytes(mem_delta=1), [], rimg.E_BOUNDS),
    ("bounds_data_offset", lambda: data_bytes(data_offset=0x13C), [], rimg.E_BOUNDS),
    ("bounds_data_size_zero", lambda: data_bytes(data_size=0), [], rimg.E_BOUNDS),
    ("bounds_data_past_end", lambda: data_bytes(data_size=8001), [], rimg.E_BOUNDS),
    ("bounds_data_wrap", lambda: data_bytes(data_offset=0xFFFFFFF0, data_size=0x200), [],
     rimg.E_BOUNDS),
    ("bounds_data_slot_arg", lambda: data_bytes(), ["--slot-base", "0", "--slot-size",
                                                    "0x400000"], rimg.E_BOUNDS),
    ("bounds_kind_6", lambda: data_bytes(subtype=6), [], rimg.E_BOUNDS),
    ("ok_data_later_format", lambda: data_bytes(fmt=7, flags=0xFFFF, rate=12345,
                                                reserved=b"\xff" * 16), [], rimg.OK),
    ("ok_data_offset_later", lambda: data_bytes(payload=b"\0" * 16 + b"\x80" * 8000,
                                                data_offset=0x150, data_size=8000), [], rimg.OK),
    ("ok_data_trailing", lambda: data_bytes(extra=b"more"), [], rimg.OK),
    ("abi_data_major_2", lambda: data_bytes(abi=2 << 16), [], rimg.E_ABI),
    ("crc_data", data_corrupt, [], rimg.E_CRC),
]


@pytest.mark.parametrize("make,extra,code", [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_verify_codes(tmp_path, make, extra, code):
    r = run("verify", write(tmp_path, make()), *extra)
    assert r.returncode == code, r.stderr
    assert r.stdout.strip() == rimg.ERR_NAMES[code]


def test_verify_nofile(tmp_path):
    r = run("verify", tmp_path / "missing.img")
    assert (r.returncode, r.stdout.strip()) == (rimg.E_NOFILE, "nofile")


def test_verify_order_magic_before_crc(tmp_path):
    data = bytearray(sealed(magic=b"XXXX\0\0\0\0", hdr_version=9))
    data[0x90] ^= 1
    assert run("verify", write(tmp_path, data)).returncode == rimg.E_MAGIC


def test_verify_order_bounds_before_abi(tmp_path):
    data = sealed(load_addr=0x9000, abi=5 << 16)
    assert run("verify", write(tmp_path, data)).returncode == rimg.E_BOUNDS


def test_verify_order_data_size_before_bounds(tmp_path):
    data = sealed(magic=b"ROBCO78\0", subtype=3, abi=1 << 16, flags=1, size=0x130,
                  load_addr=0x800000)
    assert run("verify", write(tmp_path, data)).returncode == rimg.E_SIZE


def test_verify_order_data_bounds_before_abi(tmp_path):
    data = data_bytes(data_size=0, abi=2 << 16)
    assert run("verify", write(tmp_path, data)).returncode == rimg.E_BOUNDS


def test_verify_agent_slot(tmp_path):
    data = sealed(load_addr=0x200000, subtype=4)
    r = run("verify", write(tmp_path, data), "--magic", "BOOT", "--abi-major", "2",
            "--slot-base", "0x200000", "--slot-size", "0x200000")
    assert r.returncode == 0, r.stdout


def test_usage_error_exit_code(tmp_path):
    assert run("verify").returncode == rimg.EX_USAGE
    assert run("verify", write(tmp_path, sealed()), "--slot-base", "0x8000").returncode \
        == rimg.EX_USAGE


def truncated(keep=0xC0, size=0x100):
    """Header says `size` bytes, only `keep` exist, CRC over the prefix."""
    data = make_image(size=size)[:keep]
    struct.pack_into("<I", data, 0x3C, rimg.image_crc(data, size))
    return bytes(data)


@pytest.mark.parametrize("extra", [[], ["--fat-size", "0x100"], ["--fat-size", "0xc0"]],
                         ids=["no_fat", "fat_header", "fat_read"])
def test_verify_truncated(tmp_path, extra):
    r = run("verify", write(tmp_path, truncated()), *extra)
    assert (r.returncode, r.stdout.strip()) == (rimg.E_SIZE, "size"), r.stderr


def test_verify_zero_means_default(tmp_path):
    """0 selects the default, like the zero fields of rimg_expect_t."""
    r = run("verify", write(tmp_path, sealed()), "--fat-size", "0", "--abi-major", "0",
            "--slot-base", "0", "--slot-size", "0")
    assert r.returncode == 0, r.stderr


# ---- META, pack and the layout shared with include/robco/rimg.h ----

ICON_PBM = os.path.join(ROOT, "tests", "host", "icon.pbm")
RIMG_H = os.path.join(ROOT, "include", "robco", "rimg.h")


def frame_icon():
    out = bytearray(128)
    for y in range(32):
        for x in range(32):
            if x in (0, 31) or y in (0, 31) or x == y:
                out[y * 4 + x // 8] |= 0x80 >> (x % 8)
    return bytes(out)


def rom_image(flags=1, size=0x200):
    """An unsealed ROM1 image with a zeroed META block, as crt0.S emits it."""
    data = make_image(magic=b"ROM1\0\0\0\0", load_addr=0x400000, subtype=0, abi=1 << 16,
                      flags=flags, size=size)
    data[0x60:0x120] = bytes(0xC0)
    return data


def test_layout_matches_rimg_h():
    with open(RIMG_H) as f:
        text = f.read()
    defines = dict(re.findall(r"^#define\s+(RIMG_\w+)\s+(.+?)\s*$", text, re.M))

    def num(name):
        return eval(defines[name].replace("(", " (").strip())  # "(1 << 0)" and hex

    assert num("RIMG_HDR_OFFSET") == rimg.HDR_OFFSET
    assert num("RIMG_META_OFFSET") == rimg.META_OFFSET
    assert num("RIMG_HDR_SIZE") == rimg.HDR_SIZE == struct.calcsize(rimg.HDR_FMT)
    assert num("RIMG_META_SIZE") == rimg.META_SIZE == rimg.TITLE_SIZE + rimg.ICON_SIZE
    assert num("RIMG_FLAG_META") == rimg.FLAG_META
    for kind, raw in rimg.MAGICS.items():
        c = defines[f"RIMG_MAGIC_{kind}"].strip('"').encode().decode("unicode_escape")
        assert c.encode("latin-1") == raw
    # The header struct: the same fields, sizes and order as HDR_FMT.
    body = re.search(r"typedef struct __attribute__\(\(packed\)\) rimg_header \{(.*?)\}",
                     text, re.S).group(1)
    sizes = {"uint16_t": "H", "uint32_t": "I"}
    fmt, names = "<", []
    for ctype, name, arr in re.findall(r"(\w+)\s+(\w+)(?:\[(\d+)\])?;", body):
        fmt += f"{arr}s" if arr else sizes[ctype]
        names.append(name)
    assert fmt == rimg.HDR_FMT
    assert tuple(names) == rimg.FIELDS
    meta = re.search(r"rimg_meta \{(.*?)\}", text, re.S).group(1)
    assert re.findall(r"\[(\d+)\]", meta) == [str(rimg.TITLE_SIZE), str(rimg.ICON_SIZE)]
    # The ROM1 and holotape subtypes pack uses.
    assert num("RIMG_ROM1_SYSTEM") == 0 and num("RIMG_HOLO_UTILITY") == 1
    # Data items: the kinds, the constants and the data block.
    for name, value in (("DATA_OFFSET", rimg.DATA_OFFSET), ("DATA_SIZE", rimg.DATA_SIZE),
                        ("DATA_END", rimg.DATA_END), ("DATA_STUB", rimg.DATA_STUB),
                        ("DATA_FILE_MAX", rimg.DATA_FILE_MAX),
                        ("DATA_FLAG_LOOP", rimg.DATA_FLAG_LOOP),
                        ("TEXT_MAX", rimg.TEXT_MAX), ("LABEL_MAX", rimg.LABEL_MAX)):
        assert num(f"RIMG_{name}") == value, name
    assert defines["RIMG_LABEL_FILE"] == f'"{rimg.LABEL_FILE}"'
    for kind, value in rimg.DATA_KINDS.items():
        assert num(f"RIMG_HOLO_{kind.upper()}") == value
    body = re.search(r"typedef struct __attribute__\(\(packed\)\) rimg_data \{(.*?)\}",
                     text, re.S).group(1)
    fmt, names = "<", []
    for ctype, name, arr in re.findall(r"(\w+)\s+(\w+)(?:\[(\d+)\])?;", body):
        fmt += f"{arr}s" if arr else sizes[ctype]
        names.append(name)
    assert fmt == rimg.DATA_FMT
    assert tuple(names) == rimg.DATA_FIELDS
    assert struct.calcsize(rimg.DATA_FMT) == rimg.DATA_SIZE == 32


def test_parse_icon_formats(tmp_path):
    want = frame_icon()
    with open(ICON_PBM, "rb") as f:
        assert rimg.parse_icon(f.read()) == want
    p4 = b"P4\n# comment\n32 32\n" + want
    assert rimg.parse_icon(p4) == want
    assert rimg.parse_icon(want) == want
    for bad in (b"P1\n16 16\n" + b"0 " * 256, b"P4\n32 32\n" + want[:10], b"\0" * 127,
                b"P1\n32\n"):
        with pytest.raises(rimg.RimgError):
            rimg.parse_icon(bad)


def diagonal():
    return [[x == y for x in range(32)] for y in range(32)]


def p1_rows(rows, sep=" "):
    return [sep.join("1" if v else "0" for v in row) for row in rows]


def diagonal_bytes():
    out = bytearray(128)
    for y in range(32):
        out[y * 4 + y // 8] |= 0x80 >> (y % 8)
    return bytes(out)


@pytest.mark.parametrize("text", [
    "P1\n# row 1 of 11\n32 32\n{rows}",
    "P1 # 1 1 1\n32 # 10\n32\n# row 1\n{rows}",
    "P1\n32 32\n{rows_commented}",
    "P1\n32 32\n{rows_tight}",
    "P1\n32 32\n{flat}",
])
def test_parse_icon_p1_comments_and_spacing(text):
    rows = p1_rows(diagonal())
    tight = p1_rows(diagonal(), "")
    data = text.format(rows="\n".join(rows) + "\n",
                       rows_commented="".join(f"{r} # row {i} 1 0\n" for i, r in enumerate(rows)),
                       rows_tight="\n".join(tight), flat="".join(tight))
    assert rimg.parse_icon(data.encode()) == diagonal_bytes()


def test_parse_icon_p4_header_comment():
    assert rimg.parse_icon(b"P4 # 1 0\n32 # 01\n32\n" + diagonal_bytes()) == diagonal_bytes()


@pytest.mark.parametrize("data, msg", [
    (b"P1\n32 16\n" + b"0" * 512, "32x16"),
    (b"P1\n32 32\n" + b"0" * 1023, "1023 pixels"),
    (b"P1\n32 32\n" + b"0" * 1025, "1025 pixels"),
    (b"P1\n32 32\n" + b"0" * 1023 + b"2", "bad character"),
    (b"P4\n32 32\n" + bytes(127), "127 bytes"),
    (b"P4\n32 32\n" + bytes(129), "129 bytes"),
    (b"P4\n32 32", "bad PBM header"),
])
def test_parse_icon_rejects(data, msg):
    with pytest.raises(rimg.RimgError, match=msg):
        rimg.parse_icon(data)



RAW_ICONS = [b"P1" + bytes(range(126)), b"P4\n32 32\n" + bytes(119), bytes(128), b"\xff" * 128]


@pytest.mark.parametrize("raw", RAW_ICONS, ids=["p1", "p4", "zeros", "ones"])
def test_parse_icon_128_bytes_is_raw(raw):
    assert len(raw) == 128
    assert rimg.parse_icon(raw) == raw
    assert rimg.parse_icon(raw, "raw") == raw


@pytest.mark.parametrize("raw", RAW_ICONS, ids=["p1", "p4", "zeros", "ones"])
def test_seal_stores_raw_icon(tmp_path, raw):
    p = write(tmp_path, rom_image())
    icon = write(tmp_path, raw, "icon.bin")
    r = run("seal", p, "--icon", icon)
    assert r.returncode == 0, r.stderr
    assert p.read_bytes()[0xA0:0x120] == raw


@pytest.mark.parametrize("size", [127, 129])
def test_parse_icon_rejects_other_lengths(size):
    with pytest.raises(rimg.RimgError, match=f"{size} bytes .not 128 bytes, so read as PBM.:"
                                             " bad PBM header: expected P1 or P4"):
        rimg.parse_icon(b"\x55" * size)


@pytest.mark.parametrize("size", [0, 127, 129])
def test_parse_icon_raw_format_needs_128_bytes(size):
    with pytest.raises(rimg.RimgError, match=f"{size} bytes .--icon-format raw."):
        rimg.parse_icon(bytes(size), "raw")


def test_parse_icon_pbm_format_rejects_128_bytes():
    with pytest.raises(rimg.RimgError, match="a 32x32 PBM cannot be that long"):
        rimg.parse_icon(RAW_ICONS[0], "pbm")
    want = frame_icon()
    assert rimg.parse_icon(b"P4\n32 32\n" + want, "pbm") == want


def test_icon_format_option(tmp_path):
    p = write(tmp_path, rom_image())
    icon = write(tmp_path, RAW_ICONS[0], "icon.bin")
    r = run("seal", p, "--icon", icon, "--icon-format", "pbm")
    assert r.returncode != 0 and "cannot be that long" in r.stderr
    r = run("seal", p, "--icon", ICON_PBM, "--icon-format", "raw")
    assert r.returncode != 0 and "--icon-format raw" in r.stderr
    r = run("seal", p, "--icon", ICON_PBM, "--icon-format", "pbm")
    assert r.returncode == 0, r.stderr
    assert p.read_bytes()[0xA0:0x120] == frame_icon()

def test_pack_icon_round_trip(tmp_path):
    rows = p1_rows(diagonal(), "")
    icon = write(tmp_path, ("P1\n# diagonal\n32 32\n" + "\n".join(
        f"{r} # 1" for r in rows) + "\n").encode(), "diag.pbm")
    payload = write(tmp_path, bytes(16), "payload.bin")
    out = tmp_path / "rom.img"
    r = run("pack", payload, "-o", out, "--magic", "ROM1", "--subtype", "0",
            "--load-addr", "0x400000", "--icon", icon)
    assert r.returncode == 0, r.stderr
    assert out.read_bytes()[0xA0:0x120] == diagonal_bytes()
    assert "icon=set" in run("info", out).stdout


def test_seal_sets_title_and_icon(tmp_path):
    p = write(tmp_path, rom_image())
    r = run("seal", p, "--title", "Deitrix", "--icon", ICON_PBM)
    assert r.returncode == 0, r.stderr
    data = p.read_bytes()
    assert data[0x60:0x60 + 64] == b"Deitrix".ljust(64, b"\0")
    assert data[0xA0:0x120] == frame_icon()
    assert run("verify", p).stdout.strip() == "ok"
    info = run("info", p).stdout.splitlines()
    assert "title=Deitrix" in info and "icon=set" in info and info[-1] == "crc_ok=1"


def test_seal_keeps_meta_without_options(tmp_path):
    data = rom_image()
    data[0x60:0x63] = b"Old"
    p = write(tmp_path, data)
    assert run("seal", p).returncode == 0
    lines = run("info", p).stdout.splitlines()
    assert "title=Old" in lines and "icon=blank" in lines


@pytest.mark.parametrize("args, msg", [
    (["--title", "x" * 65], "longer than 64"),
    (["--title", "café"], "not ASCII"),
])
def test_seal_rejects_bad_title(tmp_path, args, msg):
    p = write(tmp_path, rom_image())
    before = p.read_bytes()
    r = run("seal", p, *args)
    assert r.returncode == 1 and msg in r.stderr
    assert p.read_bytes() == before


def test_seal_meta_options_need_the_flag(tmp_path):
    p = write(tmp_path, make_image())
    r = run("seal", p, "--title", "x")
    assert r.returncode == 1 and "META flag" in r.stderr
    raw = write(tmp_path, bytes(128), "icon.bin")
    r = run("seal", p, "--icon", raw)
    assert r.returncode == 1 and "META flag" in r.stderr


def test_seal_rejects_bad_icon_file(tmp_path):
    p = write(tmp_path, rom_image())
    bad = write(tmp_path, b"\1" * 100, "icon.bin")
    r = run("seal", p, "--icon", bad)
    assert r.returncode == 1 and "100 bytes" in r.stderr


def test_pack_rom_round_trip(tmp_path):
    payload = write(tmp_path, b"\x01\x02\x03\x04" * 10, "payload.bin")
    out = tmp_path / "rom.img"
    r = run("pack", payload, "-o", out, "--magic", "ROM1", "--subtype", "0",
            "--load-addr", "0x400000", "--name", "DEITRIX", "--image-version", "3.0.3",
            "--title", "Deitrix test ROM", "--icon", ICON_PBM, "--mem-size", "0x8000")
    assert r.returncode == 0, r.stderr
    data = out.read_bytes()
    assert len(data) == 0x120 + 40
    assert struct.unpack_from("<I", data, 0)[0] == 0xEA000046  # b 0x120
    h = rimg.validate(data, magic="ROM1")
    assert (h["flags"], h["load_addr"], h["file_size"], h["mem_size"]) == \
        (1, 0x400000, len(data), 0x8000)
    assert (h["abi_version"], h["image_version"], h["subtype"]) == (1 << 16, 0x30003, 0)
    assert h["name"].rstrip(b"\0") == b"DEITRIX"
    assert data[0xA0:0x120] == frame_icon()
    assert data[0x120:] == b"\x01\x02\x03\x04" * 10
    assert run("verify", out, "--magic", "ROM1").stdout.strip() == "ok"


def test_pack_defaults_follow_the_magic(tmp_path):
    payload = write(tmp_path, b"abcd", "payload.bin")
    holo, boot = tmp_path / "holo.img", tmp_path / "boot.img"
    assert run("pack", payload, "-o", holo, "--magic", "ROBCO78", "--subtype", "1",
               "--load-addr", "0x800000").returncode == 0
    assert run("pack", payload, "-o", boot, "--magic", "BOOT", "--subtype", "7",
               "--load-addr", "0x8000", "--abi-version", "2.5", "--entry", "0x0").returncode == 0
    lines = run("info", holo).stdout.splitlines()
    assert "flags=0x1" in lines and "title=" in lines and "icon=blank" in lines
    h = rimg.validate(boot.read_bytes())
    assert (h["flags"], h["abi_version"], h["file_size"]) == (0, (2 << 16) | 5, 0x64)
    assert struct.unpack_from("<I", boot.read_bytes(), 0)[0] == 0xEA000016  # b 0x60
    assert "title=" not in "\n".join(run("info", boot).stdout.splitlines())


def test_pack_major_1_by_default(tmp_path):
    payload = write(tmp_path, b"abcd", "payload.bin")
    holo, rom = tmp_path / "holo.img", tmp_path / "rom.img"
    assert run("pack", payload, "-o", holo, "--magic", "ROBCO78", "--subtype", "0",
               "--load-addr", "0x800000").returncode == 0
    assert rimg.parse_header(holo.read_bytes())["abi_version"] == 1 << 16
    r = run("pack", payload, "-o", rom, "--magic", "ROM1", "--subtype", "0",
            "--load-addr", "0x400000", "--abi-version", "2.0")
    assert r.returncode == 1 and ": abi:" in r.stderr, r.stderr
    assert not rom.exists()


def test_seal_refuses_major_2(tmp_path):
    data = rom_image()
    struct.pack_into("<I", data, 0x40, 2 << 16)  # abi_version
    r = run("seal", write(tmp_path, data))
    assert r.returncode == 1 and ": abi:" in r.stderr, r.stderr


def test_pack_entry_offset(tmp_path):
    payload = write(tmp_path, bytes(64), "payload.bin")
    out = tmp_path / "boot.img"
    assert run("pack", payload, "-o", out, "--magic", "BOOT", "--subtype", "7",
               "--load-addr", "0x8000", "--entry", "0x20").returncode == 0
    assert struct.unpack_from("<I", out.read_bytes(), 0)[0] == 0xEA00001E  # b 0x80


@pytest.mark.parametrize("args, msg", [
    (["--magic", "BOOT", "--subtype", "7", "--load-addr", "0x8000", "--title", "x"], "META"),
    (["--magic", "BOOT", "--subtype", "7", "--load-addr", "0x8000", "--meta"], "META flag"),
    (["--magic", "ROM1", "--subtype", "0", "--load-addr", "0x400000", "--no-meta"], "META flag"),
    (["--magic", "ROM1", "--subtype", "0", "--load-addr", "0x500000"], "bounds"),
])
def test_pack_refuses_bad_images(tmp_path, args, msg):
    payload = write(tmp_path, b"abcd", "payload.bin")
    out = tmp_path / "out.img"
    r = run("pack", payload, "-o", out, *args)
    assert r.returncode == 1 and msg in r.stderr, r.stderr
    assert not out.exists()


@pytest.mark.parametrize("entry", ["-4", "2", "0x40", "0x44", "0x1000"])
def test_pack_rejects_bad_entry(tmp_path, entry):
    payload = write(tmp_path, bytes(64), "payload.bin")
    out = tmp_path / "out.img"
    r = run("pack", payload, "-o", out, "--magic", "BOOT", "--subtype", "7",
            "--load-addr", "0x8000", "--entry", entry)
    assert r.returncode == rimg.EX_USAGE and "entry offset" in r.stderr, r.stderr
    assert not out.exists()
    with pytest.raises(rimg.RimgError):
        rimg.pack(bytes(64), "BOOT", 7, 0x8000, entry=int(entry, 0))


@pytest.mark.parametrize("entry, word", [(0, 0xEA000016), (0x3C, 0xEA000025)])
def test_pack_entry_bounds_that_work(tmp_path, entry, word):
    data = rimg.pack(bytes(64), "BOOT", 7, 0x8000, entry=entry)
    assert struct.unpack_from("<I", data, 0)[0] == word  # b 0x60 + entry


def test_branch_range():
    assert rimg.branch_to(8) == 0xEA000000
    assert rimg.branch_to(0) == 0xEAFFFFFE
    assert rimg.branch_to(8 + 4 * ((1 << 23) - 1)) == 0xEA7FFFFF
    assert rimg.branch_to(8 - 4 * (1 << 23)) == 0xEA800000
    for bad in (8 + 4 * (1 << 23), 8 - 4 * (1 << 23) - 4, 6):
        with pytest.raises(rimg.RimgError):
            rimg.branch_to(bad)


def test_pack_usage(tmp_path):
    payload = write(tmp_path, b"abcd", "payload.bin")
    assert run("pack", payload, "--magic", "ROM1").returncode == rimg.EX_USAGE
    assert run("pack", payload, "-o", tmp_path / "x", "--magic", "ROM1", "--subtype", "0",
               "--load-addr", "0x400000", "--abi-version", "1").returncode == rimg.EX_USAGE


@pytest.mark.parametrize("key, value", [
    ("--subtype", "-1"), ("--subtype", "0x100000000"),
    ("--load-addr", "-0x8000"), ("--load-addr", "0x100008000"),
    ("--mem-size", "-1"), ("--mem-size", "0x100000000"),
])
def test_pack_refuses_numbers_outside_32_bits(tmp_path, key, value):
    payload = write(tmp_path, bytes(64), "payload.bin")
    out = tmp_path / "out.img"
    args = {"--subtype": "7", "--load-addr": "0x8000", key: value}
    r = run("pack", payload, "-o", out, "--magic", "BOOT", *(f"{k}={v}" for k, v in args.items()))
    assert r.returncode == 1 and "pack: bounds:" in r.stderr, r.stderr
    assert not out.exists()


@pytest.mark.parametrize("cmd", ["seal", "pack"])
def test_name_must_be_ascii(tmp_path, cmd):
    out = tmp_path / "out.img"
    if cmd == "seal":
        r = run("seal", write(tmp_path, make_image()), "-o", out, "--name", "PIPÉ")
    else:
        r = run("pack", write(tmp_path, bytes(64), "payload.bin"), "-o", out, "--magic", "BOOT",
                "--subtype", "7", "--load-addr", "0x8000", "--name", "Ünit")
    assert r.returncode == 1 and f"{cmd}: version: name is not ASCII" in r.stderr, r.stderr
    assert not out.exists()


@pytest.mark.parametrize("option, value", [
    ("--image-version", "١.2.3"), ("--image-version", "1.２.3"),
    ("--abi-version", "١.4"), ("--image-version", "1..3"),
])
def test_versions_take_ascii_digits_only(tmp_path, option, value):
    out = tmp_path / "out.img"
    r = run("pack", write(tmp_path, bytes(64), "payload.bin"), "-o", out, "--magic", "BOOT",
            "--subtype", "7", "--load-addr", "0x8000", f"{option}={value}")
    assert r.returncode == rimg.EX_USAGE, r.stderr
    assert not out.exists()
    parse = rimg.parse_version if option == "--image-version" else rimg.parse_abi
    with pytest.raises(ValueError):
        parse(value)


# ---- rimg.py data: data items, ROBCO78 subtypes 2 to 5 ----

LABEL = (b"version = 1\n\n[tape]\nstart = INTRO.HTP\n\n[items]\n1 = INTRO.HTP\n"
         b"2 = SIDE_A.HTP\n3 = SIDE_B.HTP\n")


def test_data_layout():
    payload = bytes(range(256)) * 146 + bytes(range(124))
    assert len(payload) == 37500
    out = rimg.data_item(payload, 3, "MUSIC", rate=37500, loop=True)
    size = 0x140 + 37500
    assert len(out) == size
    assert struct.unpack_from("<I", out, 0)[0] == 0xEAFFFFFE
    assert out[4:0x20] == bytes(0x1C)
    h = rimg.parse_header(out)
    assert h["magic"] == b"ROBCO78\0"
    assert (h["flags"], h["load_addr"], h["file_size"], h["mem_size"]) == (1, 0, size, size)
    assert h["abi_version"] == rimg.ABI_MAJOR["ROBCO78"] << 16
    assert h["subtype"] == 3
    assert h["name"].rstrip(b"\0") == b"MUSIC"
    assert out[0x60:0x120] == bytes(0xC0)
    assert struct.unpack_from("<IIHHI16s", out, 0x120) == (0x140, 37500, 0, 1, 37500, bytes(16))
    assert out[0x140:] == payload
    rimg.validate(out)


def payload_for(kind):
    return {"data": b"\x01\x02\x03", "audio": b"\x80" * 8000, "text": b"Hello\n",
            "label": LABEL}[kind]


@pytest.mark.parametrize("kind", sorted(rimg.DATA_KINDS))
def test_data_each_kind(tmp_path, kind):
    src = write(tmp_path, payload_for(kind), "payload")
    out = tmp_path / "ITEM.HTP"
    r = run("data", src, "-o", out, "--kind", kind, "--name", "ITEM")
    assert r.returncode == 0, r.stderr
    r = run("verify", out)
    assert (r.returncode, r.stdout.strip()) == (0, "ok")
    lines = run("info", out).stdout.splitlines()
    assert f"kind={kind}" in lines
    if kind in ("text", "label"):
        assert "data_rate=0x0" in lines


def test_data_command_matches_function(tmp_path):
    payload = b"\x80\x90" * 18750
    src = write(tmp_path, payload, "payload")
    out = tmp_path / "SONG.HTP"
    r = run("data", src, "-o", out, "--kind", "audio", "--name", "SONG", "--rate", "37500",
            "--loop", "--title", "A song", "--icon", ICON_PBM, "--image-version", "1.2.3")
    assert r.returncode == 0, r.stderr
    with open(ICON_PBM, "rb") as f:
        icon = rimg.parse_icon(f.read())
    want = rimg.data_item(payload, 3, "SONG", 0x010203, "A song", icon, 37500, True)
    assert out.read_bytes() == want


REFUSALS = [
    ("kind_1", dict(payload=b"x", subtype=1), rimg.E_BOUNDS),
    ("kind_6", dict(payload=b"x", subtype=6), rimg.E_BOUNDS),
    ("rate_44100", dict(payload=b"\x80" * 44100, subtype=3, rate=44100), rimg.E_BOUNDS),
    ("rate_on_text", dict(payload=b"a", subtype=4, rate=8000), rimg.E_BOUNDS),
    ("loop_on_label", dict(payload=b"version = 1\n", subtype=5, loop=True), rimg.E_BOUNDS),
    ("empty", dict(payload=b"", subtype=2), rimg.E_SIZE),
    ("audio_short_8000", dict(payload=b"\x80" * 7999, subtype=3), rimg.E_SIZE),
    ("audio_short_37500", dict(payload=b"\x80" * 37499, subtype=3, rate=37500), rimg.E_SIZE),
    ("text_long", dict(payload=b"a" * 32769, subtype=4), rimg.E_SIZE),
    ("label_long", dict(payload=b"#" * 2049, subtype=5), rimg.E_SIZE),
    ("text_byte", dict(payload=b"a\x01", subtype=4), rimg.E_IO),
    ("label_bad", dict(payload=b"no equals sign\n", subtype=5), rimg.E_IO),
    ("name_17", dict(payload=b"x", subtype=2, name="A" * 17), rimg.E_VERSION),
]


@pytest.mark.parametrize("kw,code", [r[1:] for r in REFUSALS], ids=[r[0] for r in REFUSALS])
def test_data_refuses(kw, code):
    kw = dict(kw)
    payload, subtype = kw.pop("payload"), kw.pop("subtype")
    with pytest.raises(rimg.RimgError) as e:
        rimg.data_item(payload, subtype, **kw)
    assert e.value.code == code


def test_data_text_bytes():
    for b in range(256):
        ok = b in (0x09, 0x0A) or 0x20 <= b <= 0x7E
        try:
            rimg.data_item(bytes([b]), 4)
            got = True
        except rimg.RimgError as e:
            assert e.code == rimg.E_IO
            got = False
        assert got == ok, hex(b)
    rimg.data_item(b"\r\n", 4)
    for text in (b"\r", b"\rx", b"\n\r"):
        with pytest.raises(rimg.RimgError):
            rimg.data_item(text, 4)


LABEL_CASES = [
    ("example", LABEL, True),
    ("no_items", b"version = 1\n[tape]\nstart = A.HTP\n", True),
    ("lower_case", b"version = 1\n[items]\n1 = intro.htp\n2 = side_a.htp\n", True),
    ("quoted_hash", b'version = 1\n[items]\n1 = "#1.HTP"\n', True),
    ("repeat_last_good", b"version = 1\n[items]\n1 = BAD\n1 = GOOD.HTP\n", True),
    ("version_2", b"version = 2\n[tape]\nstart = nope\n[items]\n1 = A.HTP\n2 = a.htp\n", True),
    ("key_02_no_item", b"version = 1\n[items]\n1 = A.HTP\n02 = A.HTP\n", True),
    ("no_equals", b"version = 1\njunk\n", False),
    ("line_256", b"version = 1\n# " + b"x" * 254 + b"\n", False),
    ("section_32", b"version = 1\n[" + b"s" * 32 + b"]\n", False),
    ("start_txt", b"version = 1\n[tape]\nstart = A.TXT\n", False),
    ("name_9", b"version = 1\n[items]\n1 = ABCDEFGHI.HTP\n", False),
    ("twice_other_case", b"version = 1\n[items]\n3 = SIDE.HTP\n7 = side.htp\n", False),
]


@pytest.mark.parametrize("text,ok", [c[1:] for c in LABEL_CASES], ids=[c[0] for c in LABEL_CASES])
def test_data_label_rules(text, ok):
    if ok:
        rimg.data_item(text, 5)
        return
    with pytest.raises(rimg.RimgError) as e:
        rimg.data_item(text, 5)
    assert e.value.code == rimg.E_IO


@pytest.mark.parametrize("args", [
    ["--kind", "data"],
    ["--name", "X"],
    ["--kind", "game", "--name", "X"],
    ["--kind", "audio", "--name", "X", "--rate", "44100"],
    ["--kind", "text", "--name", "X", "--rate", "8000"],
    ["--kind", "label", "--name", "X", "--loop"],
], ids=["no_name", "no_kind", "kind_game", "rate_44100", "rate_text", "loop_label"])
def test_data_usage(tmp_path, args):
    src = write(tmp_path, b"\x80" * 8000, "payload")
    out = tmp_path / "out.htp"
    r = run("data", src, "-o", out, *args)
    assert r.returncode == rimg.EX_USAGE, r.stderr
    assert not out.exists()


def test_data_bad_input_writes_nothing(tmp_path):
    src = write(tmp_path, b"caf\x80\n", "payload")
    out = tmp_path / "out.htp"
    r = run("data", src, "-o", out, "--kind", "text", "--name", "X")
    assert r.returncode == 1
    assert "data: io:" in r.stderr
    assert not out.exists()


def test_seal_takes_a_data_item(tmp_path):
    item = rimg.data_item(b"\x80" * 8000, 3, "VOICE")
    p = write(tmp_path, item, "VOICE.HTP")
    assert run("seal", p, "--title", "A voice").returncode == 0
    out = p.read_bytes()
    assert out[0x60:0x60 + 7] == b"A voice"
    assert out[0x120:] == item[0x120:]
    assert run("verify", p).returncode == 0


def test_info_kind_lines(tmp_path):
    for subtype, kind in ((0, "game"), (1, "utility"), (9, "unknown")):
        data = sealed(magic=b"ROBCO78\0", subtype=subtype, abi=1 << 16, flags=1, size=0x200,
                      load_addr=0x800000)
        lines = run("info", write(tmp_path, data)).stdout.splitlines()
        assert f"kind={kind}" in lines
        assert not any(line.startswith("data_") for line in lines)
        assert lines[-1].startswith("crc_ok=")
    lines = run("info", write(tmp_path, sealed())).stdout.splitlines()
    assert not any(line.startswith("kind=") for line in lines)
    assert lines[-1] == "crc_ok=1"


def test_info_data_block(tmp_path):
    item = rimg.data_item(b"\x80" * 37500, 3, "LOOP", rate=37500, loop=True)
    lines = run("info", write(tmp_path, item)).stdout.splitlines()
    for want in ("data_offset=0x140", "data_size=0x927c", "data_format=0x0", "data_flags=0x1",
                 "data_rate=0x927c"):
        assert want in lines
    assert lines[-1] == "crc_ok=1"
