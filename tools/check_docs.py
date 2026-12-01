#!/usr/bin/env python3
"""Check the Markdown documentation against the repository.

    check_docs.py [--root DIR] [--no-commands]

Fails (exit 1) when:
  - a relative link or image in a tracked .md file does not resolve,
    including #anchor targets, using GitHub's heading anchors of #
    and Setext headings; links and headings inside code or an HTML
    comment do not count;
  - a function declared in include/robco/*.h is missing from
    docs/guide/API.md and docs/guide/api/*.md, or one of them declares
    a function no header has (docs/guide/pending/ does not count);
  - a fenced block after <!-- check: runs --> in
    docs/guide/GETTING_STARTED.md fails when run from the root;
  - a tracked .md file contains an em dash, an emoji or a banned word.

Stdlib only. --no-commands skips the command check.

    check_docs.py --anchors --root DIR [--skip PATH]... < files

The anchor mode serves tools/check_doc_links.sh. It reads NUL-ended .md
paths, relative to DIR, on standard input and checks only their #anchor
links. A link into a --skip path, relative to DIR, is left alone, and so
is a link out of DIR or to a missing file. Symlinks are followed first. It never calls git. Each fault prints
"check-doc-links: <file>:<line> no heading for #<anchor> in <target>" on
stderr. Exits 0 with no fault, 1 with one, 2 when a file cannot be read.

Limits of the anchor check, in both modes. It reads # headings and Setext
headings, also inside block quotes. It skips fenced and indented code, code
spans and HTML comments. It does not check links on indented lines inside a
list. A heading right after a list marker counts. Front matter is not
scanned for links. Front matter runs from a --- first line to --- or ...,
holds a key: line, and has only blank, key:, list item, indented or #
lines. Any other block is Markdown, and so is a block of # lines alone.
A <!-- in a fence info string opens no comment. The .md test uses the target after symlinks. A code
block inside a list item can still give a heading, so a link to it passes
though GitHub shows no such heading. It follows symlinks before its
exclusions. It does not see code inside a block quote, so a heading-like
line there gives an anchor and a link there is checked. It does not take a
line that starts with an HTML tag as a Setext heading. It is not a full
Markdown parser: where a construct is unclear, it accepts the link.
"""

import argparse
import os
import re
import subprocess
import sys
import unicodedata
from urllib.parse import unquote

API_MD = "docs/guide/API.md"
# Topic files of the API reference. docs/guide/pending/ does not count.
API_DIR = "docs/guide/api"
GUIDE_MD = "docs/guide/GETTING_STARTED.md"
HEADER_DIR = "include/robco"

# Files the repo does not author. Their text follows upstream.
EXCLUDE_PREFIXES = ("third_party/",)

# Header functions API.md need not list. Keep this short: each entry
# needs a reason.
IGNORE_FUNCTIONS = {
    # Called only by the IRQ vector in src/arch/vectors.S.
    "robco_irq_dispatch",
}

BANNED_WORDS = re.compile(
    r"\b(claude|copilot|ai-generated|milestones?|workers?)\b", re.IGNORECASE)
EM_DASH = "—"
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️]")

CHECK_MARK = "<!-- check: runs -->"
FENCE = re.compile(r"^\s*(```+|~~~+)(.*)$")
LINK = re.compile(r"!?\[(?:[^\[\]]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)\s*$")
# Lines that open a block a Setext line cannot turn into a heading.
BLOCK_START = re.compile(r"^ {0,3}([-*+]\s|\d{1,9}[.)]\s|>|\||<)|^ {4}|^\t")
# Lines that end an open paragraph's Setext candidate.
PARA_BREAK = re.compile(r"^ {0,3}([-*+]\s|\d{1,9}[.)]\s|>|\||<)")
RULE = re.compile(r"^ {0,3}([-*_])( *\1){2,} *$")
LIST_ITEM = re.compile(r"^ {0,3}([-*+]|\d{1,9}[.)])(\s|$)")
INDENTED = re.compile(r"^( {0,3}\t| {4})")
QUOTE = re.compile(r"^ {0,3}> ?")
LIST_MARK = re.compile(r"^ {0,3}([-*+]|\d{1,9}[.)])[ \t]+")
C_KEYWORDS = {"return", "if", "while", "for", "switch", "else", "case", "sizeof",
              "do", "typedef", "struct", "enum", "union", "_Static_assert",
              "asm", "__asm__", "volatile"}


def tracked_markdown(root):
    """Tracked .md files, relative to root. Falls back to a walk without git."""
    try:
        out = subprocess.run(["git", "ls-files", "-z", "*.md"], cwd=root, check=True,
                             capture_output=True, text=True).stdout
        files = [f for f in out.split("\0") if f]
    except (OSError, subprocess.CalledProcessError):
        files = []
        for d, dirs, names in os.walk(root):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x != "build"]
            for n in names:
                if n.endswith(".md"):
                    files.append(os.path.relpath(os.path.join(d, n), root))
    return sorted(f for f in files if not f.startswith(EXCLUDE_PREFIXES))


def prose_lines(text):
    """Yields (line number, line, in_fence) for each line."""
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark[0] * len(mark)
                yield n, line, True
                continue
            if mark.startswith(fence) and not m.group(2).strip():
                fence = None
                yield n, line, True
                continue
        yield n, line, fence is not None


def strip_inline_code(line):
    return re.sub(r"(`+)(.+?)\1", "", line)


def cut_comments(line, in_comment):
    """The line without its HTML comment parts, and whether a comment is open
    at its end. A <!-- inside a code span is text."""
    masked = re.sub(r"(`+)(.+?)\1", lambda m: "x" * len(m.group(0)), line)
    out = []
    i = 0
    while i < len(line):
        if in_comment:
            j = masked.find("-->", i)
            if j < 0:
                return "".join(out), True
            i = j + 3
            in_comment = False
        else:
            j = masked.find("<!--", i)
            if j < 0:
                out.append(line[i:])
                break
            out.append(line[i:j])
            i = j + 4
            in_comment = True
    return "".join(out), in_comment


def rendered_lines(text):
    """Like prose_lines, with HTML comments cut out of the prose lines.

    A fence opens only outside a comment. A fence opener is read before a
    comment on its line, so a <!-- in its info string is text. A line that
    held only a comment comes out empty.
    """
    fence = None
    in_comment = False
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if fence is None and (in_comment or ("<!--" in line and not m)):
            was = in_comment
            cut, in_comment = cut_comments(line, in_comment)
            if was or in_comment or cut != line:
                yield n, cut, False
                continue
        if m:
            mark = m.group(1)
            if fence is None:
                fence = mark[0] * len(mark)
                yield n, line, True
                continue
            if mark.startswith(fence) and not m.group(2).strip():
                fence = None
                yield n, line, True
                continue
        yield n, line, fence is not None


def block_lines(text):
    """Yields (line number, line, kind) after rendered_lines.

    kind is "fence" in a fenced block, "code" in an indented code block,
    "list" for an indented line inside a list, which may be list text or
    code, and "text" otherwise. Indented code starts after a blank line, a
    fence or a heading, or at the top, outside a list.
    """
    after_break = True  # the line before was blank, a fence or a heading
    in_list = False
    in_code = False
    for n, line, in_fence in rendered_lines(text):
        if in_fence:
            after_break, in_code = True, False
            yield n, line, "fence"
            continue
        if not line.strip():
            after_break = True
            yield n, line, "text"
            continue
        if INDENTED.match(line):
            if in_code or (after_break and not in_list):
                in_code = True
                kind = "code"
            else:
                kind = "list" if in_list else "text"
            after_break = False
            yield n, line, kind
            continue
        in_code = False
        if LIST_ITEM.match(line):
            in_list = True
        elif after_break:
            in_list = False
        after_break = bool(HEADING.match(line))
        yield n, line, "text"


def unquote_block(line):
    """The quote depth of a line and its text without the > markers."""
    depth = 0
    while True:
        m = QUOTE.match(line)
        if not m:
            return depth, line
        line = line[m.end():]
        depth += 1


def list_heading(line):
    """The heading match of a heading after one list marker, or None.

    Quote marks may follow the marker, as in "- > ## Title".
    """
    m = LIST_MARK.match(line)
    if not m:
        return None
    return HEADING.match(unquote_block(line[m.end():])[1])


def slugify(heading):
    """GitHub's anchor for a heading text."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # links keep their text
    text = re.sub(r"<[^>]+>", "", text)                          # inline HTML
    text = text.replace("`", "")
    text = text.strip().lower()
    out = []
    for ch in text:
        if ch in " -_" or ch.isalnum() or unicodedata.category(ch) in ("Mn", "Pc"):
            out.append("-" if ch == " " else ch)
    return "".join(out)


YAML_KEY = re.compile(r"^[A-Za-z0-9_][\w .-]*:(\s|$)")
YAML_ITEM = re.compile(r"^\s*-(\s|$)")


def front_matter_end(lines):
    """Index of the first line after a --- front matter block, or 0.

    The block starts at the first line and ends at --- or .... It counts
    only when it holds a key: line and every other line is blank, a key:
    line, a list item, an indented line or a # comment. Otherwise it is
    Markdown, so a block of # lines alone is Markdown.
    """
    if not lines or lines[0].strip() != "---":
        return 0
    has_key = False
    for i in range(1, len(lines)):
        line = lines[i]
        if line.strip() in ("---", "..."):
            return i + 1 if has_key else 0
        if YAML_KEY.match(line):
            has_key = True
        elif not (not line.strip() or line[0] in " \t" or YAML_ITEM.match(line)
                  or line.startswith("#")):
            return 0
    return 0


def headings(text):
    """Heading texts in document order: # headings and Setext headings.

    A Setext heading is paragraph text followed by a line of = or -. A
    line of - after a blank line, a list item, a quote or a table row is a
    rule. A list item, a quote, a table row or a rule ends the paragraph a
    Setext line may turn into a heading. Headings in a block quote count.
    Indented code gives no heading. A --- front matter block at the top
    gives no heading.
    """
    out = []
    para = []      # lines of the open paragraph
    plain = False  # whether the open block may become a Setext heading
    para_depth = 0 # quote depth of the open paragraph
    skip_to = front_matter_end(text.splitlines())
    for i, line, kind in block_lines(text):
        if i <= skip_to or kind in ("fence", "code") or not line.strip():
            para, plain = [], False
            continue
        if kind == "list":
            line = line.lstrip()
        depth, line = unquote_block(line)
        if depth != para_depth:
            para, plain, para_depth = [], False, depth
        if not line.strip():
            para, plain = [], False
            continue
        m = HEADING.match(line) or list_heading(line)
        if m:
            out.append(m.group(2))
            para, plain = [], False
            continue
        if para and plain and SETEXT.match(line):
            out.append(" ".join(p.strip() for p in para))
            para, plain = [], False
            continue
        if RULE.match(line):
            para, plain = [], False
            continue
        if para and PARA_BREAK.match(line):
            para = []
        if not para:
            plain = not BLOCK_START.match(line)
        para.append(line)
    return out


def anchors(text):
    seen = {}
    result = set()
    for heading in headings(text):
        slug = slugify(heading)
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        result.add(slug if n == 0 else f"{slug}-{n}")
    return result


def has_heading(path, anchor, cache):
    """Whether the .md file at path has a heading for #anchor.

    The anchor is percent-decoded and compared in lower case. cache maps a
    path to its anchors.
    """
    if path not in cache:
        with open(path, encoding="utf-8", errors="replace") as f:
            cache[path] = anchors(f.read())
    return unquote(anchor).lower() in cache[path]


def has_scheme(target):
    return bool(re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I)) or target.startswith("//")


def check_anchors(root, files, skip):
    """Anchor faults in files, for tools/check_doc_links.sh.

    Reads only links whose anchor targets an existing .md file under root,
    outside the paths in skip. A missing file, a directory, another file
    type, an absolute path or a path out of root is left alone. Returns
    "<file>:<line> no heading for #<anchor> in <target>" lines.
    """
    root = os.path.abspath(root)
    real_root = os.path.realpath(root)
    real_skip = [os.path.relpath(os.path.realpath(os.path.join(root, s)), real_root)
                 .replace(os.sep, "/") for s in skip]
    errors = []
    cache = {}
    for rel in files:
        while rel.startswith("./"):
            rel = rel[2:]
        path = os.path.join(root, rel)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        skip_to = front_matter_end(text.splitlines())
        for n, line, kind in block_lines(text):
            if kind != "text" or n <= skip_to:
                continue
            for m in LINK.finditer(strip_inline_code(line)):
                target = m.group(1)
                if has_scheme(target):
                    continue
                file_part, _, anchor = target.partition("#")
                if not anchor:
                    continue
                file_part = unquote(file_part)
                if file_part.startswith("/"):
                    continue
                if file_part:
                    dest = os.path.normpath(os.path.join(os.path.dirname(path), file_part))
                else:
                    dest = path
                dest_rel = os.path.relpath(dest, root).replace(os.sep, "/")
                # Symlinks are followed before the root and skip tests.
                real = os.path.relpath(os.path.realpath(dest), real_root).replace(os.sep, "/")
                if real == ".." or real.startswith("../"):
                    continue
                if any(real == s or real.startswith(s + "/") for s in real_skip):
                    continue
                if not os.path.realpath(dest).endswith(".md") or not os.path.isfile(dest):
                    continue
                if not has_heading(dest, anchor, cache):
                    errors.append(f"{rel}:{n} no heading for #{anchor} in {dest_rel}")
    return errors


def check_links(root, files):
    errors = []
    cache = {}

    for rel in files:
        path = os.path.join(root, rel)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        skip_to = front_matter_end(text.splitlines())
        for n, line, kind in block_lines(text):
            if kind != "text" or n <= skip_to:
                continue
            for m in LINK.finditer(strip_inline_code(line)):
                target = m.group(1)
                if has_scheme(target):
                    continue
                file_part, _, anchor = target.partition("#")
                file_part = unquote(file_part)
                if file_part:
                    dest = os.path.normpath(os.path.join(os.path.dirname(path), file_part))
                else:
                    dest = path
                if not os.path.exists(dest):
                    errors.append(f"{rel}:{n}: broken link {target}")
                    continue
                if (anchor and os.path.realpath(dest).endswith(".md")
                        and os.path.isfile(dest)):
                    if not has_heading(dest, anchor, cache):
                        errors.append(f"{rel}:{n}: no heading for #{anchor} in "
                                      f"{os.path.relpath(dest, root)}")
    return errors


def strip_c_comments(text):
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def drop_preprocessor(text):
    out = []
    cont = False
    for line in text.splitlines():
        if cont or line.lstrip().startswith("#"):
            cont = line.rstrip().endswith("\\")
            continue
        out.append(line)
    return "\n".join(out)


PROTO = re.compile(r"^((?:[A-Za-z_]\w*[\s*]+)+?)\**([A-Za-z_]\w*)\s*\(")


def declared_functions(text, inline_bodies):
    """Function names declared in C text: `type name(...);`.

    With inline_bodies, `static inline type name(...) {` counts too.
    """
    names = set()
    text = drop_preprocessor(strip_c_comments(text))
    start = 0
    for m in re.finditer(r"[;{}]", text):
        stmt = text[start:m.start()].strip()
        end = m.group(0)
        start = m.end()
        if end == "}" or not stmt:
            continue
        p = PROTO.match(stmt)
        if not p:
            continue
        words = p.group(1).split()
        if words[0] in C_KEYWORDS or p.group(2) in C_KEYWORDS:
            continue
        if any(w.strip("*") in C_KEYWORDS for w in words):
            continue
        if "=" in stmt.split("(", 1)[0]:
            continue
        if end == "{" and not (inline_bodies and "inline" in words):
            continue
        names.add(p.group(2))
    return names


def header_functions(root):
    names = set()
    d = os.path.join(root, HEADER_DIR)
    for n in sorted(os.listdir(d)):
        if n.endswith(".h"):
            with open(os.path.join(d, n), encoding="utf-8") as f:
                names |= declared_functions(f.read(), inline_bodies=True)
    return names


def api_functions(text):
    """Functions API.md declares in its fenced code blocks."""
    code = []
    for _, line, in_fence in prose_lines(text):
        if in_fence and not FENCE.match(line):
            code.append(line)
        elif not in_fence:
            code.append(";")
    return declared_functions("\n".join(code), inline_bodies=True)


def api_files(root):
    """API.md, then the topic files in docs/guide/api/, relative to root."""
    files = [API_MD]
    d = os.path.join(root, API_DIR)
    if os.path.isdir(d):
        files += [f"{API_DIR}/{n}" for n in sorted(os.listdir(d)) if n.endswith(".md")]
    return files


def check_api(root):
    if not os.path.exists(os.path.join(root, API_MD)):
        return [f"{API_MD}: missing"]
    documented = set()
    errors = []
    declared = header_functions(root)
    for rel in api_files(root):
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            names = api_functions(f.read())
        documented |= names
        errors += [f"{rel}: {n}() is documented but no header declares it"
                   for n in sorted(names - declared)]
    missing = [f"{API_MD}: {n}() is declared in {HEADER_DIR} but not documented"
               for n in sorted(declared - documented - IGNORE_FUNCTIONS)]
    return missing + errors


def marked_commands(text):
    """(line, command) for each line of a fenced block after the check marker."""
    cmds = []
    armed = False
    inside = False
    for n, line, in_fence in prose_lines(text):
        if not in_fence:
            inside = False
            if line.strip() == CHECK_MARK:
                armed = True
            elif line.strip():
                armed = False
            continue
        if FENCE.match(line) and not inside:
            inside = armed
            armed = False
            continue
        if inside and not FENCE.match(line):
            cmd = line.strip()
            if cmd and not cmd.startswith("#"):
                cmds.append((n, cmd))
    return cmds


def check_commands(root, rel=GUIDE_MD):
    path = os.path.join(root, rel)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        cmds = marked_commands(f.read())
    errors = []
    for n, cmd in cmds:
        r = subprocess.run(["sh", "-c", cmd], cwd=root, capture_output=True, text=True)
        if r.returncode != 0:
            tail = (r.stderr or r.stdout).strip().splitlines()[-3:]
            errors.append(f"{rel}:{n}: `{cmd}` exited {r.returncode}: " + " / ".join(tail))
    return errors


def check_words(root, files):
    errors = []
    for rel in files:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if EM_DASH in line:
                    errors.append(f"{rel}:{n}: em dash")
                if EMOJI.search(line):
                    errors.append(f"{rel}:{n}: emoji")
                for m in BANNED_WORDS.finditer(line):
                    errors.append(f"{rel}:{n}: banned word '{m.group(0)}'")
    return errors


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    p.add_argument("--no-commands", action="store_true")
    p.add_argument("--anchors", action="store_true")
    p.add_argument("--skip", action="append", default=[])
    args = p.parse_args(argv)

    if args.anchors:
        try:
            files = [f for f in sys.stdin.read().split("\0") if f]
            errors = check_anchors(args.root, files, args.skip)
        except OSError as e:
            print(f"check-doc-links: {e}", file=sys.stderr)
            return 2
        for e in errors:
            print(f"check-doc-links: {e}", file=sys.stderr)
        return 1 if errors else 0

    files = tracked_markdown(args.root)
    errors = check_links(args.root, files)
    errors += check_api(args.root)
    errors += check_words(args.root, files)
    if not args.no_commands:
        errors += check_commands(args.root)
    for e in errors:
        print(e, file=sys.stderr)
    if errors:
        print(f"check_docs: {len(errors)} problem(s)", file=sys.stderr)
        return 1
    print(f"check_docs: {len(files)} files, {len(header_functions(args.root))} functions, ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
