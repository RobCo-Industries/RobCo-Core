# The robco command

`robco` is the command line of RobCo Studio. It installs SDK packages, writes a project from a template, builds a tape, runs it in QEMU and runs a project's scenarios. It also judges the card image of a suite release, by its files and by a boot in QEMU. This spec fixes what crosses between `robco` and whatever calls it: the command lines, the two output streams, the JSON lines of `--json`, the exit codes, the card image of a run, what ends a run, and the scenario files of `robco test`.

State today: RobCo-Studio has `robco --version`, `robco sdk list`, `robco sdk install`, `robco new`, `robco build`, `robco card check` and `robco card boot`. `robco update`, `robco run` and `robco test` are not built yet, and that tool answers them with `usage`, as unknown commands. It has no `robco run`, so it has no option `--kernel-card` either. [STUDIO_PROJECT.md](./STUDIO_PROJECT.md) fixes the project files and [SDK_PACKAGE.md](./SDK_PACKAGE.md) the packages. This spec is version 1 of every format it defines.

## Commands

| Command | Does | Needs a project |
|---|---|---|
| `robco sdk list [--index LOCATION]` | Lists the packages and tools in the cache, and with `--index` those the index offers | No |
| `robco sdk install PACKAGE[@VERSION] --index LOCATION` | Installs a package, and for `pipos` the two tools it names | No |
| `robco new TEMPLATE NAME` | Writes a new project folder from a template | No |
| `robco update --index LOCATION` | Resolves again and writes `robco.lock`. [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#robco-update) defines it. | Yes |
| `robco build [--index LOCATION]` | Builds `build/NAME.HTP` | Yes |
| `robco run --headless [--expect TEXT] [--timeout SECONDS] [--board BOARD] [--kernel-card CARD] [--index LOCATION]` | Builds, then boots the tape in QEMU and prints its serial lines | Yes |
| `robco test [SCENARIO...] [--update-golden] [--board BOARD[,BOARD...]] [--index LOCATION]` | Builds, then runs the project's scenarios in QEMU, on one board or on several | Yes |
| `robco card check CARD [--manifest FILE] [--sums FILE]` | Judges the image file of a released card, and starts no machine | No |
| `robco card boot CARD --boot FILE [--board BOARD] [--timeout SECONDS] [--input]` | Boots a released card in QEMU and judges the lines of its serial port | No |

Every command also takes `--json`. [robco --version](#robco---version) prints the version of the tool. It is not in the table: it takes `--json` too, and it checks no cache and writes no `result` line, as its section says.

### Options

- An option that takes a value is written as two arguments, `--index LOCATION`, or as one, `--index=LOCATION`.
- Options and the other arguments may come in any order after the command words `sdk list`, `sdk install`, `new`, `update`, `build`, `run`, `test`, `card check` and `card boot`.
- An unknown command, an unknown option, an option given twice, `--json` included, a missing value, a value outside its limits, a missing argument or an extra argument fails with `usage`. The command does nothing else.
- An argument that starts with `-` and is longer than one character is an option. One that is no option of the command fails with `usage`. A single `-` is a plain argument.
- In the two-argument form, the value of an option is the next argument, and an argument that starts with `-` is no value: `--index --json` fails with `usage` for a missing value. The one-argument form takes any value that is not empty: `--index=-odd`.
- `--` ends the options. Every argument after the first `--` is a plain argument, whatever it starts with, and the `--` itself is none. So `robco new holotape-c -- -P` names the project `-P`. `robco new -- holotape-c --json` takes `--json` as the project name, which then fails the name rules, and the command writes text and no JSON line. A `--` with nothing after it changes nothing. The command words come before it: `robco -- build` names no command.
- An option that a command line does not show is unknown to that command: `robco new` with `--index` fails with `usage`.
- `--index` follows [Where the index is](./SDK_PACKAGE.md#where-the-index-is). It is an option on every command line that shows it, with brackets or without. A command that must read the index and has no `--index` fails with `index: location`, and not with `usage`.
- `robco` with no argument fails with `usage`.
- The tool writes JSON lines when one of the arguments before the first `--` is exactly `--json`, wherever it stands among them, also after an unknown command. After `--` the text `--json` is a plain argument and switches nothing. One rule decides both what `--json` means to the command and which stream the lines go to, so the two cannot disagree.
- A command line that fails with `usage` still follows [Output streams](#output-streams), in the mode that the rule above gives.
- Every command of the table but `card check` then checks the place of the cache, by [The cache folder](./SDK_PACKAGE.md#the-cache-folder), and fails with `cache: path` before it reads any file. [robco --version](#robco---version) and [robco card check](#robco-card-check) check no cache.

### The project folder

A command that needs a project runs in the project root. It looks for the manifest, a file whose name ends in `.robco`, in the current folder only, as [The manifest's file name](./STUDIO_PROJECT.md#the-manifests-file-name) says. Without one it fails with `project: none`. When the folder holds a file `robco.toml`, the old name of the manifest, the detail says so and says to rename it to the project's name followed by `.robco`. With two or more it fails with `project: many`, and the detail names them in byte order. A folder of a template holds `template.robco`, so a command in it fails with `manifest: name` or `manifest: file`.

Before it looks, and right after the check of the cache, the command checks the path of the current folder. A path that is not valid Unicode text fails with `project: path`: bytes that are not UTF-8 on Linux and macOS, an unpaired surrogate on Windows. The reason is the one of [The cache folder](./SDK_PACKAGE.md#the-cache-folder): a build passes the project folder to the compiler as text, in the path maps too. The command has read no file and deleted nothing by then. A current folder that the host does not let the tool name or read is `io: read`.

`robco new` needs no project and makes the same check on the same folder, with the same code: the folder it writes is `NAME` in the current folder, and `NAME` is ASCII, so the path of the new project is valid Unicode text exactly when the path of the current folder is. [robco new](#robco-new) has its place among the checks of that command.

State: `robco build` makes this check and fails with `manifest: path`, not `project: path`. `robco new` does not make it.

### Output streams

| Mode | Standard output | Standard error |
|---|---|---|
| Without `--json` | Text for a person. Its wording is not a contract. `robco run --headless` is the exception: it writes the serial lines and nothing else, as [Serial lines](#serial-lines) says. | First the diagnostics of the compiler and the linker, as those programs print them. Then, when the command fails, one error line. It is the last line. |
| With `--json` | The JSON lines of [JSON lines](#json-lines), and nothing else | Nothing |

A command that fails without `--json` prints exactly one error line:

```
<code>: <detail>
```

`<code>` is a code of [Error codes](#error-codes), such as `manifest: name`. `<detail>` is text for a person, on the same line. A tool acts on the code and on the exit code, never on the detail.

## Exit codes

Every command ends with one of these codes. A caller can act on the code alone.

| Code | Name | Meaning | Commands |
|---|---|---|---|
| 0 | `ok` | The command did what it was asked, and every check it made held | All |
| 1 | `failed` | The command ran to its end, and a check did not hold: a check on the running tape, or a check of a card | `run`, `test`, `card check`, `card boot` |
| 2 | `usage` | The command line is wrong | All |
| 3 | `project` | The project's files, or a value given for the project, are refused | All but `sdk list`, `sdk install` and `card check`. `card boot` uses it for `run: board` only. |
| 4 | `sdk` | A package, a tool, the index or the cache is refused | All but `card check` |
| 5 | `build` | A compile, the link, `objcopy` or the seal failed | `build`, `run`, `test` |
| 6 | `timeout` | The time limit of a run passed before the run ended | `run`, `card boot` |
| 7 | `simulator` | QEMU did not start, died or stopped answering | `run`, `test`, `card boot` |
| 8 | `guest` | The machine failed outside the tape: a kernel fault, a runner ROM that did not report, or one that could not read its settings | `run`. `card boot` reports a kernel fault as a failed check, with 1, since the fault is what it looks for. |
| 9 | `io` | The host refused to read, write, create or rename a file | All |
| 10 | `internal` | A fault of the tool itself. The message asks for a report. | All |

A command that cannot tell which case holds never ends with 0.

`robco run` gives one code per outcome. [What ends a run](#what-ends-a-run) has the rules.

| Outcome of `robco run --headless` | With `--expect TEXT` | Without `--expect` |
|---|---|---|
| A line held `TEXT` | 0 | |
| The tape ended with an exit status, whatever the status | 1, `run: unmatched` | 0 |
| The tape ended in another way: the kernel killed it, or it was missing or damaged on the card, so `holo_launch` returned a negative value | 1, `run: unmatched` | 1, `run: tape` |
| The time limit passed | 6 | 6 |
| QEMU did not start, died or did not answer | 7 | 7 |
| A line held an `ev=exception` or `ev=panic` marker, or an `ev=ready` marker of the kernel before the runner's `done` line | 8 | 8 |
| The runner ROM reported `result=config`: it could not read its settings or make its key | 8 | 8 |

A tape that is missing or damaged on the card gives 1 and not 8: the runner started, called `holo_launch` and reported what it returned. Code 8 is for a machine that gave no such report.

`robco test` counts runs. A run is one scenario on one board. The command ends with 0 when every run passed, with 7 when QEMU failed in at least one run, and with 1 when a run failed and QEMU failed in none. A fault of the machine inside a run fails that run, so it gives 1.

### Error codes

Every failure has one code. This table maps each code to its exit code, including the codes that [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#errors) and [SDK_PACKAGE.md](./SDK_PACKAGE.md) define.

| Code | Exit | Defined in | When |
|---|---|---|---|
| `usage` | 2 | [Options](#options) | The command line is wrong |
| `project: none` | 3 | [The project folder](#the-project-folder) | The current folder holds no file whose name ends in `.robco` |
| `project: many` | 3 | [The project folder](#the-project-folder) | The current folder holds two or more files whose names end in `.robco`, compared without regard to case |
| `project: path` | 3 | [The project folder](#the-project-folder) | The path of the project folder is not valid Unicode text, so the tool cannot build in it. For `robco new` it is the path of the current folder, which the new project folder lies in. |
| `manifest: syntax`, `manifest: format`, `manifest: unknown key`, `manifest: type`, `manifest: missing`, `manifest: name`, `manifest: version`, `manifest: title`, `manifest: kind`, `manifest: subtype`, `manifest: platform`, `manifest: abi`, `manifest: path`, `manifest: icon`, `manifest: sources`, `manifest: file` | 3 | [Errors](./STUDIO_PROJECT.md#errors) | The manifest is refused, or its file name is not `project.name` followed by `.robco` |
| `lock: syntax`, `lock: format`, `lock: unknown key`, `lock: entry`, `lock: stale`, `lock: hash`, `lock: missing`, `lock: tool` | 3 | [Reading the lock](./STUDIO_PROJECT.md#reading-the-lock), [A stale lock](./STUDIO_PROJECT.md#a-stale-lock), [What the lock pins](./STUDIO_PROJECT.md#what-the-lock-pins) | `robco.lock` is refused, or no longer matches what it pins |
| `new: name`, `new: template`, `new: exists` | 3 | [robco new](#robco-new) | The name, the template or the folder is refused |
| `run: board` | 3 | [Starting QEMU](#starting-qemu) | The package has no such board. `robco test` uses the same code, and `robco card boot` for a board that its `boot.json` does not list. |
| `run: kernel` | 3 | [The kernel of a released card](#the-kernel-of-a-released-card) | The card of `--kernel-card` has no kernel that the run can use |
| `test: none`, `test: name`, `test: syntax`, `test: format`, `test: unknown key`, `test: type`, `test: missing`, `test: step`, `test: value`, `test: golden` | 3 | [Scenario files](#scenario-files) | A scenario file or a golden image is refused |
| `package: archive`, `package: format`, `package: manifest`, `package: hash` | 4 | [The archive](./SDK_PACKAGE.md#the-archive), [Reading sdk.json](./SDK_PACKAGE.md#reading-sdkjson) | A package is refused: its archive, a format it uses, one of its files `sdk.json`, `flags.json` and `boot.json`, or a hash |
| `index: location`, `index: read`, `index: syntax`, `index: format`, `index: entry`, `index: duplicate`, `index: host` | 4 | [Reading the index](./SDK_PACKAGE.md#reading-the-index) | The index has no location, could not be fetched or opened, is not valid, or has no archive for this host |
| `sdk: no package`, `sdk: no tool` | 4 | [Version and ABI rules](./SDK_PACKAGE.md#version-and-abi-rules) | Nothing in the index fits |
| `tool: hash` | 4 | [Hashes](./SDK_PACKAGE.md#hashes) | A tool archive fails its check, or the cache holds another archive of that tool |
| `tool: archive` | 4 | [Tool archives](./SDK_PACKAGE.md#tool-archives) | A tool archive cannot be extracted, or does not hold what the index says |
| `tool: program` | 4 | [robco build](#robco-build), [Starting QEMU](#starting-qemu) | An installed tool folder lacks a program the command must start |
| `firmware: hash` | 4 | [Firmware pins](./SDK_PACKAGE.md#firmware-pins) | A firmware file fails its check |
| `cache: path` | 4 | [The cache folder](./SDK_PACKAGE.md#the-cache-folder) | `ROBCO_CACHE` is not an absolute path, the system names no cache folder, or the path of the cache is not valid Unicode text |
| `templates: none`, `templates: format`, `templates: manifest`, `templates: token` | 4 | [robco new](#robco-new), [templates.json](./SDK_PACKAGE.md#templatesjson) | No `templates` package is installed, or the installed one is refused |
| `build: compile`, `build: link`, `build: objcopy`, `build: seal` | 5 | [robco build](#robco-build) | A build step failed |
| `run: unmatched`, `run: tape` | 1 | [What ends a run](#what-ends-a-run) | The tape ended without the awaited result |
| `run: timeout` | 6 | [What ends a run](#what-ends-a-run), [What ends a boot](#what-ends-a-boot) | The time limit passed |
| `sim: start`, `sim: died`, `sim: qmp` | 7 | [Starting QEMU](#starting-qemu) | QEMU did not start, died or did not answer. `robco card boot` uses the same codes. |
| `guest: fault`, `guest: runner` | 8 | [What ends a run](#what-ends-a-run) | The machine failed outside the tape |
| `test: failed` | 1 | [robco test](#robco-test) | At least one run of a scenario failed |
| `card: failed` | 1 | [robco card check](#robco-card-check) | At least one check of the card failed |
| `boot: failed` | 1 | [robco card boot](#robco-card-boot) | At least one check of the card or of its boot failed |
| `io: read`, `io: write` | 9 | This table | The host refused to open, read, write, create or rename a file that exists or should be made. The detail names the path. It covers the manifest, `robco.lock`, the sources, the outputs and the cache. A file of the project that is simply absent has its own code, such as `project: none`. A local index that cannot be read is `index: read`. |
| `internal` | 10 | This table | A fault of the tool itself |

`test: failed` gives exit code 7 in place of 1 when QEMU failed in a run, as [Exit codes](#exit-codes) says.

The table is closed. A tool reports no code that it lacks, and a code that a tool would need and the table lacks is a change to this spec first. A tool that meets a failure with no code of its own reports `internal`.

### Order of checks

A tool reads seven kinds of file. It checks every one in the same six steps and reports the first failure, so two tools give the same code for the same bad file.

1. The file is there, and the host lets the tool read it.
2. The bytes parse: they are UTF-8, and TOML 1.1 with a table at the top or JSON with an object at the top.
3. `format` is present, is a positive integer, and is one the tool knows.
4. No key is unknown, in the files that refuse unknown keys.
5. Each key or field, in the order of the tables of its spec: a required one is present, then its type is right, then its value has the form and the limits its table gives.
6. The rules that need another file, the file system or the index.

`format` comes before unknown keys and before every value, so a file of a later format reports its format and nothing else: a tool cannot tell a key of a later format from a mistake. `format` cannot come before step 2, since a tool must parse a file to read it.

The code of each step, per file:

| File | 1. Not there, or not readable | 2. Does not parse | 3. `format` | 4. Unknown key | 5. A key or a field | 6. Then |
|---|---|---|---|---|---|---|
| The manifest | The folder's path is no Unicode text: `project: path`. Absent: `project: none`. Two or more: `project: many`. Not readable: `io: read`. | `manifest: syntax` | `manifest: format` | `manifest: unknown key`. A `build.backend` other than `robco` fails here. | `manifest: missing`, `manifest: type`, then the code of the value. The tables come in the order `[project]`, `[target]`, `[build]`. | The icon file, `manifest: path` and `manifest: icon`. Then each pattern of `sources` in order, `manifest: path` and `manifest: sources`. Then the file name, `manifest: file`. |
| `robco.lock` | Absent: no error. Not readable: `io: read`. | `lock: syntax` | `lock: format` | `lock: unknown key` | `lock: entry` | `lock: stale`. Then `lock: missing`, `lock: hash` and `lock: tool`, at steps 7 to 9 of [The steps of update, build, run and test](#the-steps-of-update-build-run-and-test). |
| A scenario file | A file name that breaks the rule: `test: name`. A `SCENARIO` with no file: `test: none`. Not readable: `io: read`. | `test: syntax` | `test: format` | `test: unknown key` | `timeout_ms`, then `step`, then each step in order. In a step: `test: missing`, `test: step`, `test: type`, `test: value`. | `test: golden` |
| The index | `index: location`, `index: read` | `index: syntax` | `index: format` | Ignored | `index: entry` | `index: duplicate`. Then, where an entry is used, `index: host` and the `sdk:` codes. |
| `sdk.json` | Absent from the archive: `package: archive` | `package: manifest` | `package: format`, for `format` and then for `formats` | Ignored | `package: manifest` | What must equal the index entry, `package: manifest`. Then the hashes, `package: hash`. |
| `flags.json`, `boot.json` | Absent from a `pipos` package: `package: manifest`, at the install | `package: manifest` | `package: format` | Ignored. In `boot.json` this covers the top object and a board entry only: a key of `boards` is a board and a key of `modes` is a mode, and step 5 checks both. | `package: manifest`. For `boot.json` that is every name and every argument outside its closed form. | For `boot.json`, a board it does not list: `run: board` |
| `templates.json` | `templates: manifest` | `templates: manifest` | `templates: format` | `templates: manifest` | `templates: manifest` | `templates: token` |

`robco card check` and `robco card boot` judge a card image, a suite manifest and a sums file. Those are not among the seven kinds: a fault in them is a failed check, by [robco card check](#robco-card-check), and only a file the host does not let the tool read is `io: read`. The `boot.json` of `--boot` is one of the seven, read as the row above says.

[The steps of update, build, run and test](#the-steps-of-update-build-run-and-test) says when a command reads each file: the manifest first, then the scenario files, then `robco.lock`, the index when it must resolve or download, `sdk.json` at an install and whenever it uses an installed package, `flags.json` when it builds and `boot.json` before it starts QEMU. `robco new` reads `templates.json`. Each spec has the details of one file: [Errors](./STUDIO_PROJECT.md#errors), [Reading the lock](./STUDIO_PROJECT.md#reading-the-lock), [Scenario files](#scenario-files), [Reading the index](./SDK_PACKAGE.md#reading-the-index), [Reading sdk.json](./SDK_PACKAGE.md#reading-sdkjson), [Reading flags.json](./SDK_PACKAGE.md#reading-flagsjson), [boot.json](./TESTING.md#bootjson) and [templates.json](./SDK_PACKAGE.md#templatesjson).

## JSON lines

With `--json` a command writes one JSON object per line on standard output.

| Rule | Detail |
|---|---|
| Encoding | UTF-8, no byte order mark. Each line is one object with no line break inside, ended by one line feed, on every system. |
| Order of keys | `v`, then `kind`, then the keys of the kind in the order of its table |
| `v` | The integer `1` for this spec, on every line |
| Numbers | Integers only |
| Paths | `/` as the separator on every system. A path inside the project is relative to the project root. |
| The last line | Exactly one `result` line, and it is the last line of every run. [robco --version](#robco---version) is the one exception: it writes one `version` line and no `result` line. |
| Errors | A run that ends with a code other than 0 writes exactly one `error` line, right before the `result` line. A run that ends with 0 writes none. |
| A run with no `result` line | The command was killed. A caller treats it as failed. |

Rules for a newer version:

- A new key on an existing kind, and a new kind, do not raise `v`. A caller ignores a key and a kind it does not know.
- A key that is removed, renamed, retyped or given another meaning raises `v`. So does a kind that is removed.
- A caller that reads a `v` larger than it knows stops and reports it. It does not guess.

### Kinds

| `kind` | Written by | Meaning |
|---|---|---|
| `step` | `sdk install`, `update`, `build`, `run`, `test`, `card boot` | A unit of work started, ended or was skipped |
| `diagnostic` | `build`, `run`, `test`, `card boot` | One line that a program started by the tool printed |
| `item` | `sdk list` | One package or tool |
| `serial` | `run`, `test`, `card boot` | One line of the machine's PL011 |
| `scenario` | `test` | A scenario started or ended |
| `check` | `test` | One step of a scenario ended |
| `verdict` | `card check`, `card boot` | One check of a card, or of its boot, on one subject |
| `error` | All | The one failure of the run |
| `result` | All | The end of the run |

`robco --version` writes one more kind, `version`, and no other command writes it. [robco --version](#robco---version) defines it.

### step

| Key | Type | Value |
|---|---|---|
| `step` | string | `resolve`, `download`, `verify`, `install`, `compile`, `link`, `objcopy`, `seal`, `card` or `boot` |
| `item` | string | What the step works on. Empty when the step has one subject only. |
| `state` | string | `start`, `done` or `skip` |

A `start` line is followed by a `done` line with the same `step` and `item`, unless the command fails inside the step. A `skip` line stands alone: the work was not needed. Only `install` writes `skip`. Every other step runs each time, so a build that changes nothing writes the same `compile`, `link`, `objcopy` and `seal` lines as the first. Version 1 runs one step at a time, so no two steps are open at once.

| `step` | `item` | The work |
|---|---|---|
| `resolve` | Empty | Reading the index and picking packages and tools: step 6 of [The steps of update, build, run and test](#the-steps-of-update-build-run-and-test), and steps 1 to 3 of [robco sdk install](#robco-sdk-install). A command that reads the index only to download an item of its lock writes no `resolve` line. |
| `download` | `pipos@1.4.0` for a package, `gcc@15.2.1-1.1/linux-x64` for a tool | Fetching an archive |
| `verify` | As `download` | The size and the SHA-256 of the whole archive, against the index, by [Hashes](./SDK_PACKAGE.md#hashes). A download that ended short fails here. |
| `install` | As `download` | Everything after that: the rules of the archive, `sdk.json`, the checks of a `pipos` or `templates` package, extracting, the hash of each file, the record, and moving the folder into the cache. `skip` when the cache already holds it and its record passed the check of [Hashes](./SDK_PACKAGE.md#hashes). |
| `compile` | `crt0` for the startup code, else the source path | Step 1 or 2 of [Build order](./SDK_PACKAGE.md#build-order) |
| `link`, `objcopy`, `seal` | Empty | Steps 3, 4 and 5 |
| `card` | Empty | Writing [the simulator card](#the-simulator-card). For `card boot`, writing the copy of the card and its first-stage image into the run's folder. |
| `boot` | The board | From starting QEMU to the `cont` command |

An item that is already in the cache writes one `install` line with `skip` and no `download` or `verify` line.

Every failure of an install comes inside a step, so a caller always knows which step failed. A failure that comes before its step would have begun opens the step first, with a `start` line and no `done` line:

| Failure | Step it opens |
|---|---|
| The record of a cached item differs from the expected hash, the cache folder of the item cannot be read, or a name is no [cache folder name](./SDK_PACKAGE.md#the-cache-folder) | `install` |
| The temporary folder cannot be made, or an unfinished folder in the cache cannot be cleared | `download` |
| The archive cannot be fetched, or gives more bytes than the index says | `download` |

### diagnostic

| Key | Type | Value |
|---|---|---|
| `program` | string | `gcc`, `objcopy` or `qemu` |
| `text` | string | One line of what the program printed, without its line end |

### serial

| Key | Type | Value |
|---|---|---|
| `t_ms` | integer | Milliseconds on the host's clock since the tool sent `cont` |
| `text` | string | One line of the PL011, by the rules of [Serial lines](#serial-lines) |

### verdict

| Key | Type | Value |
|---|---|---|
| `check` | string | A check name of [Checks of a card](#checks-of-a-card) or [Checks of a boot](#checks-of-a-boot) |
| `subject` | string | What the check looked at, as the table of the check gives it, such as `/ROBCO/UOS.SYS` or `bootagent`. Empty for a check of the whole card or of the whole boot, and empty when the chain is not known. |
| `state` | string | `held`, `failed` or `not run` |
| `detail` | string | Text for a person, on one line. Empty when the check held and has nothing to name. |

The name keeps it apart from `check`, which is one step of a scenario of `robco test`.

### error

| Key | Type | Value |
|---|---|---|
| `code` | string | A code of [Error codes](#error-codes) |
| `detail` | string | Text for a person, on one line |
| `exit` | integer | The exit code of the run |

### result

Every `result` line starts with these keys:

| Key | Type | Value |
|---|---|---|
| `command` | string | `sdk list`, `sdk install`, `new`, `update`, `build`, `run`, `test`, `card check` or `card boot`. The empty string when the command line named none of them, which ends with `usage`. |
| `ok` | boolean | `true` when `exit` is 0 |
| `exit` | integer | The exit code of the run |

The keys that follow depend on the command. Each command's section lists them. They are present when the table says "Always", also after `usage`, and otherwise only when `ok` is `true`. A `result` line with an empty `command` has no key after `exit`.

## robco --version

`robco --version`, `robco -V` and `robco version` are three spellings of one command. It prints the version of the tool and the RobCo-Core commit whose specs and sealing code the tool was built with. A caller asks it first, to learn which tool it speaks to.

| Rule | Detail |
|---|---|
| The command line | One of the three spellings, alone or with `--json` before or after it. Any other argument fails with `usage`, with the empty `command`. |
| What it reads | Nothing. It checks no cache, so it also answers when `ROBCO_CACHE` is wrong, and it needs no project. |
| Exit code | 0 |
| Without `--json` | One line on standard output: `robco`, one space, `<version>`, one space, `robco-core`, one space, `<commit>`, one line feed. Unlike the other text of a command, this line is a contract. |
| With `--json` | One `version` line on standard output, and nothing else: no `result` line and no `error` line |
| `<version>` | The version of the tool, such as `0.1.0`: 1 to 64 bytes from `0x21` to `0x7E` |
| `<commit>` | 40 lower case hex digits. The word `unknown` when the tool was built from sources without their git files. |

The `version` line:

| Key | Type | Value |
|---|---|---|
| `version` | string | `<version>` |
| `robco_core` | string | `<commit>` |

Both forms, for one tool:

```text
robco 0.1.0 robco-core 2222222222222222222222222222222222222222
{"v":1,"kind":"version","version":"0.1.0","robco_core":"2222222222222222222222222222222222222222"}
```

The line has no `result` line after it because it is the one answer a caller reads before it knows which `v` the tool writes. `v` is on the line itself, by [JSON lines](#json-lines).

## robco sdk list

`robco sdk list [--index LOCATION] [--json]` writes one `item` line per package version and per tool archive: every one in the cache, and with `--index` also every one the index lists. It changes nothing. It reads the cache and the index before it writes the first `item` line, so a command that fails writes none. The cache holds an item by the table of [The cache folder](./SDK_PACKAGE.md#the-cache-folder): a folder whose name is no version, or that has no record, is not listed.

| Key | Type | Value |
|---|---|---|
| `type` | string | `package` or `tool` |
| `name` | string | The name |
| `version` | string | The version |
| `host` | string | The host of a tool archive, such as `linux-x64`. Empty for a package. |
| `installed` | boolean | The cache holds it |
| `offered` | boolean | The index lists it. `false` without `--index`. |

Packages come first, then tools. Each group is sorted by `name`, then by `version`: as numbers for a package, as bytes for a tool, then by `host`. The `result` line adds one key:

| Key | Type | Present | Value |
|---|---|---|---|
| `count` | integer | When `ok` | The number of `item` lines |

## robco sdk install

`robco sdk install PACKAGE[@VERSION] --index LOCATION [--json]` installs one package into the cache.

| Argument | Picks |
|---|---|
| `PACKAGE` | The highest version of that package in the index, among those whose `formats` the tool knows |
| `PACKAGE@X.Y` | The highest version whose first two parts are `X.Y`, such as `pipos@1.4`, among those whose `formats` the tool knows |
| `PACKAGE@X.Y.Z` | That version |

The command reads `formats` from the index entry, as [Version and ABI rules](./SDK_PACKAGE.md#version-and-abi-rules) says, and downloads nothing to pick. A `PACKAGE@X.Y.Z` whose entry uses a format the tool does not know fails with `package: format` before any download.

Any other form after `@` fails with `usage`. A package that the index does not list at a version that matches fails with `sdk: no package`. `gcc` and `qemu` are tools, not packages, so `robco sdk install gcc` fails with `sdk: no package`.

The command then does this, in order, and stops at the first failure:

| Step | Work | Fails with |
|---|---|---|
| 1 | It checks the command line and the place of the cache, and reads the index. | `usage`, 2. `cache: path`, 4. An `index:` code, 4. |
| 2 | It resolves the package and the packages it requires, by [Resolving requires](./SDK_PACKAGE.md#resolving-requires), with the argument as the root. | `sdk: no package`, `package: format`, 4 |
| 3 | When `pipos` is among those packages, it adds the two tools that package names, for the running host, as [Tools a package names](./SDK_PACKAGE.md#tools-a-package-names) says: `gcc`, then `qemu`. | `sdk: no tool`, `index: host`, 4 |
| 4 | It takes the packages of step 2 sorted by name in byte order, and then the tools. One that the cache holds is skipped, once its record equals the hash of the index entry. Any other is downloaded, checked and installed, by the rules of [Hashes](./SDK_PACKAGE.md#hashes), [The archive](./SDK_PACKAGE.md#the-archive) and [Tool archives](./SDK_PACKAGE.md#tool-archives). | A `package:` code, `tool: hash`, `tool: archive`, 4. `io: write`, 9. |

It reads no manifest and writes no `robco.lock`. It downloads no firmware file. A second run with the same arguments skips everything and ends with 0. A failure leaves nothing of the failed item behind and leaves the items installed before it in place.

The `result` line adds:

| Key | Type | Present | Value |
|---|---|---|---|
| `packages` | array of objects | When `ok` | `name`, `version` and `state` of each package, sorted by name in byte order |
| `tools` | array of objects | When `ok` | `name`, `version`, `host` and `state` of each tool, `gcc` first |

`state` is `installed` when this run put it into the cache and `present` when the cache already held it.

## robco new

`robco new TEMPLATE NAME [--json]` writes a new project into the folder `NAME` of the current folder. Everything it writes comes from the installed `templates` package of [The templates package](./SDK_PACKAGE.md#the-templates-package). It reads no index and installs nothing.

The rule of the command: a project that `robco new` wrote is one that `robco build` accepts. [What robco new leaves](#what-robco-new-leaves) states the rule in full and says where each check of a build is made.

After its command line, `usage`, and the place of the cache, `cache: path`, it makes these checks in order and stops at the first that fails. It writes nothing until all have passed.

| Order | Check | Error |
|---|---|---|
| 1 | The path of the current folder is valid Unicode text, by [The project folder](#the-project-folder) | `project: path` |
| 2 | `NAME` follows the [name rules](./STUDIO_PROJECT.md#name-rules), as given. The command does not change its case. | `new: name`, with the reason |
| 3 | The cache holds a `templates` package. The command takes the highest version among the installed items of `<cache>/packages/templates/`, by [The cache folder](./SDK_PACKAGE.md#the-cache-folder). | `templates: none`. The detail ends with `run robco sdk install templates`. |
| 4 | The `sdk.json` of that package in the cache is a regular file of at most 4 MiB, reads by [Reading sdk.json](./SDK_PACKAGE.md#reading-sdkjson), and the tool knows every format in its `formats` | `package: manifest`, `package: format` |
| 5 | The package passes the part of [the one check](./SDK_PACKAGE.md#the-one-check) that reads no file of a template: its property table, its layout, `templates.json`, the path rules and the limits | `templates: format`, `templates: manifest` or `package: manifest`, by the table of that section |
| 6 | `templates.json` lists a template whose `id` is `TEMPLATE` | `new: template`. The detail lists the ids. |
| 7 | Every file of that template reads as a regular file of the size the check saw. The template passes the part of the one check that reads its files, by [What the files of a template must hold](./SDK_PACKAGE.md#what-the-files-of-a-template-must-hold): the tokens, its `template.robco` and its icon, and, in a tool that has `robco test`, its scenario files and its golden images. | `templates: manifest`, also for a file that changed. `templates: token` for a token. |
| 8 | The host lets the tool resolve the path of the current folder through every link, as rule 5 of [Syntax](./STUDIO_PROJECT.md#syntax) resolves a project root, and list the entries of that folder | `io: read` |
| 9 | The listing of check 8 holds no entry that stands in the way of `NAME`, by the table below | `new: exists` |

A host that refuses to read a folder or a file of the cache, or the current folder, fails the check it is in with `io: read`. A cache folder that cannot be read is not an empty cache. A current folder that the host does not let the tool name fails with `io: read` before check 1.

Check 9 compares `NAME` with the names that the listing of the current folder gives. It does not go by whether `NAME` opens, since a file system that folds case opens `pipes` for `PIPES`.

| An entry of the current folder | Result |
|---|---|
| None is `NAME`, and none differs from `NAME` only in case | The check passes |
| One is `NAME`, byte for byte, and is a folder that holds nothing | The check passes. The command replaces that folder. |
| One is `NAME`, byte for byte, and is a file, a link, also a link to an empty folder, or a folder that holds anything | `new: exists` |
| One differs from `NAME` only in case, by [Names that differ only in case](./SDK_PACKAGE.md#names-that-differ-only-in-case), whatever it is. An empty folder `pipes` beside the asked `PIPES` is such an entry. | `new: exists` |

So the words "an empty folder" cover one entry only: the one spelled `NAME`. An empty folder under another spelling is refused like any other entry under that spelling.

Check 9 gives one answer on every file system. With a folder `Pipes` in the current folder, empty or not, `robco new holotape-c PIPES` fails with `new: exists` everywhere. On a file system that folds case, `Pipes` is the entry that `PIPES` names, and the project root would keep the spelling of the older folder. On one that keeps case, the two folders would lie side by side, and no disk that folds case could hold a copy of both.

State: RobCo-Studio makes all nine checks, 1 to 9, in that order. In check 7 it reads every file of the template and runs the part of the one check that reads them: the tokens, `template.robco` parsed as a template and filled with names, and the icon that the manifest names. In check 8 it resolves the current folder and lists its entries. In check 9 it refuses an entry that differs from `NAME` only in case. It has no `robco test`, so it reads no scenario file and no golden image of a template. It writes `template.robco` as `NAME/NAME.robco`.

Which names the command refuses:

| Argument | Refused |
|---|---|
| `NAME` | Everything the [name rules](./STUDIO_PROJECT.md#name-rules) refuse: a name longer than 8 characters, a lower case letter, any character outside `A` to `Z`, `0` to `9`, `_` and `-`, and a device name such as `CON`, `NUL` or `COM1`. So no name holds a `/`, a `.` or a space, and `NAME` is one folder of the current folder. Every name that passes is a [plain name](./SDK_PACKAGE.md#plain-names). |
| A `NAME` that an entry of the current folder spells in another case, such as `PIPES` beside `Pipes` | Refused by check 9, with `new: exists` |
| A `NAME` that starts with `-` | It is a valid name. On the command line it comes after `--`, by [Options](#options). |
| `TEMPLATE` | Any text that is no `id` of the package. The command never uses it as a path: it only compares it with the ids. |

Which package the command reads:

| Case | What the command does |
|---|---|
| Several versions are installed | It takes the highest. It never falls back to a lower one. |
| A folder of `<cache>/packages/templates/` whose name is no version, or that has no valid record | It is no installed item. The command passes it over. |
| The highest version fails check 4, 5 or 7. An older tool may have installed it under a narrower check. | The command fails. The detail names the folder of the package and says to delete it and run `robco sdk install templates`. An install alone does not replace it, since an install skips an item the cache holds. No command removes a package in version 1. |
| A `templates.json` of a later format | `templates: format`. The detail asks for a newer tool. |

Then it writes:

1. It creates a new folder beside the target, in the current folder. Its name starts with a dot and holds `NAME`, such as `.PIPES.robco-new-4711`. The tool creates it itself and fails when the name is taken, so the folder is never a link and never an older folder.
2. It writes each file of the template there, at its `path`, with the folders the path needs. The one exception is `template.robco`, which it writes as `NAME.robco`. It creates every folder and every file new, so it writes nothing through a link. A `substitute` file gets every `@NAME@` replaced by `NAME`. Every other byte is the package's byte.
3. It removes an empty `NAME` folder if there is one, and renames the new folder to `NAME`. When the rename fails, it puts the empty folder back.

A failure at any step removes the new folder and reports `io: write`. So the command leaves either the whole project or nothing. It writes no `robco.lock` and no `build/`: the first `robco build`, `robco run` or `robco test` in the project resolves and writes the lock, and needs `--index` for it. No template can write them either, by the path rules of [templates.json](./SDK_PACKAGE.md#templatesjson).

The `result` line adds:

| Key | Type | Present | Value |
|---|---|---|---|
| `template` | string | When `ok` | The template's `id` |
| `name` | string | When `ok` | `NAME` |
| `path` | string | When `ok` | The folder written, relative to the current folder: `NAME` |
| `files` | array of strings | When `ok` | The paths written, relative to `path`, sorted in byte order. The manifest is in it as `NAME.robco`. |

### What robco new leaves

`robco new` ends with 0 only when the project it wrote passes every check that a project command makes before it needs the index or a package. Those checks are steps 1, 2, 3 and 5 of [The steps of update, build, run and test](#the-steps-of-update-build-run-and-test) for `robco update`, `robco build`, `robco run` and `robco test`, and step 4 for `robco test`. Step 4 has a condition of its own, which the table and the paragraph after it state: a tool makes that check only when it has `robco test`.

The rule holds when the next command is the same tool, runs in the folder `NAME` with the same cache, and nothing changed the folder or the folders above it in between.

`robco new` makes each of those checks itself before it writes anything, or the template rules already settle it. The fourth column says which:

| Step | Check of a project command | Its code | Where `robco new` settles it | Code in `robco new` |
|---|---|---|---|---|
| 1 | The place of the cache | `cache: path` | The same check, at the same place | `cache: path` |
| 1 | The path of the project folder is valid Unicode text | `project: path` | Check 1, on the current folder. `NAME` is ASCII, so the new folder passes when the current folder does. | `project: path` |
| 1, 2 | The host lets the tool name the project folder and resolve it through every link | `io: read` | Check 8 resolves the current folder the same way. The new folder is one that the tool made in it, and no link. | `io: read` |
| 2 | One manifest is there | `project: none`, `project: many` | Every template lists `template.robco` at its root, and no other path whose last component ends in `.robco`, by the path rules of [templates.json](./SDK_PACKAGE.md#templatesjson). Check 5. The command writes it as `NAME.robco`. | `templates: manifest` |
| 2 | The host lets the tool read the manifest | `io: read` | The tool creates the file new, as a regular file. A file it cannot write fails the command. | `io: write` |
| 2 | The manifest parses, has a known `format`, no unknown key, and every key in its form | A `manifest:` code | The manifest of the template is read by the same rules before any substitution, and again with the shortest and the longest name in the place of the token, by [What the files of a template must hold](./SDK_PACKAGE.md#what-the-files-of-a-template-must-hold). Check 7. | `templates: manifest` |
| 2 | `project.name` follows the [name rules](./STUDIO_PROJECT.md#name-rules): its length and characters, and no device name | `manifest: name` | Check 2 holds `NAME` to the same rules. The manifest of a template has `@NAME@` as its whole `project.name`, written as six bytes, so the name that the command writes is `NAME`. | `new: name`, `templates: manifest` |
| 2 | The manifest's file name is `project.name` followed by `.robco` | `manifest: file` | The command writes the manifest as `NAME.robco`, and `project.name` is `NAME` by the row above | `new: name`, `templates: manifest` |
| 2 | Every component of a path that the manifest writes is a [plain name](./SDK_PACKAGE.md#plain-names), by rules 1 to 4 of [Syntax](./STUDIO_PROJECT.md#syntax) | `manifest: path` | The manifest of the template is read by the same rules, and it holds no token in a path. Check 7. | `templates: manifest` |
| 2 | The icon is a regular file inside the root, spelled as its folder holds it, and passes the icon rules | `manifest: path`, `manifest: icon` | The icon of the template's manifest is a `path` of the template, byte for byte, and its bytes pass the icon rules. It is no `substitute` file, so the command writes the bytes that the check read. Check 7. The new folder holds no link. | `templates: manifest` |
| 2 | Each pattern of `sources` matches a regular `.c` file with a plain name, and no two sources differ only in case | `manifest: path`, `manifest: sources` | Each pattern matches a `path` of the template that ends in `.c`. Check 7. Every `path` is plain, and no two differ only in case. Check 5. | `templates: manifest` |
| 3 | `build` in the project root is a real folder, or is not there | `io: write` | No `path` of a template starts with `build`, in any case. Check 5. The tool makes the new folder itself. | `templates: manifest` |
| 4 | For `robco test`: each scenario file follows [Scenario files](#scenario-files), and each golden image it names is there, in the format of [Golden images](#golden-images) | A `test:` code but `test: none` | In a tool that has `robco test`: the scenario files and the golden images of the template are read by the same rules, and no golden image is a `substitute` file. Check 7. In a tool that has none: nothing. The builder of the package and the checker hold these rules, by [What the files of a template must hold](./SDK_PACKAGE.md#what-the-files-of-a-template-must-hold). | `templates: manifest` |
| 5 | `robco.lock` reads and is not stale, when it is there | `io: read`, a `lock:` code | No `path` of a template is `robco.lock`, in any case. Check 5. So a new project has no lock. | `templates: manifest` |

What the rule leaves out, on purpose:

| Case | What the next command does | Why `robco new` does not check it |
|---|---|---|
| The index offers no `pipos` package for the `target.abi` of the template, or lacks a tool | Step 6 fails with `sdk: no package`, `sdk: no tool` or an `index:` code | `robco new` reads no index |
| No `--index` on the first `robco build` | Step 6 fails with `index: location` | A new project has no lock, and a command without a lock resolves |
| A source of the template does not compile or link | Step 11 fails with a `build:` code | RobCo-Reel builds and tests each template before it packs it, by [What RobCo-Reel must add for the templates](./SDK_PACKAGE.md#what-robco-reel-must-add-for-the-templates). A tool compiles nothing in `robco new`. |
| A template with no scenario file | `robco test` fails with `test: none` | The code says that there is nothing to run. It refuses no file. |
| The folder, or a folder above it, changed after `robco new` ended | The code of the check that fails | The rule covers what `robco new` left, not what came later |

Step 4, said plainly. A tool makes the check of that row with the reader of scenario files that its own `robco test` uses. A tool without `robco test` has no such reader and no step 4, so the rule of this section holds for it without that row: it makes no promise about a command it does not have. For a later tool that reads the same project, the scenario files rest on two parties. The builder of the `templates` package must keep the scenario rules. The checker holds them when the package is built, and no package is published that the checker refused, by [The package checker](./SDK_PACKAGE.md#the-package-checker). A tool that gains `robco test` must make the check from that release on, at an install and in `robco new`.

The folder that the command leaves is spelled `NAME`, byte for byte, in the listing of the current folder. Check 9 refused every other spelling, an empty folder included, and the command renames its new folder to `NAME`.

State: RobCo-Studio makes the checks of the fourth column for the name, for steps 3 and 5, and for two paths that differ only in case. It holds the paths of a template to its own path rules, not to the plain name rule. It reads no `template.robco` and no icon of a template, so it makes none of the checks of check 7. It has no `robco test` yet.

## The steps of update, build, run and test

`robco update`, `robco build`, `robco run` and `robco test` share one list of steps. A command takes the steps that its column marks, in the order of the table, and stops at the first step that fails. No command takes a step out of this order, and no section of this spec gives another one.

| Step | Work | `update` | `build` | `run` | `test` | Fails with |
|---|---|---|---|---|---|---|
| 1 | Check the command line, by [Options](#options), then the place of the cache, by [The cache folder](./SDK_PACKAGE.md#the-cache-folder), then the path of the project folder, by [The project folder](#the-project-folder) | Yes | Yes | Yes | Yes | `usage`, 2. `cache: path`, 4. `project: path`, 3. |
| 2 | Find and read the manifest, in the six steps of [Order of checks](#order-of-checks), then check its file name | Yes | Yes | Yes | Yes | `project: none`, `project: many`, 3. `io: read`, 9. A `manifest:` code, 3. |
| 3 | Delete `build/NAME.HTP` when it is there, by [What a build writes and deletes](#what-a-build-writes-and-deletes) | No | Yes | Yes | Yes | `io: write`, 9 |
| 4 | Find and read the scenario files, then read the golden images, by [robco test](#robco-test) | No | No | No | Yes | A `test:` code, 3. `io: read`, 9. |
| 5 | Read `robco.lock`, by [Reading the lock](./STUDIO_PROJECT.md#reading-the-lock). When the file is there, check it for [a stale lock](./STUDIO_PROJECT.md#a-stale-lock), as far as the manifest and the lock alone can tell. | No | Yes | Yes | Yes | `io: read`, 9. `lock: syntax`, `lock: format`, `lock: unknown key`, `lock: entry`, `lock: stale`, 3. |
| 6 | Resolve: read the index and pick the `pipos` package and the packages it requires, by [Resolving requires](./SDK_PACKAGE.md#resolving-requires), then the two tools it names, by [Tools a package names](./SDK_PACKAGE.md#tools-a-package-names) | Always | Without a lock | Without a lock | Without a lock | An `index:` code, `sdk: no package`, `sdk: no tool`, 4 |
| 7 | Install each package of the lock, or of the resolution, that the cache lacks. The packages come sorted by name in byte order. | Yes | Yes | Yes | Yes | An `index:` code, 4. `lock: missing`, `lock: hash`, 3. A `package:` code, 4. `io: write`, 9. |
| 8 | Read `sdk.json` of each of those packages in the cache. With a lock from step 5: finish the stale check with what the packages require, then check the locked tools against the `pipos` package, step 4 of [What the lock pins](./STUDIO_PROJECT.md#what-the-lock-pins). | No | Yes | Yes | Yes | `package: manifest`, `package: format`, 4. `lock: stale`, `lock: tool`, 3. |
| 9 | Install the tools that the cache lacks: `gcc`, and then `qemu` where the column says so | No | `gcc` | `gcc`, `qemu` | `gcc`, `qemu` | An `index:` code, 4. `lock: missing`, `lock: hash`, 3. `tool: hash`, `tool: archive`, 4. `io: write`, 9. |
| 10 | Write `robco.lock`, when step 6 resolved, by [How the tool writes the lock](./STUDIO_PROJECT.md#how-the-tool-writes-the-lock) | Yes | Without a lock | Without a lock | Without a lock | `io: write`, 9 |
| 11 | Build the tape, by [robco build](#robco-build) | No | Yes | Yes | Yes | `package: manifest`, `package: format`, `tool: program`, 4. A `build:` code, 5. `io: write`, 9. |
| 12 | Read `boot.json`, check the boards and find the QEMU program, steps 1 and 2 of [Starting QEMU](#starting-qemu) | No | No | Yes | Yes | `package: manifest`, `package: format`, 4. `run: board`, 3. `tool: program`, 4. |
| 13 | With `--kernel-card`, read the kernel of that card, by [The kernel of a released card](#the-kernel-of-a-released-card). Then write [the simulator card](#the-simulator-card). | No | No | Yes | Yes | `io: read`, 9. `run: kernel`, 3. `io: write`, 9. |
| 14 | Start QEMU and read the machine: once for `run`, by [What ends a run](#what-ends-a-run), and once per scenario and board for `test`, by [robco test](#robco-test) | No | No | Yes | Yes | For `run`: `sim: start`, `sim: died`, `sim: qmp`, 7. `run: unmatched`, `run: tape`, 1. `run: timeout`, 6. `guest: fault`, `guest: runner`, 8. For `test`: `test: failed`, 1 or 7. |

The number after each code is the exit code of the command, as [Error codes](#error-codes) maps it. Any step that reads or writes a file may also fail with `io: read` or `io: write`, 9, when the host refuses. Any step may fail with `internal`, 10.

What the order means:

- Step 3 comes right after the manifest, because the manifest gives `NAME`. A command that fails at step 2 deletes nothing. A command that fails at any later step leaves no `build/NAME.HTP`, so a failed command never leaves an older tape behind. `robco update` never touches `build/`.
- A command installs no tool before step 9. The version of `gcc` and of `qemu` comes from the lock of step 5 or from the resolution of step 6, and step 8 has checked it against the `pipos` package. A project fresh from `robco new` has no lock, so `robco run` and `robco test` resolve at step 6 like `robco build`, and only then install `qemu`.
- `robco build` never installs `qemu`. `robco update` installs the packages, since step 7 is what checks them, and no tool.
- Steps 7 and 9 read the index only when the cache lacks an item, by [Where the index is](./SDK_PACKAGE.md#where-the-index-is). With a lock, the item to download is the index entry with the name, the version and the hash that the lock pins. Without such an entry the step fails with `lock: missing`.
- An item that the cache holds is not downloaded. Steps 7 and 9 compare its record with the hash of the lock or of the resolution, by [Hashes](./SDK_PACKAGE.md#hashes): `lock: hash` with a lock, `package: hash` or `tool: hash` after a resolution.
- The lock is written at step 10, after every install of the command passed its checks. A command that fails before step 10 writes no lock: a first build that fails leaves the project without one, and a `robco update` that fails leaves the old one as it is.
- Steps 12 to 14 come after the build. A `--board` that the package does not list fails at step 12, with the tape built.

A command that runs again with nothing changed takes the same steps:

| It reads | It writes | It never writes |
|---|---|---|
| The manifest, `robco.lock`, the sources and the icon, the scenario files and the golden images for `test`, `sdk.json`, `flags.json` and `boot.json` of the locked package, and the `.robco-archive` record of each locked item | `build/`, and the folder of each run in the system's temporary folder | The manifest, the sources, the scenario files, `robco.lock` when step 5 found one, and the cache when it holds every locked item |

Such a command reads no index and needs no `--index` and no network: step 6 does not run, and steps 7 and 9 find every item in the cache. Step 11 compiles, links and seals every time. Only an install is ever skipped, so the `step` lines of two runs are the same. `robco test --update-golden` is the one command that writes under `tests/golden/`.

Without a network, the same steps give these results:

| The cache | `robco.lock` | `--index` | Result |
|---|---|---|---|
| Holds every locked item | There | Any, or none | The command works. It reads no index. |
| Holds every item the resolution picks | None | A local file | The command works. It resolves, downloads nothing and writes the lock. |
| Any | None | An `https://` location | `index: read`, 4, at step 6 |
| Lacks an item | There | An `https://` location | `index: read`, 4, at step 7 or 9 |
| Lacks an item | Any | A local file that lists the archive at an `https://` URL | `package: hash` or `tool: hash`, 4, at step 7 or 9. The detail says that nothing was fetched. |
| Lacks an item | There | None | `index: location`, 4, at step 7 or 9 |
| Any | None | None | `index: location`, 4, at step 6 |

The `step` lines of `--json` follow the same order: `resolve` at step 6, then `download`, `verify` and `install` at steps 7 and 9, `compile`, `link`, `objcopy` and `seal` at step 11, `card` at step 13 and `boot` at step 14.

```mermaid
flowchart TB
    A["1. Command line"] --> B["2. Read the manifest"]
    B --> C["3. Delete the older tape"]
    C --> D["4. test: scenario files, golden images"]
    D --> E{"5. robco.lock there?"}
    E -- "Yes" --> S{"Stale?"}
    S -- "Yes" --> X["lock: stale, exit 3"]
    S -- "No" --> G["7. Install the packages"]
    E -- "No, or update" --> F["6. Resolve from the index"]
    F --> G
    G --> H["8. Read sdk.json, check the lock against it"]
    H --> I["9. Install gcc, and qemu for run and test"]
    I --> J["10. Write robco.lock after a resolution"]
    J --> K["11. Build the tape"]
    K --> L["12. Read boot.json, find QEMU"]
    L --> M["13. Write the card"]
    M --> N["14. Start QEMU"]
```

## What one command leaves for the next

A command that ends with 0 leaves nothing that the next command refuses. The table lists each pair of commands, what holds, and the section that makes it hold. A check that depends on something else, such as the index, the network or a value on the command line, can still fail.

| First command | Next command | What holds | Made true in |
|---|---|---|---|
| `robco sdk install templates` | `robco new` | The package passes the one check of `robco new`, for every template it lists and every `NAME` that passes the name rules | [The one check](./SDK_PACKAGE.md#the-one-check) |
| `robco sdk install pipos` | `robco build` | `sdk.json` reads by the same rules in both. The install read `flags.json` by the lists that a build uses. The cache holds `gcc` at the version the package names. | [Reading sdk.json](./SDK_PACKAGE.md#reading-sdkjson), [Layout of pipos](./SDK_PACKAGE.md#layout-of-pipos), [robco sdk install](#robco-sdk-install) |
| `robco sdk install pipos` | `robco run`, `robco test` | The install read `boot.json` by the rules that step 12 uses. The cache holds `qemu` at the version the package names. | [Layout of pipos](./SDK_PACKAGE.md#layout-of-pipos) |
| `robco new` | `robco update`, `robco build`, `robco run`, `robco test` | The project passes every step before the first one that needs the index or a package. For step 4, the scenarios, this holds when the tool has `robco test`. Two cases are left out: `robco test` in a project whose template has no scenario, `test: none`, and a project that a tool without `robco test` wrote. | [What robco new leaves](#what-robco-new-leaves) |
| `robco update`, or a first `robco build`, `robco run` or `robco test` | A later `robco build`, `robco run` or `robco test` | The lock that the tool wrote reads by [Reading the lock](./STUDIO_PROJECT.md#reading-the-lock). It is not stale on the same host while `[target]` of the manifest stays as it was. | [How the tool writes the lock](./STUDIO_PROJECT.md#how-the-tool-writes-the-lock), [A stale lock](./STUDIO_PROJECT.md#a-stale-lock) |
| `robco build` | `robco build`, `robco run`, `robco test` | The next command builds again. It removes each output of the older build before it writes its own. | [What a build writes and deletes](#what-a-build-writes-and-deletes) |
| `robco test --update-golden` | `robco test` | Each image it wrote is at the path its scenario names, in the format that step 4 reads | [Golden images](#golden-images) |

Three limits of the table:

- A package that an older tool installed under a narrower check can fail a later command. The detail then names the folder to delete, as [robco new](#robco-new) says for the `templates` package.
- A person may change the cache and the project between two commands. Each command checks again what it reads, and hashes no installed file again, by [Hashes](./SDK_PACKAGE.md#hashes).
- After `robco update` the cache holds the packages and no tool, by [robco update](./STUDIO_PROJECT.md#robco-update). The next `robco build` installs `gcc`, and needs the index for it when the cache lacks it.

## The environment of a program the tool starts

The tool starts three programs: `arm-none-eabi-gcc` and `arm-none-eabi-objcopy` in a build, and QEMU in a run. Each acts on environment variables by itself, whatever its command line says. GCC acts on `GCC_EXEC_PREFIX`, `COMPILER_PATH`, `LIBRARY_PATH`, `CPATH`, `C_INCLUDE_PATH`, `CPLUS_INCLUDE_PATH`, `OBJC_INCLUDE_PATH`, `DEPENDENCIES_OUTPUT`, `SUNPRO_DEPENDENCIES`, `SOURCE_DATE_EPOCH`, `TMPDIR`, `LANG` and the `LC_` family.

With the environment of the person passed on, a `CPATH` puts a header of the host in front of the headers of the package. A `LIBRARY_PATH` gives the link another library. A `DEPENDENCIES_OUTPUT` makes the compiler write a file that the person's shell named. One project would then give two tapes on two machines. A list of refused variables would always miss one. So the tool passes nothing on: it builds the environment of every program it starts from nothing, and the table of each system is closed.

On Linux and macOS:

| Variable | Value | Why |
|---|---|---|
| `PATH` | The path of `bin/` of the tool folder that holds the program, and no other folder | A program that looks a helper up by name finds only a file of its own tool folder. GCC looks its assembler and its linker up this way when it does not find them beside itself. |
| `LC_ALL` | `C` | It overrides `LANG` and every other `LC_` variable. The text a program prints, which becomes `diagnostic` lines, and the way it reads text are then the same for every person. |
| `LANG` | `C` | The same, for a program that reads `LANG` and not `LC_ALL` |
| `TMPDIR` | The value in the tool's own environment, when that value is an absolute path. Else unset. | GCC writes its temporary files there. A system that gives each person a temporary folder says so through this variable, and the program then keeps to that folder. Unset, a program takes the default of the system. A relative path would name a folder under whatever folder the program runs in. |

On Windows:

| Variable | Value | Why |
|---|---|---|
| `PATH` | The path of `bin/` of the tool folder that holds the program, and no other folder | The same as on Linux and macOS |
| `LC_ALL` | `C` | The same |
| `LANG` | `C` | The same |
| `TEMP` | The value in the tool's own environment, when that value is an absolute path. Else unset. | The temporary folder of a Windows program, for the reasons of `TMPDIR` |
| `TMP` | Copied the same way | The other name of that folder, which some programs read first |
| `SystemRoot` | Copied the same way | The folder of Windows itself. Programs fail to start without it: the libraries of the system find their files through it, the socket library among them. QEMU opens its ports on `127.0.0.1` with that library. |
| `windir` | Copied the same way | The older name of the same folder, which some programs still read |

What holds for both tables:

| Rule | Detail |
|---|---|
| Closed | The environment of a started program holds the rows of the table of its system and no other variable. `HOME`, `USER`, `SHELL`, `TZ` and every variable that a person set are not passed on. |
| A copied value | The tool copies the value as it is. An unset variable, an empty value and a value that is no absolute path give one result: the tool leaves the variable unset and reports no error. |
| Names on Windows | Windows compares the name of a variable without case. The tool finds the variable of a row under any case, by the mapping of [Names that differ only in case](./SDK_PACKAGE.md#names-that-differ-only-in-case), and sets it under the spelling of the table. |
| No date | The tool neither copies nor sets `SOURCE_DATE_EPOCH`. Version 1 fixes no date of a build. A later version that needs one sets it itself, to a value that this spec states, and never copies it. A source that uses `__DATE__` or `__TIME__` takes the clock of the build, and its tape then differs from one build to the next. |
| What a started program starts | `gcc` starts its compiler proper, its assembler and its linker. Each inherits this environment from `gcc`. |
| A helper of the tool | A process that the tool starts beside a program, such as one that makes QEMU die with the tool, gets the environment of that program |
| No other way to start | The tool starts no program with the environment it runs in |
| What the tool reads itself | The tables say what a started program gets. The tool itself reads the variables of [The cache folder](./SDK_PACKAGE.md#the-cache-folder), and those of the system's temporary folder for the folder of a run. It takes no flag, program, option or path of a build or of a run from any other variable, by [What a tool accepts in flags.json](./SDK_PACKAGE.md#what-a-tool-accepts-in-flagsjson) and [Starting QEMU](#starting-qemu). |

Who holds it. A tool that builds must start `gcc` and `objcopy` with this environment, and a tool that runs must start QEMU with it. A tool archive must work in it: a program that needs another variable, such as a search path for its libraries, fails where it runs, with the code of its step. The party that writes the index must list no such archive.

The environment is part of what makes a build give one tape: [What must be equal](./SDK_PACKAGE.md#what-must-be-equal) rests on it.

State: RobCo-Studio does not build this environment yet. Its build passes the environment of the person on to `gcc` and `objcopy`. It has no `robco run`, so it starts no QEMU.

### QEMU and the tables

QEMU gets the table of its system and no row more, on Linux, on macOS and on Windows. The line of [Starting QEMU](#starting-qemu) is what makes the table enough:

| What a QEMU can take from the environment | Variables | In the environment of QEMU | Why no start needs it |
|---|---|---|---|
| A display | `DISPLAY`, `WAYLAND_DISPLAY`, `XAUTHORITY` | Unset, and the tool must keep them unset | `common` holds `-display none`, so QEMU opens no window. With the variables unset, QEMU has no way to the screen of the person either. |
| Sound | `XDG_RUNTIME_DIR`, `PULSE_SERVER`, `QEMU_AUDIO_DRV` | Unset | No machine of the four has a sound device, by [What QEMU cannot test](./TESTING.md#what-qemu-cannot-test), and version 1 leaves sound out. So QEMU has no device to open a sound backend of the host for. |
| The configuration of the person | `HOME`, `XDG_CONFIG_HOME` | Unset | `common` holds `-no-user-config` |
| Shared libraries | `LD_LIBRARY_PATH`, `DYLD_LIBRARY_PATH` | Unset | A `qemu` archive carries its libraries where its programs find them by themselves, or uses those of the system |

Not verified on a real start. RobCo-Studio has no `robco run` yet, and the suite's own harness starts QEMU with the environment of the person, so neither proves the table. The table is read from the command line and from the build of QEMU that [K1](https://github.com/RobCo-Industries/RobCo-Studio/blob/main/docs/spikes/K1.md) packed. The first real start on each system settles it. A variable that a start turns out to need becomes a row of the table of that system, in a change to this spec, and the tool passes none before that.

## robco build

`robco build [--index LOCATION] [--json]` builds the tape of the project in the current folder. It takes steps 1 to 11 of [The steps of update, build, run and test](#the-steps-of-update-build-run-and-test). Step 11, the build itself, does these in order and stops at the first failure:

| Order | Work | Errors |
|---|---|---|
| 1 | Read `flags.json` of the locked `pipos` package, by [Reading flags.json](./SDK_PACKAGE.md#reading-flagsjson) | `package: manifest`, `package: format` |
| 2 | Find `arm-none-eabi-gcc` and `arm-none-eabi-objcopy` in `bin/` of the locked `gcc` tool, with `.exe` on Windows | `tool: program` |
| 3 | Compile the startup code and each source, steps 1 and 2 of [Build order](./SDK_PACKAGE.md#build-order), in the order of the [source list](./STUDIO_PROJECT.md#source-order) | `build: compile`, with the source |
| 4 | Link, step 3 | `build: link` |
| 5 | `objcopy`, step 4 | `build: objcopy` |
| 6 | Seal and validate, by [Sealing and packing](./IMAGE_FORMAT.md#sealing-and-packing) | `build: seal`, with the `@RC` name of the code, such as `size` |
| 7 | Write `build/NAME.HTP` and `build/NAME.elf` | `io: write` |

The tool starts each program with the environment of [The environment of a program the tool starts](#the-environment-of-a-program-the-tool-starts): the closed table of the system, built from nothing. No variable of the person reaches `gcc` or `objcopy`.

A program that exits with a code other than 0 fails its step. Each line a program prints becomes a `diagnostic` line with `--json`. [What a holotape build produces](./STUDIO_PROJECT.md#what-a-holotape-build-produces) says what is left after a failure.

| Case | Error |
|---|---|
| A program of `bin/` that the host cannot start | `tool: program` |
| A source that the host does not let the tool read | `io: read`, at the compile step of that source |
| A program that exits with 0 and leaves no output file, as a compile with `-fsyntax-only` would | The code of its step: `build: compile`, `build: link` or `build: objcopy`. The detail names the missing output. |
| A `flags.json` that breaks [What a tool accepts in flags.json](./SDK_PACKAGE.md#what-a-tool-accepts-in-flagsjson) | `package: manifest`, before any program starts |

### What a build writes and deletes

Step 11, the build itself, writes under `build/` of the project root and nowhere else. The command as a whole also writes the cache at steps 7 and 9 and `robco.lock` at step 10, by [the steps](#the-steps-of-update-build-run-and-test). A package and a project both come from outside, so the build proves where each output lands, and it never follows a link when it writes or deletes.

| Rule | Detail |
|---|---|
| The outputs | The object of the startup code, one object per source, `build/NAME.elf`, the raw image that `objcopy` writes, and `build/NAME.HTP`. Where the objects and the raw image lie under `build/` is the tool's choice, outside `build/test/` and `build/gen/`: `robco test` owns the first, and [A project folder](./STUDIO_PROJECT.md#a-project-folder) keeps the second for generated files. So no command leaves a folder where a later build puts an output. |
| Every output lies inside `build/` | The tool keeps its own list of the outputs and checks each path by its components before any command runs. It never reads the outputs off a command line. A path outside `build/` is a fault of the tool: `internal`. |
| `build` is a real folder | When the project root holds a `build` that is a link, or that is no folder, the command fails with `io: write` at step 3 and deletes nothing. So the older tape of another folder is never deleted through a link. |
| The older tape goes first | Step 3 of [the steps](#the-steps-of-update-build-run-and-test) deletes `build/NAME.HTP`, right after the manifest gave `NAME`. A tape that is a link is removed as a link, and its target stays. |
| Folders | The tool creates each folder under `build/` one component at a time. A component that is a link, or that is no folder, fails with `io: write`. |
| Outputs are removed before the commands | Before the first command, the tool removes whatever sits at each output path: a file of an earlier build, or a link, which is removed as a link. A folder there fails with `io: write`. |
| Outputs must exist after | After each command, its output must be a regular file, and no link. So a file there is one that this run wrote, and an older object can never stand in for a failed compile. |
| The tape | The tool writes the sealed tape to `build/NAME.HTP.tmp`, which it creates new, and renames it to `build/NAME.HTP`. It removes a stale regular file of that name first. Any other entry there fails with `io: write`. The rename is the last thing a build does, so a build that fails leaves no new tape. |
| Inputs may be links | The icon, a source and a source folder may be symbolic links that stay inside the project root, by the path rules of [Syntax](./STUDIO_PROJECT.md#syntax). One that leads outside fails with `manifest: path`. |
| File names that a pattern matched | They keep the path rules too, as [Syntax](./STUDIO_PROJECT.md#syntax) says. A matched name becomes a source path, an object path under `build/` and an argument of the compiler. |

A failure of the host on any of these is `io: write`, with the path.

The `result` line adds:

| Key | Type | Present | Value |
|---|---|---|---|
| `tape` | string | When `ok` | `build/NAME.HTP` |
| `elf` | string | When `ok` | `build/NAME.elf` |
| `size` | integer | When `ok` | The size of the tape in bytes |
| `sha256` | string | When `ok` | The SHA-256 of the tape, 64 lower case hex digits |
| `abi` | string | When `ok` | `target.abi`, such as `1.3` |
| `gcc` | string | When `ok` | The version of the locked `gcc` tool, such as `15.2.1-1.1` |
| `sources` | array of strings | When `ok` | The [source list](./STUDIO_PROJECT.md#source-order), in link order |

`robco update` writes `step` lines for `resolve`, `download`, `verify` and `install`, and a `result` line with no added key. [Examples](#examples) has one.

## The simulator card

`robco run` and `robco test` boot the machine from a card image that the tool builds for each run. It is the card of a real device, less the firmware files, with the runner ROM in place of Deitrix.

| Property | Value |
|---|---|
| Size | 16 MiB, 16,777,216 bytes |
| Sector 0 | An MBR with one partition entry at offset `0x1BE`: status `0x00`, first CHS `FE FF FF`, type `0x0E`, last CHS `FE FF FF`, first sector 2048, 30,720 sectors. Bytes 510 and 511 are `55 AA`. Every other byte of sectors 0 to 2047 is 0. |
| Volume | FAT16, made by the suite's own FatFs: `fs_mkfs()` with `FS_MKFS_FAT` and a cluster of 512 bytes |
| Dates | The library's fixed time, 2026-01-01 00:00:00, on every file and folder. The tool sets no clock. |
| Entries | Created in the order of the table below, which fixes the order inside each folder |

The files, in the order the tool creates them:

| Order | Path on the card | Bytes from | Read by |
|---|---|---|---|
| 1 | `/PIPOS.IMG` | The package, `boot/PIPOS.IMG`. With `--kernel-card`, `/PIPOS.IMG` of that card. | Nothing in QEMU. A real device's firmware loads it. |
| 2 | `/config.txt` | The package, `boot/config.txt` | Nothing in QEMU |
| 3 | `/PIPBOY/` | A folder | |
| 4 | `/PIPBOY/PIPOS.CFG` | The tool: the text below | The kernel |
| 5 | `/PIPBOY/ROM1.ROM` | The package, `boot/RUNNER.ROM` | The kernel |
| 6 | `/PIPBOY/RUNNER.CFG` | The tool: the text of [RUNNER.CFG](./SDK_PACKAGE.md#runnercfg) | The runner ROM |
| 7 | `/PIPBOY/HOLO/` | A folder | |
| 8 | `/PIPBOY/HOLO/NAME.HTP` | The project, `build/NAME.HTP` | The kernel, for the runner ROM |

`NAME` is `project.name`. The card holds nothing else: no firmware file, no save folder and no other tape. The kernel creates `/PIPBOY/SAVE` when the tape first saves.

`/PIPBOY/PIPOS.CFG` is exactly this text: 11 lines, each ended by one line feed, 113 bytes in all.

```
[display]
scheme = green
line_delay_ms = 0
backend = hdmi

[audio]
volume = 100
beep = no

[holotape]
slot = off
```

| Key | Value | Why |
|---|---|---|
| `display.scheme` | `green` | The default colours of a tape follow the scheme. A fixed scheme keeps golden images right. |
| `display.line_delay_ms` | `0` | No pause between the boot lines, so the tape starts as soon as the kernel is up. The package's own `boot/PIPOS.CFG` pauses 150 ms per line. |
| `display.backend` | `hdmi` | QEMU has no SPI panel. The screen a capture reads is the HDMI one. |
| `audio.volume` | `100` | A fixed level in the audio trace |
| `audio.beep` | `no` | No power-on beep in the audio trace, so every sound in it is the tape's |
| `holotape.slot` | `off` | QEMU has no card on SPI0. The tape is on the boot card. |

The tool writes all six keys even where the value is the kernel's default, so a later kernel with other defaults gives the same run.

The same package and the same tape give the same card image, byte for byte, on every system. The files always fit: the kernel, the ROM and the tape are each at most 4 MiB. Each run, and each scenario of `robco test`, starts from a fresh copy of the card. What a tape saves is gone when the run ends.

Left out on purpose: FAT32, a card for a real device, a card with Deitrix, and a card that keeps its saves between runs.

### The kernel of a released card

`robco run --headless --kernel-card CARD` runs the tape on the kernel of a released card, in place of the package's kernel image. The run still takes the runner ROM, `config.txt`, `boot.json`, the firmware stub and everything else from the package. `robco test` has no such option.

| Rule | Detail |
|---|---|
| When | The tool reads `CARD` at step 13 of [the steps](#the-steps-of-update-build-run-and-test), before it writes the simulator card |
| What it reads | `/PIPOS.IMG` of the card, by the layout of [The layout of a released card](#the-layout-of-a-released-card). It reads no other file of the card. |
| What it checks | The file passes steps 1 to 6 of [Validation](./IMAGE_FORMAT.md#validation) as `BOOT` 6 in its slot |
| Where the bytes go | `/PIPOS.IMG` of the simulator card, and the file of `{image}`, which the tool writes into the run's folder. Step 2 of [Starting QEMU](#starting-qemu) then checks no `PKG/boot/PIPOS.IMG`. |
| A file the host does not let the tool read | `io: read`, with the path |
| A card with another layout, with no `/PIPOS.IMG`, or whose `/PIPOS.IMG` fails a step | `run: kernel`, with the reason. The run uses the card as configuration, so a fault in it is a refused input and not a failed check, unlike in [robco card check](#robco-card-check). |
| The card itself | Opened for reading only, and never changed |

## robco run

`robco run --headless [--expect TEXT] [--timeout SECONDS] [--board BOARD] [--kernel-card CARD] [--index LOCATION] [--json]` builds the tape, boots it in QEMU on the runner ROM and reads the machine's serial lines until the run ends.

| Option | Value | Default | Meaning |
|---|---|---|---|
| `--headless` | None | | Required in version 1. Without it the command fails with `usage`: the run in a window comes later. |
| `--expect` | `TEXT`, 1 to 200 bytes, with no line feed | None | The text to wait for. See [What --expect matches](#what---expect-matches). |
| `--timeout` | Whole seconds, 1 to 3600 | 60 | The time limit of the run |
| `--board` | One board name | `raspi0` | The QEMU machine. Only `robco test` takes a list. The name is checked against `boot.json` at step 12 of [the steps](#the-steps-of-update-build-run-and-test), so a value with a comma fails there with `run: board`. |
| `--kernel-card` | The path of a card image file | None | The run takes the kernel from that card. See [The kernel of a released card](#the-kernel-of-a-released-card). |

The command takes every step of [The steps of update, build, run and test](#the-steps-of-update-build-run-and-test), in that order. It installs the `qemu` tool at step 9, once the lock or the resolution has named its version. A failure before step 14 ends the command with that failure's code, and no QEMU starts.

### Starting QEMU

The tool boots the machine from the `pipos` package that the lock names, `PKG`, and the `qemu` tool that the lock names.

1. It reads `PKG/boot.json`, by the rules of [boot.json](./TESTING.md#bootjson). A file that is not JSON, or that breaks a reader rule of that section, fails with `package: manifest` and names the file. The closed forms of [What a tool accepts in boot.json](./TESTING.md#what-a-tool-accepts-in-bootjson) are reader rules: a board, a program, a mode or an argument outside them fails the same way. The install made this check, and the tool makes it again here, since the cache is a folder that a person can change. A `format` other than `1` fails with `package: format`. A `--board` that the file does not list fails with `run: board`, and the detail lists the boards. `robco test` checks every board of its `--board` list here, in the order given, and fails at the first that the file does not list, before any machine starts. The mode is the board's `default_mode`. The file's own rules make sure the board lists that mode. A mode that a board does not list is `run: board` too.
2. The program is the board's `qemu` value in `bin/` of the `qemu` tool folder, with `.exe` on Windows. Step 1 held the value to one of two bare names, so it names a file of that folder and nothing else. The tool never looks a program up on the search path of the host. A missing program fails with `tool: program`. `robco test` finds the program of every board of its list here. The tool also checks the two files of the package that QEMU will read, `PKG/boot/fwstub.bin` and, without `--kernel-card`, `PKG/boot/PIPOS.IMG`: each is a regular file, reached through no link below `PKG`. One that is missing, or is anything else, fails with `package: manifest` and names the path.
3. It makes a new, empty folder for the run in the system's temporary folder, and writes [the simulator card](#the-simulator-card) there as `sd.img`. The tool creates the folder itself in this command and never takes one that was there. It makes the path of the folder absolute. A temporary folder whose path is not valid Unicode text fails with `io: write`: QEMU takes the path of the card as text. `robco test` writes the card once, into a folder of its own, and gives the folder of each run a copy of those bytes as `sd.img`.
4. It builds the command line in the order of [boot.json](./TESTING.md#bootjson): `{stub}` is `PKG/boot/fwstub.bin`, `{image}` is `PKG/boot/PIPOS.IMG`, or with `--kernel-card` the kernel of that card in the run's folder, and `{sd}` is the card. Each is an absolute path, with every comma doubled as that section says. It attaches QMP once, no qtest, both serial ports and the card, and no other device. It adds no `-seed` option: [the key of a run](./SDK_PACKAGE.md#the-key-of-a-run) must come from random numbers that nobody fixed. The tool fills every placeholder itself, so a placeholder it cannot fill at this point, such as `{sd}` with no card, is a fault of the tool: `internal`.
5. QMP and both serial ports use TCP on `127.0.0.1`, on every system.
6. It starts QEMU with the environment of [The environment of a program the tool starts](#the-environment-of-a-program-the-tool-starts), and so that QEMU dies when the tool dies. It connects to QMP and to both serial ports, and only then sends QMP `cont`. The time limit of the run starts at `cont`.
7. While the machine runs, it sends QMP `query-status` every 20 ms. [QEMU keep-alive](./TESTING.md#qemu-keep-alive) says why: without it QEMU 10.1 at times leaves a `raspi0` or `raspi1ap` machine halted until the next QMP command, which a quiet tool never sends.

The command line of QEMU is closed. A package, a project and a scenario all come from outside, so the tool builds the line from its own text and from the checked forms of `boot.json`, and from nothing else. Every part, and where it comes from:

| Part | Comes from |
|---|---|
| The program | `bin/` of the locked `qemu` tool folder, and the board's `qemu`: one of two names |
| `-M` and its value | The tool's own `-M`, and the board's `machine`: the key of the entry, one of four names |
| `common`, the arguments of the mode, and `sd` | The strings of `boot.json`, each held to its closed form at step 1 |
| The path in `{stub}` and in `{image}` | Two files of the installed package, checked at step 2. With `--kernel-card`, `{image}` is the kernel of that card, which the tool wrote into the run's folder. |
| The path in `{sd}` | `sd.img` in the run's folder, which the tool created and wrote |
| QMP, the two serial ports and `-S` | The tool's own text, with the ports it took on `127.0.0.1` |

| Rule | Detail |
|---|---|
| No shell | The tool passes the program and each argument as one word of an argument list. No shell reads the line, so a space, a quote or a `$` in a path reaches QEMU as it is. |
| No other argument | The tool passes nothing that the table above does not name |
| Three host paths | No string of `boot.json` holds a path. The only paths of the host on the line are the three the tool fills in. Each is absolute, valid Unicode text, and has every comma doubled. |
| Nothing from a project | The manifest, `robco.lock` and a scenario file give QEMU no program, no option and no path. The lock says which package folder and which `qemu` tool folder the tool uses, and no more. |
| Nothing from the command line but the board | `--board` picks a board entry by its key. The tool passes the `machine` of the entry it found, and never the text of the option. |
| Nothing from the environment | The tool reads no environment variable for a program, an option or an argument of QEMU. Two values of the environment shape a path, and this spec names both: the cache folder, by [The cache folder](./SDK_PACKAGE.md#the-cache-folder), and the system's temporary folder, which holds the run's folder. |
| No variable from a file | The tool sets no environment variable of QEMU from a file it read: a package, an index, a project file or a scenario |
| No variable from the person | QEMU inherits nothing. The tool builds the environment of QEMU from nothing, as the closed table of the system in [The environment of a program the tool starts](#the-environment-of-a-program-the-tool-starts). [QEMU and the tables](#qemu-and-the-tables) says why QEMU needs no row more, and that no display variable is ever set. |
| QMP | No file that the tool reads gives it a QMP command. One value of a file may reach QMP: the golden name of a `screen` step, inside the file name of a capture. That name is 1 to 32 characters from `a` to `z`, `0` to `9`, `_` and `-`, and the file lies in the run's folder. |

State: RobCo-Studio has no `robco run` yet. Its boot reader builds the line as an argument list in this order and doubles the commas. It does not hold the closed forms yet, at the install or before a start.

| Failure | When | Error |
|---|---|---|
| QEMU does not start, QEMU exits, or a connection is not made within 10 s of the start | Before `cont` is answered | `sim: start` |
| QEMU exits, or one of its three connections closes | After `cont` is answered, before the run ends | `sim: died` |
| QMP answers a command with an error, or does not answer within 10 s. That covers `cont`, each `query-status` and each `screendump`. | At any time | `sim: qmp` |

A run that fails before `cont` is answered has not run: `outcome` is `not_run`. After that the outcome is `simulator`.

A read that waits on a silent machine is not a closed connection. A machine that prints nothing for a while is still running.

When the run ends, the tool stops QEMU and removes the run's folder before it exits. No QEMU process outlives the command, however the command ends.

### Serial lines

The tool reads the PL011, the first serial port, as lines.

| Rule | Detail |
|---|---|
| A line | The bytes up to a line feed, without the line feed and without one carriage return before it |
| A long line | Cut at 4096 bytes. The rest starts a new line. |
| An unfinished line | It is not a line until its line feed comes. When the run ends, the bytes still waiting are written as one last line and are never matched. |
| As text | UTF-8. Each byte that is not part of a valid UTF-8 sequence becomes one U+FFFD. So a broken sequence of three bytes gives three U+FFFD, and never one for the whole sequence. |

Without `--json` the command writes each line on standard output as it comes, ended by one line feed. With `--json` it writes one `serial` line per line. The mini UART carries the script channel and is never printed.

### What --expect matches

`TEXT` matches a line when the bytes of `TEXT` occur in the bytes of the line. The match is exact and case-sensitive. `TEXT` is plain text and never a pattern: no character in it is special. Only whole lines of the PL011 are searched.

Left out on purpose: regular expressions, a match across two lines, and a match on the script channel.

### What ends a run

The tool handles each whole line in this order, and the first rule that holds ends the run:

| Order | Rule | Outcome | Exit | Error |
|---|---|---|---|---|
| 1 | The line is written out, as [Serial lines](#serial-lines) says | | | |
| 2 | `--expect` is given and `TEXT` matches the line | `matched` | 0 | None |
| 3 | The line holds a kernel marker with `ev=exception` or `ev=panic` | `guest` | 8 | `guest: fault`, with the line |
| 4 | The line is the runner's `done` line with `result=config` | `guest` | 8 | `guest: runner`, with the line |
| 5 | The line is the runner's `done` line with another result, and `--expect` is given | `ended` | 1 | `run: unmatched` |
| 6 | The same, without `--expect`, and the result is `exit` | `ended` | 0 | None |
| 7 | The same, without `--expect`, and the result is not `exit` | `ended` | 1 | `run: tape`, with the result |
| 8 | The line holds the kernel marker `stage=pipos ev=ready`, and the runner's `done` line did not come before | `guest` | 8 | `guest: runner`, with the line |

"The runner's `done` line" and "a kernel marker" have the exact meaning of [When a run is over](./SDK_PACKAGE.md#when-a-run-is-over). A runner's `done` line whose `result` is a word that the tool does not know ends the run like any result but `exit`: rule 5 with `--expect`, else rule 7 with `run: tape`, and `tape_result` holds the word. So a tool built before a new result is added still ends the run when the line comes. The runner's `done` line is the one line that carries the key of the run, or the `result=config` line that comes before any `run` line. A line that only looks like it is text, and rules 4 to 7 pass over it.

A tape can print any line, so [Who may print a line](./SDK_PACKAGE.md#who-may-print-a-line) sorts the rules by what a tape can do:

| Rules | A tape can trigger them | What that gives the tape |
|---|---|---|
| 2 | Yes, by printing `TEXT` | The match that `--expect` asks for. This is the point of the option. |
| 3 and 8 | Yes, by printing a line in the form of a kernel marker | A failed run with exit code 8, for a machine that had no fault. Never a passed run. |
| 4 | No | |
| 5, 6 and 7 | Only by ending | The result and the status are the ones `holo_launch` returned. A tape cannot make rule 6 hold without ending with a status from 0 to 255. |

Between lines, two more things end the run:

| Event | Outcome | Exit | Error |
|---|---|---|---|
| The time limit passes | `timeout` | 6 | `run: timeout` |
| QEMU exits or a connection closes | `simulator` | 7 | `sim: died` |
| QMP answers with an error, or does not answer within 10 s | `simulator` | 7 | `sim: qmp` |

Rule 2 comes before the others, so `--expect` can wait for any line, a marker included. The exit status of the tape is not the exit code of the command: it is `tape_rc` in the `result` line.

```mermaid
flowchart TB
    L["A whole line"] --> P["Write it out"]
    P --> M{"--expect matches?"}
    M -- Yes --> OK["matched, 0"]
    M -- No --> F{"exception or panic?"}
    F -- Yes --> G["guest, 8"]
    F -- No --> D{"the runner's done line,<br/>with the key of the run?"}
    D -- "result=config" --> G
    D -- "other result" --> E["ended: 1 with --expect,<br/>else 0 for exit, 1 otherwise"]
    D -- No --> R{"kernel ready,<br/>no done before?"}
    R -- Yes --> G
    R -- No --> N["Next line, or the time limit, or QEMU gone"]
```

The `result` line adds:

| Key | Type | Present | Value |
|---|---|---|---|
| `outcome` | string | Always | `matched`, `ended`, `timeout`, `simulator` or `guest`. `not_run` when the command failed before QMP `cont` was answered, at any step of [The steps of update, build, run and test](#the-steps-of-update-build-run-and-test). |
| `board` | string | Always | The value of `--board`, or `raspi0` without the option. Empty after `usage`. |
| `line` | string | Always | The line that ended the run, by rules 2 to 8. Empty for `timeout`, `simulator` and `not_run`. |
| `tape_result` | string | Always | The `result` of the runner's `done` line when that line ended the run, else empty. Rule 4 gives `config`. Rule 2 gives the result too when the line that held `TEXT` is the runner's `done` line. |
| `tape_rc` | integer | Always | The `rc` of that line when `tape_result` is not empty, else 0 |
| `ms` | integer | Always | Milliseconds from `cont` to the end of the run. 0 for `not_run`. |

## robco test

`robco test [SCENARIO...] [--update-golden] [--board BOARD[,BOARD...]] [--index LOCATION] [--json]` builds the tape and runs scenarios against it, each in a machine of its own.

| Argument or option | Meaning |
|---|---|
| `SCENARIO` | The name of a scenario: the file `tests/SCENARIO.toml`. Several names run in the order given, and a name given twice fails with `usage`. With none, every `tests/*.toml`, sorted by the byte value of the name. |
| `--update-golden` | Writes golden images in place of comparing them. See [Golden images](#golden-images). |
| `--board` | One board name, or several with one comma between two names and no space, such as `raspi0,raspi2b`. Default `raspi0`. An empty name, and a name that comes twice, fail with `usage`. |

A run is one scenario on one board. The command makes one run for each scenario and each board of `--board`. The runs come scenario by scenario, and for one scenario board by board in the order of `--board`.

The command takes every step of [The steps of update, build, run and test](#the-steps-of-update-build-run-and-test), in that order. Its own parts of that list are these:

1. At step 4, after it has read the manifest, it finds the scenario files and reads every one, in the order they will run. A `SCENARIO` that breaks the name rule of [Scenario files](#scenario-files) fails with `test: name`, and the tool looks for no file. With `SCENARIO` arguments the tool reads those files and no other file of `tests/`. The first file that breaks a rule of [Scenario files](#scenario-files) ends the command with its `test: ...` code. No scenario file at all, a `tests/` folder that is not there, or a `SCENARIO` with no file, fails with `test: none`. A test run that found nothing to run never passes.
2. Still at step 4, without `--update-golden`, it reads every golden image the scenarios name, in the order of the scenarios and of their steps. A missing image, or a file that is not a PNG in the format of [Golden images](#golden-images), fails with `test: golden` and names the path. With `--update-golden` it reads no golden image.
3. At steps 5 to 13 it reads the lock or resolves, installs the packages, `gcc` and `qemu`, builds the tape, checks every board of `--board` against `boot.json` and writes the card. It installs `qemu` at step 9, never before the lock or the resolution has named its version.
4. At step 14 it makes the runs one after another. Each gets a fresh copy of [the simulator card](#the-simulator-card) and a new QEMU, started as [Starting QEMU](#starting-qemu) says. A run that fails does not stop the next one.
5. It ends with the code that [Exit codes](#exit-codes) gives for the outcomes. When a run did not pass, the error is `test: failed`, and the detail counts the runs that failed. A QEMU that fails in a run is not an error of the command by itself: the run gets the outcome `simulator`, the next run starts, and the command ends with `test: failed` and exit code 7. No `sim:` code ends `robco test`.

### Scenario files

A scenario is a file `tests/NAME.toml` in the project. `NAME` is 1 to 32 characters from `a` to `z`, `0` to `9`, `_` and `-`, and it is the scenario's name. A `.toml` file in `tests/` with another name fails with `test: name`. Folders inside `tests/` are not searched.

A scenario file is spelled as its folder holds it, by [Names in a project](./SDK_PACKAGE.md#names-in-a-project). The tool compares the name with the listing of `tests/` and does not go by whether the file opens. So with a file `tests/Start.toml` and no other, `robco test start` fails with `test: none` and `robco test` fails with `test: name`, on every system.

The file is TOML 1.1 in UTF-8, as the project file is: [TOML 1.1 and a reader built on a 1.0 parser](./STUDIO_PROJECT.md#toml-11-and-a-reader-built-on-a-10-parser) applies. Its keys:

| Key | Type | Required | Default | Limits | Meaning |
|---|---|---|---|---|---|
| `format` | integer | Yes | | `1` for this spec | The format version, outside any table |
| `timeout_ms` | integer | No | `120000` | 1000 to 3600000 | The time limit of the whole scenario, from `cont` |
| `step` | array of tables | Yes | | 1 to 256 steps | The steps, in order, each written as `[[step]]` |

Each step holds exactly one action key, and `timeout_ms` where the table allows it:

| Action key | Type | Limits | The step | Passes when | `timeout_ms` |
|---|---|---|---|---|---|
| `expect` | string | 1 to 200 bytes, none below `0x20` and none equal to `0x7F` | Waits for a line of the PL011 that holds the text | Such a line comes | Allowed. Default `10000`, 1 to 600000. |
| `press` | string | A key name | Presses the key and holds it | The machine answers `ok` | Not allowed |
| `release` | string | A key name | Releases the key | The machine answers `ok` | Not allowed |
| `tap` | string | A key name | Presses the key, then releases it | The machine answers `ok` twice | Not allowed |
| `dial` | integer | -1000000 to 1000000, not 0 | Turns the dial by that many detents | The machine answers `ok` | Not allowed |
| `sleep_ms` | integer | 1 to 60000 | Waits that long on the host's clock | Always | Not allowed |
| `screen` | string | A golden name: 1 to 32 characters from `a` to `z`, `0` to `9`, `_` and `-` | Takes one capture of the screen and compares it with the golden image of that name | The two are equal | Not allowed |
| `exit` | integer | 0 to 255 | Waits for the tape to end | The runner's `done` line has `result=exit` and this `rc` | Allowed, as for `expect` |

A key name is one of `up`, `down`, `left`, `right`, `select`, `back` and `dial_push`.

`dial_push` is the one name this spec ties to a control of a program: it is the push of the list knob, by [Input](./PIPOS_ABI.md#input). What the other names reach in a program is the kernel's own matter.

An `exit` step may only be the last step. A scenario without one passes when its last step passes, and the tool then stops the machine while the tape still runs.

| Error | When |
|---|---|
| `test: syntax` | The file is not TOML 1.1 or not UTF-8. The detail has the line. |
| `test: format` | `format` is missing, is not a positive integer, or is larger than the tool knows. For a larger value the message asks for a newer tool. |
| `test: unknown key` | A key or a table this spec does not define, at the top or in a step |
| `test: type` | A key has the wrong TOML type |
| `test: missing` | `step` is absent or empty, or a step holds no action key |
| `test: step` | A step holds two action keys, holds `timeout_ms` where it is not allowed, or is an `exit` step that is not the last. Also more than 256 steps. |
| `test: value` | A value is outside its limits: a number, a text, a key name or a golden name |
| `test: name` | The file's name breaks the name rule |

The tool checks a file in the steps of [Order of checks](#order-of-checks). After `format` and the unknown keys it checks `timeout_ms`, then `step`, then each step in the order of the file. In one step the order is: no action key, `test: missing`. Two action keys, a `timeout_ms` that is not allowed, or an `exit` step that is not the last, `test: step`. A wrong type, `test: type`. A value outside its limits, `test: value`.

A scenario names no board, no package and no tape. It must pass on every board, and `--board` picks the boards it runs on. A scenario gives QEMU no program, no option and no path: [Starting QEMU](#starting-qemu) builds the command line without it, and every step acts on a machine that already runs.

Left out on purpose: loops, conditions, variables, steps that read the script channel, text typed as characters, GPIO lines, and a scenario that runs two machines.

### What a step does

An `expect` step searches the lines of the PL011 in order. The scenario keeps a place in the stream, which starts at the first line of the boot. The step takes the first line at or after that place that holds the text, by the match rule of [What --expect matches](#what---expect-matches), and moves the place to the line after it. So a line that came before the step began still counts, and two `expect` steps never take the same line.

A key step sends one line on the script channel, the mini UART, as the suite's own tests do, and waits for the status line:

| Step | Lines sent, each ended by a line feed |
|---|---|
| `press = "select"` | `key select 1` |
| `release = "select"` | `key select 0` |
| `tap = "select"` | `key select 1`, then after its `ok`, `key select 0` |
| `dial = -3` | `dial -3` |

The [script backend](../guide/api/input.md#script-backend) defines these lines and their answers. The tool sends one line at a time. The answer is the next line of the mini UART that is `ok`, or starts with `ok ` or with `err`. Other lines are passed over. Only the line `ok` passes the step. `ok dropped`, any `err` line, or no answer within 10 s fails it. The kernel reads the script channel only while the tape sleeps or reads input, as [What the kernel gives a ROM](./SDK_PACKAGE.md#what-the-kernel-gives-a-rom) says, so a key sent to a tape that does neither fails at that limit.

A `screen` step sends QMP `screendump` once, with a file in the run's folder, reads the PPM that QEMU writes, and compares. The tool makes the name of that file from its own text and, at most, the golden name of the step. It takes one capture and never tries again.

An `exit` step waits for the runner's `done` line, as [When a run is over](./SDK_PACKAGE.md#when-a-run-is-over) defines it: the line with the key of the run. It fails at once when the line has another result or another `rc`. A line of a tape in the same form, with another key or none, is text: it neither passes nor fails the step.

### What ends a scenario

A run of a scenario passes when every step passed. It fails at the first step that fails, and the steps after it do not run. A run in which QEMU failed has the outcome `simulator`, and every other failed run has `failed`. A step fails by its own rule in the table of [Scenario files](#scenario-files), or by one of these:

| Event | Fails | `reason` |
|---|---|---|
| The step's own limit passes | That step | `timeout` |
| The scenario's limit passes | The step that is running | `timeout` |
| The tool reads a line that holds a kernel marker with `ev=exception` or `ev=panic` | The step that is running, whatever its action | `guest` |
| The tool reads the kernel marker `stage=pipos ev=ready`, and the runner's `done` line did not come before it | The step that is running, whatever its action | `guest` |
| QEMU exits, a connection closes or QMP fails | The step that is running | `simulator` |
| QEMU writes no capture for a `screen` step, or a file that is not a `P6` PPM with a maximum value of 255 | That step | `simulator` |
| An `expect` step reaches the runner's `done` line before a line that holds its text | That step | `ended` |
| An `exit` step finds the runner's `done` line with another result or another `rc` | That step | `status` |
| The machine answers a key step with anything but `ok`, or not at all | That step | `script` |
| A `screen` step finds another size, or another pixel | That step | `size` or `pixels` |

The tool reads the PL011 from `cont` until the last step has passed. When a line of the third or fourth row comes while no step runs, the next step fails with it before it does anything else.

The runner's `done` line fails no step but an `expect` step. A tape may end while a key step or a `sleep_ms` step runs: the kernel's main loop then answers the script channel, and an `exit` step that follows finds the line.

A scenario passes on nothing a tape can fake but the text of its `expect` steps. The third and fourth rows take lines that a tape can print too, and they only fail a step. [Who may print a line](./SDK_PACKAGE.md#who-may-print-a-line) has the whole list.

### Golden images

| Property | Value |
|---|---|
| Path | `tests/golden/SCENARIO/NAME.png`, with `SCENARIO` the scenario's name and `NAME` the value of the `screen` step. The path names no board. Every component is spelled as its folder holds it, by [Names in a project](./SDK_PACKAGE.md#names-in-a-project): an image under another spelling, such as `Ready.png`, is a missing image on every system. |
| Format | PNG, 8 bits per channel, colour type 2, which is RGB with no alpha and no palette, by the table of the format below. Any other file fails with `test: golden`. |
| Size | 640 by 480 pixels, the one pair of [The size of a golden image](#the-size-of-a-golden-image). A file of any other size fails with `test: golden`. |
| Source | A capture of QEMU, written by `robco test --update-golden` or by the suite's own test harness. Never drawn or edited by hand. |
| Boards | One image per screen, shared by every board. No image belongs to one board. |

The format, part by part. A reader of a golden image accepts a file that passes every row and refuses any other. The readers are `robco test`, the check of a template in a tool that has `robco test`, and the checker.

| Part | Rule |
|---|---|
| Signature and chunks | The 8 bytes of the PNG signature, then chunks. `IHDR` is the first chunk and `IEND` the last, and no byte follows `IEND`. The CRC of every chunk is right. |
| `IHDR` | 13 bytes. A width of 640 and a height of 480, the one pair of [The size of a golden image](#the-size-of-a-golden-image). A reader checks the pair before it inflates anything. Bit depth 8. Colour type 2. Compression method 0, filter method 0. Interlace method 0 or 1. |
| `IDAT` | One or more, with no other chunk between two of them. Together they inflate to exactly the bytes that the width, the height and the interlace method ask for: no fewer and no more. [The size of a golden image](#the-size-of-a-golden-image) gives the two counts. |
| Rows of pixels | Each row of the inflated data starts with a filter type from 0 to 4 |
| `PLTE` and `tRNS` | Refused. Colour type 2 allows both: `PLTE` as a suggested palette and `tRNS` as one transparent colour. A golden image has no palette and no alpha, so it holds neither. |
| Any other chunk whose name starts with a lower case letter | Passed over. Such a chunk is ancillary, and no pixel depends on it. |
| Any other chunk whose name starts with an upper case letter, a second `IHDR` included | Refused. It is a critical chunk that this format does not know. |

`robco test --update-golden` writes files that pass every row, with interlace method 0.

The screen of a tape is the same on every board. The suite's own tests rest on that today: Pip-OS and Deitrix each keep one image per screen, with no board in its name, and compare the capture of every board with it. So a scenario that runs on several boards compares every board with the same image, and a tape whose screen differs between two boards fails.

The comparison:

1. The tool decodes the capture, a binary PPM, `P6` with a maximum value of 255, into rows of RGB pixels.
2. It decodes the golden image into rows of RGB pixels.
3. The two have the same width and the same height. Otherwise the step fails with the reason `size`.
4. Every pixel has the same three values. Otherwise the step fails with the reason `pixels`, and reports the first pixel that differs, reading rows from the top and each row from the left, and how many pixels differ.

The tool checks the size of the capture on the header of the PPM, before it reads a pixel, by [The size of a golden image](#the-size-of-a-golden-image). So both images are 640 by 480 when step 3 passes.

There is no tolerance, no mask and no scaling. The bytes of the two files are never compared: two PNG writers give different files for the same pixels.

When a `screen` step fails, the tool writes the capture to `build/test/SCENARIO/BOARD/NAME.png`, so a person can look at it. It empties `build/test/SCENARIO/` before the first run of the scenario.

With `--update-golden` the tool reads no golden image, and a `screen` step compares against what the command itself captured:

1. The first capture that the command takes for a path stands in for the golden image of that path, and its step passes. A capture of another size than [The size of a golden image](#the-size-of-a-golden-image) allows stands in for nothing: its step fails with `size`.
2. Every later capture for the same path is compared with that first capture, by the comparison above. That is the same `screen` step on a later board, and a later `screen` step of the scenario with the same name. A difference fails the step with `size` or `pixels`, as it would against an image. The tool then writes both captures under `build/test/SCENARIO/`, each in the folder of its board. When both come from one board, it writes the later one only.
3. After the last run of a scenario, when the scenario passed on every board, the tool writes the first capture of each path to that path, as a PNG in the format above, and creates the folders it needs. It writes each path once.
4. When a run of the scenario failed, on any board and for any reason, the tool writes no image of that scenario and leaves the files that are there as they are. The other scenarios are not affected.

Every case, for one `screen` step:

| Case | Without `--update-golden` | With `--update-golden` |
|---|---|---|
| The image is missing | `test: golden`, exit code 3, at step 4. No machine starts. | The image is not read. It is written when the scenario passes on every board. |
| The image is there, and the scenario runs on one board | The capture is compared with the image. A difference fails the step with `size` or `pixels`, and the command ends with `test: failed`. | The image is not read. The capture replaces it when the scenario passes. |
| The scenario runs on several boards, and their screens agree | Each run compares its own capture with the one image. Each run passes or fails on its own. | One image is written, after the last board. |
| The scenario runs on several boards, and two screens disagree | At most the boards that show the image pass. Every other run fails at the step, with `size` or `pixels`. | The step fails on the first board whose capture differs from the first board's, with `size` or `pixels`. No image of the scenario is written or changed, and the command ends with `test: failed`. |

So `--update-golden` never writes one path twice, and never writes an image that a board of the command does not show. A person looks at the new files before committing them.

Left out on purpose: a tolerance, a region to leave out, an image per board, and a way to pick the board whose screen wins. A screen that shows a clock or a random value cannot be compared in version 1.

### The size of a golden image

A golden image has the size of the screen it was taken from, and no other. The machine of `robco test` has one screen. [The simulator card](#the-simulator-card) sets `display.backend` to `hdmi`. Every stage of the suite asks for a framebuffer of 640 by 480 pixels, by [config.txt](./BOARD_SUPPORT.md#configtxt), and so does the kernel on every board. A capture is that whole framebuffer. A tape draws on a logical surface of 320 by 240 pixels, and the kernel shows it scaled by 2 in the framebuffer, by [Display](./PIPOS_ABI.md#display). So no capture has the size of that surface, and the list of sizes is closed:

| Width | Height | The screen |
|---|---|---|
| 640 | 480 | The HDMI framebuffer of the machine, the same on every board |

A change to this table is a change to this spec. The rule binds a golden image of a project and of a template: a file under `tests/golden/` that a scenario names. The suite's own harness also keeps crops of a capture, and those are no golden images of this spec.

The reason. Without the table, the header of a file is the only limit of what a reader takes. `IHDR` can state 2^31 - 1 pixels a side. A golden image of a template may hold 16 MiB, by [Limits of a templates package](./SDK_PACKAGE.md#limits-of-a-templates-package), and 16 MiB of deflate data can inflate to about 16 GiB. A golden image of a project has no limit on the size of its file.

A reader of a golden image makes three checks, in this order:

| Order | Check | Bound |
|---|---|---|
| 1 | The length that a chunk states is a count to check, never a size to reserve. A chunk that states more bytes than the file has left is refused. | The bytes of the file |
| 2 | The width and the height of `IHDR` are a pair of the table. The reader makes this check before it inflates a byte of `IDAT`. | 640 by 480 |
| 3 | The `IDAT` chunks inflate to the bytes that the size asks for. The reader stops one byte past that count and refuses the file. | With interlace method 0: 922,080 bytes, 480 rows of 1 + 3 x 640 bytes. With interlace method 1: 922,500 bytes, 900 rows in the seven passes. |

Who holds the rule:

| Party | What it must do |
|---|---|
| The builder of a `templates` package, RobCo-Reel | Ship only golden images of a size of the table |
| The checker | Refuse a template whose golden image has another size, with the three checks in their order |
| `robco test`, and the check of a template in a tool that has `robco test` | Make the three checks in their order. A file that fails one is no golden image: `test: golden` in `robco test`, `package: manifest` at an install and `templates: manifest` in `robco new`. |
| `robco test --update-golden` | Write only images of a size of the table |

A capture is held to the table too. A `screen` step reads the header of the PPM that QEMU wrote before it reads a pixel:

| The header of the capture | The step |
|---|---|
| A width or a height that is not 1 to 9 ASCII digits, the form of [Numbers in a PBM header](./IMAGE_FORMAT.md#numbers-in-a-pbm-header) | Fails with the reason `simulator`: the file is no `P6` PPM |
| A width and a height that are no pair of the table | Fails with the reason `size`. The tool reads no pixel of the file. |
| 640 and 480 | Goes on to the comparison |

That holds with and without `--update-golden`. So the tool never keeps, compares or writes an image of another size.

State: the checker makes the three checks in their order. RobCo-Studio has no `robco test` and reads no golden image. The golden image of `holotape-c` and the suite's own full captures are 640 by 480.

### Time

A scenario may rely on order and never on durations.

| A scenario may assume | A scenario may not assume |
|---|---|
| Steps run in order, and a step starts after the one before it passed | How much time passes between two steps |
| An `expect` step has seen every line up to the one it took | That a line comes within a given time on every host |
| A capture shows the screen as it was at some moment after the step before it passed | That a capture shows a given frame of an animation |
| `sleep_ms` waits at least that long on the host's clock | That the machine ran for that long |

The reasons:

- Each capture stops the machine for a few milliseconds, because QEMU holds its main lock while it writes the image. [K5](https://github.com/RobCo-Industries/RobCo-Studio/blob/main/docs/spikes/K5.md) measured about 3 to 6 ms per capture, and stalls of up to 300 ms when the image went to a slow disk. The machine's clock does not slow down: the machine runs fewer instructions.
- The machine's speed is the host's speed. A loaded host runs the tape more slowly.
- Every command to QEMU and every line on the script channel takes time that the tape does not see.

So a tape that is to be tested logs a line after each frame it presents, and its scenario waits for that line before a `screen` step. The capture then shows that frame, however slow the host is. The [holotape-c template](./SDK_PACKAGE.md#the-holotape-c-template) does this. A time limit is a bound for a broken run, never a measure: a scenario that needs its limits to be tight is wrong.

### Lines of robco test

A run writes two `scenario` lines, one with `start` and one with `done`. Every `step`, `serial` and `check` line of the run comes between the two, and no line of another run does. So a caller tells the runs of one scenario on two boards apart by the `scenario` line that came last.

A `scenario` line:

| Key | Type | Value |
|---|---|---|
| `name` | string | The scenario's name |
| `state` | string | `start` or `done` |
| `board` | string | The board of the run |
| `outcome` | string | Empty for `start`. For `done`: `passed`, `failed`, or `simulator` when QEMU failed. |
| `failed_step` | integer | The number of the step that failed, counting from 1. 0 for `start` and for `passed`, and for `simulator` when QEMU failed before the first step began. |
| `updated` | integer | The number of golden images the tool wrote when this run ended. The images of a scenario are written after its last board, so only the `done` line of that run can hold more than 0. 0 for `start` and without `--update-golden`. |
| `ms` | integer | Milliseconds from `cont` to the end. 0 for `start`, and when `cont` was not answered. |

A `check` line, one per step that ran. A step that QEMU failed under writes one too, with the reason `simulator`:

| Key | Type | Value |
|---|---|---|
| `scenario` | string | The scenario's name |
| `index` | integer | The number of the step, counting from 1 |
| `action` | string | The step's action key |
| `ok` | boolean | The step passed |
| `reason` | string | Empty when `ok`. Else `timeout`, `guest`, `ended`, `simulator`, `script`, `status`, `size` or `pixels`. |
| `detail` | string | Text for a person. For `script` the answer line. For `status` the runner's `done` line. For `size` both sizes. |
| `ms` | integer | Milliseconds the step took |

A `check` line with the reason `pixels` adds five keys:

| Key | Type | Value |
|---|---|---|
| `x`, `y` | integer | The first pixel that differs, with 0, 0 at the top left |
| `want` | string | The golden image's pixel, as `#rrggbb` in lower case hex. With `--update-golden`, the pixel of the first capture of that path. |
| `got` | string | The capture's pixel, in the same form |
| `count` | integer | How many pixels differ |

The `result` line adds:

| Key | Type | Present | Value |
|---|---|---|---|
| `scenarios` | integer | Always | How many runs ended: one per scenario and board. 0 when the command failed before the first. |
| `passed` | integer | Always | How many passed |
| `failed` | integer | Always | How many did not |
| `updated` | integer | Always | How many golden images were written |

## robco card check

`robco card check CARD [--manifest FILE] [--sums FILE] [--json]` reads the image file of a released card and judges it. It starts no machine, needs no project and reads no cache. It opens `CARD` for reading only, and it never writes to it or changes it.

| Argument or option | Meaning |
|---|---|
| `CARD` | The path of the card image file |
| `--manifest` | A suite manifest, by [The manifest](../../releases/README.md#the-manifest). It adds the checks `manifest`, `version` and `commits`. |
| `--sums` | The `SHA256SUMS` file that a nightly run writes beside its cards, by [Nightly](./TESTING.md#nightly). It adds the check `sums`. |

The command reads `CARD` and the file of each option before its first check. A file that the host does not let the tool open or read ends the command with `io: read`, and the detail names the path. No check runs then. Every other fault of these files is a failed check, with exit code 1: a `CARD` that is no card image at all fails `layout`, and a manifest that does not parse or has the wrong shape fails `manifest`. The command judges these files. It does not configure itself from them, so a fault in them is a finding and not a refused input.

The command runs every check it can, also after one failed, so one run shows every fault. A check that cannot run because an earlier one failed is reported as `not run`, never as held. When the chain is not known, because `chain` did not hold, each check that works per file, per item, per stage or per exchange writes exactly one `verdict` line, with an empty `subject` and the state `not run`. The counts of the `result` line count that one line. A check that an option turns on writes no line at all without its option, also when the chain is not known: `version` and `commits` need `--manifest`, and `input` of [robco card boot](#robco-card-boot) needs `--input`.

### The layout of a released card

[Files on the SD card](./IMAGE_FORMAT.md#files-on-the-sd-card) says the boot partition is FAT32. The rest of the layout is stated by the tools that write a card: `tests/harness/sdimage.py` and `tools/mksdimage.sh` write the MBR, and `SDIMAGE_MIB` in `mk/robco.mk` gives the size, 64 MiB. [SD images](./TESTING.md#sd-images) has the table. This spec takes those numbers:

| Property | Value |
|---|---|
| Sector 0 | An MBR. Bytes 510 and 511 are `55 AA`. The entry at `0x1BE` has the type `0x0C`, FAT32 with LBA, the first sector 2048 and a sector count above 0, and its last sector lies inside the file. The three other entries are all 0. |
| Volume | The partition holds a FAT32 file system, and it mounts |
| Size | Not checked. The nightly cards are 64 MiB. |

### Which chain a card holds

The first-stage image that the firmware loads tells the chain:

| The card holds | Chain |
|---|---|
| `/RETROS.IMG` and no `/PIPOS.IMG` | `terminal` |
| `/PIPOS.IMG` and no `/RETROS.IMG` | `pipboy` |
| Both, or neither | None. The check `chain` fails. |

### The card files

Each row is a file that the check `image` validates. The magic, the subtype and the slot of a row come from [Subtypes](./IMAGE_FORMAT.md#subtypes), and the ABI major from [Magics](./IMAGE_FORMAT.md#magics). The last column names the repository that builds the image, for the check `version`.

| Chain | Path | Magic and subtype | Required | Built by |
|---|---|---|---|---|
| `terminal` | `/RETROS.IMG` | `BOOT` 5 | Yes | RETROS-BIOS |
| `terminal` | `/ROBCO/MFBOOT.SYS` | `BOOT` 4 | Yes | MFBootAgent |
| `terminal` | `/ROBCO/MFBOOT.BAK` | `BOOT` 4 | When present | MFBootAgent |
| `terminal` | `/ROBCO/MAINT.SYS` | `BOOT` 2 | When present | MFBootAgent |
| `terminal` | `/ROBCO/DIAG.SYS` | `BOOT` 3 | When present | MFBootAgent |
| `terminal` | `/ROBCO/UOS.SYS` | `BOOT` 0 | Yes | UOS |
| `terminal` | `/UOS/HOLO/*.HTP` | `ROBCO78` 4 | Each one present | None |
| `terminal` | `/UOS/HOLO/*/*.HTP` | `ROBCO78` 4, or 5 for `TAPE.HTP` | Each one present | None |
| `pipboy` | `/PIPOS.IMG` | `BOOT` 6 | Yes | Pip-OS |
| `pipboy` | `/PIPBOY/ROM1.ROM` | `ROM1` 0 | Yes | Deitrix |
| `pipboy` | `/PIPBOY/HOLO/*.HTP` | `ROBCO78` 0 to 4 | Each one present | None |

So MFBootAgent builds three kinds of image: the boot agent, the maintenance image and the diagnostics image. Each seals a version triple of its own, and each must equal the manifest's version of MFBootAgent. A holotape item is content that a card carries. No repository of the manifest builds it, so the check `version` skips it.

An image is validated by steps 1 to 6 of [Validation](./IMAGE_FORMAT.md#validation), with the size of its FAT directory entry. A program is validated in its slot, and a data item with no slot. A `.HTP` file of a kind from 6 to 255 takes steps 1 to 3 alone, as a listing does by [Unknown kinds](./IMAGE_FORMAT.md#unknown-kinds), and passes. A kind that its folder does not allow fails at step 4: kind 5 in `/PIPBOY/HOLO`, and any known kind but 4 right inside `/UOS/HOLO`. So a `TAPE.HTP` of kind 5 right inside `/UOS/HOLO` fails at step 4, though a terminal ignores it. In a tape folder, a folder right inside `/UOS/HOLO` by [Stored tapes of a terminal](./IMAGE_FORMAT.md#stored-tapes-of-a-terminal), kind 4 holds, and kind 5 holds only in the file `TAPE.HTP`. Any other known kind fails at step 4 there, and so does a kind 5 file of another name.

On a terminal card the command reads `/UOS/HOLO/*.HTP` and `/UOS/HOLO/*/*.HTP`, one folder level and no deeper. It does not read a folder inside a tape folder, nor a folder whose name breaks the rule of a tape folder. It does not judge the payload of a label: a label that names a file the folder lacks still holds, since a device skips such a name.

State: RobCo-Studio reads tape folders.

### Checks of a card

The check names are fixed words of this spec. The table is closed. The command writes one `verdict` line per check and subject, in the order of the table. Inside a check with one line per file, the files come in the order of [The card files](#the-card-files), and the `.HTP` files of one folder sorted by the byte value of the name. On a terminal card the files right inside `/UOS/HOLO` first, then each tape folder in order of the byte value of its name, the files of one folder sorted as above.

| Check | Subject | Holds when | Not run when | Contract |
|---|---|---|---|---|
| `layout` | Empty | The image has the layout of [The layout of a released card](#the-layout-of-a-released-card). The sector count of the partition entry is at least the total sector count that the FAT32 volume states in its boot sector, the 32-bit field at offset `0x20`. A volume that states 0 there fails. | Never | [Files on the SD card](./IMAGE_FORMAT.md#files-on-the-sd-card) |
| `chain` | Empty | The card holds exactly one chain, by [Which chain a card holds](#which-chain-a-card-holds) | `layout` failed | [Files on the SD card](./IMAGE_FORMAT.md#files-on-the-sd-card) |
| `image` | The path on the card | One line per file of the card's chain in [The card files](#the-card-files), or one line with an empty subject when the chain is not known. A required file is there. The file passes its validation steps, with the magic, the subtype and the slot of its row. The detail of a failure names the step by its `@RC` name, such as `crc`. | `chain` did not hold | [Validation](./IMAGE_FORMAT.md#validation) |
| `item` | The path on the card | One line per `.HTP` file of the card's chain, a file of a tape folder included, or one line with an empty subject when the chain is not known. It names the kind: a known kind by its name, such as `audio`, an unknown kind by its number. It gives the title of the META block and whether the item has an icon, which is when one of the 128 icon bytes is not 0. It holds when the `image` line of the same path held. It fails when the title of the META block breaks the rules of the block: a byte that is not ASCII before the first NUL, or a byte other than NUL after it. A title of 64 bytes with no NUL holds, and an empty title holds. | The `image` line of the same path failed, or `chain` did not hold | [Item kinds](./IMAGE_FORMAT.md#item-kinds), [Unknown kinds](./IMAGE_FORMAT.md#unknown-kinds), [META block](./IMAGE_FORMAT.md#meta-block) |
| `firmware` | Empty | No file on the card, in any folder, has the long or the short name `bootcode.bin`, `start.elf` or `fixup.dat`, in any case. These are the names of the `FILES` line of `tools/fetch_firmware.sh`. | `layout` failed | [Nightly](./TESTING.md#nightly) |
| `manifest` | The path of `FILE` | With `--manifest`. The file is JSON, no object gives a key twice, and it keeps every rule of the shape. The detail counts the broken rules. | Never | [The manifest](../../releases/README.md#the-manifest) |
| `version` | The path on the card | With `--manifest`. One line per file of the chain whose row names a repository, or one line with an empty subject when the chain is not known. `image_version` equals `(major << 16) \| (minor << 8) \| patch` of the manifest's version of that repository. | `manifest` failed, `chain` did not hold, or the `image` line of the same path did not hold | [Header](./IMAGE_FORMAT.md#header), [The manifest](../../releases/README.md#the-manifest) |
| `commits` | `/ROBCO/VERSIONS.TXT` or `/PIPBOY/VERSIONS.TXT`. Empty when the chain is not known. | With `--manifest`. The file of the card's chain is there and keeps the rules of `verify-night`: one row per repository, a 12-digit commit that starts the manifest's commit, and an empty Note column. | `manifest` failed, or `chain` did not hold | [The commands](../../releases/README.md#the-commands) |
| `sums` | The file name of `CARD` | With `--sums`. `FILE` has exactly one line for the last component of the path of `CARD`, and its SHA-256 equals the SHA-256 of the bytes of `CARD` | Never | [Nightly](./TESTING.md#nightly) |

Without `--manifest` the command writes no line for `manifest`, `version` and `commits`. Without `--sums` it writes none for `sums`.

The command ends with 0 when every check held. When at least one check failed it ends with 1 and `card: failed`, and the detail counts the checks that failed and those not run. It writes no `step` line.

The `result` line adds:

| Key | Type | Present | Value |
|---|---|---|---|
| `chain` | string | Always | `terminal` or `pipboy`. Empty when `chain` did not hold, and after `usage`. |
| `held` | integer | Always | How many `verdict` lines say `held` |
| `failed` | integer | Always | How many say `failed` |
| `not_run` | integer | Always | How many say `not run` |

## robco card boot

`robco card boot CARD --boot FILE [--board BOARD] [--timeout SECONDS] [--input] [--json]` boots the image file of a released card in QEMU and judges the lines of its PL011. It needs no project. It boots a copy of `CARD` and never writes to `CARD` itself.

| Argument or option | Value | Default | Meaning |
|---|---|---|---|
| `CARD` | A path | | The card image file |
| `--boot` | A path | None. Without it the command fails with `usage`. | A `boot.json`, by [boot.json](./TESTING.md#bootjson) |
| `--board` | One board name | `raspi2b` for a `terminal` card, `raspi0` for a `pipboy` card | The QEMU machine. The nightly run boots each card on that board. |
| `--timeout` | Whole seconds, 1 to 3600 | 120, the limit of the nightly boot | The time limit of the boot |
| `--input` | None | | Also runs the exchanges of [Console input a tool may rely on](./BOOT_PROTOCOL.md#console-input-a-tool-may-rely-on) |

### Starting the machine of a card

The command starts QEMU as [Starting QEMU](#starting-qemu) says for `robco run`, step for step, with the same closed command line, the same environment and the same failures. It takes these things in place of what `robco run` takes from a `pipos` package and from a project:

| `robco run` takes | `robco card boot` takes |
|---|---|
| `PKG/boot.json` | `FILE` of `--boot`. It is read by step 1 of [Starting QEMU](#starting-qemu), with the same codes: `package: manifest` and `package: format`, and `run: board` for a board the file does not list. Without `--board`, the board is known only after the tool read `CARD`, so that `run: board` comes at step 4 of the list below. A `FILE` that the host does not let the tool read is `io: read`. |
| `PKG/boot/fwstub.bin` for `{stub}` | `boot/fwstub.bin` in the folder that holds `FILE`, the place it has in an installed `pipos` package. So `--boot` can name the `boot.json` of a package in the cache. The file is checked as step 2 checks the stub, at step 5 of the list below. |
| `PKG/boot/PIPOS.IMG` for `{image}` | The first-stage image of the card, `/RETROS.IMG` or `/PIPOS.IMG`, which the tool reads out of `CARD` and writes into the run's folder |
| The simulator card for `{sd}` | A copy of the bytes of `CARD`, as `sd.img` in the run's folder |
| The `qemu` tool that the lock names | The one `qemu` tool that the cache holds for the running host. None, or more than one, fails with `sdk: no tool`, and the detail names the versions the cache holds. |
| The board's `default_mode` | The same |

Nothing else of `CARD` reaches the command line of QEMU: the card is a file, and only its path, in `{sd}`, is an argument. A string of `FILE` keeps the closed forms of [What a tool accepts in boot.json](./TESTING.md#what-a-tool-accepts-in-bootjson), as a string of a package does.

The command works in this order:

1. It checks the command line, by [Options](#options), and the place of the cache.
2. It reads `FILE`, as step 1 of [Starting QEMU](#starting-qemu) reads `boot.json`. A `--board` that `FILE` does not list fails here with `run: board`, before the tool reads `CARD`.
3. It reads `CARD`, and runs the checks `layout`, `chain` and `image` of [robco card check](#robco-card-check), the last for the first-stage image alone. When one of them fails, no machine starts and every check of the boot is `not run`. When `chain` failed, the check `stage` writes one line with an empty subject, by the rule of [robco card check](#robco-card-check), and with `--input` the check `input` does too.
4. It chooses the board. Without `--board`, it takes the board of the card's chain. A board that `FILE` does not list fails with `run: board`.
5. It finds the `qemu` tool, the QEMU program of the chosen board and the stub, as step 2 of [Starting QEMU](#starting-qemu) does, with `sdk: no tool`, `tool: program` and `package: manifest`.
6. It makes the run's folder and writes the copy of the card and the first-stage image there, in a `card` step. It starts QEMU, in a `boot` step, sends `cont` and reads the PL011 by [Serial lines](#serial-lines). With `--json` each line is a `serial` line.

### The chains

| Chain | Stages, in order | The last line |
|---|---|---|
| `terminal` | `bios`, `bootagent`, `uos` | The marker `@RC stage=uos ev=ready` with `screen=login` |
| `pipboy` | `pipos` | The line `deitrix: ready`, by the rule of [Events](./BOOT_PROTOCOL.md#events) for a reader that waits for the ROM |

### Checks of a boot

The check names are fixed words of this spec. The table is closed, and it adds to the table of [Checks of a card](#checks-of-a-card), whose `layout`, `chain` and `image` lines come first.

| Check | Subject | Holds when | Not run when | Contract |
|---|---|---|---|---|
| `stage` | The `@RC` name of the stage | One line per stage of the chain, or one line with an empty subject when the chain is not known. The first marker of the stage is `boot`, and it comes after the last line of the stage before it. `bootagent` and `uos` then print `handoff trusted=1`, as the nightly run asks. When the last line of the chain came and a stage never printed `boot`, the line of that stage fails. | The boot did not start, or it ended before the last line of the chain and before the stage printed a marker: at the time limit, when QEMU failed, or at a check that failed | [Events](./BOOT_PROTOCOL.md#events) |
| `end` | `uos` or `deitrix`. Empty when the chain is not known. | The last line of the chain came. On a `terminal` card a `ready` of `uos` with any `screen` but `login` fails `end` at that line. A released card holds its users, so it reaches the login. | The boot did not start, or it ended before that line | [Events](./BOOT_PROTOCOL.md#events) |
| `marker` | Empty | Every marker of the boot whose event is a row of the Events table comes from a stage that the row names in `Printed by`. A marker of an event outside the table is ignored. The detail of a failure gives the first such line. | The boot did not start | [Events](./BOOT_PROTOCOL.md#events) |
| `clean` | Empty | No stage prints `error`, `panic`, `exception`, `shell`, `halt` or `rom_kill`. With `--input` the `shell` and `shell_cmd` markers of the BIOS exchange are allowed, and no other. | The boot did not start | [Nightly](./TESTING.md#nightly) |
| `input` | `bios`, `uos` or `pipos` | With `--input`. One line per exchange of the card's chain: the BIOS exchange and the UOS exchange on a `terminal` card, the Pip-OS exchange on a `pipboy` card. One line with an empty subject when the chain is not known. The exchange holds as [Console input a tool may rely on](./BOOT_PROTOCOL.md#console-input-a-tool-may-rely-on) says. | The boot did not start, it ended before the exchange began, or the exchange did not run, by [Exchanges that do not run](#exchanges-that-do-not-run) | That section |

The command writes the `verdict` lines of the boot after the boot ended, in the order of the table.

When `end` fails at a `ready` of `uos`, the boot ends before the UOS exchange began. So the `uos` line of `input` is `not run`, as for any check that an earlier failure blocks.

### Exchanges that do not run

On some healthy cards an exchange cannot give the line it awaits, by the words of [Console input a tool may rely on](./BOOT_PROTOCOL.md#console-input-a-tool-may-rely-on). On a slow host the key of the BIOS exchange can also come too late. In each case below the `input` line is `not run`, and the detail says why. Such a line fails nothing. The tool sends nothing more for that exchange and waits for nothing more from it. The boot goes on to the next stage and the next exchange.

| Exchange | It does not run when | Detail |
|---|---|---|
| `bios` | `key_window` comes with `ms=0`. No key counts. The tool sends no byte. | `key window closed` |
| `bios` | The tool sent its byte, then reads `key_window_end key=0`. The byte came after the window closed. The tool sends no `CONTINUE`. | `key came late` |
| `pipos` | The start line `deitrix: start tab=<NAME>` already names `INV`. Then `2` changes nothing and no `deitrix: tab=` line comes. | `starts on INV` |

The section fixes `1` to `5` as the positions 0 to 4 of the mode selector, but it fixes the tab name of one position alone, `INV`. So the tool cannot send another digit and await a known line, and the Pip-OS exchange is `not run` on a card that starts on `INV`.

A marker is found and split by the rules of a kernel marker in [When a run is over](./SDK_PACKAGE.md#when-a-run-is-over).

None of the six events of `clean` comes in a clean boot by design. The Events table gives each of them a cause that is a fault, a halt on purpose or a shell a person asked for, and the nightly boot of each card holds the same six.

### What ends a boot

The boot ends at the first of these events: the last line of the chain came, and with `--input` the last exchange ended, or the last line of the chain came when the last exchange is `not run` by [Exchanges that do not run](#exchanges-that-do-not-run); a `ready` of the last stage came that fails `end`, at that line; a `marker` or a `clean` check failed, at that line; the time limit passed; QEMU did not start, died or did not answer. The tool then stops QEMU, judges every check, and removes the run's folder, as [Starting QEMU](#starting-qemu) says.

The exit code and the error then come from the first row of this table that applies:

| Case | Exit | Error |
|---|---|---|
| At least one check failed | 1 | `boot: failed` |
| QEMU did not start, died or did not answer | 7 | A `sim:` code |
| The time limit passed | 6 | `run: timeout` |
| Every check held, or held but for `input` lines by [Exchanges that do not run](#exchanges-that-do-not-run) | 0 | None |

So a failed check wins over the time limit and over a QEMU failure: a stage that panics and stops QEMU is a failed boot, not a fault of QEMU. When the boot reached the last line of the chain, no check is `not run`, except an `input` line by [Exchanges that do not run](#exchanges-that-do-not-run). A boot whose only `not run` lines are of that kind and that has no failed check ends with 0, by the last row.

A boot that ends in a kernel fault is a failed `clean` check, with exit code 1 and not 8: the fault is what the command looks for. The command never ends with 8.

After the end, the checks that the boot did not reach are `not run`, by the column "Not run when" of [Checks of a boot](#checks-of-a-boot). The detail of `boot: failed` counts the checks that failed and those not run.

The `result` line adds:

| Key | Type | Present | Value |
|---|---|---|---|
| `chain` | string | Always | `terminal` or `pipboy`. Empty when `chain` did not hold, and after `usage`. |
| `board` | string | Always | The board of the boot. Empty when no board was chosen. |
| `held` | integer | Always | How many `verdict` lines say `held` |
| `failed` | integer | Always | How many say `failed` |
| `not_run` | integer | Always | How many say `not run` |
| `ms` | integer | Always | Milliseconds from `cont` to the end of the boot. 0 when the boot did not start. |

A boot whose `input` lines did not run can still end with 0. The `result` line gives their count in `not_run`, so a caller that needs every exchange to have run reads that count.

## Examples

Each block is the whole standard output of one command with `--json`. Hashes are placeholders.

`robco sdk install pipos@1.4 --index index.json --json`, on Linux, with `gcc` already in the cache:

```json
{"v":1,"kind":"step","step":"resolve","item":"","state":"start"}
{"v":1,"kind":"step","step":"resolve","item":"","state":"done"}
{"v":1,"kind":"step","step":"download","item":"pipos@1.4.0","state":"start"}
{"v":1,"kind":"step","step":"download","item":"pipos@1.4.0","state":"done"}
{"v":1,"kind":"step","step":"verify","item":"pipos@1.4.0","state":"start"}
{"v":1,"kind":"step","step":"verify","item":"pipos@1.4.0","state":"done"}
{"v":1,"kind":"step","step":"install","item":"pipos@1.4.0","state":"start"}
{"v":1,"kind":"step","step":"install","item":"pipos@1.4.0","state":"done"}
{"v":1,"kind":"step","step":"install","item":"gcc@15.2.1-1.1/linux-x64","state":"skip"}
{"v":1,"kind":"step","step":"download","item":"qemu@10.1.2/linux-x64","state":"start"}
{"v":1,"kind":"step","step":"download","item":"qemu@10.1.2/linux-x64","state":"done"}
{"v":1,"kind":"step","step":"verify","item":"qemu@10.1.2/linux-x64","state":"start"}
{"v":1,"kind":"step","step":"verify","item":"qemu@10.1.2/linux-x64","state":"done"}
{"v":1,"kind":"step","step":"install","item":"qemu@10.1.2/linux-x64","state":"start"}
{"v":1,"kind":"step","step":"install","item":"qemu@10.1.2/linux-x64","state":"done"}
{"v":1,"kind":"result","command":"sdk install","ok":true,"exit":0,"packages":[{"name":"pipos","version":"1.4.0","state":"installed"}],"tools":[{"name":"gcc","version":"15.2.1-1.1","host":"linux-x64","state":"present"},{"name":"qemu","version":"10.1.2","host":"linux-x64","state":"installed"}]}
```

`robco sdk list --json`, after that:

```json
{"v":1,"kind":"item","type":"package","name":"pipos","version":"1.4.0","host":"","installed":true,"offered":false}
{"v":1,"kind":"item","type":"tool","name":"gcc","version":"15.2.1-1.1","host":"linux-x64","installed":true,"offered":false}
{"v":1,"kind":"item","type":"tool","name":"qemu","version":"10.1.2","host":"linux-x64","installed":true,"offered":false}
{"v":1,"kind":"result","command":"sdk list","ok":true,"exit":0,"count":3}
```

`robco new holotape-c PIPES --json`:

```json
{"v":1,"kind":"result","command":"new","ok":true,"exit":0,"template":"holotape-c","name":"PIPES","path":"PIPES","files":["PIPES.robco","icon.pbm","src/main.c","tests/golden/start/ready.png","tests/start.toml"]}
```

`robco new holotape-c pipes --json`, which fails:

```json
{"v":1,"kind":"error","code":"new: name","detail":"\"pipes\" holds lower case letters: use A to Z, 0 to 9, _ and -","exit":3}
{"v":1,"kind":"result","command":"new","ok":false,"exit":3}
```

`robco build --json` in that project, with a lock and every package in the cache:

```json
{"v":1,"kind":"step","step":"install","item":"pipos@1.4.0","state":"skip"}
{"v":1,"kind":"step","step":"install","item":"gcc@15.2.1-1.1/linux-x64","state":"skip"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"start"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"done"}
{"v":1,"kind":"step","step":"compile","item":"src/main.c","state":"start"}
{"v":1,"kind":"step","step":"compile","item":"src/main.c","state":"done"}
{"v":1,"kind":"step","step":"link","item":"","state":"start"}
{"v":1,"kind":"step","step":"link","item":"","state":"done"}
{"v":1,"kind":"step","step":"objcopy","item":"","state":"start"}
{"v":1,"kind":"step","step":"objcopy","item":"","state":"done"}
{"v":1,"kind":"step","step":"seal","item":"","state":"start"}
{"v":1,"kind":"step","step":"seal","item":"","state":"done"}
{"v":1,"kind":"result","command":"build","ok":true,"exit":0,"tape":"build/PIPES.HTP","elf":"build/PIPES.elf","size":2304,"sha256":"0000000000000000000000000000000000000000000000000000000000000001","abi":"1.4","gcc":"15.2.1-1.1","sources":["src/main.c"]}
```

`robco build --json` with a mistake in `src/main.c`:

```json
{"v":1,"kind":"step","step":"install","item":"pipos@1.4.0","state":"skip"}
{"v":1,"kind":"step","step":"install","item":"gcc@15.2.1-1.1/linux-x64","state":"skip"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"start"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"done"}
{"v":1,"kind":"step","step":"compile","item":"src/main.c","state":"start"}
{"v":1,"kind":"diagnostic","program":"gcc","text":"src/main.c:12:5: error: 'x' undeclared (first use in this function)"}
{"v":1,"kind":"error","code":"build: compile","detail":"src/main.c","exit":5}
{"v":1,"kind":"result","command":"build","ok":false,"exit":5}
```

`robco build --json` in a project whose manifest says `backend = "make"`:

```json
{"v":1,"kind":"error","code":"manifest: unknown key","detail":"build.backend = \"make\"","exit":3}
{"v":1,"kind":"result","command":"build","ok":false,"exit":3}
```

`robco run --headless --expect "tape: ready" --json` in that project, with a lock and everything in the cache. The serial lines between the first and the last are cut:

```json
{"v":1,"kind":"step","step":"install","item":"pipos@1.4.0","state":"skip"}
{"v":1,"kind":"step","step":"install","item":"gcc@15.2.1-1.1/linux-x64","state":"skip"}
{"v":1,"kind":"step","step":"install","item":"qemu@10.1.2/linux-x64","state":"skip"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"start"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"done"}
{"v":1,"kind":"step","step":"compile","item":"src/main.c","state":"start"}
{"v":1,"kind":"step","step":"compile","item":"src/main.c","state":"done"}
{"v":1,"kind":"step","step":"link","item":"","state":"start"}
{"v":1,"kind":"step","step":"link","item":"","state":"done"}
{"v":1,"kind":"step","step":"objcopy","item":"","state":"start"}
{"v":1,"kind":"step","step":"objcopy","item":"","state":"done"}
{"v":1,"kind":"step","step":"seal","item":"","state":"start"}
{"v":1,"kind":"step","step":"seal","item":"","state":"done"}
{"v":1,"kind":"step","step":"card","item":"","state":"start"}
{"v":1,"kind":"step","step":"card","item":"","state":"done"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"start"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"done"}
{"v":1,"kind":"serial","t_ms":41,"text":"@RC stage=pipos ev=boot midr=0x410fb767 soc=bcm2835 base=0x20000000 board_rev=0x00900092 mem=0x1c000000 entry_mode=svc"}
{"v":1,"kind":"serial","t_ms":902,"text":"@RC stage=runner ev=run tape=PIPES.HTP key=2e91c7045b0fa3d6"}
{"v":1,"kind":"serial","t_ms":931,"text":"tape: ready"}
{"v":1,"kind":"result","command":"run","ok":true,"exit":0,"outcome":"matched","board":"raspi0","line":"tape: ready","tape_result":"","tape_rc":0,"ms":931}
```

`robco run --headless --expect "never" --json`, where the tape returns 3. Only the end is shown:

```json
{"v":1,"kind":"serial","t_ms":2210,"text":"@RC stage=pipos ev=holo_exit status=3"}
{"v":1,"kind":"serial","t_ms":2211,"text":"@RC stage=runner ev=done result=exit rc=3 key=47d0b61e09c85a2f"}
{"v":1,"kind":"error","code":"run: unmatched","detail":"the tape ended and no line held \"never\"","exit":1}
{"v":1,"kind":"result","command":"run","ok":false,"exit":1,"outcome":"ended","board":"raspi0","line":"@RC stage=runner ev=done result=exit rc=3 key=47d0b61e09c85a2f","tape_result":"exit","tape_rc":3,"ms":2211}
```

The first `robco run --headless --timeout 5 --index index.json --json` in a project fresh from `robco new`, which has no lock yet, with `qemu` not in the cache. The command resolves, installs `qemu` only then, and writes the lock before it compiles. The tape of the template waits for a key, so the time limit ends the run. The serial lines are cut:

```json
{"v":1,"kind":"step","step":"resolve","item":"","state":"start"}
{"v":1,"kind":"step","step":"resolve","item":"","state":"done"}
{"v":1,"kind":"step","step":"install","item":"pipos@1.4.0","state":"skip"}
{"v":1,"kind":"step","step":"install","item":"gcc@15.2.1-1.1/linux-x64","state":"skip"}
{"v":1,"kind":"step","step":"download","item":"qemu@10.1.2/linux-x64","state":"start"}
{"v":1,"kind":"step","step":"download","item":"qemu@10.1.2/linux-x64","state":"done"}
{"v":1,"kind":"step","step":"verify","item":"qemu@10.1.2/linux-x64","state":"start"}
{"v":1,"kind":"step","step":"verify","item":"qemu@10.1.2/linux-x64","state":"done"}
{"v":1,"kind":"step","step":"install","item":"qemu@10.1.2/linux-x64","state":"start"}
{"v":1,"kind":"step","step":"install","item":"qemu@10.1.2/linux-x64","state":"done"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"start"}
{"v":1,"kind":"step","step":"compile","item":"crt0","state":"done"}
{"v":1,"kind":"step","step":"compile","item":"src/main.c","state":"start"}
{"v":1,"kind":"step","step":"compile","item":"src/main.c","state":"done"}
{"v":1,"kind":"step","step":"link","item":"","state":"start"}
{"v":1,"kind":"step","step":"link","item":"","state":"done"}
{"v":1,"kind":"step","step":"objcopy","item":"","state":"start"}
{"v":1,"kind":"step","step":"objcopy","item":"","state":"done"}
{"v":1,"kind":"step","step":"seal","item":"","state":"start"}
{"v":1,"kind":"step","step":"seal","item":"","state":"done"}
{"v":1,"kind":"step","step":"card","item":"","state":"start"}
{"v":1,"kind":"step","step":"card","item":"","state":"done"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"start"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"done"}
{"v":1,"kind":"serial","t_ms":931,"text":"tape: ready"}
{"v":1,"kind":"error","code":"run: timeout","detail":"no end within 5 s","exit":6}
{"v":1,"kind":"result","command":"run","ok":false,"exit":6,"outcome":"timeout","board":"raspi0","line":"","tape_result":"","tape_rc":0,"ms":5000}
```

`robco run --headless --json` after someone set `abi = "1.5"` in the manifest. The command fails at step 5, before any install, and no machine runs:

```json
{"v":1,"kind":"error","code":"lock: stale","detail":"pipos 1.4.0 does not fit target.abi 1.5, run robco update","exit":3}
{"v":1,"kind":"result","command":"run","ok":false,"exit":3,"outcome":"not_run","board":"raspi0","line":"","tape_result":"","tape_rc":0,"ms":0}
```

`robco update --index index.json --json` in a project whose package is in the cache:

```json
{"v":1,"kind":"step","step":"resolve","item":"","state":"start"}
{"v":1,"kind":"step","step":"resolve","item":"","state":"done"}
{"v":1,"kind":"step","step":"install","item":"pipos@1.4.0","state":"skip"}
{"v":1,"kind":"result","command":"update","ok":true,"exit":0}
```

`robco biuld --json`, a command the tool does not know:

```json
{"v":1,"kind":"error","code":"usage","detail":"unknown command \"biuld\"","exit":2}
{"v":1,"kind":"result","command":"","ok":false,"exit":2}
```

`robco test --json` in the same project. The lines of the install and of the build and most serial lines are cut:

```json
{"v":1,"kind":"step","step":"card","item":"","state":"start"}
{"v":1,"kind":"step","step":"card","item":"","state":"done"}
{"v":1,"kind":"scenario","name":"start","state":"start","board":"raspi0","outcome":"","failed_step":0,"updated":0,"ms":0}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"start"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"done"}
{"v":1,"kind":"serial","t_ms":931,"text":"tape: ready"}
{"v":1,"kind":"check","scenario":"start","index":1,"action":"expect","ok":true,"reason":"","detail":"","ms":931}
{"v":1,"kind":"check","scenario":"start","index":2,"action":"screen","ok":true,"reason":"","detail":"","ms":6}
{"v":1,"kind":"check","scenario":"start","index":3,"action":"tap","ok":true,"reason":"","detail":"","ms":4}
{"v":1,"kind":"serial","t_ms":948,"text":"@RC stage=runner ev=done result=exit rc=0 key=0a5f3e8172c4d96b"}
{"v":1,"kind":"check","scenario":"start","index":4,"action":"exit","ok":true,"reason":"","detail":"","ms":7}
{"v":1,"kind":"scenario","name":"start","state":"done","board":"raspi0","outcome":"passed","failed_step":0,"updated":0,"ms":948}
{"v":1,"kind":"result","command":"test","ok":true,"exit":0,"scenarios":1,"passed":1,"failed":0,"updated":0}
```

The same run after someone changed the golden image. Only the end is shown:

```json
{"v":1,"kind":"check","scenario":"start","index":2,"action":"screen","ok":false,"reason":"pixels","detail":"tests/golden/start/ready.png differs, capture kept as build/test/start/raspi0/ready.png","ms":6,"x":12,"y":8,"want":"#000000","got":"#33e066","count":412}
{"v":1,"kind":"scenario","name":"start","state":"done","board":"raspi0","outcome":"failed","failed_step":2,"updated":0,"ms":937}
{"v":1,"kind":"error","code":"test: failed","detail":"1 of 1 runs failed","exit":1}
{"v":1,"kind":"result","command":"test","ok":false,"exit":1,"scenarios":1,"passed":0,"failed":1,"updated":0}
```

`robco test --update-golden --board raspi0,raspi2b --json`, where the two boards show the same screen. The lines of the install and of the build and the serial lines are cut. One image is written, after the last board:

```json
{"v":1,"kind":"step","step":"card","item":"","state":"start"}
{"v":1,"kind":"step","step":"card","item":"","state":"done"}
{"v":1,"kind":"scenario","name":"start","state":"start","board":"raspi0","outcome":"","failed_step":0,"updated":0,"ms":0}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"start"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"done"}
{"v":1,"kind":"check","scenario":"start","index":1,"action":"expect","ok":true,"reason":"","detail":"","ms":931}
{"v":1,"kind":"check","scenario":"start","index":2,"action":"screen","ok":true,"reason":"","detail":"","ms":6}
{"v":1,"kind":"check","scenario":"start","index":3,"action":"tap","ok":true,"reason":"","detail":"","ms":4}
{"v":1,"kind":"check","scenario":"start","index":4,"action":"exit","ok":true,"reason":"","detail":"","ms":7}
{"v":1,"kind":"scenario","name":"start","state":"done","board":"raspi0","outcome":"passed","failed_step":0,"updated":0,"ms":948}
{"v":1,"kind":"scenario","name":"start","state":"start","board":"raspi2b","outcome":"","failed_step":0,"updated":0,"ms":0}
{"v":1,"kind":"step","step":"boot","item":"raspi2b","state":"start"}
{"v":1,"kind":"step","step":"boot","item":"raspi2b","state":"done"}
{"v":1,"kind":"check","scenario":"start","index":1,"action":"expect","ok":true,"reason":"","detail":"","ms":602}
{"v":1,"kind":"check","scenario":"start","index":2,"action":"screen","ok":true,"reason":"","detail":"","ms":5}
{"v":1,"kind":"check","scenario":"start","index":3,"action":"tap","ok":true,"reason":"","detail":"","ms":4}
{"v":1,"kind":"check","scenario":"start","index":4,"action":"exit","ok":true,"reason":"","detail":"","ms":6}
{"v":1,"kind":"scenario","name":"start","state":"done","board":"raspi2b","outcome":"passed","failed_step":0,"updated":1,"ms":617}
{"v":1,"kind":"result","command":"test","ok":true,"exit":0,"scenarios":2,"passed":2,"failed":0,"updated":1}
```

The same command where the screen of `raspi2b` differs from the screen of `raspi0`. The run on `raspi0` is as above. The lines from the second `scenario` line on:

```json
{"v":1,"kind":"scenario","name":"start","state":"done","board":"raspi0","outcome":"passed","failed_step":0,"updated":0,"ms":948}
{"v":1,"kind":"scenario","name":"start","state":"start","board":"raspi2b","outcome":"","failed_step":0,"updated":0,"ms":0}
{"v":1,"kind":"step","step":"boot","item":"raspi2b","state":"start"}
{"v":1,"kind":"step","step":"boot","item":"raspi2b","state":"done"}
{"v":1,"kind":"check","scenario":"start","index":1,"action":"expect","ok":true,"reason":"","detail":"","ms":602}
{"v":1,"kind":"check","scenario":"start","index":2,"action":"screen","ok":false,"reason":"pixels","detail":"raspi2b differs from raspi0 for tests/golden/start/ready.png, captures kept as build/test/start/raspi2b/ready.png and build/test/start/raspi0/ready.png","ms":5,"x":12,"y":8,"want":"#33e066","got":"#000000","count":412}
{"v":1,"kind":"scenario","name":"start","state":"done","board":"raspi2b","outcome":"failed","failed_step":2,"updated":0,"ms":609}
{"v":1,"kind":"error","code":"test: failed","detail":"1 of 2 runs failed","exit":1}
{"v":1,"kind":"result","command":"test","ok":false,"exit":1,"scenarios":2,"passed":1,"failed":1,"updated":0}
```

`robco test --json` where QEMU does not start. Only the end is shown. The run counts as failed, and the exit code is 7:

```json
{"v":1,"kind":"scenario","name":"start","state":"start","board":"raspi0","outcome":"","failed_step":0,"updated":0,"ms":0}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"start"}
{"v":1,"kind":"scenario","name":"start","state":"done","board":"raspi0","outcome":"simulator","failed_step":0,"updated":0,"ms":0}
{"v":1,"kind":"error","code":"test: failed","detail":"1 of 1 runs failed, QEMU failed in 1","exit":7}
{"v":1,"kind":"result","command":"test","ok":false,"exit":7,"scenarios":1,"passed":0,"failed":1,"updated":0}
```

A scenario file that uses every kind of step, `tests/moves.toml`:

```toml
format = 1
timeout_ms = 60000

[[step]]
expect = "game: title"
timeout_ms = 20000

[[step]]
screen = "title"

[[step]]
tap = "select"

[[step]]
expect = "game: level 1"

[[step]]
press = "right"

[[step]]
sleep_ms = 300

[[step]]
release = "right"

[[step]]
dial = -3

[[step]]
expect = "game: cursor x=4"

[[step]]
screen = "moved"

[[step]]
tap = "back"

[[step]]
exit = 0
timeout_ms = 5000
```

Its golden images are `tests/golden/moves/title.png` and `tests/golden/moves/moved.png`, one each for every board.

`robco card check cards/robco-terminal.img --manifest releases/suite-2026.12.json --sums cards/SHA256SUMS --json`, on a terminal card whose UOS image seals 0.1.1 where the manifest says 0.1.0. The card holds one loose item and the tape folder `/UOS/HOLO/LOGS` with a label and two items:

```json
{"v":1,"kind":"verdict","check":"layout","subject":"","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"chain","subject":"","state":"held","detail":"terminal"}
{"v":1,"kind":"verdict","check":"image","subject":"/RETROS.IMG","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"image","subject":"/ROBCO/MFBOOT.SYS","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"image","subject":"/ROBCO/UOS.SYS","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"image","subject":"/UOS/HOLO/STORY.HTP","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"image","subject":"/UOS/HOLO/LOGS/DAY1.HTP","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"image","subject":"/UOS/HOLO/LOGS/DAY2.HTP","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"image","subject":"/UOS/HOLO/LOGS/TAPE.HTP","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"item","subject":"/UOS/HOLO/STORY.HTP","state":"held","detail":"kind text, title \"Story\", no icon"}
{"v":1,"kind":"verdict","check":"item","subject":"/UOS/HOLO/LOGS/DAY1.HTP","state":"held","detail":"kind text, title \"Day one\", no icon"}
{"v":1,"kind":"verdict","check":"item","subject":"/UOS/HOLO/LOGS/DAY2.HTP","state":"held","detail":"kind text, title \"Day two\", no icon"}
{"v":1,"kind":"verdict","check":"item","subject":"/UOS/HOLO/LOGS/TAPE.HTP","state":"held","detail":"kind label, title \"Overseer logs\", no icon"}
{"v":1,"kind":"verdict","check":"firmware","subject":"","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"manifest","subject":"releases/suite-2026.12.json","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"version","subject":"/RETROS.IMG","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"version","subject":"/ROBCO/MFBOOT.SYS","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"version","subject":"/ROBCO/UOS.SYS","state":"failed","detail":"the image seals 0.1.1, the manifest names UOS 0.1.0"}
{"v":1,"kind":"verdict","check":"commits","subject":"/ROBCO/VERSIONS.TXT","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"sums","subject":"robco-terminal.img","state":"held","detail":""}
{"v":1,"kind":"error","code":"card: failed","detail":"1 check failed, 0 not run","exit":1}
{"v":1,"kind":"result","command":"card check","ok":false,"exit":1,"chain":"terminal","held":19,"failed":1,"not_run":0}
```

`robco card boot cards/robco-pipboy.img --boot sdk/boot.json --json`, on a Pip-Boy card that boots to the ROM:

```json
{"v":1,"kind":"verdict","check":"layout","subject":"","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"chain","subject":"","state":"held","detail":"pipboy"}
{"v":1,"kind":"verdict","check":"image","subject":"/PIPOS.IMG","state":"held","detail":""}
{"v":1,"kind":"step","step":"card","item":"","state":"start"}
{"v":1,"kind":"step","step":"card","item":"","state":"done"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"start"}
{"v":1,"kind":"step","step":"boot","item":"raspi0","state":"done"}
{"v":1,"kind":"serial","t_ms":38,"text":"@RC stage=pipos ev=boot midr=0x410fb767 soc=bcm2835 base=0x20000000 board_rev=0x00900092 mem=0x1c000000 entry_mode=svc"}
{"v":1,"kind":"serial","t_ms":611,"text":"@RC stage=pipos ev=load path=/PIPBOY/ROM1.ROM size=81920 crc=0x5d0e11a2 addr=0x00400000 name=deitrix"}
{"v":1,"kind":"serial","t_ms":612,"text":"@RC stage=pipos ev=rom rc=ok name=deitrix version=0.1.0 size=81920 crc=0x5d0e11a2"}
{"v":1,"kind":"serial","t_ms":612,"text":"@RC stage=pipos ev=jump entry=0x00400000"}
{"v":1,"kind":"serial","t_ms":2410,"text":"deitrix: ready"}
{"v":1,"kind":"verdict","check":"stage","subject":"pipos","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"end","subject":"deitrix","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"marker","subject":"","state":"held","detail":""}
{"v":1,"kind":"verdict","check":"clean","subject":"","state":"held","detail":""}
{"v":1,"kind":"result","command":"card boot","ok":true,"exit":0,"chain":"pipboy","board":"raspi0","held":7,"failed":0,"not_run":0,"ms":2410}
```

## Left out of version 1

One line each, so nobody adds them by accident:

- `robco run` without `--headless`, and any window.
- Keys on the command line of `robco run`.
- `robco sdk remove` and `robco sdk doctor`, and an index URL built into the tool. So no command removes a package or a tool: a person deletes its folder in the cache, and the error that asks for it names the folder.
- A hash of an installed file on every use. An install checks each file once.
- Byte counts inside a download, and steps that run at the same time.
- A JSON line for the script channel, and parsed markers as JSON. A caller parses the `text` of a `serial` line.
- Sound, the holotape slot, GPIO lines, a second machine.
- A QEMU option from the command line, from the manifest, from a scenario or from the environment. [Starting QEMU](#starting-qemu) lists every part of the line. The `--boot` of `robco card boot` names a `boot.json`, whose strings keep the closed forms.
- A command that judges a suite manifest alone, and one for the data item vectors.
- A variable of the person's environment passed on to the compiler or to QEMU, and a key or an option that adds one. [The environment of a program the tool starts](#the-environment-of-a-program-the-tool-starts) has the closed tables.
- A golden image per board, and a `--board` value that stands for every board.
