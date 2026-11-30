"""Unit tests for tools/check_docs.py on small trees in a temp directory."""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import check_docs  # noqa: E402

HEADER = """\
#ifndef ROBCO_DEMO_H
#define ROBCO_DEMO_H
#define DEMO_MAX(a, b) ((a) > (b) ? (a) : (b));
typedef void (*demo_fn_t)(int);
/* int not_a_function(void); */
int demo_init(unsigned flags);
void demo_long(unsigned a,
               unsigned b) __attribute__((noreturn));
static inline int demo_inline(int x)
{
    return demo_init(x);
}
#endif
"""

API = """\
# API

```c
int demo_init(unsigned flags);
void demo_long(unsigned a,
               unsigned b) __attribute__((noreturn));
static inline int demo_inline(int x);
```

```c
static void helper(void)
{
    int rc = demo_init(0);
}
```
"""


def make_tree(tmp_path, api=API, header=HEADER, files=None):
    (tmp_path / "include" / "robco").mkdir(parents=True)
    (tmp_path / "include" / "robco" / "demo.h").write_text(header)
    (tmp_path / "docs" / "guide").mkdir(parents=True)
    (tmp_path / "docs" / "guide" / "API.md").write_text(api)
    for name, text in (files or {}).items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return str(tmp_path)


def test_clean_tree_passes(tmp_path, capsys):
    root = make_tree(tmp_path, files={"README.md": "See [API](docs/guide/API.md#api).\n"})
    assert check_docs.main(["--root", root]) == 0
    assert "ok" in capsys.readouterr().out


def test_header_parser():
    names = check_docs.declared_functions(HEADER, inline_bodies=True)
    assert names == {"demo_init", "demo_long", "demo_inline"}


def test_api_parser_ignores_calls_and_definitions():
    assert check_docs.api_functions(API) == {"demo_init", "demo_long", "demo_inline"}


def test_broken_link(tmp_path):
    root = make_tree(tmp_path, files={"README.md": "[x](docs/missing.md) and ![i](img.png)\n"})
    errors = check_docs.check_links(root, ["README.md"])
    assert len(errors) == 2
    assert "docs/missing.md" in errors[0]


def test_links_in_code_are_ignored(tmp_path):
    text = "`[x](nope.md)`\n\n```\n[y](nope.md)\n```\n[web](https://example.com/x)\n"
    root = make_tree(tmp_path, files={"README.md": text})
    assert check_docs.check_links(root, ["README.md"]) == []


def test_missing_anchor(tmp_path):
    doc = "# Title\n\n## Boot and entry (`boot.h`)\n\n## Same\n\n## Same\n\n```\n# not a heading\n```\n"
    links = ("[a](doc.md#boot-and-entry-booth) [b](doc.md#same-1) [c](#local)\n"
             "[d](doc.md#not-a-heading) [e](doc.md#nope)\n\n## Local\n")
    root = make_tree(tmp_path, files={"doc.md": doc, "links.md": links})
    errors = check_docs.check_links(root, ["links.md"])
    assert len(errors) == 2
    assert "#not-a-heading" in errors[0]
    assert "#nope" in errors[1]


def test_anchor_mode_agrees_with_the_full_check(tmp_path, capsys, monkeypatch):
    doc = "# Title\n\n## Second part\n"
    links = "[a](b.md#second-part)\n[b](b.md#gone)\n[c](missing.md#x)\n"
    root = make_tree(tmp_path, files={"docs/b.md": doc, "docs/a.md": links})
    full = check_docs.check_links(root, ["docs/a.md"])
    assert full == ["docs/a.md:2: no heading for #gone in docs/b.md",
                    "docs/a.md:3: broken link missing.md#x"]
    assert check_docs.check_anchors(root, ["docs/a.md"], []) == [
        "docs/a.md:2 no heading for #gone in docs/b.md"]
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("./docs/a.md\0"))
    assert check_docs.main(["--anchors", "--root", root]) == 1
    err = capsys.readouterr().err
    assert err == "check-doc-links: docs/a.md:2 no heading for #gone in docs/b.md\n"


def test_slugify_matches_github():
    assert check_docs.slugify("Boot and entry (`boot.h`)") == "boot-and-entry-booth"
    assert check_docs.slugify("Put it on an SD card") == "put-it-on-an-sd-card"
    assert check_docs.slugify("config.txt") == "configtxt"
    assert check_docs.slugify("CRC-32 (`crc32.h`)") == "crc-32-crc32h"
    assert check_docs.slugify("robco_main") == "robco_main"


def test_undocumented_function(tmp_path):
    api = API.replace("int demo_init(unsigned flags);\n", "")
    root = make_tree(tmp_path, api=api)
    errors = check_docs.check_api(root)
    assert errors == [f"{check_docs.API_MD}: demo_init() is declared in include/robco "
                      "but not documented"]


def test_stale_function(tmp_path):
    api = API.replace("```\n\n", "int demo_gone(void);\n```\n\n", 1)
    root = make_tree(tmp_path, api=api)
    errors = check_docs.check_api(root)
    assert errors == [f"{check_docs.API_MD}: demo_gone() is documented but no header "
                      "declares it"]


@pytest.mark.parametrize("text,what", [
    ("Written by Claude.\n", "banned word"),
    ("A milestone.\n", "banned word"),
    ("Two workers.\n", "banned word"),
    ("This is AI-generated.\n", "banned word"),
    ("One — two.\n", "em dash"),
    ("Done ✅\n", "emoji"),
])
def test_banned_content(tmp_path, text, what):
    root = make_tree(tmp_path, files={"README.md": text})
    errors = check_docs.check_words(root, ["README.md"])
    assert len(errors) == 1 and what in errors[0]


def test_framework_and_network_are_not_banned(tmp_path):
    root = make_tree(tmp_path, files={"README.md": "The firmware and the network work.\n"})
    assert check_docs.check_words(root, ["README.md"]) == []


def test_checked_commands(tmp_path):
    guide = ("Not run:\n\n```sh\nfalse\n```\n\n"
             "<!-- check: runs -->\n```sh\n# a comment\ntrue\nexit 3\n```\n")
    root = make_tree(tmp_path, files={check_docs.GUIDE_MD: guide})
    errors = check_docs.check_commands(root)
    assert len(errors) == 1
    assert "`exit 3` exited 3" in errors[0]


def test_main_reports_failures(tmp_path, capsys):
    root = make_tree(tmp_path, files={"README.md": "[x](gone.md)\n"})
    assert check_docs.main(["--root", root, "--no-commands"]) == 1
    assert "gone.md" in capsys.readouterr().err


def test_api_topic_files_count(tmp_path):
    api = API.replace("int demo_init(unsigned flags);\n", "")
    topic = "# Topic\n\n```c\nint demo_init(unsigned flags);\nint demo_gone(void);\n```\n"
    pending = "# Pending\n\n```c\nvoid demo_long(unsigned a, unsigned b);\n```\n"
    root = make_tree(tmp_path, api=api.replace("void demo_long(unsigned a,\n"
                                               "               unsigned b) __attribute__((noreturn));\n", ""),
                     files={"docs/guide/api/topic.md": topic,
                            "docs/guide/pending/later.md": pending})
    errors = check_docs.check_api(root)
    assert errors == [
        f"{check_docs.API_MD}: demo_long() is declared in include/robco but not documented",
        "docs/guide/api/topic.md: demo_gone() is documented but no header declares it",
    ]


def anchor_faults(tmp_path, files, rel="links.md"):
    root = make_tree(tmp_path, files=files)
    return check_docs.check_anchors(root, [rel], [])


def test_setext_level_one_gives_an_anchor(tmp_path):
    doc = "Title here\n==========\n\nText.\n"
    assert check_docs.anchors(doc) == {"title-here"}
    assert anchor_faults(tmp_path, {"doc.md": doc, "links.md": "[a](doc.md#title-here)\n"}) == []


def test_setext_level_two_gives_an_anchor(tmp_path):
    doc = "Intro\n\nSecond part\n---\n"
    assert check_docs.anchors(doc) == {"second-part"}
    assert anchor_faults(tmp_path, {"doc.md": doc, "links.md": "[a](doc.md#second-part)\n"}) == []


def test_rule_after_a_blank_line_is_not_a_heading():
    assert check_docs.anchors("Some text\n\n---\n\nMore\n") == set()
    assert check_docs.anchors("---\n") == set()


def test_front_matter_gives_no_heading():
    doc = "---\ntitle: Doc\n---\n\n# Real\n"
    assert check_docs.anchors(doc) == {"real"}


def test_repeat_counts_across_both_heading_kinds():
    doc = "Same\n====\n\n## Same\n\nSame\n---\n"
    assert check_docs.anchors(doc) == {"same", "same-1", "same-2"}


def test_link_in_a_one_line_comment_is_not_checked(tmp_path):
    links = "# Links\n\nText <!-- [x](#old) --> and [y](#links).\n"
    assert anchor_faults(tmp_path, {"links.md": links}) == []
    root = make_tree(tmp_path / "full", files={"links.md": links})
    assert check_docs.check_links(root, ["links.md"]) == []


def test_link_in_a_comment_over_lines_is_not_checked(tmp_path):
    links = "# Links\n\n<!--\n[x](#old)\n```\n-->\n[y](#gone)\n"
    assert anchor_faults(tmp_path, {"links.md": links}) == ["links.md:7 no heading for #gone in links.md"]


def test_heading_in_a_comment_gives_no_anchor(tmp_path):
    doc = "<!--\n## Hidden\nOld\n---\n-->\n<!-- # Also hidden -->\n# Shown\n"
    assert check_docs.anchors(doc) == {"shown"}
    faults = anchor_faults(tmp_path, {"doc.md": doc, "links.md": "[a](doc.md#hidden)\n"})
    assert faults == ["links.md:1 no heading for #hidden in doc.md"]


def test_comment_marker_in_code_is_text():
    doc = "Uses `<!--` here\n\n# After\n"
    assert check_docs.anchors(doc) == {"after"}


def test_link_in_indented_code_is_not_checked(tmp_path):
    links = "# Links\n\nText:\n\n    [x](#gone)\n\n\tsee [y](#gone)\n\n[z](#links)\n"
    assert anchor_faults(tmp_path, {"links.md": links}) == []
    assert check_docs.anchors("    # Code\n\nText\n\n    # More code\n") == set()


def test_indented_line_in_a_paragraph_is_still_checked(tmp_path):
    links = "# Links\n\nText\n    [x](#gone)\n"
    assert anchor_faults(tmp_path, {"links.md": links}) == ["links.md:4 no heading for #gone in links.md"]


def test_list_ends_the_setext_candidate():
    assert check_docs.anchors("Text\n- item\n---\n") == set()
    assert check_docs.anchors("Text\n> quote\n---\n") == set()
    assert check_docs.anchors("Text\n***\nMore\n---\n") == {"more"}


def test_heading_in_a_block_quote_gives_an_anchor(tmp_path):
    doc = "> # Quoted title\n\n> > ## Deeper\n\n> Quoted setext\n> ---\n"
    assert check_docs.anchors(doc) == {"quoted-title", "deeper", "quoted-setext"}
    links = "[a](doc.md#quoted-title) [b](doc.md#deeper)\n"
    assert anchor_faults(tmp_path, {"doc.md": doc, "links.md": links}) == []


def test_list_continuation_with_a_valid_link_passes(tmp_path):
    links = "# Links\n\n- item\n\n    more, see [x](#links)\n"
    assert anchor_faults(tmp_path, {"links.md": links}) == []


def test_list_continuation_with_a_missing_anchor_is_accepted(tmp_path):
    links = "# Links\n\n- item\n\n    more, see [x](#gone)\n- next\n    [y](#gone)\n"
    assert anchor_faults(tmp_path, {"links.md": links}) == []


def test_heading_in_a_list_item_gives_an_anchor(tmp_path):
    assert check_docs.anchors("- ## Setup\n") == {"setup"}
    assert check_docs.anchors("1. ## Build\n") == {"build"}
    assert check_docs.anchors("> - ## Quoted\n\n- > ## Listed\n") == {"quoted", "listed"}
    links = "[a](doc.md#setup)\n"
    assert anchor_faults(tmp_path, {"doc.md": "- ## Setup\n", "links.md": links}) == []


def test_link_in_front_matter_is_not_checked(tmp_path):
    links = '---\nlink: "[x](#gone)"\n---\n\n# Links\n'
    assert anchor_faults(tmp_path, {"links.md": links}) == []
    root = make_tree(tmp_path / "full", files={"links.md": links})
    assert check_docs.check_links(root, ["links.md"]) == []


def test_markdown_test_uses_the_resolved_target(tmp_path):
    files = {"plain.txt": "no headings\n", "actual.md": "# Real\n",
             "links.md": "[a](alias.md#x)\n[b](noext#gone)\n"}
    root = make_tree(tmp_path, files=files)
    os.symlink("plain.txt", os.path.join(root, "alias.md"))
    os.symlink("actual.md", os.path.join(root, "noext"))
    assert check_docs.check_anchors(root, ["links.md"], []) == [
        "links.md:2 no heading for #gone in noext"]
    assert check_docs.check_links(root, ["links.md"]) == [
        "links.md:2: no heading for #gone in noext"]


def test_known_limit_code_in_a_list_item_gives_a_heading(tmp_path):
    # GitHub renders no heading here; the check accepts the link.
    doc = "- item\n\n        # Fake\n"
    assert "fake" in check_docs.anchors(doc)
    assert anchor_faults(tmp_path, {"doc.md": doc, "links.md": "[a](doc.md#fake)\n"}) == []


def test_comment_marker_in_a_fence_info_string_opens_no_comment(tmp_path):
    doc = "~~~text <!-- note\ncode\n~~~\n\n# After\n"
    assert check_docs.anchors(doc) == {"after"}
    links = "[a](doc.md#after)\n"
    assert anchor_faults(tmp_path, {"doc.md": doc, "links.md": links}) == []


def test_comment_after_a_closed_fence_is_still_honoured(tmp_path):
    doc = "```\ncode\n```\n<!--\n# Hidden\n-->\n# Shown\n"
    assert check_docs.anchors(doc) == {"shown"}


def test_rules_around_markdown_are_not_front_matter(tmp_path):
    doc = "---\n# Middle\nSome text.\n---\n\n# End\n"
    assert check_docs.anchors(doc) == {"middle", "some-text", "end"}
    links = "[a](doc.md#middle)\n"
    assert anchor_faults(tmp_path, {"doc.md": doc, "links.md": links}) == []
    assert check_docs.anchors("---\n# Only\n---\n") == {"only"}
    assert check_docs.anchors("---\nNote: read this.\n# Head\nSee [a](#head).\n\n---\n") == {"head"}


def test_yaml_front_matter_with_a_link_value_is_not_scanned(tmp_path):
    links = ('---\ntitle: Doc\n# a comment\ntags:\n  - "[x](#gone)"\n'
             'note: >\n  more [y](#gone)\n---\n\n# Links\n')
    assert anchor_faults(tmp_path, {"links.md": links}) == []


def test_front_matter_may_end_with_dots(tmp_path):
    doc = "---\ntitle: Doc\nlink: \"[x](#gone)\"\n...\n\n# Real\n"
    assert check_docs.anchors(doc) == {"real"}
    assert anchor_faults(tmp_path, {"links.md": doc}) == []
