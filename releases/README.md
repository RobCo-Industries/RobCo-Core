# Suite releases

A suite release names one commit and one version for each of the six repositories. Its manifest lives here as `releases/suite-<YYYY.MM>.json`. A second release in the same month is `suite-<YYYY.MM>.1`, then `.2`, and so on.

[`tools/release/manifest.py`](../tools/release/manifest.py) writes and checks these files. It uses the Python standard library only.

## The manifest

```json
{
  "suite": "suite-2026.12",
  "repositories": {
    "RobCo-Core": {"version": "0.1.0", "commit": "<40 hex digits>"},
    "RETROS-BIOS": {"version": "0.1.0", "commit": "<40 hex digits>"},
    "MFBootAgent": {"version": "0.1.0", "commit": "<40 hex digits>"},
    "UOS": {"version": "0.1.0", "commit": "<40 hex digits>"},
    "Pip-OS": {"version": "0.1.0", "commit": "<40 hex digits>"},
    "Deitrix": {"version": "0.1.0", "commit": "<40 hex digits>"}
  }
}
```

- The file has the keys `suite` and `repositories` and nothing else.
- `suite` is `suite-YYYY.MM` or `suite-YYYY.MM.N`.
- All six repositories are there, and no other one.
- Each entry has `version`, as `MAJOR.MINOR.PATCH`, and `commit`, the full 40-digit commit. Nothing else.
- The digits of `suite` and of `version` are the ASCII digits `0` to `9`.
- A version fits an image header: the major is at most 65535, the minor and the patch at most 255, as [the image format](../docs/spec/IMAGE_FORMAT.md#inputs) gives them.
- No object gives a key twice. The tool refuses a file that does.
- The RobCo-Core commit is the library commit the stages pin. The manifest itself sits on a later commit.

## The note

Each manifest has a note beside it: `releases/suite-<YYYY.MM>.md` for `releases/suite-<YYYY.MM>.json`. It is the hand-written part of the release note, such as what was tested and what ran on a real board. `assemble.py --notes` adds it after the generated text. Its first line with text is a `## ` heading, never a `# ` title, since the release note has one already. The release workflow fails a named manifest with no note beside it. A manifest's file name is its `suite` followed by `.json`, or the workflow fails it before the night.

## The rules

`check` reads the six checkouts under a work folder, one folder per repository, named as the repository. It reads every file at the manifest's commit with git, never from the working tree, so an edit that is not committed changes nothing. A file missing at that commit is an error that names the repository, the commit and the path. It checks every rule, prints one `::error::` line per broken rule and only then exits with 1.

- The manifest has the shape above.
- Each checkout holds the manifest's commit. It does not have to be checked out.
- Each commit is on its repository's default branch: `main` for RobCo-Core and RETROS-BIOS, `master` for the others. The checkout must therefore hold that branch, as `origin/<branch>` or as a local branch, with its history. A checkout fetched by commit alone, with no branch, fails this rule.
- RETROS-BIOS, MFBootAgent, UOS and Pip-OS pin the manifest's RobCo-Core commit.
- Deitrix pins the manifest's Pip-OS commit.
- The version in code equals the manifest's version. RETROS-BIOS reads `RETROS_VERSION_STR` in `src/robco_config.h`, MFBootAgent `MFB_VERSION_STR` in `src/robco_config.h`, `MT_VERSION_STR` in `maint/robco_config.h` and `DG_VERSION_STR` in `diag/robco_config.h`, UOS `UOS_VERSION_STR` in `src/kernel/robco_config.h`, Pip-OS the three `PIPOS_VERSION_` lines in `kernel/robco_config.h`, and Deitrix `VERSION :=` in its `Makefile`. RobCo-Core has no version in code. MFBootAgent builds three images, and each seals its own version, so its three lines must hold the same string. When they differ, the check fails and names each file with its value.
- Each `CHANGELOG.md` has an empty `## Unreleased` or `## [Unreleased]` section, and the next section is the manifest's version, as `## [0.1.0] - date` or `## 0.1.0`. `--rehearsal` skips this rule and no other.
- With `--tag NAME`, the tag equals the manifest's `suite`.

A `v` tag of a repository is checked by `remote-tags`, not by `check`.

## Vectors

[`tests/vectors/suite/`](../tests/vectors/suite/) holds one manifest per case and `vectors.ini`, which gives the result of each. [`generate.py`](../tests/vectors/suite/generate.py) writes them all. A reader in any language runs the same files and gives the same results.

Each section of `vectors.ini` is `[vector <name>]` with these keys:

| Key | Value |
|---|---|
| `input` | The file, in the same folder |
| `expect` | `ok` or `refused` |
| `problems` | Only with `refused`, and only when the file is JSON with no key given twice: how many problems the shape rules count |

A file that is not JSON or gives a key twice is refused whole and has no `problems`. The shape rules count problems like this:

| Rule | Problems |
|---|---|
| The top value is no object | One, and nothing else is checked |
| A top key other than `suite` and `repositories` | One for each |
| `suite` is missing, is no string or has another form | One |
| `repositories` is missing or is no object | One, and nothing below it is checked |
| A repository that is not one of the six | One for each |
| One of the six is missing | One for each |
| An entry that is no object | One, and its keys are not checked |
| A key of an entry other than `version` and `commit` | One for each |
| `version` is missing, is no string, has another form or does not fit an image header | One |
| `commit` is missing, is no string or is not 40 lower-case hex digits | One |

The Python tool is the only reader that runs them today, through [`test_release_manifest_vectors.py`](../tests/tools/test_release_manifest_vectors.py).

## The commands

```sh
python3 -I tools/release/manifest.py new --suite suite-2026.12 --work w --out releases/suite-2026.12.json
python3 -I tools/release/manifest.py check --manifest F --work w [--rehearsal] [--tag NAME] [--github-output F]
python3 -I tools/release/manifest.py verify-night --manifest F --versions VERSIONS.txt
python3 -I tools/release/manifest.py remote-tags --manifest F [--require] [--remote REPO=URL ...]
python3 -I tools/release/manifest.py tags --manifest F
```

- `new` writes a manifest from the checkouts under `w/`. Each of the five stages gets its `HEAD` commit and the version in code at that commit. RobCo-Core gets the library commit that RETROS-BIOS, MFBootAgent, UOS and Pip-OS pin at their `HEAD`, not the head of `main`: a release ships the stages with the library they were built and tested on. Its version is the newest version section of its changelog at that commit, or `0.1.0` when it has none. `new` fails when the four pins differ, when the pinned commit is missing from the RobCo-Core checkout or not on `main`, and when Deitrix's Pip-OS pin is not the Pip-OS `HEAD`. Move the pin first. It writes `--out` whole or not at all.
- `check` runs the rules above. With `--github-output` it writes `suite` and the six commits as `core_sha`, `retros_sha`, `mfboot_sha`, `uos_sha`, `pipos_sha` and `deitrix_sha`.
- `verify-night` reads the `VERSIONS.txt` of a nightly run. Each repository's 12-digit commit must start the manifest's commit, and its Note column must be empty, which means no pin differed.
- `remote-tags` asks each repository for its `v<version>` tag with `git ls-remote`. It is the only command that talks to a remote. A tag on another commit fails. A missing tag is printed and passes, unless `--require` is given. `--remote REPO=URL` replaces a repository's address, which is `https://github.com/RobCo-Industries/<name>.git` by default.
- `tags` prints the commands that make the six `v` tags, push them, then make and push the suite tag in RobCo-Core. It runs nothing. Each line names a repository by its folder, as `git -C UOS ...`, so run the lines from the work folder that holds the six checkouts. It does not ask a remote, so it prints a line for a tag that exists already: skip the lines of the tags `remote-tags` reports as present. The suite tag line holds `MANIFEST_COMMIT` in place of the commit that holds the manifest, since the tool cannot know it.

Every command exits 0 on success and 1 with `::error::` lines on any failure. An output file that cannot be written is such a failure, and its line names the path.
