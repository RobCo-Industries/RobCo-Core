# Release tools

Standard library Python tools for a release of the suite. Run them with `python3 -I`. On an error they print an `::error::` line and exit with code 1. None of them makes a tag.

## cut_changelog.py

Turns the unreleased section of a changelog into a version section. It reads both `## Unreleased` and `## [Unreleased]`. It joins a `### ` group that appears twice into its first place and rewrites no entry. It refuses an empty unreleased section and a version that already has a section.

```sh
python3 -I tools/release/cut_changelog.py cut CHANGELOG.md --version 1.0.0 --date 2026-12-01
python3 -I tools/release/cut_changelog.py check CHANGELOG.md --version 1.0.0
python3 -I tools/release/cut_changelog.py section CHANGELOG.md --version 1.0.0
```

`check` passes when the unreleased section is empty and the next section is that version. `section` prints the version's section.

The tool reads headings and code fences, not all of Markdown. A line of three or more backticks or tildes opens a fence at any indent, since an entry in a list holds its code indented, and the same mark, at least as long, closes it. A heading inside a fence is text. So a fence line shown as indented code, four spaces in with no fence around it, would be read as a real fence: put such an example inside a fence.

## notices.py

Joins the `LICENSE` of the six repositories and each licence file under `RobCo-Core/third_party/` into one file. A licence file is one whose name starts with `LICENSE`, `LICENCE` or `COPYING`. `--work` holds one checkout per repository, named as the repository. A missing licence file fails. The same inputs give the same bytes.

```sh
python3 -I tools/release/notices.py --work w --out NOTICES.txt
```

Licence files directly in `third_party/` come first, then the folders. Other loose files there are ignored. Each folder inside a package under `third_party/`, the package folder included, gives its own licence files, or its `PROVENANCE` file when it has none, as the font in `third_party/fixedsys-excelsior/` does. A package folder must state its own terms: one with no licence file and no `PROVENANCE` of its own fails, even when a folder inside it has a licence. A package's own texts come before those of the folders inside it. A folder the tool cannot read fails too.

## assemble.py

Builds the files of a release from one night's two `pins` card folders, as the nightly run uploads them. It checks each folder's `SHA256SUMS`, needs the two `VERSIONS.txt` to be the same, packs each image with `gzip -n` and checks that `gunzip -c` gives the night's SHA-256 again. It writes `assets/` with the two `.gz` images, `fetch_firmware.sh`, `NOTICES.txt`, `VERSIONS.txt`, `<suite>.json` and `SHA256SUMS`, and the release note `NOTES.md`. `--out` must not exist. It does not compare the night with the manifest: `manifest.py verify-night` does.

```sh
python3 -I tools/release/assemble.py --manifest suite.json --terminal card-terminal \
    --pipboy card-pipboy --notices NOTICES.txt --fetch-firmware tools/fetch_firmware.sh --out dist \
    [--notes releases/suite-2026.12.md]
```

`--notes FILE` adds the hand-written part of the note. `NOTES.md` is then the generated text, one empty line, and the file's text, ending with exactly one newline. Without `--notes`, `NOTES.md` is the generated text alone. The tool checks the file before it writes anything, and refuses it in this order:

1. `FILE is missing or no regular file`
2. `FILE is larger than 64 KiB`
3. `FILE is not UTF-8`
4. `FILE is empty`, also for a file of white space only
5. `FILE does not open with a ## heading`, when its first line with text does not start with `## `
