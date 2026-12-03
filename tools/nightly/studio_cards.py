#!/usr/bin/env python3
"""Run RobCo-Studio's robco card check and card boot on the two nightly cards.

    studio_cards.py --robco studio/target/release/robco \\
        --terminal card-terminal --pipboy card-pipboy --core lib \\
        --work studio-work --out studio-out [--timeout 120] [--studio-commit SHA]

It checks each card against its SHA256SUMS before anything reads it. It
writes the boot file with make boot-json in the RobCo-Core checkout and puts
the firmware stub at boot/fwstub.bin beside it. It lays out a tool cache
that holds one QEMU tool: links to the QEMU programs on PATH. Then it runs
six commands, each in an environment of PATH, HOME, TMPDIR, LANG=C and
ROBCO_CACHE only: card check on each card, and card boot on each card,
without and with --input. All six run even when one fails. It keeps each
command's standard output and standard error in --out and prints a block
per command. The run fails when a command ends with a code other than 0,
when a verdict says failed, when the result line is missing, or when a
line of the output is no JSON object. A check "not run" is no failure by
itself, and the block lists it. At the end it checks both cards against
their SHA256SUMS again. It removes the work folder when all passed.
Standard library only.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile

HOSTS = {("Linux", "x86_64"): "linux-x64", ("Darwin", "arm64"): "macos-arm64"}
PROGRAMS = ("qemu-system-arm", "qemu-system-aarch64")
CARDS = (("terminal", "robco-terminal.img"), ("pipboy", "robco-pipboy.img"))
NOT_ASKED = ("Not asked: manifest, version and commits. The night has no suite manifest, "
             "so robco writes no line for them.")
# Time robco gets beyond --timeout, for the start of QEMU and the checks
# around the boot. A card check gets this alone.
SLACK = 120


class StudioError(Exception):
    pass


def host_name(system=None, machine=None):
    system = system or platform.system()
    machine = machine or platform.machine()
    try:
        return HOSTS[(system, machine)]
    except KeyError:
        raise StudioError(f"no QEMU tool for the host {system} {machine}: robco knows "
                          f"{', '.join(sorted(HOSTS.values()))}") from None


def qemu_version(text):
    """The version from the first line of qemu-system-arm --version."""
    first = text.splitlines()[0] if text else ""
    m = re.match(r"QEMU emulator version ([0-9][0-9A-Za-z.+_-]{0,63})(?:\s|$)", first)
    if not m:
        raise StudioError(f"no QEMU version in the line {first!r}")
    return m.group(1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def lay_out_cache(cache, path, host):
    """<cache>/tools/qemu/<version>/<host>/ with bin/ links to the QEMU
    programs on path and a 65-byte .robco-archive: the SHA-256 of
    qemu-system-arm."""
    found = {}
    for name in PROGRAMS:
        where = shutil.which(name, path=path)
        if not where:
            raise StudioError(f"{name} is not on PATH")
        found[name] = os.path.abspath(where)
    out = subprocess.run([found["qemu-system-arm"], "--version"], capture_output=True,
                         text=True, timeout=60, env={"PATH": path, "LANG": "C"})
    version = qemu_version(out.stdout)
    tool = os.path.join(cache, "tools", "qemu", version, host)
    os.makedirs(os.path.join(tool, "bin"))
    for name, target in found.items():
        os.symlink(target, os.path.join(tool, "bin", name))
    with open(os.path.join(tool, ".robco-archive"), "w", encoding="ascii", newline="\n") as f:
        f.write(sha256(found["qemu-system-arm"]) + "\n")
    return tool, version


def boot_files(core, work, env):
    """boot.json in work and the stub at work/boot/fwstub.bin, a real file."""
    for argv in (["make", "-C", core, "boot-json", f"BOOT_JSON={os.path.join(work, 'boot.json')}"],
                 ["make", "-s", "-C", os.path.join(core, "tests", "fwstub")]):
        p = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=300)
        if p.returncode != 0:
            raise StudioError(f"{' '.join(argv[:4])} failed with {p.returncode}:\n"
                              f"{p.stdout}{p.stderr}")
    os.mkdir(os.path.join(work, "boot"))
    shutil.copyfile(os.path.join(core, "tests", "fwstub", "build", "fwstub.bin"),
                    os.path.join(work, "boot", "fwstub.bin"))


def read_sums(path):
    sums = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            digest, _, name = line.rstrip("\n").partition("  ")
            sums[name] = digest
    return sums


def card_problem(folder, name):
    """None when folder/name matches its line of folder/SHA256SUMS."""
    sums = read_sums(os.path.join(folder, "SHA256SUMS"))
    if name not in sums:
        return f"{folder}/SHA256SUMS does not list {name}"
    if sha256(os.path.join(folder, name)) != sums[name]:
        return f"{name} does not match SHA256SUMS"
    return None


def commands(cards, boot, timeout):
    """(label, argv after robco) of the six commands, in order."""
    out = []
    for kind, folder in cards:
        name = dict(CARDS)[kind]
        out.append((f"check-{kind}", ["card", "check", os.path.join(folder, name), "--sums",
                                      os.path.join(folder, "SHA256SUMS"), "--json"]))
    for kind, folder in cards:
        card = os.path.join(folder, dict(CARDS)[kind])
        base = ["card", "boot", card, "--boot", boot, "--timeout", str(timeout)]
        out.append((f"boot-{kind}", base + ["--json"]))
        out.append((f"boot-{kind}-input", base + ["--input", "--json"]))
    return out


def judge(code, stdout):
    """(counts text, lines to show, problems) for one command."""
    problems, shown, result = [], [], None
    if code != 0:
        problems.append(f"exit code {code}")
    for line in stdout.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            obj = None
        if not isinstance(obj, dict):
            problems.append(f"a line that is no JSON object: {line[:200]}")
            continue
        if obj.get("kind") == "verdict" and obj.get("state") != "held":
            state = obj.get("state")
            text = f"{state} {obj.get('check')} {obj.get('subject')}".rstrip()
            shown.append(f"{text}: {obj.get('detail')}")
            if state != "not run":
                problems.append(f"{state} {obj.get('check')} {obj.get('subject')}".rstrip())
        elif obj.get("kind") == "result":
            if result is not None:
                problems.append("more than one result line")
            result = obj
    if result is None:
        problems.append("no result line")
        counts = "no counts"
    else:
        counts = (f"{result.get('held')} held, {result.get('failed')} failed, "
                  f"{result.get('not_run')} not run")
        if result.get("failed") != 0:
            problems.append(f"the result counts {result.get('failed')} failed")
    return counts, shown, problems


def run(argv, environ=None, host=None):
    environ = os.environ if environ is None else environ
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--robco", required=True)
    p.add_argument("--terminal", required=True, help="the card-terminal folder")
    p.add_argument("--pipboy", required=True, help="the card-pipboy folder")
    p.add_argument("--core", required=True, help="a RobCo-Core checkout")
    p.add_argument("--work", required=True, help="a new folder for the boot file and the cache")
    p.add_argument("--out", required=True, help="where the outputs go")
    p.add_argument("--timeout", type=int, default=120, help="seconds per boot")
    p.add_argument("--studio-commit", default="", help="the RobCo-Studio commit, for the summary")
    args = p.parse_args(argv)
    robco = os.path.abspath(args.robco)
    work = os.path.abspath(args.work)
    out = os.path.abspath(args.out)
    cards = [("terminal", os.path.abspath(args.terminal)),
             ("pipboy", os.path.abspath(args.pipboy))]
    env = {"PATH": environ.get("PATH", "/usr/bin:/bin"),
           "HOME": environ.get("HOME", work),
           "TMPDIR": environ.get("TMPDIR") or tempfile.gettempdir(),
           "LANG": "C"}

    for kind, folder in cards:
        problem = card_problem(folder, dict(CARDS)[kind])
        if problem:
            print(f"::error::studio_cards: {problem}")
            return 1
    if os.path.lexists(work):
        print(f"::error::studio_cards: the work folder {work} already exists")
        return 1
    try:
        host = host or host_name()
        os.makedirs(work)
        boot_files(os.path.abspath(args.core), work, env)
        cache = os.path.join(work, "cache")
        _, version = lay_out_cache(cache, env["PATH"], host)
    except (StudioError, OSError, subprocess.SubprocessError) as e:
        for line in str(e).splitlines():
            print(f"::error::studio_cards: {line}")
        return 1
    run_env = dict(env, ROBCO_CACHE=cache)
    os.makedirs(out, exist_ok=True)

    blocks, failed = [], []
    for n, (label, rest) in enumerate(commands(cards, os.path.join(work, "boot.json"),
                                               args.timeout), 1):
        cmd = [robco] + rest
        limit = SLACK + (args.timeout if rest[1] == "boot" else 0)
        try:
            proc = subprocess.run(cmd, env=run_env, capture_output=True, text=True,
                                  timeout=limit)
            code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as e:
            code = f"none, killed after {limit} s"
            stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
            stderr = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
        for suffix, text in (("stdout", stdout), ("stderr", stderr)):
            with open(os.path.join(out, f"{n}-{label}.{suffix}"), "w", encoding="utf-8") as f:
                f.write(text)
        counts, shown, problems = judge(code if isinstance(code, int) else -1, stdout)
        if not isinstance(code, int):
            problems[0] = f"exit code {code}"
        lines = [f"{n}. {label}: robco {' '.join(rest)}", f"exit code {code}", counts]
        lines += [f"  {s}" for s in shown]
        if rest[1] == "check":
            lines.append(NOT_ASKED)
        lines += [f"  FAILED: {s}" for s in problems]
        blocks.append(lines)
        if problems:
            failed.append(f"command {n} ({label}) failed: {'; '.join(problems)}")

    for kind, folder in cards:
        name = dict(CARDS)[kind]
        if card_problem(folder, name):
            failed.append(f"{name} changed during the run")

    for lines in blocks:
        print("\n".join(lines) + "\n")
    for line in failed:
        print(f"::error::studio_cards: {line}")
    verdict = ("studio_cards: robco agrees: every check held"
               if not failed else f"studio_cards: {len(failed)} problem(s)")
    print(verdict)

    summary = environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        studio = (f"RobCo-Studio `{args.studio_commit[:12]}`" if args.studio_commit
                  else "RobCo-Studio")
        text = [f"## robco on the cards\n", f"{studio}, QEMU {version}, host {host}.\n"]
        for lines in blocks:
            text.append("```\n" + "\n".join(lines) + "\n```\n")
        text += [f"- {line}\n" for line in failed]
        text.append(f"\n{verdict}\n")
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(text))

    if failed:
        print(f"studio_cards: kept {work} for the failure")
        return 1
    shutil.rmtree(work)
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
