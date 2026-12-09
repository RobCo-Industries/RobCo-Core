# SDK packages

An SDK package is a versioned zip archive that holds what a Studio project builds and runs against: headers, libraries, linker scripts, kernels and boot data. An SDK index lists the packages and the tools Studio downloads. This spec fixes the archive, its manifest `sdk.json`, the build flags `flags.json`, the runner ROM, the firmware pins, the `templates` package, the index, the rules that say whether a package fits a project, and every hash check.

State today: Pip-OS builds the `pipos` package with `make sdk-package`, and RobCo-Reel builds the `templates` package with `make templates-package`. RobCo-Studio installs both, builds against `pipos` with `robco build` and writes a project from `templates` with `robco new`. The checker of this spec is `tools/sdk_check.py` in this repository. No package is published yet and no public index exists. The `pipos` package that Pip-OS writes today says MIT for every file, so it does not yet pass [Licences](#licences), and no `pipos` package is published before it does. Pip-OS also ships its SDK as the `sdk/` folder of its repository, as [PIPOS_ABI.md](./PIPOS_ABI.md#sdk) describes. A package is the compiled form of that folder plus the boot files. [STUDIO_PROJECT.md](./STUDIO_PROJECT.md) fixes the project that uses a package. [TESTING.md](./TESTING.md#bootjson) fixes `boot.json`.

## Who a rule binds

Each rule of this spec names who must keep it. There are five parties:

| Party | Who it is | What it must do |
|---|---|---|
| The builder | The job that writes a package archive: Pip-OS for `pipos`, RobCo-Reel for `templates` | Write an archive that keeps every rule of this spec |
| The checker | [The package checker](#the-package-checker), run on an archive before it is published | Refuse an archive that breaks any rule of this spec, the rules that bind only the builder included |
| A tool that installs | `robco sdk install`, and every command that installs a package or a tool into the cache | Refuse what the rules marked for a tool refuse, with the code the rule names. It extracts nothing from an archive it refuses. |
| A tool that builds | `robco build`, and the build step of `robco run` and `robco test` | Refuse a `flags.json` that breaks [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson), and run no command from it. Start each program of a build with the environment of [The environment of a program the tool starts](./STUDIO_CLI.md#the-environment-of-a-program-the-tool-starts). |
| A tool that runs | `robco run` and `robco test`, from the step that reads `boot.json` | Refuse a `boot.json` that breaks [What a tool accepts in boot.json](./TESTING.md#what-a-tool-accepts-in-bootjson), and start no QEMU from it. Start QEMU with the environment of the same section. |

A rule that names no party binds all five. A rule with an error code binds a tool, since only a tool reports codes. The checker is stricter than a tool on purpose: a tool refuses what could harm the host or give a wrong build, and the checker refuses everything that is not this spec.

## Packages and tools

| Name | Kind | Contents | Version |
|---|---|---|---|
| `pipos` | Package | Headers, `libpip.a`, `crt0.S`, linker scripts, `flags.json`, kernels, the runner ROM, the firmware stub, `boot.json`, the firmware pins | `MAJOR.MINOR.BUILD`. `MAJOR.MINOR` is the Pip-OS ABI it implements. |
| `templates` | Package | The project skeletons that `robco new` writes | The RobCo-Reel release, `X.Y.Z` |
| `gcc` | Tool | One xPack `arm-none-eabi-gcc` archive per host, from its publisher | The full xPack release, such as `15.2.1-1.1` |
| `qemu` | Tool | One QEMU build per host, with its source archive | The QEMU version, such as `10.1.2` |

A package is our archive with an `sdk.json`. A tool is an upstream or separate archive that the index points to by URL and hash. A tool has no `sdk.json`.

Other packages, such as `deitrix`, `terminal` and `reel`, follow the same rules when they exist. This spec defines the layout of `pipos` and of `templates`.

## The archive

A package file is a zip archive named `<name>-<version>.zip`, such as `pipos-1.3.0.zip`.

| Rule | Detail |
|---|---|
| Compression | Stored or deflate only |
| Entries | Regular files and folders only. No symbolic links, no devices. The name of a folder entry ends with one `/`, and the name of a file entry does not. An entry may state its type: in its mode bits when it was made on Unix, and in the directory attribute when it was made on DOS and its attributes are not all 0. A stated type agrees with the name: a regular file for a name without `/`, a folder for a name with it. An archive need not hold an entry for a folder. |
| Names | `/` is the separator. A name is relative. Every component is a [plain name](#plain-names). So the bytes of a name are ASCII, whatever the entry's flags say, and a name with any other byte is refused. |
| Twice | No name comes twice |
| Case | No two paths that differ only in case, in any component, by [Names that differ only in case](#names-that-differ-only-in-case) |
| File and folder | No file whose path is also a folder of another entry |
| Manifest | `sdk.json` at the archive root |
| The record | No entry at the root named `.robco-archive`, in any case. An install writes that file. See [What the cache records](#what-the-cache-records). |
| Everything else | Listed in `sdk.json` `files`, and nothing unlisted |

A tool that installs checks every row before it extracts anything. An archive that breaks a row fails the install with `package: archive` and names the entry. The checker refuses the same archives.

A tool installs a package into its own folder, `<cache>/packages/<name>/<version>/`. The tool never writes into an installed package folder after the install. [What the cache records](#what-the-cache-records) names the one file the install adds.

### Names

This section is the one definition of a name for the Studio specs: this spec, [STUDIO_PROJECT.md](./STUDIO_PROJECT.md) and [STUDIO_CLI.md](./STUDIO_CLI.md). Every other section links here. None states a rule of its own on the characters of a name, on case or on folding.

A file system may take two different texts for one file. A rule that leaves this out holds on one system and fails on another: a package passes its check on Linux, and on macOS one of its files replaces another, or the extraction fails.

| What a file system does | Example | Where |
|---|---|---|
| It folds case | `README` and `Readme` name one file | The default file systems of macOS and Windows |
| It folds Unicode normalization | `é` written as U+00E9, and as `e` with U+0301, name one file | macOS |
| It gives a name back in another form than it took | A name with `é` goes in composed and comes back decomposed | HFS+ volumes of macOS. Version control may change the form too. |
| It drops a dot or a space at the end | `a.` names `a` | Windows |
| It reads a name as a device or as a drive | `NUL.txt` is the null device. `C:payload` is a path on drive `C:`, which leaves the folder a tool extracts into. | Windows |

Two classes of name answer this. Who writes a name decides its class:

| Class | Characters | Folding it leaves | For |
|---|---|---|---|
| A [plain name](#plain-names) | 66 ASCII characters | Case alone. [Names that differ only in case](#names-that-differ-only-in-case) settles it. | Every name that the suite or a project writes: in a package, a template, an index, a lock and a manifest, and every file that a source pattern matches |
| A [portable name](#portable-names) | Any character but the refused ones | Case and normalization | The names inside a tool archive, which its publisher chose |

A plain name is ASCII for two reasons. No tool then needs the tables of the Unicode Standard to compare two names. And a check made on one system holds on every system.

Where each class applies:

| Text | Class | Section |
|---|---|---|
| Every component of the name of a package archive entry, and of each `path` of `sdk.json` `files` | Plain | [The archive](#the-archive) |
| Every component of a prefix of `licences` | Plain | [Licences](#licences) |
| Every component of a path field of `flags.json` | Plain | [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson) |
| Every component of a `path` of a template | Plain | [templates.json](#templatesjson) |
| Every component of a relative `url` and of a `root` in an index | Plain | [The index](#the-index) |
| A tool version and a firmware `tag`, which name cache folders | Plain | [The index](#the-index), [Firmware pins](#firmware-pins) |
| Every name that a tool creates under `<cache>` | Plain | [The cache folder](#the-cache-folder) |
| Every component of a path that the manifest writes, and of a file that a source pattern matches | Plain | [Names in a project](#names-in-a-project) |
| Every component of the name of a tool archive entry, and of a link target in it | Portable | [Tool archives](#tool-archives) |

#### Plain names

A plain name is a [portable name](#portable-names) in which every character is one of these 66:

| Characters |
|---|
| `A` to `Z` |
| `a` to `z` |
| `0` to `9` |
| `.`, `_`, `-` and `+` |

So a plain name holds no space, no `/`, no `~`, no `@` and nothing outside ASCII. It keeps the other rows of a portable name: it does not end with a dot, and its stem is no device name. `lib`, `crt0.S`, `LicenseRef-FatFs.txt`, `.gitignore` and `1.0+git` are plain names. `my file.c`, `café.c`, `aux.c` and `a.` are not.

A plain path is one or more plain names joined by `/`. It has no empty component, and it does not start or end with `/`.

The four marks are the ones the names of the suite use: the dot of a file ending, `_` and `-` inside a name, and `+` in a version and in a licence identifier. Every file of the `pipos` layout and of the `holotape-c` template has a plain path. So have the sources and the icon of the two projects built so far, the template's and Culvert's.

#### Portable names

A portable name is a text that no file system of Linux, macOS and Windows reads as more than a name. The rule applies on every system, also where the running system would accept the text.

A portable name is a text that passes every row:

| Rule | Detail |
|---|---|
| Length | At least one character |
| Characters | None of `<`, `>`, `:`, `"`, `/`, `\`, `\|`, `?` and `*`. No control character: none from U+0000 to U+001F and none from U+007F to U+009F. |
| Its end | It does not end with a dot or a space. So `.` and `..` are no portable names. |
| Device names | Its stem is not a device name of the table below. The stem is the part before the first dot, with the spaces at its end dropped. The stem is compared without case, by [Names that differ only in case](#names-that-differ-only-in-case). |

| Device names |
|---|
| `CON`, `PRN`, `AUX`, `NUL` |
| `COM0` to `COM9`, and `COM` followed by `¹`, `²` or `³`, U+00B9, U+00B2 and U+00B3 |
| `LPT0` to `LPT9`, and `LPT` followed by `¹`, `²` or `³` |

So `nul`, `Nul.txt`, `aux.c`, `COM1.tar.gz` and `con .h` are refused, and `null`, `console.c` and `com10` pass. The list is the one Microsoft gives for file names.

A portable name may hold any other character. So two portable names can still name one file where a file system folds case or normalization. Only a tool archive holds such names, and [Tool archives](#tool-archives) says what a tool does then.

State: the checker holds both classes as written, with the whole list of device names. RobCo-Studio has no plain name rule yet. Its portable name check knows `CON`, `PRN`, `AUX`, `NUL`, `COM1` to `COM9` and `LPT1` to `LPT9`, and not `COM0`, `LPT0` or the names that end in `¹`, `²` or `³`.

#### Names that differ only in case

Two names differ only in case when they are not the same bytes, and become the same bytes once every letter from `A` to `Z` is replaced by its lower case letter. No other character changes. The comparison uses no locale, no normalization and no table of the Unicode Standard. So `README` and `Readme` differ only in case.

Where a Studio spec compares a name "in any case", "without case" or "in lower case", it uses the same mapping: two texts are equal when they become the same bytes.

Only plain names are compared in pairs. They hold no letter but `A` to `Z` and `a` to `z`, so the comparison finds every pair that a file system could fold into one.

In an archive and in `files` the rule covers every component of every path:

| Case | Example | Result |
|---|---|---|
| Two files | `lib/Crt0.S` and `lib/crt0.S` | Refused |
| Two folders above files | `Lib/a.h` and `lib/b.h` | Refused: a file system that folds case puts both files into one folder |
| A file and a folder | `docs` and `Docs/API.md` | Refused |
| One folder spelled the same way twice | `lib/a.h` and `lib/b.h` | Fine |

The reason for the rule: the default file systems of macOS and Windows fold case, so one of the two files would replace the other in the cache.

The same four rows hold wherever a Studio spec says that no two paths differ only in case: the entries of an archive, `files` of `sdk.json`, the paths of one template, the entries of a `templates` package, and the source list of a project. A folder counts whether or not the list holds an entry for it: every path stands for itself and for each folder above it. So a template whose `id` is `licenses` is refused beside the `LICENSES` folder of its package.

State: the checker holds all four rows, and folds `A` to `Z` as written, in every component of every path. RobCo-Studio holds the four rows with another fold: it compares the full Unicode lower case and upper case forms, not `A` to `Z` alone.

#### Names in a project

A package, a template and an index land on disks that their builder never saw, so the builder must give them names that are safe on every file system at once. A person's files already sit on that person's disk. No file system holds two names that it takes for one, so two files of a project cannot collide where they are. A project still has a name rule, for another reason: the names that a build reads decide the bytes of the tape.

| Name | Rule | Reason |
|---|---|---|
| A path that the manifest writes, and a file that a source pattern matches | Every component is a plain name, spelled as its folder holds it. [Syntax](./STUDIO_PROJECT.md#syntax) has the rules and their codes. | A pattern sorts its matches by byte value, and that order is the link order, which decides the bytes of the tape. Only an ASCII name has the same bytes on every system. |
| Two paths of the source list | They do not differ only in case, in any component: `Src/a.c` and `src/b.c` are refused like `src/Draw.c` and `src/draw.c` | A file system that folds case cannot hold both files, and it cannot hold the two folders apart either |
| `project.name` | The form of [Name rules](./STUDIO_PROJECT.md#name-rules). Every such name is a plain name. | It is the 8.3 stem of the tape on a card |
| A scenario name and a golden name | The forms of [Scenario files](./STUDIO_CLI.md#scenario-files). Every such name is a plain name, and its file is spelled as its folder holds it. | A test that runs on one system runs on every system |
| A name that a template substitutes | `@NAME@` becomes `project.name`. The path of a template file is plain, so it holds no `@` and no token. | A new project starts with plain names only |
| The project root and the folders above it | Valid Unicode text, by [The project folder](./STUDIO_CLI.md#the-project-folder). No rule on characters. | No name of them reaches the tape |
| Every other file of the project, such as a header, a note or an asset | No rule. The tool never names one. | The compiler opens a header by the text of its `#include` line |

Spelled as its folder holds it means that the name equals, byte for byte, the name that a listing of the folder gives. The tool compares the two itself. It does not go by whether the file opens, since a file system that folds case opens `Draw.c` for `draw.c`.

When a project moves to another system, the names of the first five rows keep their bytes, so the manifest, the source order and the tape stay the same. The files of the last row are the person's care: a header that a source includes in another case than its folder holds compiles where the file system folds case and fails where it does not, and the compiler says so.

### Limits

A tool that installs reads compressed and downloaded data, so every read has a bound that comes from a checked value. A tool stops reading one byte past a bound and refuses the item.

| What | Limit | Over the limit |
|---|---|---|
| A downloaded archive | The `size` of its index entry | `package: hash` or `tool: hash`, by [Hashes](#hashes) |
| `sdk.json` | 4 MiB, 4,194,304 bytes | `package: manifest` |
| `flags.json` and `boot.json` | 4 MiB each | `package: manifest` |
| A file of a package | The `size` of its `files` entry | `package: hash` |
| The files of a `templates` package | The limits of [Limits of a templates package](#limits-of-a-templates-package) | `package: manifest` at an install, `templates: manifest` in `robco new` |
| A tool archive | The limits of [Tool archives](#tool-archives) | `tool: archive` |
| The pixel data of a golden image of a template, once inflated | The bytes that 640 by 480 pixels ask for, at most 922,500, by [The size of a golden image](./STUDIO_CLI.md#the-size-of-a-golden-image) | `package: manifest` at an install, `templates: manifest` in `robco new`, for a tool that has `robco test` |

Format 1 sets no limit on the number of entries of a package archive, and none on the size of a listed file but the size its entry states. The limits bind a tool. The builder and the checker keep the same numbers, so no published package fails on one.

A size that a file states for its own content is never a bound. A reader reserves nothing by such a size before a rule of this spec has checked it. Each such size, and the rule that bounds it:

| A size that a file states | Read by | Bounded by |
|---|---|---|
| The size of a zip entry of a package, compressed or not | A tool that installs, the checker | The row of the table above for that file. A reader stops one byte past that bound, whatever the entry states. |
| The size of an entry of a tool archive, zip or tar | A tool that installs | The bytes written, the count of entries and the 1 MiB of a link target or a record, by [Tool archives](#tool-archives) |
| The width and the height of a golden image, and the length of each of its chunks | `robco test`, the check of a template, the checker | 640 by 480 and the bytes of the file, by [The size of a golden image](./STUDIO_CLI.md#the-size-of-a-golden-image). A reader checks both before it inflates anything. |
| The width and the height of a capture that QEMU wrote | `robco test` | The same section: the header is checked before any pixel is read |
| The width and the height of a PBM icon | A tool that builds, the check of a template, the checker | 32 by 32, by [Icon decoding](./IMAGE_FORMAT.md#icon-decoding). The result is always 128 bytes. |
| `file_size` and `mem_size` of the header of a tape | A tool that seals | [Seal steps](./IMAGE_FORMAT.md#seal-steps) 5 and 12: `file_size` equals the length of the image the tool holds, and `load_addr + mem_size` stays inside the slot. A tool reserves nothing by either field. |

State: the checker holds every limit of the first table. At an install RobCo-Studio holds every row but the last, and it reads no `flags.json` or `boot.json` there. A build reads `sdk.json` and `flags.json` of the installed package with no limit of its own. RobCo-Studio has no `robco test` and reads no golden image. The checker refuses a golden image of another size before it inflates anything.

### The cache folder

`<cache>` is the system's standard per-user cache folder plus `robco`:

| System | `<cache>` |
|---|---|
| Linux | `$XDG_CACHE_HOME/robco`. When `XDG_CACHE_HOME` is unset, empty or not an absolute path: `$HOME/.cache/robco`. |
| macOS | `$HOME/Library/Caches/robco` |
| Windows | `%LOCALAPPDATA%\robco` |

The environment variable `ROBCO_CACHE` overrides the table on every system. Its value is used as `<cache>` itself, with no `robco` added. A value that is set but empty counts as unset. A value that is not an absolute path fails with `cache: path`. Every command of the table of [Commands](./STUDIO_CLI.md#commands) needs the cache, and makes this check right after the check of its command line, before it reads any file. [robco --version](./STUDIO_CLI.md#robco---version) is not in that table: it needs no cache and makes no such check. The tool creates `<cache>` and its subfolders when it first needs them.

Two more cases fail with `cache: path`, at the same place:

| Case | Why |
|---|---|
| `ROBCO_CACHE` is not set, and the variable of the table for the running system is unset, empty or not an absolute path: `HOME` on Linux and macOS, `LOCALAPPDATA` on Windows | The tool has no folder to use, and it never guesses one |
| The path of `<cache>` is not valid Unicode text: bytes that are not UTF-8 on Linux and macOS, an unpaired surrogate on Windows | A build passes the package and toolchain folders to the compiler as text, in the [path maps](#path-maps) too, and they must spell the folder as the compiler sees it |

State: every command of the table of commands checks that `<cache>` is an absolute path, and fails with `cache: path` when the variable of the system is missing. No command checks there that the path is valid Unicode text. `robco build` checks it later, before it reads the project.

| Folder | Content |
|---|---|
| `<cache>/packages/<name>/<version>/` | An installed package |
| `<cache>/tools/<name>/<version>/<host>/` | An installed tool: what the folder `root` of its archive holds, so `bin/` is right under it, such as `<cache>/tools/gcc/15.2.1-1.1/linux-x64/bin/`. See [Tool archives](#tool-archives). |
| `<cache>/firmware/<tag>/` | The firmware files of one [firmware pin](#firmware-pins) |
| `<cache>/tmp/` | The temporary folders of installs that run now. Each install makes one folder of its own there and removes it when it ends. |

A person may delete `<cache>` at any time, or the folder of one package or one tool. The next command that needs a file downloads it again and checks it as [Hashes](#hashes) says. A person may delete what `<cache>/tmp/` holds when no command runs.

No command removes a package or a tool from the cache in version 1. Where an error says that a folder of the cache must go, the detail names the folder, and a person deletes it.

Every name that a tool creates under `<cache>` is one [plain name](#plain-names). A folder that something else put there may have any name, and it is no item, by the table below. The names a tool creates are plain: a package name and a host name by their forms, a package version by its form, and a tool version and a firmware tag by the forms of [The index](#the-index) and [Firmware pins](#firmware-pins). A package name, a host name and a package version hold no upper case letter. So of these names only two tool versions, or two firmware tags, can differ only in case. [Reading the index](#reading-the-index) refuses an index that lists two such versions of one tool, and a tool never trusts a folder for its name alone: it compares the record, by [What the cache records](#what-the-cache-records). A tool checks a name again right before it joins it to `<cache>`. A name that fails there is refused in the `install` step, with `package: archive` or `tool: archive`, and nothing is created.

What counts as an installed item:

| Folder | Is it an item |
|---|---|
| `<cache>/packages/<name>/<version>/` with `<name>` a package name, `<version>` in the form `X.Y.Z` of `sdk.json`, and a valid record | Yes |
| `<cache>/tools/<name>/<version>/<host>/` with `<name>` `gcc` or `qemu`, the version and the host in their forms, and a valid record | Yes |
| A folder under `packages/` or `tools/` whose name is not in the form above, such as `packages/templates/1.0`, `packages/templates/old` or a name that is not UTF-8 | No. Every command passes it over: `robco sdk list` does not list it, and `robco new` does not take it for a version. No command removes it. |
| A folder in the right place with no record, or with a record in another form | No. See [What the cache records](#what-the-cache-records). |

#### What the cache records

A lock pins the hash of an archive, and the cache keeps the extracted files, not the archive. So each install records which archive a folder came from.

| Rule | Detail |
|---|---|
| The file | `.robco-archive`, right under the package folder or the tool folder |
| Its content | The SHA-256 of the archive the folder was extracted from: 64 lower case hex digits and one line feed, 65 bytes |
| When it is written | By the install, into the temporary folder, before the folder moves into the cache. So one rename brings the files and the record. |
| What it is not | A file of the package. `files` of `sdk.json` does not list it, and no check of `files` counts it. |
| An archive that holds an entry of that name in that place | Refused: `package: archive` for a package, `tool: archive` for a tool |

The cache holds an item when its folder is there and holds a `.robco-archive` in that form. A folder without one was not put there by an install that ended. The tool treats the item as missing: the next install of it removes the folder first.

Two tools may install one item at once. The rules that keep the cache whole:

1. An install extracts and checks everything in its own folder under `<cache>/tmp/`, writes the record there last, and moves the folder into place with one rename. So a folder in place either holds every checked file and its record, or it is not an item.
2. When the rename finds a folder in place, another install was first. The tool reads that folder's record and goes on as for an item the cache holds: equal to the expected hash, the item is `present`, and otherwise the hash error of [Hashes](#hashes).
3. A tool that finds a folder without a valid record renames it into its own temporary folder and judges it there. A folder that now has a valid record goes back. Only a folder the tool holds and found unfinished is removed.

A command that finds an item in the cache does not download it. It compares the record with the hash it would have downloaded, as [Hashes](#hashes) says. So two projects whose locks pin two archives of one version cannot both build from one cache, and the tool says so instead of building with the wrong one.

```mermaid
flowchart LR
    I["Index"] --> D["Download the archive"]
    D --> H1{"Archive SHA-256<br/>matches the index?"}
    H1 -- No --> X["Delete it, fail"]
    H1 -- Yes --> Z["Check the entries<br/>extract to a temporary folder"]
    Z --> S["Read sdk.json<br/>check its formats"]
    S --> H2{"Every file's SHA-256<br/>matches sdk.json?"}
    H2 -- No --> X
    H2 -- Yes --> M["Write .robco-archive<br/>move the folder into the cache"]
```

## sdk.json

`sdk.json` is a JSON object, UTF-8, at the archive root. It holds at most 4 MiB, by [Limits](#limits).

| Field | Type | Required | Meaning |
|---|---|---|---|
| `format` | integer | Yes | `1` for this spec |
| `name` | string | Yes | The package name: 1 to 32 characters from `a` to `z`, `0` to `9` and `-`, starting with a letter. Equals the name in the file name and in the index. |
| `version` | string | Yes | `X.Y.Z`, decimal, each part from 0 to 65535 with no leading zero: `1.3.0`, never `1.03.0`. Equals the version in the file name and in the index. |
| `abi` | string | For `pipos` | The ABI the package implements, `MAJOR.MINOR`, each part from 0 to 65535 with no leading zero. Equals the first two parts of `version`. See [Which package carries which field](#which-package-carries-which-field). |
| `built_from` | array of objects | Yes | One per repository that went into the package. At least one entry, and no `repo` twice. |
| `formats` | object | Yes | The format versions the package uses. See below. |
| `requires` | array of objects | No | Other packages this one needs. Empty by default. No `name` twice, and never the package's own name: a package cannot require itself. |
| `tools` | array of objects | For `pipos` | The compiler and the emulator that go with this package. See [Tools a package names](#tools-a-package-names). |
| `firmware` | object | For `pipos` | The firmware pins. See [Firmware pins](#firmware-pins). |
| `licences` | array of objects | Yes | The licence of each part. At least one entry. See [Licences](#licences). |
| `files` | array of objects | Yes | Every file in the archive but `sdk.json` |

`built_from` entries:

| Field | Type | Meaning |
|---|---|---|
| `repo` | string | The repository name, such as `Pip-OS`: 1 to 64 characters from `A` to `Z`, `a` to `z`, `0` to `9`, `.`, `_` and `-` |
| `commit` | string | The full 40-digit commit, lower case hex |

`formats` holds one integer per format, each from 1. A package names every format it carries and no other.

| Key | Format | Defined in |
|---|---|---|
| `rimg` | The `rimg` header version, `hdr_version` | [IMAGE_FORMAT.md](./IMAGE_FORMAT.md) |
| `flags` | `flags.json` `format` | This spec |
| `boot` | `boot.json` `format` | [TESTING.md](./TESTING.md#bootjson) |
| `runner` | The runner ROM's contract: `RUNNER.CFG` and its marker lines | [The runner ROM](#the-runner-rom) |
| `templates` | `templates.json` `format` | [templates.json](#templatesjson) |
| `project` | The `format` of the manifests a package holds | [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#format-version) |
| `scenario` | Scenario file `format` of the scenarios a package holds | [STUDIO_CLI.md](./STUDIO_CLI.md#scenario-files) |

A `pipos` package carries exactly `rimg`, `flags`, `boot` and `runner`. A `templates` package carries exactly `templates`, `project` and `scenario`.

| Case | In `sdk.json` | In an index entry |
|---|---|---|
| A name of its kind is missing | `package: manifest` | `index: entry` |
| A name the tool knows, which the kind does not carry, such as `rimg` in `templates` | `package: manifest` | No error when the index is read. The install then fails where `sdk.json` is read. |
| A name the tool does not know | `package: format`, by [Reading sdk.json](#reading-sdkjson) | No error. The entry fails rule 4 of [Version and ABI rules](#version-and-abi-rules) and is passed over. This is how a later package adds a format. |
| A value that is not an integer from 1 | `package: format` | `index: entry` |

The builder writes exactly the names of the kind, and the checker refuses any other list.

`requires` entries:

| Field | Type | Meaning |
|---|---|---|
| `name` | string | A package name |
| `abi` | string | The lowest ABI of that package, `MAJOR.MINOR`. It fits by the rules of [Version and ABI rules](#version-and-abi-rules). |

`files` entries:

| Field | Type | Meaning |
|---|---|---|
| `path` | string | The entry name in the archive: a [plain path](#plain-names). Never `sdk.json`, in any case. |
| `size` | integer | The size in bytes, from 0. A file may be empty. |
| `sha256` | string | 64 lower case hex digits |

`files` is sorted by `path` in byte order, and the order is required. A reader checks that each `path` is greater than the one before it, compared byte by byte. A list out of order, or one path twice, fails with `package: manifest` and names the path. The order makes two builds of one package write the same `sdk.json`, and lets a reader find a path that comes twice in one pass. No other array of `sdk.json` has a required order but `tools`. No two paths of `files` differ only in case, in any component, by [Names that differ only in case](#names-that-differ-only-in-case). Either case fails with `package: manifest`.

### JSON forms

These rules hold for `sdk.json`, `flags.json`, `templates.json`, the index, and the `boot.json` of a package.

| Rule | Detail |
|---|---|
| An integer | A JSON number written with digits only: no sign, no fraction and no exponent. So `1.0` and `1e0` are no integers. Its value is from 0 to 18,446,744,073,709,551,615, which is 2^64 - 1. A larger number breaks the form of its field. |
| A string | Text that has a UTF-8 form. A string with an unpaired surrogate, such as `"\ud800"`, makes the file invalid, like bytes that are not UTF-8. |
| A key that comes twice in one object | A tool takes the last one, as the common JSON parsers read it. The builder must write none. The checker refuses one, in each of the five files. |
| A boolean | `true` or `false`. The numbers 0 and 1 are no booleans. |
| Nesting | A JSON file of a package nests objects and arrays at most 32 levels deep, and the top value is level 1. The builder must not write a deeper file. The checker and a tool that installs refuse a deeper file as a file that is not JSON: `package: manifest`, and `templates: manifest` for `templates.json` in `robco new`. They count the depth on the text before they parse it, so no parser reads a deep file. |

### Which package carries which field

| Field | `pipos` | `templates` | Any other package |
|---|---|---|---|
| `abi` | Required | Must be absent | Optional |
| `tools` | Required | Must be absent | Must be absent |
| `firmware` | Required | Must be absent | Optional |
| `formats` | Exactly `rimg`, `flags`, `boot`, `runner` | Exactly `templates`, `project`, `scenario` | Any of the seven names |
| `requires` | Optional | Absent or empty | Optional |
| `built_from` | One entry for `Pip-OS` and one for `RobCo-Core` | Exactly one entry, for `RobCo-Reel` | One or more |
| `licences` | The list of [Licences of pipos](#licences-of-pipos) | `MIT` in every entry | By [Licences](#licences) |

A required field that is absent, and a field that is present where it must be absent, fail with `package: manifest` and name the field. So does a value that breaks its row. A tool that installs holds every row but two: which repositories `built_from` of a `pipos` package names, and which licences a `pipos` package lists. Those two bind the builder, and the checker holds them, since a tool cannot know what went into a kernel.

The `built_from` row, part by part:

| Part | `pipos` | `templates` | Who holds it |
|---|---|---|---|
| How many entries | Exactly two | Exactly one | The builder, the checker, a tool that installs |
| Which repositories | `Pip-OS` and `RobCo-Core`, one entry each | `RobCo-Reel` | For `pipos`: the builder and the checker. For `templates`: a tool that installs too. |
| The order of the entries | Any. No party holds an order, and no reader gives one a meaning. | One entry | |

So a tool installs a `pipos` package whose two entries name other repositories, and the checker refuses it. A tool refuses a `pipos` package with one entry or with three.

A tool never works out an ABI from a version. Where `abi` is required and absent, the package is refused: in `sdk.json` with `package: manifest`, in an index entry with `index: entry`. Where `abi` is present in a `pipos` package, it must equal the first two parts of `version`, as text: `1.3` for `1.3.0`. Another value fails with the same two codes. A package without `abi` fits no project and no `requires` entry, by [Version and ABI rules](#version-and-abi-rules).

One place has no `abi` field to read: `robco.lock`, which holds a name, a version and a hash. There the ABI of a locked `pipos` package is the first two parts of its version, which this rule makes equal to its `abi`. [A stale lock](./STUDIO_PROJECT.md#a-stale-lock) uses it.

### Reading sdk.json

- An archive with no `sdk.json` at its root fails with `package: archive`, by [The archive](#the-archive).
- An `sdk.json` that is not UTF-8, is not JSON, or whose top value is not an object fails with `package: manifest`. The same code covers `flags.json` and `boot.json`: `package: manifest` means that a file of the package was read and is not valid, and the detail names the file. A file that could not be fetched or opened never gets this code.
- A missing `format`, one that is not a positive integer, and one larger than the tool knows fail with `package: format`. For a larger one the message asks for a newer tool.
- A value of `formats` that is not an integer from 1 fails with `package: format`.
- A format in `formats` that the tool does not know, by its name or by its value, fails with `package: format` and names the format. Studio links its format code when it is built, so it never guesses. A tool of this spec knows the seven names of the table above, each with the value `1`.
- A field the tool does not know is ignored. A new field that changes how a package must be read raises `format`.
- A required field that is missing or has the wrong type, and a value outside the form its table gives, fail with `package: manifest`.
- The checks come in this order: the file parses, `format`, `formats`, then each field in the order of the table of [sdk.json](#sdkjson), then [what must equal the index entry](#what-must-equal-the-index-entry), then the hashes of [Hashes](#hashes). [Order of checks](./STUDIO_CLI.md#order-of-checks) has the same steps for every file a tool reads.

### What must equal the index entry

An index entry says what a package is before anyone downloads it, and the resolver decides on that alone. So the package must be what its entry says. When an install has read `sdk.json`, it compares these fields with the index entry it fetched the archive for:

| Field | Equal means |
|---|---|
| `name`, `version` | The same text, byte for byte |
| `abi` | The same text, or absent in both |
| `requires` | The same entries in the same order. An absent `requires` equals an empty array. |
| `tools` | The same entries in the same order, or absent in both |
| `formats` | The same names, each with the same value. The order of names does not count. |

A field that differs fails the install with `package: manifest` and names the field. The package does not enter the cache. A package that is already in the cache was checked when it was installed, and a later command checks the hash of the archive it came from, by [What the cache records](#what-the-cache-records). So this comparison runs at an install only.

### Layout of pipos

A `pipos` package holds exactly these files. The third column says where each comes from at the commits in `built_from`.

| Path | Content | From |
|---|---|---|
| `sdk.json` | The manifest | The package job |
| `LICENSES/LicenseRef-FatFs.txt` | The licence text of FatFs | RobCo-Core `third_party/fatfs/LICENSE.txt`, byte for byte |
| `LICENSES/LicenseRef-Fixedsys-Excelsior.txt` | The terms of the console font | RobCo-Core `third_party/fixedsys-excelsior/PROVENANCE`, byte for byte |
| `LICENSES/MIT.txt` | The MIT licence text with the copyright line of the suite | Pip-OS `LICENSE`. RobCo-Core's `LICENSE` holds the same bytes. |
| `boot.json` | The QEMU arguments per board | RobCo-Core `make boot-json`. See [boot.json](./TESTING.md#bootjson). |
| `boot/PIPOS.CFG` | The default Pip-OS config | Pip-OS `boot/PIPOS.CFG` |
| `boot/PIPOS.IMG` | The release kernel | Pip-OS `build/pipos.img` |
| `boot/RUNNER.ROM` | The runner ROM: it launches the project's tape and prints its exit status. See [The runner ROM](#the-runner-rom). | Pip-OS `sdk/examples/runner/`, built |
| `boot/config.txt` | The default `config.txt` | Pip-OS `boot/config.txt` |
| `boot/fwstub.bin` | The QEMU firmware stub. It makes the firmware entry of [State at entry](./BOOT_PROTOCOL.md#state-at-entry) in place of the firmware. | RobCo-Core `tests/fwstub/`, built |
| `boot/pipos.elf` | The kernel's ELF, for a debugger | Pip-OS `build/pipos.elf` |
| `docs/API.md` | The system call reference | Pip-OS `docs/API.md` |
| `flags.json` | Compile and link flags. See [flags.json](#flagsjson). | The package job, from `sdk/pipos-app.mk` |
| `include/pipos/*.h` | The ten SDK headers listed below | Pip-OS `sdk/include/pipos/` |
| `lib/crt0.S` | The startup code, as source. See [Startup code](#startup-code). | Pip-OS `sdk/crt0.S` |
| `lib/holotape.ld` | Links at `0x00800000` | Pip-OS `sdk/holotape.ld` |
| `lib/libpip.a` | Syscall wrappers and the small libc. See [Building libpip.a](#building-libpipa). | Pip-OS `sdk/lib/*.c` and the RobCo-Core sources that `pipos-app.mk` names, built |
| `lib/rom.ld` | Links at `0x00400000` | Pip-OS `sdk/rom.ld` |

The headers are the whole of `sdk/include/pipos/`, byte for byte:

| Header | Holds |
|---|---|
| `pip.h` | Includes the nine others. A tape or a ROM includes `<pipos/pip.h>` and nothing else of the SDK. |
| `abi.h` | Call numbers, error codes, limits and the structs of [PIPOS_ABI.md](./PIPOS_ABI.md) |
| `crc32.h` | `pip_crc32()` |
| `crt0.h` | `pip_main()` and the registers at entry, which are those of a launch in [State at entry](./BOOT_PROTOCOL.md#state-at-entry) |
| `heap.h` | The heap allocator |
| `ini.h` | The INI parser, `pip_ini_get()` and its codes |
| `printf.h` | `pip_printf()` and `pip_snprintf()` |
| `selftest.h` | The self-check markers of a test ROM |
| `string.h` | `memcpy()`, `strlen()` and the other string functions |
| `syscall.h` | One `pip_<name>()` wrapper per call |

"Exactly" binds the builder, and the checker holds it. A tool that installs holds less, so a later package of format 1 can add a file and an older tool still installs it. The layout says what a tool may rely on, not all that a package may ever hold.

| Case | The builder and the checker | A tool that installs |
|---|---|---|
| A file of the first table, or a header of the second, that the archive lacks or that `files` does not list | Refused | `package: manifest`, with the path. This check comes before the check for unlisted entries, so a layout file that the archive holds and `files` leaves out gets this code. |
| An entry of the archive that `files` does not list, outside the two tables | Refused | `package: archive`, by [The archive](#the-archive) |
| A path that `files` lists and the archive lacks, outside the two tables | Refused | `package: hash`, by [Hashes](#hashes) |
| One more header in `include/pipos/`, listed in `files` | Allowed. A later package may add a header. | Installed |
| Any other file beyond the two tables, listed in `files` | Refused | Installed like every listed file. A tool does not refuse a file it does not know. |
| A file named `include/pipos/pipos.h` | Refused. No file of that name exists. | Installed like every listed file |

A tool that installs reads two files of a `pipos` package by the rules of the command that later uses them, before the package enters the cache:

| File | Read by | Used by | A failure at the install |
|---|---|---|---|
| `flags.json` | [Reading flags.json](#reading-flagsjson) | `robco build`, at every build | `package: manifest`, `package: format` |
| `boot.json` | The reader rules of [boot.json](./TESTING.md#bootjson) and the closed forms of [What a tool accepts in boot.json](./TESTING.md#what-a-tool-accepts-in-bootjson), as step 1 of [Starting QEMU](./STUDIO_CLI.md#starting-qemu) applies them | `robco run` and `robco test`, before QEMU starts | `package: manifest`, `package: format` |

So an install keeps no `pipos` package whose `flags.json` a build refuses, and none whose `boot.json` a run refuses. A board that a person asks for and the file does not list is `run: board`, and no fault of the package.

Both files cross the same boundary: their strings become the program and the arguments of a process on the person's machine. What a tool that installs holds in `boot.json`:

| In `boot.json` | A tool that installs |
|---|---|
| A board, a `machine`, a `qemu` program or a mode outside the table of names | `package: manifest`, with the field |
| A string of `common`, of `sd` or of a mode that matches no row of the argument table, or a placeholder outside the place its form gives it | `package: manifest`, with the field and the string |
| A key it does not know in the top object or in a board entry | Ignored. Nothing of it reaches a command line. |
| A `format` it does not know | `package: format` |

The two tables are those of [What a tool accepts in boot.json](./TESTING.md#what-a-tool-accepts-in-bootjson). An install starts no QEMU. It holds the forms so that a refused package never enters the cache, and a run holds them again, since the cache is a folder that a person can change.

State: at an install, RobCo-Studio asks that the package lists `boot.json` and `flags.json`, and reads neither. It reads `flags.json` at every build, by the lists its build uses. No command reads `boot.json` yet.

What Pip-OS's package job does for the layout:

1. `make sdk-package` writes `pipos-<version>.zip` with the files of the first table, each from the source the table names, and an `sdk.json` that lists every one of them.
2. The copy of `sdk/include/pipos/` takes every header of the folder, so a header added later ships without a change to the job.

What it must still add: the two `LICENSES/LicenseRef-` files, and the `licences` list of [Licences of pipos](#licences-of-pipos). Today it writes `LICENSES/MIT.txt` alone and one `MIT` entry.

### Tools a package names

`tools` in the `sdk.json` of `pipos` names the two tools a project must use with this package, at one exact version each. The tool that resolves takes those versions. It never takes the newest version the index lists.

`tools` holds exactly two entries, `gcc` first, then `qemu`:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `name` | string | Yes | `gcc` or `qemu` |
| `version` | string | Yes | The version, spelled as the index spells it: the full xPack release for `gcc`, such as `15.2.1-1.1`, and the QEMU version for `qemu`, such as `10.1.2` |

| Entry | What the version says |
|---|---|
| `gcc` | The compiler that built `lib/libpip.a`, and the compiler that every project build against this package runs |
| `qemu` | The emulator that the package's kernel, firmware stub and `boot.json` were tested with |

The reason: the sealed tape is equal across build paths only when the project's objects and `libpip.a` come from the same compiler release. [K2](https://github.com/RobCo-Industries/RobCo-Studio/blob/main/docs/spikes/K2.md) built Culvert with another release of the compiler and got another tape. If the tool took the newest `gcc` of the index, adding a compiler to the index would change the tapes of every project at its next `robco update`, and no package would say which compiler its `libpip.a` came from. `boot.json` and the kernel depend on the emulator in the same way, since the [canary suite](./TESTING.md#canary-suite) proves one QEMU version at a time.

Rules for the tool:

| Case | What the tool does |
|---|---|
| Resolving | For the `pipos` package it picked, it takes each tool at the `version` the package names. The index entry of the package carries the same `tools`, so resolving needs no download. |
| Comparing versions | As strings, byte for byte. Tool versions have no order. |
| The index has no tool with that name and version | Fails with `sdk: no tool` and names the tool and the version |
| That tool has no archive for the running host | Fails with `index: host`, for `gcc` and for `qemu`, whatever the command installs |
| `tools` of an installed `sdk.json` differs from `tools` of its index entry | Fails the install with `package: manifest`, by [What must equal the index entry](#what-must-equal-the-index-entry) |
| `tools` is absent in a `pipos` package, has another length, another order or another name | Fails with `package: manifest` |
| A package other than `pipos` carries `tools` | Fails with `package: manifest` |

Left out on purpose: a second package that names tools, and a range of versions. One package names both tools, at one version each.

Rules for Pip-OS, which builds the package:

1. Its package job downloads the `linux-x64` archive of the `gcc` release from the publisher and checks it against a SHA-256 pinned in the Pip-OS repository.
2. It builds `lib/libpip.a` with that compiler and with no other.
3. It fails when `arm-none-eabi-gcc -dumpfullversion` does not print the part of `version` before the first `-`, such as `15.2.1` for `15.2.1-1.1`.
4. It writes the two versions into `tools`.

### Building libpip.a

Pip-OS builds `lib/libpip.a` with `ar rcsD`. The `D` flag writes 0 for every date, user and group id and a fixed mode, so two builds of one package from one commit give the same archive. Without it `ar` stores the build time and the archive hash differs on every build. `pipos-app.mk` runs `ar rcsD`. [K2](https://github.com/RobCo-Industries/RobCo-Studio/blob/main/docs/spikes/K2.md) measured this.

## flags.json

`flags.json` holds the compile and link flags of a project build. Pip-OS writes it from `pipos-app.mk` when it builds the package, so the flags have one source. It holds at most 4 MiB, by [Limits](#limits).

| Field | Type | Required | Meaning |
|---|---|---|---|
| `format` | integer | Yes | `1` for this spec |
| `cflags` | array of strings | Yes | Flags for each C compile, in order |
| `include_dirs` | array of strings | Yes | Folders for `-I`, relative to the package root |
| `ldflags` | array of strings | Yes | Flags for the link, in order |
| `linker_scripts` | object | Yes | Kind to script path, relative to the package root: `holotape`, `rom` |
| `crt0` | string | Yes | The startup code source, relative to the package root: `lib/crt0.S` |
| `crt0_defines` | object | Yes | Kind and subtype to an array of macro definitions for the startup code. Keys: `holotape-game`, `holotape-utility`, `rom`. Each string is `NAME=VALUE`, passed as `-D` and the string. |
| `libs` | array of strings | Yes | Archive paths relative to the package root, in link order |
| `system_libs` | array of strings | Yes | Flags for the compiler's own libraries, last on the link line, such as `-lgcc` |
| `abi_define` | string | Yes | The macro that carries the project's ABI. See [PIPOS_ABI.md](./PIPOS_ABI.md#calls-newer-than-the-target-abi). |

No flag in `cflags` or `ldflags` holds a path. Paths live in the fields made for them, so a tool joins them to the package folder on any system. `flags.json` holds no path map either: the tool adds the maps itself, as [Path maps](#path-maps) says. [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson) gives the closed form of every value.

### Build order

A tool runs these steps in order, with `gcc` the `arm-none-eabi-gcc` of the locked tool archive, `PKG` the installed package folder and `<maps>` the flags of [Path maps](#path-maps). Each command is an argument list passed to the program with no shell, so a quote inside an argument reaches `gcc` as it is.

1. Compile the startup code:
   `gcc <cflags> -D<abi_define>=<abi> -D<crt0_defines>... -I<PKG/include_dirs>... <maps> -c <PKG/crt0> -o <crt0 object>`.
   `<crt0_defines>` is the array of the project's kind and subtype, such as `holotape-game`, one `-D` argument per string, in array order.
2. For each source, in the order of the source list of [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#source-order):
   `gcc <cflags> -D<abi_define>=<abi> -I<PKG/include_dirs>... <maps> -c <source> -o <object>`.
3. `gcc <ldflags> -T <PKG/linker script> <crt0 object> <objects> <PKG/libs>... <system_libs> -o build/NAME.elf`, with `<objects>` in the order of the source list.
4. `arm-none-eabi-objcopy -O binary build/NAME.elf <raw>`
5. Seal `<raw>` into `build/NAME.HTP`.

`<abi>` is `0x` and 8 lower case hex digits: `(MAJOR << 16) | MINOR` of `target.abi`, such as `0x00010003` for `1.3`. Steps 1 and 2 pass the same value. The object paths are the tool's choice, under `build/`.

### Startup code

The package ships the startup code as source, `lib/crt0.S`, and every project build compiles it at step 1 of [Build order](#build-order). So the header's `abi_version` holds the project's target ABI, not the package's.

| Rule | Detail |
|---|---|
| The file | `lib/crt0.S` is Pip-OS's `sdk/crt0.S` at the commit in `built_from`, byte for byte |
| The ABI | `crt0.S` writes `PIPOS_ABI_TARGET` into `abi_version`. The build passes it as `-DPIPOS_ABI_TARGET=<abi>`, through `abi_define`. |
| Magic and subtype | From `crt0_defines`: `PIP_IMG_MAGIC="ROBCO78"` and `PIP_IMG_SUBTYPE=0` for `holotape-game`, `PIP_IMG_MAGIC="ROBCO78"` and `PIP_IMG_SUBTYPE=1` for `holotape-utility`, `PIP_IMG_MAGIC="ROM1"` and `PIP_IMG_SUBTYPE=0` for `rom` |
| An older target | A project with `abi = "1.3"` built against `pipos` 1.4.0 gets `abi_version = 0x00010003`. The loader checks only the major, so the tape loads on every 1.x kernel. |
| No define | Without `PIPOS_ABI_TARGET`, `abi.h` defines it to `PIP_ABI_VERSION`, the ABI of the headers. `pipos-app.mk` builds this way when its `ABI` variable is not set. See [The target ABI in pipos-app.mk](./PIPOS_ABI.md#the-target-abi-in-pipos-appmk). |

Seal never changes `abi_version`, as [Seal steps](./IMAGE_FORMAT.md#seal-steps) says. Only the compile of `crt0.S` sets it.

What Pip-OS's `sdk/crt0.S` and `abi.h` do for this rule:

1. `abi.h` defines `PIPOS_ABI_TARGET` to `PIP_ABI_VERSION` when it is not defined, and stops with `#error` when it is larger than `PIP_ABI_VERSION`. These are the rules of [Calls newer than the target ABI](./PIPOS_ABI.md#calls-newer-than-the-target-abi).
2. `crt0.S` writes `.word PIPOS_ABI_TARGET` in place of `.word PIP_ABI_VERSION`.

### Path maps

No path of the machine that builds may reach a build output, so every root that appears on a compile line gets a map to a fixed name. The tool adds three `-ffile-prefix-map` flags to every compile, steps 1 and 2 of [Build order](#build-order), and to no other step:

1. `-ffile-prefix-map=<project root>=.`
2. `-ffile-prefix-map=<toolchain root>=toolchain`
3. `-ffile-prefix-map=<package root>=sdk`

`<project root>` is the absolute path of the folder that holds the manifest. `<toolchain root>` is the absolute path of the folder that holds the gcc archive's `bin/`. `<package root>` is `PKG`, the installed package folder under `<cache>`. On Windows the tool passes each map twice, first with `\` and then with `/` as the separator, so six flags in all.

Without the maps, the person's folder path, the toolchain path and the cache path, which holds the user name, land in the debug info of `build/NAME.elf`. The maps keep them out. They do not change the tape, which holds no debug info. [K2](https://github.com/RobCo-Industries/RobCo-Studio/blob/main/docs/spikes/K2.md) measured the first two maps. The third follows from the same rule and is not measured yet. Two checks will measure it: the agreement check that compares tapes across systems and build paths, and a check that searches the ELF for the project root, the toolchain root and the cache root.

### What must be equal

Only the sealed tape, `build/NAME.HTP`, must be byte-equal across host systems and project folders, for the same manifest, lock and sources. Objects, `build/NAME.elf` and the map files may differ. [K2](https://github.com/RobCo-Industries/RobCo-Studio/blob/main/docs/spikes/K2.md) found the tape equal on Linux, macOS and Windows and through two build paths with no extra flag. The Windows ELF differs in its debug sections through the `libgcc.a` of xPack's Windows archive, and no compile flag cures that. So the tool adds no `-fno-ident`, and a test of a build compares tapes only.

The environment of the compiler is part of what makes this hold. GCC acts on variables such as `CPATH`, `LIBRARY_PATH` and `SOURCE_DATE_EPOCH` by itself, so a setting of one person could change the tape or pull a header of the host into it. A tool that builds must start `gcc` and `objcopy` with the closed environment of [The environment of a program the tool starts](./STUDIO_CLI.md#the-environment-of-a-program-the-tool-starts), which passes no variable of the person on. The same manifest, lock and sources then meet the same compiler on every machine. K2 measured the tape before this rule. So it shows that the tape was equal on its machines, and not that a variable cannot change it.

### What a tool accepts in flags.json

`flags.json` crosses a boundary: a package comes from an index, and its flags become arguments of programs that run on the person's machine. A flag such as `-fplugin=`, `-B`, `-specs=`, `-Wl,-T` or `-Wl,-Map=` makes the compiler or the linker read, write or run a file that the package chose. A list of refused flags would always miss one. So every value has a closed form, and a tool refuses anything else.

A flag of `cflags`, `ldflags` or `system_libs` must match one shape of this table, as a whole. The letters of a shape are ASCII.

| Shape | The whole flag is | Allowed in |
|---|---|---|
| Machine | `-m`, then one of `a` to `z` and `0` to `9`, then any number of `a` to `z`, `0` to `9`, `=`, `+`, `.`, `_` and `-` | `cflags`, `ldflags` |
| Feature | `-f`, then one name of the feature list below | `cflags`, `ldflags` |
| Standard | `-std=`, then one or more of `a` to `z`, `0` to `9`, `+` and `:` | `cflags`, `ldflags` |
| Optimisation | One of `-O`, `-O0`, `-O1`, `-O2`, `-O3`, `-Os`, `-Og`, `-Oz` and `-Ofast` | `cflags`, `ldflags` |
| Debug | `-g` or `-ggdb`, alone or with one digit from `0` to `3`. Or `-gdwarf-` with one digit from `2` to `5`. | `cflags`, `ldflags` |
| Warning | `-W`, then one of `a` to `z` and `0` to `9`, then any number of `a` to `z`, `0` to `9`, `=`, `+` and `-`. Or one of `-w`, `-pedantic` and `-pedantic-errors`. No comma, so `-Wl,`, `-Wa,` and `-Wp,` are no warnings. | `cflags`, `ldflags` |
| Word | One of `-nostdlib`, `-nostartfiles`, `-nodefaultlibs`, `-nostdinc`, `-nolibc` and `-static` | `cflags`, `ldflags` |
| Define | `-D`, then a C name. Then nothing, or `=` and any number of `A` to `Z`, `a` to `z`, `0` to `9`, `_`, `.`, `+` and `-`. | `cflags`, `ldflags` |
| Undefine | `-U`, then a C name | `cflags`, `ldflags` |
| Linker | `-Wl,`, then one or more linker words of the list below, joined by `,` | `ldflags` only |
| Library | `-l`, then one of `a` to `z` and `0` to `9`, then any number of `a` to `z`, `0` to `9`, `_`, `+` and `-`, such as `-lgcc` | `system_libs` only. No other shape is allowed there. |

A C name is one of `A` to `Z`, `a` to `z` and `_`, then any number of `A` to `Z`, `a` to `z`, `0` to `9` and `_`.

The feature list. What follows `-f` is exactly one of these names:

| Group | Names |
|---|---|
| Environment | `freestanding`, `builtin`, `no-builtin` |
| Sections and data | `function-sections`, `data-sections`, `common`, `no-common`, `merge-constants`, `no-merge-constants`, `zero-initialized-in-bss`, `no-zero-initialized-in-bss`, `toplevel-reorder`, `no-toplevel-reorder`, `ident`, `no-ident` |
| Code generation | `omit-frame-pointer`, `no-omit-frame-pointer`, `short-enums`, `no-short-enums`, `strict-aliasing`, `no-strict-aliasing`, `wrapv`, `signed-char`, `unsigned-char`, `inline`, `no-inline`, `inline-functions`, `no-inline-functions`, `delete-null-pointer-checks`, `no-delete-null-pointer-checks`, `no-tree-loop-distribute-patterns` |
| Unwinding | `exceptions`, `no-exceptions`, `unwind-tables`, `no-unwind-tables`, `asynchronous-unwind-tables`, `no-asynchronous-unwind-tables` |
| Stack protector | `stack-protector`, `stack-protector-strong`, `stack-protector-all`, `no-stack-protector` |
| Position | `pic`, `PIC`, `no-pic`, `pie`, `PIE`, `no-pie` |
| Visibility | `visibility=hidden`, `visibility=default` |

The list is closed because GCC has hundreds of `-f` options and several read or write a file, such as `-fopt-info=FILE` and `-fplugin=FILE`.

The linker words:

| Word |
|---|
| `--gc-sections` |
| `--no-warn-rwx-segments` |

The list is closed because GNU ld takes the value of an option such as `--output` or `--script` from the next word, so an open form would let `-Wl,--output,NAME` write a file.

The other fields:

| Field | Form |
|---|---|
| `include_dirs`, each string | A package path, as below |
| `linker_scripts`, each value | A package path. A tool looks up the key `holotape` for a holotape project. Format 1 defines the keys `holotape` and `rom`. |
| `crt0` | A package path |
| `crt0_defines`, each string of each array | A C name, `=`, then a value. A value is any number of `A` to `Z`, `a` to `z`, `0` to `9`, `_`, `.`, `+` and `-`. Or it is `"`, any number of those characters and spaces, and `"`. A tool looks up the key of the project's kind and subtype: `holotape-game` or `holotape-utility`. Format 1 also defines `rom`. |
| `libs`, each string | A package path |
| `abi_define` | A C name |

A package path is a [plain path](#plain-names) in which no component starts with `-`. So no path reads as an option. A tool joins it to the installed package folder and checks, component by component, that the result lies inside that folder.

The keys of the two objects:

| Object | Format 1 defines | A tool requires |
|---|---|---|
| The object `linker_scripts` | `holotape`, `rom` | `holotape` |
| The object `crt0_defines` | `holotape-game`, `holotape-utility`, `rom` | `holotape-game`, `holotape-utility` |

| Party | Rule for the keys |
|---|---|
| The builder | Writes exactly the keys of the second column, each once |
| The checker | Refuses an object that lacks a key of the second column, and one that holds any other key |
| A tool that installs, and a tool that builds | Requires every key of the third column: all three, whatever the kind and the subtype of the project. An install knows no project, and a build makes the same check, so a package that an install keeps is one that every build accepts. A build of a game also fails when `holotape-utility` is missing. |
| A tool, for any other key | It does not refuse the key and never looks it up. It still checks the value under it, by the row of its object in the table above. So an older tool installs a later package of format 1 that adds a key. |

A tool requires no `rom` key: a format 1 tool builds no ROM.

What a tool does:

| Rule | Detail |
|---|---|
| Every value is checked | Also the values under a key of `linker_scripts` or `crt0_defines` that the tool does not look up |
| A key a tool requires and the object lacks | `package: manifest`, with the key, such as `crt0_defines.holotape-game` |
| A value outside its form | `package: manifest`, with the field and the value. The tool starts no program. |
| When a tool that installs checks | Before a `pipos` package enters the cache, with the rest of its checks. A package with a refused `flags.json` is never installed. |
| When a tool that builds checks | At every build, before the first command. The cache is a folder that a person can change. |
| The builder and the checker | Pip-OS writes only values in these forms, and the checker refuses a `pipos` package whose `flags.json` breaks one |
| File names on a command line | A tool passes a relative file name whose first character is `-` or `@` as `./` and the name. The compiler reads the first as an option and the second as a file of more arguments. |
| Programs | A tool starts `arm-none-eabi-gcc` and `arm-none-eabi-objcopy` from `bin/` of the locked `gcc` tool folder, each by its full path. No file of a package, an index or a project names a program, and a tool looks none up on the search path of the host. |
| The environment | A tool reads no environment variable for a flag, a program or a path of a build, but those of [The cache folder](#the-cache-folder). It sets no environment variable of a program from a file it read: a package, an index or a project file. A program of a build inherits no variable of the person either. A tool builds the environment of `gcc` and of `objcopy` from nothing, as the closed table of the system in [The environment of a program the tool starts](./STUDIO_CLI.md#the-environment-of-a-program-the-tool-starts). |

A change to a list of this section is a change to this spec. A package whose `flags.json` needs a flag outside these lists carries a higher `flags` value in `formats`. A tool that does not know it then passes the package over when it resolves, by rule 4 of [Version and ABI rules](#version-and-abi-rules), and does not fail at the build.

Every flag that Pip-OS writes today passes: the `cflags` and `ldflags` of the [example](#examples), which are those of `pipos-app.mk`.

State: RobCo-Studio checks `flags.json` at every build, and not at an install. It requires the two keys the project looks up: `holotape` and the `crt0_defines` key of its subtype. So a build of a game does not fail when `holotape-utility` is missing. The checker reads `flags.json` by the same lists and holds the keys of format 1.

### Reading flags.json

| Order | Check | Error |
|---|---|---|
| 1 | The file is a regular file of the installed package, at most 4 MiB. A tool does not read it through a link. | `package: manifest` |
| 2 | It is UTF-8 JSON with an object at the top | `package: manifest` |
| 3 | `format` is present, is a positive integer, and is one the tool knows | `package: format`. For a larger one the message asks for a newer tool. |
| 4 | Each field in the order of the table of [flags.json](#flagsjson): it is present, then its type is right, then every value in it has the form of [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson) | `package: manifest`, with the field |
| 5 | The keys a tool requires are there, by the table of keys in [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson): `linker_scripts.holotape`, `crt0_defines.holotape-game` and `crt0_defines.holotape-utility`. The check does not depend on the project, so an install and a build make the same one. | `package: manifest`, with the key |
| 6 | Each package path stays inside the package folder, component by component | `package: manifest` |

An unknown field is ignored, so nothing of it reaches a command. A tool reports the first failure. A tool that installs makes checks 1 to 5. A tool that builds makes all six, at every build.

## The runner ROM

The runner ROM is the ROM that `robco run` and `robco test` boot. It launches one tape, prints how the tape ended and exits. It draws nothing, shows no menu and reads no key. With it, a tape project runs without Deitrix.

State today: Pip-OS builds it from `sdk/examples/runner/` with its SDK and ships it in the `pipos` package.

| Property | Value |
|---|---|
| Path in the package | `boot/RUNNER.ROM` |
| Path on a card | `/PIPBOY/ROM1.ROM` |
| Image | A sealed `ROM1` image, subtype 0, with the header `name` `RUNNER`. It is built with `pipos-app.mk` with no `ABI` variable, so it carries the ABI of the package. |
| Version of this contract | `runner` in `formats` of `sdk.json`, `1` for this spec. It covers `RUNNER.CFG` and the marker lines. |

### What the kernel gives a ROM

These are facts of the kernel as it is, and the runner is shaped by them. None is a request.

The kernel enters a ROM and a holotape by a launch, which returns, and not by a handoff: see [Firmware entry, handoff and launch](./BOOT_PROTOCOL.md#firmware-entry-handoff-and-launch). The launch column of [State at entry](./BOOT_PROTOCOL.md#state-at-entry) gives what such an image finds, and the rows of this table that name the mode, the registers or the stack follow it. Every kernel marker that this table names is a row of [Events](./BOOT_PROTOCOL.md#events). [Whose line a marker is](./BOOT_PROTOCOL.md#whose-line-a-marker-is) gives their order around a launch.

| Fact | Consequence |
|---|---|
| The kernel loads one ROM, `/PIPBOY/ROM1.ROM`. It has no setting for another path. | The tool copies `boot/RUNNER.ROM` to the card under that name. |
| A ROM gets no argument. `args` in its startup block is empty. | The runner reads the tape's name from a file on the card, with `file_open` and `file_read`. |
| A ROM runs in USR mode and prints only through `log`. It cannot read the values of a `boot` marker. | The runner prints no `boot` marker, like every image that a launch entered. |
| `holo_launch` returns the tape's exit status or a negative code, as [Launching](./PIPOS_ABI.md#launching) says. | The runner prints that value and needs nothing else. |
| The launch of the ROM returns. After the ROM exits, the kernel prints `ev=rom_exit` and `ev=ready rom=1` and stays in its main loop. It does not power off. | QEMU keeps running. The tool ends the run. |
| The kernel sets no time limit on a tape that keeps making calls. The [hang rule](./PIPOS_ABI.md#hang-recovery) ends a tape that makes no call for `hang_ms`: the kernel prints `ev=holo_kill reason=hang` and `holo_launch` returns `-PIP_ETIMEDOUT`, -42. With `hang_ms = 0` the rule is off. | For a tape the hang rule ended, the runner prints `result=error rc=-42`. A tape that keeps making calls, or any tape with the rule off, holds the machine, and the tool's time limit ends the run. |
| While a tape runs, the kernel reads the script channel only inside `sleep_ms`, the input calls, `file_read` and `holo_enumerate`. | A key sent to a tape that makes none of those calls is not answered. |
| The kernel prints `ev=holo_start name=<file>` when a tape starts and `ev=holo_error code=<code> name=<file>` when a load fails. It prints nothing for a name that it does not find. | A tool reads the runner's lines, not these. |
| `log` writes its text to the PL011 as it is, with no prefix. A line feed, a tab and every printable ASCII byte pass, `@` included, and any other byte prints as `?`. A ROM and a holotape print through the same call. This is `sys_log()` in Pip-OS's `kernel/sys_system.c`, with `pipos_log_char()` in `kernel/sysabi.c`. | A holotape can start a fresh line and print any text on it, a line in the form of any marker included. The text of a line on the PL011 never proves who printed it. |
| The kernel prints its own markers on the same PL011. | A holotape can print a line in the form of a kernel marker too. |
| A holotape may open every file of the boot card outside `/PIPBOY/SAVE`, as [Files](./PIPOS_ABI.md#files) says, and may read the ROM slot, as [Sandbox](./PIPOS_ABI.md#sandbox) says. | A secret in `RUNNER.CFG`, or in a static object of the runner, is no secret. |
| A holotape has no access to the ROM's heap and stack. It starts with the registers the kernel sets, `r0`, `sp` and `lr`, and every other register 0. | A value that the runner keeps in automatic variables only stays unknown to the tape. |
| No call reads back what was printed on the PL011, and the kernel keeps no copy of it. | A holotape cannot read a line the runner printed. |
| No call writes the mini UART. Only the kernel prints there: `ready` once, and the answers of the script channel. | An answer on the script channel is the kernel's. |
| While a holotape runs, the ROM waits inside `holo_launch` and runs no code. | The runner prints nothing while a tape runs. |
| When a holotape ends, the kernel prints one line that ends in a line feed before `holo_launch` returns: `ev=holo_exit`, `ev=holo_kill` or `ev=error code=umode`. This is the rule `Return` of [Whose line a marker is](./BOOT_PROTOCOL.md#whose-line-a-marker-is). | The runner's `done` line starts at the start of a line, whatever the tape left unfinished. |
| `rand` returns a value from 0 to 2^31 - 1 from the hardware generator, or `-PIP_EIO`. | The runner can make a number that nobody can predict. |

### RUNNER.CFG

The runner reads `/PIPBOY/RUNNER.CFG`: 1 to 255 bytes of INI text.

| Section | Key | Required | Value |
|---|---|---|---|
| `run` | `tape` | Yes | The file name of the tape, such as `PIPES.HTP`: a name `holo_launch` accepts, with no folder. 1 to 12 bytes, each from `0x21` to `0x7E`. |

The runner reads this one key and passes an empty argument string to the tape. Left out on purpose: an argument string, a list of tapes and a tape on the slot card.

#### What the tool writes

The tool writes the file as exactly these two lines, with `NAME` the `project.name`:

```
[run]
tape = NAME.HTP
```

Byte for byte: `[run]`, one line feed, `tape`, one space, `=`, one space, `NAME`, `.HTP`, one line feed. No carriage return, no byte order mark, no comment, no blank line and no other space. A name has 1 to 8 bytes, so the file has 19 to 26 bytes. The tool writes no other form.

#### What the runner accepts

The runner parses the file with `pip_ini_get()`. The call exists: `include/pipos/ini.h` declares it and `libpip.a` holds it. It is RobCo-Core's `ini_get()` under the SDK's prefix, with the same limits and the same codes, so the runner links nothing but the SDK and no SDK change is needed.

```c
int pip_ini_get(const char *text, size_t len, const char *section, const char *key,
                char *out, size_t out_size);
```

The runner calls `pip_ini_get(buf, n, "run", "tape", name, 13)`, with `n` the bytes read. The call accepts more than the two lines the tool writes. This is the whole grammar, so a card written by hand behaves the same on every runner:

| Part | Rule |
|---|---|
| The file | 1 to 255 bytes. A byte order mark is not skipped: its bytes make the first line a syntax error. |
| A line | It ends at a line feed. One carriage return right before the line feed is dropped. The last line may lack its line feed, and one carriage return at its end is dropped too. |
| The longest line | 255 bytes without its line end. No file of 255 bytes holds a longer one, so the limit of the file is the one that counts. |
| Bytes | A byte below `0x20` other than a tab, or the byte `0x7F`, anywhere in a line, is refused. That covers a NUL and a carriage return that is not before a line feed. Bytes from `0x80` up pass in a comment and in a value. |
| Blanks | A blank is a space or a tab. Blanks at the start of a line are skipped. |
| An empty line | Skipped. So is a line that holds only blanks. |
| A comment | A line whose first byte after its blanks is `#` or `;`. Skipped to its end. |
| A section line | `[`, blanks, the name, blanks, `]`, then only blanks and an optional comment. The name has 1 to 31 bytes from `A` to `Z`, `a` to `z`, `0` to `9`, `_`, `.` and `-`. Blanks between those bytes are part of the name. |
| A key line | The key, blanks, `=`, blanks, the value. The key has 1 to 31 bytes from the same set, with no blank. |
| A plain value | It runs to the end of the line, or to a `#` or `;` that starts the value or follows a blank. Blanks at its end are dropped. It may be empty. At most 127 bytes. |
| A quoted value | It starts with `"` and ends at the next `"` that no backslash escapes. Inside, `\"` is a quote, `\\` a backslash and `\n` a line feed. Any other byte after a backslash is refused. After the closing quote come only blanks and an optional comment. At most 127 bytes after the escapes. |
| Any other line | Refused |
| Names | Compared byte for byte. `[Run]` and `Tape` are other names. |
| A key before any section | It belongs to the section with the empty name, never to `run` |
| `tape` twice in `run` | The last one counts. A second `[run]` line continues the section. |
| Other sections and keys | Parsed and ignored. The whole file must parse, so an error in a line the runner does not need still fails. |
| The value of `tape` | 1 to 12 bytes, each from `0x21` to `0x7E`. Twelve is the longest 8.3 name: 8 bytes, a dot and 3 bytes. |

Each way the file can be wrong, and the line the runner then prints. [Runner markers](#runner-markers) defines the line. The parser reports the first bad line of the file, so a bad line comes before a missing key.

| The file | The runner prints `@RC stage=runner ev=done result=config` and |
|---|---|
| Does not exist | `rc=-2 why=open`. -2 is `-PIP_ENOENT`. |
| Cannot be opened for another reason, such as a card error | `rc=<rc> why=open`, with the value `file_open` returned, such as `-5` |
| Cannot be read | `rc=<rc> why=read`, with the negative value `file_read` returned |
| Has 0 bytes, or more than 255 | `rc=0 why=size` |
| Holds a control byte | `rc=-4 why=parse`. -4 is `PIP_INI_ERR_CHAR`. |
| Holds a line that is no section, key, comment or empty line, a section line or a quoted value that breaks its rule, or a key line with no `=` | `rc=-2 why=parse`. -2 is `PIP_INI_ERR_SYNTAX`. |
| Holds a section name or a key above 31 bytes, or a value above 127 | `rc=-3 why=parse`. -3 is `PIP_INI_ERR_TOO_LONG`. |
| Parses and has no key `tape` in a section `run` | `rc=-5 why=parse`. -5 is `PIP_INI_ERR_NOT_FOUND`. |
| Parses and the last `tape` of `run` has more than 12 bytes | `rc=-6 why=parse`. -6 is `PIP_INI_ERR_SPACE`. |
| Parses and the value is empty, or holds a byte outside `0x21` to `0x7E`, such as a space | `rc=0 why=name` |

### What the runner does

The runner is `pip_main()` of one C file. It runs these steps once, in order, and stops at the first that fails:

| Step | Action | On failure it prints `ev=done` with |
|---|---|---|
| 1 | `file_open("/PIPBOY/RUNNER.CFG")` | `result=config why=open`, `rc` the value returned |
| 2 | `file_read` into a buffer of 256 bytes until it returns 0 or the buffer is full, then `file_close`, also after a read that failed. The value `file_close` returns is not checked. | `result=config why=read`, `rc` the negative value returned |
| 3 | The file holds 1 to 255 bytes | `result=config why=size rc=0` |
| 4 | `pip_ini_get(buf, n, "run", "tape", name, 13)`, as [What the runner accepts](#what-the-runner-accepts) says | `result=config why=parse`, `rc` the negative value returned |
| 5 | The value has 1 to 12 bytes, each from `0x21` to `0x7E` | `result=config why=name rc=0` |
| 6 | `rand`, twice. The key is the first value, then the second, each as 8 lower case hex digits. See [The key of a run](#the-key-of-a-run). | `result=config why=rand`, `rc` the negative value of the first call that failed |
| 7 | Print `ev=run` with the value and the key | |
| 8 | `holo_launch(value, "")` | |
| 9 | Print `ev=done` with the result of step 8 and the key | |
| 10 | Return 0 from `pip_main()` when the result is `exit`, else 1 | |

The runner prints each marker with one `pip_printf()` call, as one line that ends in a line feed. It prints nothing else. It never draws and never reads an event. A failure of steps 1 to 6 returns 1 from `pip_main()` after its `done` line.

### The key of a run

A holotape prints on the same port as the runner, with the same call, and may print any text. So a line `ev=done` proves nothing by its text: a tape could print it and then hang, and a tool would take a run that never ended for one that ended well. The runner therefore marks its lines with a key that no tape can know.

| Rule for the runner | Detail |
|---|---|
| Making the key | Two `rand` calls, at step 6, after the settings are read and before anything else is printed. Each value is from 0 to 2^31 - 1. The key is both values written with `%08x%08x`: 16 lower case hex digits, 62 random bits. The first and the ninth digit are from `0` to `7`. |
| Printing it | Once in the `run` line, before `holo_launch`. Once in the `done` line, after `holo_launch` returned. Nowhere else. |
| Keeping it | In automatic variables of `pip_main()` only, so it lives in registers and on the ROM's stack. No static object, no global and no file ever holds it or a text that contains it. `pip_printf()` formats on the caller's stack and fits this rule. |
| A new key per boot | The runner never reads the key from the card and never takes it from the tool. |

Why a tape cannot print a `done` line with the key:

| A tape cannot | Because |
|---|---|
| Print before the `run` line | The runner prints it before `holo_launch`. Until then only the kernel and the runner have printed, and neither prints text that a project supplies, but the tape's file name in `tape=`. |
| Read the key from memory | The key is on the ROM's stack and in registers. A holotape has no access to the ROM's heap and stack, and the kernel clears the registers before it starts the tape. The ROM slot, which a tape may read, holds no copy. |
| Read the key from the card | The key is never on the card. |
| Read the key from the serial port | No call reads back what was printed. |
| Guess the key | A guess is right once in 2^62. |
| Make the runner print | The runner waits inside `holo_launch` while a tape runs. |

So a `done` line with the key of the `run` line was printed by the runner, after `holo_launch` returned. It proves two things at once: the tape has ended, and `rc` is the value `holo_launch` returned.

The key gives no secrecy to anything else, and it is no protection of the device. It only tells the runner's lines from a tape's.

### Runner markers

The lines follow the marker format of [Serial markers](./BOOT_PROTOCOL.md#serial-markers), with the stage name `runner`. The keys come in the order shown, with one space between them.

| Line | When |
|---|---|
| `@RC stage=runner ev=run tape=<file> key=<key>` | Right before `holo_launch`. At most once per boot. |
| `@RC stage=runner ev=done result=<result> rc=<rc> key=<key>` | After `holo_launch` returned. `<rc>` is the value it returned, as a signed decimal number, printed with `%d`. `<key>` is the key of the `run` line. |
| `@RC stage=runner ev=done result=config rc=<rc> why=<why>` | The runner could not start the tape, and `holo_launch` was not called. This line has no key and comes with no `run` line. |

A runner that reaches its end prints exactly one `done` line, and it is the last line the runner prints. `<file>` is the value of `tape` in `RUNNER.CFG`, 1 to 12 bytes from `0x21` to `0x7E`. `<key>` is 16 lower case hex digits, as [The key of a run](#the-key-of-a-run) says. `<result>` is a name of the table below. `<rc>` is an optional `-` and 1 to 10 decimal digits. `<why>` is `open`, `read`, `size`, `parse`, `name` or `rand`. Each line ends with one line feed, has one space between its parts, and holds no other byte.

| `result` | `holo_launch` returned | Meaning |
|---|---|---|
| `exit` | 0 to 255 | The tape ran and ended. `rc` is its exit status. |
| `fault` | `-PIP_EFAULT`, -14 | The kernel killed the tape after a fault. The kernel printed `ev=holo_kill` first. |
| `missing` | `-PIP_ENOENT`, -2 | No such tape on the card |
| `bad` | `-PIP_ENOEXEC`, -40 | The file failed a validation step, or it is no program: a data item or an item of an unknown kind |
| `io` | `-PIP_EIO`, -5 | A read of the card failed |
| `eject` | `-PIP_ENODEV`, -41 | The slot card was pulled while its tape ran |
| `mode` | `-PIP_ECANCELED`, -43 | A new position of the mode selector ended the tape. The kernel printed `ev=holo_kill reason=mode` first. See [The mode selector and holotapes](./PIPOS_ABI.md#the-mode-selector-and-holotapes). |
| `error` | Any other negative value | Such as `-PIP_EINVAL`, -22, for a name the kernel refuses, or `-PIP_ETIMEDOUT`, -42, when the [hang rule](./PIPOS_ABI.md#hang-recovery) ended the tape. The kernel then printed `ev=holo_kill reason=hang` first. |
| `config` | Not called | See the steps above. `why` is `open`, `read`, `size`, `parse`, `name` or `rand`. |

A run of a tape that returns 3:

```
@RC stage=pipos ev=jump entry=0x00400000
@RC stage=runner ev=run tape=PIPES.HTP key=3f2a9c0b5d417e86
@RC stage=pipos ev=holo_start name=PIPES.HTP
tape: ready
@RC stage=pipos ev=holo_exit status=3
@RC stage=runner ev=done result=exit rc=3 key=3f2a9c0b5d417e86
@RC stage=pipos ev=rom_exit status=0
@RC stage=pipos ev=ready rom=1
```

A run of a tape that prints a `done` line of its own, with a guessed key, and then returns 3. A tool takes the tape's line for text and the runner's line for the end:

```
@RC stage=pipos ev=jump entry=0x00400000
@RC stage=runner ev=run tape=PIPES.HTP key=6c01d4e27a93b5f0
@RC stage=pipos ev=holo_start name=PIPES.HTP
@RC stage=runner ev=done result=exit rc=0 key=0000000000000000
@RC stage=pipos ev=holo_exit status=3
@RC stage=runner ev=done result=exit rc=3 key=6c01d4e27a93b5f0
@RC stage=pipos ev=rom_exit status=0
@RC stage=pipos ev=ready rom=1
```

A card without the tape:

```
@RC stage=runner ev=run tape=PIPES.HTP key=1b7e44a90c35d2f8
@RC stage=runner ev=done result=missing rc=-2 key=1b7e44a90c35d2f8
@RC stage=pipos ev=rom_exit status=1
@RC stage=pipos ev=ready rom=1
```

A card without `RUNNER.CFG`:

```
@RC stage=runner ev=done result=config rc=-2 why=open
@RC stage=pipos ev=rom_exit status=1
@RC stage=pipos ev=ready rom=1
```

The `stage=pipos` lines are the kernel's own and are shown for context. Only the `stage=runner` lines are part of this contract.

### When a run is over

A tool reads the PL011 line by line, as [Serial lines](./STUDIO_CLI.md#serial-lines) says, and sorts each whole line into one of three kinds.

| Kind | How a tool finds it |
|---|---|
| A runner line | The whole line, from its first byte to its last, is one of the three lines of [Runner markers](#runner-markers): the same parts in the same order, one space between them, a value of the right form in each, and nothing before or after. In the `done` line with a key, `<result>` may also be a word the tool does not know: 1 to 16 bytes from `a` to `z`, other than `config`. Such a line is a runner line with an unknown result. A later version of this spec may add a result, and a tool built before it still finds the line. |
| A kernel marker | The line contains the four bytes `@RC `, and it is no runner line. The marker runs from the first of them to the end of the line. A tape may leave a line unfinished, so a kernel marker does not always start its line. The tool splits the marker at spaces into `key=value` pairs, at the first `=` of each, and takes the first pair of each name. A marker whose `stage` is `runner` is no kernel marker, so a line whose marker names `stage=runner` with `ev=panic` is text, wherever its `@RC ` starts. The runner prints no such line, and the kernel never prints under the name `runner`. |
| Text | Every other line |

The table is read from the top. A line in the shape of a runner line is a runner line, and never a kernel marker, though it holds `@RC ` too. The comparison is on bytes: every byte of a runner line is ASCII.

A tool then keeps one value, the key of the run, and follows these rules:

1. The first runner line with `ev=run` gives the key of the run. A later `ev=run` line is text.
2. A runner line with `ev=done` and `key=` is the runner's `done` line only when a `run` line came before it and its key equals the key of the run. Otherwise it is text.
3. A runner line with `ev=done` and `result=config` is the runner's `done` line only when no `run` line came before it. Otherwise it is text.

The first of these lines ends the run:

| Line | The run ended because | A tape can print it |
|---|---|---|
| The runner's `done` line, by rules 2 and 3 | The runner reported. `result` and `rc` say how. | No |
| A kernel marker with `ev=exception` or `ev=panic`, of any stage | The kernel stopped on a fault of its own. No `done` line will come. | Yes |
| A kernel marker with `stage=pipos` and `ev=ready`, before the runner's `done` line | The kernel reached its main loop and the runner did not report: the ROM did not load, with `rom=0`, or the kernel killed it, with `rom=1`. No `done` line will come. | Yes |

A run with none of these lines is not over. The tape still runs, and only the tool's time limit ends it. A tape that makes no call for `hang_ms` is ended by the kernel's hang rule, and the runner's `done` line comes with `result=error rc=-42`. The time limit still ends a run the hang rule does not catch, such as a tape that keeps making calls. After the runner's `done` line the machine idles in the kernel's main loop, with the script channel still answering, until the tool stops QEMU.

#### Who may print a line

This table lists every line a tool reads, who prints it, and what a tool may conclude. The rule behind it: a tool takes good news only from a line that a tape cannot print, and it takes bad news from any line.

| Line | Printed by | A tape can print the same bytes | A tool concludes |
|---|---|---|---|
| The first `ev=run` runner line | The runner | No. No tape has run yet. | The key of the run. Nothing else. |
| A later `ev=run` runner line | A tape | Yes | Nothing. It is text. |
| An `ev=done` runner line with the key of the run | The runner | No. See [The key of a run](#the-key-of-a-run). | The tape has ended, and `rc` is what `holo_launch` returned. This is the only line that can end a run well. |
| An `ev=done` runner line with another key, or before any `run` line | A tape | Yes | Nothing. It is text. |
| An `ev=done result=config` runner line before any `run` line | The runner | No. No tape has run. | The run is over, and it failed: the runner could not start the tape. |
| An `ev=done result=config` runner line after a `run` line | A tape | Yes | Nothing. It is text. |
| A kernel marker with `ev=exception` or `ev=panic` | The kernel | Yes | The run is over, and it failed. Never that a run went well. |
| A kernel marker `stage=pipos ev=ready` before the runner's `done` line | The kernel | Yes | The run is over, and it failed. Never that a run went well. |
| Any other kernel marker, such as `ev=holo_exit` or `ev=rom_exit` | The kernel | Yes | Nothing. A tool reads none of them. |
| A line that holds the text of `--expect` or of an `expect` step | Anyone. The tape, by design. | Yes, and that is the point | That a line held the text. Nothing about how or whether the tape ended. |
| `ok`, `ok dropped` and `err` lines on the mini UART | The kernel | No. No call writes the mini UART. | The answer to a line the tool sent on the script channel |

So a tape that prints a kernel marker can only fail its own run: the tool reports `guest: fault` or `guest: runner` for a machine that had no fault. A tape that prints text in the shape of the runner's lines changes nothing. And a tape cannot make a tool believe that it ended, or that it ended with a given status.

```mermaid
flowchart TB
    B["Kernel boots"] --> L{"ROM1.ROM loads?"}
    L -- No --> R0["ev=ready rom=0"]
    L -- Yes --> C{"RUNNER.CFG usable,<br/>rand works?"}
    C -- No --> CFG["ev=done result=config"]
    C -- Yes --> RUN["ev=run tape=NAME.HTP key=KEY"]
    RUN --> H["holo_launch"]
    H --> RES["ev=done result=... rc=... key=KEY"]
    CFG --> X["ROM exits<br/>ev=rom_exit, ev=ready rom=1"]
    RES --> X
```

### What Pip-OS must add for the runner

1. `sdk/examples/runner/`: `main.c` and a `Makefile` that includes `pipos-app.mk` with `KIND := rom`, `NAME := RUNNER` and `IMAGE := RUNNER.ROM`. The code follows [What the runner does](#what-the-runner-does) and [The key of a run](#the-key-of-a-run), and prints the lines of [Runner markers](#runner-markers), byte for byte.
2. Its package build copies the built image to `boot/RUNNER.ROM` and writes `"runner": 1` into `formats` of `sdk.json`.
3. A target test on every board that boots a card with the runner as `/PIPBOY/ROM1.ROM`: a tape that returns 0, a tape that returns 3, a missing tape, a tape with a bad CRC, a card without `RUNNER.CFG`, and one card for each row of the table of bad files in [What the runner accepts](#what-the-runner-accepts). Each case checks the exact `done` line and that `ev=ready rom=1` follows.
4. A target test of the key: the `run` and `done` lines of one boot carry the same key, two boots give two keys, and a tape that prints a `done` line with a key of its own and then returns 3 is followed by the runner's line with `rc=3` and the key of the `run` line.
5. A build check that the runner's own object file, built from `main.c`, has an empty `.data` and an empty `.bss`, so the key has no static home.

No kernel change is needed.

### What Pip-OS must keep for the runner

The key holds only while these stay true. Each is a fact of Pip-OS today. A change to one of them is a change to this spec first.

| Fact | Where Pip-OS has it |
|---|---|
| A holotape has no access to the ROM's heap and stack | `holo_regions` in `kernel/sys_holo.c`, and [Sandbox](./PIPOS_ABI.md#sandbox) |
| A holotape starts with every register 0 but `r0`, `sp` and `lr` | `pipos_image_run()` in `kernel/rom.c`, on the library's `umode_run()` |
| No call reads back the text of `log`, and the kernel keeps no copy an image can reach | `sys_log()` in `kernel/sys_system.c` |
| No call writes the mini UART | The whole table of calls in `kernel/sys_*.c` |
| The ROM runs no code while a holotape runs | `holo_launch` in `kernel/sys_holo.c` |
| A whole kernel line ends every tape before `holo_launch` returns | `run_tape()` in `kernel/sys_holo.c` |
| `rand` returns the hardware generator's bits, and no fixed sequence | `sys_rand()` in `kernel/sys_system.c` |
| `pip_printf()` keeps its text on the caller's stack | `sdk/lib/printf.c` |

A kernel that prefixed or escaped what a holotape logs would also tell the two apart. It is left out on purpose: the test ROMs and the conformance tape of Pip-OS print `@RC` lines of their own through `log`, and that must keep working.

## Firmware pins

The Pi firmware files are never part of a package. The `pipos` package carries their pins in `sdk.json` `firmware`, with the values of `tools/fetch_firmware.sh` at the RobCo-Core commit the package was built from.

| Field | Type | Meaning |
|---|---|---|
| `repo` | string | Exactly `raspberrypi/firmware` |
| `tag` | string | The release tag, such as `1.20260915`. It names a cache folder, so it has the form of a tool version in [The index](#the-index): a [plain name](#plain-names) of 1 to 64 characters. |
| `commit` | string | The full commit of that tag: 40 lower case hex digits |
| `base_url` | string | The download base, an `https` URL in the form of [The index](#the-index) that does not end with `/`. `<base_url>/<file>` is each file. |
| `files` | array of objects | Exactly three entries, one for each of `bootcode.bin`, `start.elf` and `fixup.dat`, in any order. Each holds `name` and `sha256`, 64 lower case hex digits. |

Every field is required. A value outside its form fails with `package: manifest` and names the field.

State: the checker holds every field of the table to its form. RobCo-Studio holds `repo`, `commit` and `files` to theirs. It reads `tag` and `base_url` as strings and holds neither to a form.

No command of version 1 of [STUDIO_CLI.md](./STUDIO_CLI.md) downloads a firmware file: [the simulator card](./STUDIO_CLI.md#the-simulator-card) holds none, and `robco sdk install` fetches none. A later command that writes a card for a real device downloads each file, checks its SHA-256 and keeps it in `<cache>/firmware/<tag>/`. A mismatch deletes the file and fails with `firmware: hash`. That command checks the SHA-256 of a file that the folder already holds too, before each use. So two tags that a file system takes for one folder never pass a wrong file. The tool never puts a firmware file into a package, an index or a release of its own.

## The templates package

The `templates` package holds the project skeletons that `robco new` writes. RobCo-Reel builds it with `make templates-package`. State today: it holds one template, `holotape-c`, and no package is published yet.

It is a package like any other: the rules of [The archive](#the-archive), [sdk.json](#sdkjson), [Hashes](#hashes) and [What a package must never contain](#what-a-package-must-never-contain) apply, and it installs into `<cache>/packages/templates/<version>/`.

| Property | Value |
|---|---|
| File name | `templates-<version>.zip` |
| `version` | `X.Y.Z`, the RobCo-Reel release it was built from |
| `abi`, `tools`, `firmware` | Absent |
| `requires` | Absent, or an empty array. The builder writes an empty array. |
| `built_from` | Exactly one entry: `RobCo-Reel` and its commit |
| `formats` | Exactly `templates`, `project` and `scenario`, each `1` for this spec |
| `licences` | `MIT` in every entry, and every path of `files` covered by an entry, by [Licences](#licences) |

`project` and `scenario` are the format versions of the manifest and of the scenario files that the templates hold. A tool that does not know one of them refuses the package by the rule of [Reading sdk.json](#reading-sdkjson), so it never writes a project it cannot build.

### Layout of templates

| Path | Content |
|---|---|
| `sdk.json` | The manifest |
| `templates.json` | The list of templates |
| `<id>/` | The files of the template `<id>`, laid out as they go into a new project. One folder per template of `templates.json`. |
| `LICENSES/MIT.txt` | The licence text, RobCo-Reel's `LICENSE` |

The archive holds nothing else. This binds the builder, the checker and a tool alike, because a tool copies what a template folder holds into a person's project:

| Entry | Result |
|---|---|
| A file at the root other than `sdk.json` and `templates.json` | Refused |
| A folder at the root other than `LICENSES` and the folder of a listed template | Refused |
| A file in `LICENSES/` other than `MIT.txt`, or a folder there | Refused |
| A file under `<id>/` that the `files` of that template do not list | Refused |
| A folder entry under `<id>/` that holds no listed file. So a template cannot make an empty folder in a project. | Refused |
| A template of `templates.json` with no folder in the package | Refused |

### templates.json

`templates.json` is a JSON object, UTF-8, at the archive root. Its `format` equals `templates` in `formats` of `sdk.json`.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `format` | integer | Yes | `1` for this spec |
| `templates` | array of objects | Yes | One or more templates, sorted by `id` in byte order, no `id` twice |

A template:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `id` | string | Yes | The name a person gives to `robco new`, and the folder of the template in the archive. 1 to 32 characters from `a` to `z`, `0` to `9` and `-`. It starts with a letter. |
| `title` | string | Yes | A short name for lists. 1 to 64 bytes, each from `0x20` to `0x7E`. |
| `description` | string | Yes | One sentence. 1 to 200 bytes, each from `0x20` to `0x7E`. |
| `kind` | string | Yes | The `project.kind` of the manifest the template writes. Exactly `holotape` in format 1, the one kind a format 1 tool builds. Any other value is refused. |
| `files` | array of objects | Yes | Every file of the template, sorted by `path` in byte order, no path twice. It lists `template.robco`, so it is never empty. |

A file:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `path` | string | Yes | The path of the file inside `<id>/` and inside the new project, by the rules below |
| `substitute` | boolean | Yes | `true`: the tool replaces the tokens of [Tokens](#tokens) in this file. `false`: the tool copies the file byte for byte. |

A `path` of a template follows these rules. Each closes one way for a package to write where a project's own files do not belong:

| Rule | Detail |
|---|---|
| The path rules of a manifest | Rules 1 to 4 of [Syntax](./STUDIO_PROJECT.md#syntax): relative, `/` as the separator, every component a [plain name](#plain-names), no `*` |
| No option | No component starts with `-` |
| Reserved names | Its first component is not `robco.lock` and not `build`, compared in lower case. Only the tool writes those in a project, by [A project folder](./STUDIO_PROJECT.md#a-project-folder). So `Build/x` and `ROBCO.LOCK` are refused too. No path but `template.robco` has a last component that ends in `.robco`, compared in lower case, at any depth. Only the manifest has that extension, by [The manifest's file name](./STUDIO_PROJECT.md#the-manifests-file-name). So `a.robco`, `src/x.Robco` and `src/template.robco` are refused, and a folder `x.robco/` is not. |
| The manifest | The `files` of every template list `template.robco`, spelled so, at the root of the template, with `substitute` set to `true`. `robco new` writes it as `NAME.robco`, the manifest that makes the new folder a project. `robco.toml`, `Template.robco` and `src/template.robco` are no manifest of a template. |
| Case | No two paths of one template differ only in case, in any component, by [Names that differ only in case](#names-that-differ-only-in-case). The folders above a file count: `Src/a.c` and `src/b.c` are refused. |

A path holds no token of [Tokens](#tokens). This is no rule of its own and has no check of its own: `@` is none of the 66 characters of a plain name, so the first row refuses it. A tool and the checker report such a path as a path that is not plain.

#### Limits of a templates package

| What | Limit |
|---|---|
| `sdk.json` | 4 MiB, as for every package |
| `templates.json` | 1 MiB, 1,048,576 bytes |
| One file of a template | 16 MiB, 16,777,216 bytes |
| The files of one template | 4096 |
| The bytes of one template, all its files together | 64 MiB, 67,108,864 bytes |

The limits keep `robco new` from filling a disk from one package. They have no bearing on a real template: `holotape-c` holds five files and under 8 KiB.

#### What the files of a template must hold

`robco new` promises a project that passes the first checks of `robco build`, by [What robco new leaves](./STUDIO_CLI.md#what-robco-new-leaves). So the rules of this section bind the builder of a `templates` package, and a tool and the checker read four kinds of file of a template, and not only its list.

One rule stands behind every row. A rule on the content of a file holds for the bytes that `robco new` writes, for every `NAME` that the [name rules](./STUDIO_PROJECT.md#name-rules) allow, from 1 character to 8. A reader checks each file once, as it stands in the package, before any substitution. So each row is written so that this one reading settles every name: a file whose bytes must not change is no `substitute` file, and a limit counts a token as the longest name.

Which files may be `substitute` files:

| File of a template | `substitute` | Reason |
|---|---|---|
| `template.robco` | `true` | It carries the name |
| The icon that `project.icon` names | `false` | A raw icon is exactly 128 bytes, and a PBM has a fixed count of pixels. A token in such a file would change its length with the name: the check would pass, and the build of a project with a shorter name would refuse the icon. |
| Each golden image that a scenario file names | `false` | A PNG guards its bytes with check values, so a replaced byte breaks the file |
| Every other file, a scenario file and a source included | `true` or `false` | The next table settles a scenario file. No rule reads the content of the others. |

What each file holds:

| File of a template | Rule |
|---|---|
| Every file with `substitute` set to `true` | It holds no token other than `@NAME@`, by [Tokens](#tokens) |
| `template.robco` | Its `substitute` is `true`. It is a manifest by [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#the-manifest), read in the six steps of [Order of checks](./STUDIO_CLI.md#order-of-checks), with the differences of the table of the manifest below. |
| Each `path` of two components, `tests` and a name that ends in `.toml` | The part of the name before `.toml` is a scenario name: 1 to 32 characters from `a` to `z`, `0` to `9`, `_` and `-`. The file is a scenario file by [Scenario files](./STUDIO_CLI.md#scenario-files): its keys and its steps. In a file with `substitute` set to `true`, each `@NAME@` in the text of an `expect` step counts as 8 bytes toward the limit of that text. |
| Each golden image that a `screen` step of such a file names | `tests/golden/<scenario>/<name>.png` is a `path` of the template, byte for byte. Its `substitute` is `false`. The file is a PNG in the format of [Golden images](./STUDIO_CLI.md#golden-images), so it is 640 by 480 pixels, by [The size of a golden image](./STUDIO_CLI.md#the-size-of-a-golden-image). |
| `template.robco` and each scenario file | It uses only the forms that TOML 1.0 and TOML 1.1 share, as [TOML 1.1 and a reader built on a 1.0 parser](./STUDIO_PROJECT.md#toml-11-and-a-reader-built-on-a-10-parser) says of the files of a template |

The third row follows `robco test`, which fails a project with `test: name` for any `.toml` file right under `tests/` whose name is no scenario name. So a template with `tests/Start.toml` is refused. A file under `tests/` in another form is no scenario file: `robco test` never reads it, and it has no rule here. `tests/notes.txt`, `tests/start.TOML` and `tests/lib/a.toml` are such files. A template may hold no scenario file.

How the manifest of a template is read:

| Part | Rule | Reason |
|---|---|---|
| `project.name` | Its value is exactly `@NAME@` | The folder, the manifest and the tape carry one name. `robco new` holds that name to the [name rules](./STUDIO_PROJECT.md#name-rules) before it reads a template. |
| The bytes of that value | The file writes the value with the six bytes `@NAME@`, and not through an escape. The filled readings below are the test. | `robco new` replaces bytes, not values. A name written as `"@NAME@"` reads as `@NAME@` and is never replaced. The new project would carry the name `@NAME@`, which `robco build` refuses. |
| `project.title` | It keeps the form of a title, with each `@NAME@` counted as 8 bytes toward the limit of 64 | 8 is the length of the longest name. A title that fits with it fits with every name. |
| `project.kind` | It equals the `kind` of the template in `templates.json` | The list says what the template builds |
| `target.abi` | Its major is the one the image tools of this repository seal a tape with, or the one of the `holotape-c` template of this spec. The two are one major, except while the examples of the specs still show an older one, as [`[target]`](./STUDIO_PROJECT.md#target) says. | A template builds against a package, and a package has one major |
| Every other key | It is read as it stands. `@` is in the form of no other value, so a token in another value fails. | Nothing but the name and the title changes with the name |
| The icon file | `project.icon`, when present, equals a `path` of the template, byte for byte. Its `substitute` is `false`. The bytes of that file pass the icon rules of [IMAGE_FORMAT.md](./IMAGE_FORMAT.md#seal). | The files of the template stand for the project folder: a new project holds those files and no other |
| The sources | Each pattern of `build.sources`, or the default pattern, matches at least one `path` of the template. Every `path` it matches ends in `.c`. | The same |

The filled readings. After the reading above, a reader takes the bytes of `template.robco` and puts a name in the place of every `@NAME@`, as `robco new` does. It does so twice: with `N`, the shortest name, and with `NNNNNNNN`, the longest. It reads each result as the manifest of a project, by the plain rules of [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#the-manifest) with none of the differences above. Each result must pass steps 2 to 5 of [Order of checks](./STUDIO_CLI.md#order-of-checks), its `project.name` must be the name that was put in, and its icon and its sources must pass the last two rows of the table.

A manifest that passes the three readings holds for every name. A name holds only `A` to `Z`, `0` to `9`, `_` and `-`, so a name in the place of a token ends no string and starts no escape. TOML allows `@` only inside a string and a comment, so the file parses the same way with any name. A name between the two lengths changes nothing but the length of the name and of the title, and both ends passed.

The paths of a template are plain, and no two differ only in case, by the path rules of [templates.json](#templatesjson). So the icon and the sources of a new project pass rules 4 and 6 of [Syntax](./STUDIO_PROJECT.md#syntax) once they pass the rows above.

Who holds each rule:

| Rule | The builder | The checker | A tool that installs, and `robco new` |
|---|---|---|---|
| The tokens of each `substitute` file | Must keep it | Holds it | Holds it |
| `template.robco`: the three readings, its `substitute`, its icon with `substitute` set to `false`, and its sources | Must keep it | Holds it | Holds it |
| The scenario files, and their golden images with `substitute` set to `false` | Must keep it | Holds it | A tool that reads no scenario file does not hold it. A tool that has `robco test` must hold it, at an install and in `robco new`, with the reader that `robco test` uses. |
| Only the forms that TOML 1.0 and TOML 1.1 share | Must keep it | Holds it: it reads these files with a TOML 1.0 parser | Does not hold it. A tool reads with a TOML 1.1 parser, as every reader of a project must, and takes a file that uses a form of TOML 1.1. |

So until a tool has `robco test`, the scenario files of a new project rest on the builder and on the checker, which the builder must run before it publishes, by [The package checker](#the-package-checker). [What robco new leaves](./STUDIO_CLI.md#what-robco-new-leaves) says the same of step 4.

Every file of `holotape-c` passes these rules: its icon and its golden image are no `substitute` files, and its manifest writes the token as six bytes.

State: RobCo-Studio holds the first two rows, at an install and in `robco new`. One function checks the files of a template: it reads every file with its tokens, makes the three readings of `template.robco`, and reads the icon and the sources. An install runs it after the hashes and before the package enters the cache, and `robco new` runs it on the files in the cache. RobCo-Studio has no `robco test` and reads no scenario file, so it does not hold the third row. The checker holds all four rows, with a TOML 1.0 parser. It makes the three readings, so it refuses a name written through an escape, and it refuses an icon or a golden image with `substitute` set to `true`.

#### The one check

One check decides whether a package is a valid `templates` package. It is the whole of [The templates package](#the-templates-package): the property table, the layout, every row of the tables of `templates.json`, the path rules, the limits, and [what the files of a template must hold](#what-the-files-of-a-template-must-hold). Two places run it, and a tool has one implementation of it for both:

| Where | When | A failure is |
|---|---|---|
| A tool that installs | The parts that read no file of a template: before anything is extracted, with the rest of the checks of the archive. What the files of a template must hold, in the rows that a tool holds: for every template, after the hashes of the files, before the package enters the cache. | `package: manifest`, whatever the rule. The package does not enter the cache. |
| `robco new` | On the cached folder, before it writes anything. It reads the files of the one template it writes, and of no other. See [robco new](./STUDIO_CLI.md#robco-new). | The code of the table below |

So a package that an install keeps is a package that `robco new` accepts, for every template of the package and for every `NAME` that passes the name rules. `robco new` then fails only for what lies outside the package: the name, a `TEMPLATE` that the package does not list, the current folder, or a host that refuses. The checker runs every rule on the archive, the rows that a tool does not hold included.

`robco new` reads the folder in the cache and checks all of it before it writes anything:

| Case | Error |
|---|---|
| `sdk.json` breaks a row of the property table, lists a file the folder lacks, or leaves out a file the folder holds | `package: manifest` |
| `templates.json` is missing, is not a regular file, is over its limit, is not UTF-8 JSON, or its top value is not an object | `templates: manifest` |
| `format` is missing, is not a positive integer, or is larger than the tool knows | `templates: format`. For a larger one the message asks for a newer tool. |
| A required field other than `format` is missing or has the wrong type | `templates: manifest` |
| A field this spec does not define, at the top, in a template or in a file | `templates: manifest`, with its name. This file is new, so it starts strict. |
| Two templates with the same `id`, a list that is not sorted, an empty `templates`, or a value outside its form or its limits | `templates: manifest` |
| A `kind` other than `holotape` | `templates: manifest` |
| A `path` that breaks a path rule, a template without `template.robco`, or two paths of one template that differ only in case | `templates: manifest` |
| A listed file that the package does not hold at `<id>/<path>` | `templates: manifest` |
| An entry that the layout does not hold, a link, or anything that is no regular file and no folder | `templates: manifest` |
| A file or a template over a limit | `templates: manifest` |
| A file of the template with `substitute` set to `true` holds a token other than `@NAME@` | `templates: token` |
| The `template.robco`, the icon, a scenario file or a golden image of the template breaks a rule of [What the files of a template must hold](#what-the-files-of-a-template-must-hold), its `substitute` value included | `templates: manifest`, with the file and the rule |

The checks come in this order: `sdk.json` and its property table, `templates.json` by the six steps of [Order of checks](./STUDIO_CLI.md#order-of-checks), the kinds of the entries, the case rule, the layout, the listed files, `files` of `sdk.json` against the folder, and the limits. What the files of a template must hold comes last, template by template in the order of `templates.json`. In one template the order is: the tokens of each file in the order of `files`, then `template.robco` with its first reading, then its two filled readings, each with its icon and its sources, then each scenario file in the order of `files`, with its golden images in the order of its steps.

`robco new` reads each file as a regular file, never through a link, and reads no more than the size it checked. It does not hash the files again and compares no record: the install checked every hash, the cache is the person's own folder, and a build does not hash the package's files again either. [Hashes](#hashes) has the rule.

Which templates a package holds:

| Rule | Binds |
|---|---|
| A package holds one or more templates | Everyone. An empty `templates` is refused. |
| A template whose `id` is `holotape-c` is the one of [The holotape-c template](#the-holotape-c-template): its entry in `templates.json`, and its `template.robco` and `tests/start.toml` byte for byte | The builder and the checker. A tool does not compare a template with this spec. |
| Every `templates` package that RobCo-Reel publishes holds `holotape-c` | RobCo-Reel's build. It is no rule of the format: a tool installs a package without it, and `robco new holotape-c` then fails with `new: template`. A rule of the format would tie every later package to one template. |

### Tokens

A token is `@`, then one or more of `A` to `Z` and `_`, then `@`. Tokens count only in a file with `substitute` set to `true`.

| Token | Replaced by |
|---|---|
| `@NAME@` | The project name given to `robco new`, which follows the [name rules](./STUDIO_PROJECT.md#name-rules) |

The tool replaces every `@NAME@` in the file's bytes and changes nothing else. Any other token in such a file fails `robco new` with `templates: token` and names the file and the token. An install refuses the package for it with `package: manifest`, by [The one check](#the-one-check), so `robco new` meets such a file only in a package that an older tool installed. A file that needs such text as it stands sets `substitute` to `false`.

The tool never changes line ends, on any system. A `path` is plain, so it holds no token. Left out on purpose: a title or a version given on the command line, and files that depend on an answer. One file is renamed: `robco new` writes `template.robco` as `NAME/NAME.robco`. Every other file keeps its path.

### The holotape-c template

The first template is `holotape-c`: a holotape in C that draws one screen, logs one line and ends on a key. Its entry in `templates.json`:

```json
{
  "format": 1,
  "templates": [
    {
      "id": "holotape-c",
      "title": "Holotape in C",
      "description": "A holotape in C that draws one screen and ends when you push the list knob.",
      "kind": "holotape",
      "files": [
        {"path": "icon.pbm", "substitute": false},
        {"path": "src/main.c", "substitute": false},
        {"path": "template.robco", "substitute": true},
        {"path": "tests/golden/start/ready.png", "substitute": false},
        {"path": "tests/start.toml", "substitute": false}
      ]
    }
  ]
}
```

| File | Must hold |
|---|---|
| `template.robco` | The manifest below, byte for byte |
| `icon.pbm` | A 32x32 PBM icon, `P1` or `P4`, of original art |
| `src/main.c` | The tape, by the rules below |
| `tests/start.toml` | The scenario below, byte for byte |
| `tests/golden/start/ready.png` | The golden image of the tape's screen, taken from QEMU, 640 by 480 pixels, by the rules of [Golden images](./STUDIO_CLI.md#golden-images) |

`template.robco`:

```toml
format = 1

[project]
name = "@NAME@"
title = "@NAME@"
version = "0.1.0"
kind = "holotape"
subtype = "utility"
icon = "icon.pbm"

[target]
platform = "pipos"
abi = "1.0"

[build]
backend = "robco"
sources = ["src/*.c"]
```

`tests/start.toml`:

```toml
format = 1

[[step]]
expect = "tape: ready"

[[step]]
screen = "ready"

[[step]]
tap = "dial_push"

[[step]]
exit = 0
```

The tape, `src/main.c`:

1. Its first line is `/* SPDX-License-Identifier: MIT */`. It includes `<pipos/pip.h>` and no other header, and it calls only what ABI 1.0 has. `pip.h` is `include/pipos/pip.h` of the package, as [Layout of pipos](#layout-of-pipos) says. It is the header that Pip-OS's `sdk/examples/tape/main.c` and RobCo-Reel's `samples/hello/main.c` include.
2. It draws one screen and calls `present` once. The screen depends only on the code and on the default colours of `gfx_info`. It shows no clock, no random value, no project name and no animation.
3. After `present` returns, it logs the line `tape: ready` once, with one `pip_printf("tape: ready\n")`.
4. It then waits for events. On a `PIP_EV_BUTTON` event for the button `PIP_BTN_PUSH` with the value `PIP_EV_CLICK` or `PIP_EV_LONG`, a click or a long push of the list knob, it returns 0 from `pip_main()`. It ignores every other event and draws nothing more. Every push gives exactly one of the two, so a push ends the tape however long it lasts, also when a slow host holds a scripted push past the long push time.

Rule 2 makes one golden image right for every project name and every board. Rule 3 gives `robco run --headless --expect "tape: ready"` its line, after the frame is on the screen. Rule 4 lets the scenario send a key and read an exit status.

The golden image is right only on the card of [The simulator card](./STUDIO_CLI.md#the-simulator-card), whose `PIPOS.CFG` sets the colour scheme.

### What RobCo-Reel must add for the templates

State: RobCo-Reel has all four.

1. `templates/holotape-c/` with the five files above.
2. A build of the template through `pipos-app.mk`, for its own tests: a Makefile outside the template folder with `NAME`, `TITLE`, `VERSION := 0.1.0`, `SUBTYPE := utility`, `ICON`, `ABI := 1.0` and `SRCS := src/main.c`, run in the template folder.
3. A target test on every board that boots that tape with the `PIPOS.CFG` of [The simulator card](./STUDIO_CLI.md#the-simulator-card), waits for `tape: ready`, compares the screen with `tests/golden/start/ready.png` pixel for pixel, sends a push with `dial_push` and reads the tape's exit status 0. The ROM that launches the tape is the runner ROM once the Pip-OS pin holds it, and the repository's test launcher until then.
4. `make templates-package`, which writes `templates-<version>.zip` with `sdk.json`, `templates.json`, `holotape-c/` and `LICENSES/`.

## The index

The index is one JSON file that lists every package and tool a tool may install.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `format` | integer | Yes | `1` for this spec |
| `packages` | array of objects | Yes | Every package version |
| `tools` | array of objects | Yes | Every tool version |

`packages` entries:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `name` | string | Yes | The package name |
| `version` | string | Yes | `X.Y.Z`, in the form `sdk.json` asks for |
| `abi` | string | For `pipos` | As in `sdk.json`, by [Which package carries which field](#which-package-carries-which-field) |
| `requires` | array | No | As in `sdk.json`: no `name` twice, and never the entry's own name |
| `tools` | array | For `pipos` | As in `sdk.json`. See [Tools a package names](#tools-a-package-names). |
| `formats` | object | Yes | As in `sdk.json`: one integer from 1 per format the package carries, with every name of its kind. The resolver reads it for the fourth rule of [Version and ABI rules](#version-and-abi-rules). |
| `url` | string | Yes | Where the archive is, in a form of [URLs and paths in an index](#urls-and-paths-in-an-index). Any other value fails with `index: entry`. |
| `size` | integer | Yes | The archive size in bytes, from 0. No archive has 0 bytes, so such an entry fails its download with `package: hash`. |
| `sha256` | string | Yes | The archive's SHA-256, 64 lower case hex digits |

`tools` entries:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `name` | string | Yes | `gcc` or `qemu`. An entry with another name is skipped, as [Reading the index](#reading-the-index) says. |
| `version` | string | Yes | The version, compared as a string. For `gcc` it is the full xPack release. It names a cache folder, so it is a [plain name](#plain-names) of 1 to 64 characters: `1.0/2`, `a:b`, `1.0~rc1` and `10.1.` are refused. The same form holds in `tools` of `sdk.json` and in `robco.lock`. |
| `archives` | object | Yes | Host name to an archive object. It may be empty. A resolution that takes the tool then fails with `index: host`. |

An archive object:

| Field | Type | Required | Meaning |
|---|---|---|---|
| `url` | string | Yes | Where the archive is, in the form of the `url` of a package entry |
| `size` | integer | Yes | Its size in bytes |
| `sha256` | string | Yes | Its SHA-256, 64 lower case hex digits |
| `root` | string | Yes | The folder inside the archive that holds `bin/`. Empty when `bin/` is at the top. Otherwise a [plain path](#plain-names): relative, with `/`, no `..`. The index writer lists no archive whose folder has another kind of name. |

#### URLs and paths in an index

| Form | Rule | Allowed in |
|---|---|---|
| An `https` URL | `https://`, then one or more characters, each from U+0021 to U+007E. So it holds no space, no control character and nothing outside ASCII: a URL writes those with a percent escape. `https://` alone is refused. | Every index, and `firmware.base_url` of `sdk.json` |
| A relative path | A [plain path](#plain-names). It names a file relative to the folder of the index file. | An index read from a local file only. In an index that was downloaded, it fails with `index: entry`: a remote index must not name a file of the person's machine. |

A tool checks `root` and every relative path twice: where it reads the index, with `index: entry`, and again where it joins the value to a folder, where it proves that the result stays inside that folder.

State: RobCo-Studio takes an `https` URL that holds any character but one below U+0020 and U+007F, so a space and a character outside ASCII pass. It holds a relative path to its portable name check, not to the plain name rule. It reads a tool version as 1 to 64 characters from U+0021 to U+007E but `"` and `\`, and compares two versions of one tool byte for byte.

A host name has 1 to 32 characters from `a` to `z`, `0` to `9` and `-`, and starts with a letter. This spec defines five: `linux-x64`, `linux-arm64`, `macos-x64`, `macos-arm64` and `windows-x64`. A tool finds its own host among them.

| Key of `archives` | What the tool does |
|---|---|
| One of the five names | Reads the archive object |
| Another name in the form above | The same. It is a host that a later tool knows. The tool checks its archive object like the others, keeps it, and writes its hash into the lock with the rest, so a lock written today works on that host later. |
| A key in another form | Fails with `index: entry` and names the key |
| No key for the running host, in a tool that a resolution takes | Fails with `index: host`. A resolution takes both tools at the versions the package names, in every command: `robco build` and `robco update` too, which install no `qemu`. A lock without an archive for the running host would be [stale](./STUDIO_PROJECT.md#a-stale-lock) as soon as it was written. |

### Tool archives

A tool archive is a zip archive, or a tar archive compressed with gzip. The tool tells the two apart by the first bytes of the file: `50 4B 03 04` for zip and `1F 8B` for gzip. It never goes by the name in the URL.

The tool installs one in these steps:

1. It downloads the archive and checks it, by [Hashes](#hashes).
2. It extracts every entry into a temporary folder under `<cache>`. A symbolic link whose target stays inside the archive is kept as a link.
3. It takes the folder that `root` names, or the whole extraction when `root` is empty, and checks that it holds `bin/`.
4. It writes `.robco-archive` into that folder, by [What the cache records](#what-the-cache-records), moves the folder to `<cache>/tools/<name>/<version>/<host>/` and removes what is left of the temporary folder.

| Case | Error |
|---|---|
| The file is neither kind of archive, or its data cannot be read to the end | `tool: archive` |
| An entry would land outside the extraction folder: an absolute name, a `..` component, or a link that leads outside | `tool: archive`, with the entry |
| `root` names no folder of the archive, or that folder holds no `bin/` | `tool: archive`, with `root` |
| The folder holds an entry named `.robco-archive` | `tool: archive` |

A tool archive is not ours, so it need not keep the rules of [The archive](#the-archive). A tool that installs holds it to these instead:

| Rule | Detail | Error |
|---|---|---|
| Kinds of entry | Regular files, folders and symbolic links. A hard link, a device, a pipe or any other kind is refused. | `tool: archive` |
| Names | UTF-8. `/` and `\` both separate components. An absolute name and a name that starts with a drive letter are refused. Empty and `.` components are dropped. Every other component is a [portable name](#portable-names), so `..` is refused. A component need not be a plain name: the archive is its publisher's. | `tool: archive` |
| Link targets | Relative, UTF-8, each component a portable name or `..`. Every link of the extraction must lead to something inside the extraction folder. Every link of the folder that is installed must lead inside that folder. | `tool: archive` |
| A name twice | The tool creates every file and every link new, and never replaces one. A file or a link whose name is taken is refused. So two names that the file system takes for one, by case or by normalization, fail the install and overwrite nothing. The tool applies no fold rule of its own. | `tool: archive` |
| Bytes written | At most 8 GiB, 8,589,934,592 bytes, all entries together. For a tar archive the same bound holds for the stream once it is unzipped. | `tool: archive` |
| Entries | At most 400,000 | `tool: archive` |
| A link target in a zip archive, and the records between the data of two entries of a tar archive: headers, long names and pax records | At most 1 MiB, 1,048,576 bytes | `tool: archive` |
| The host refuses a write | | `io: write` |

The pinned compiler unpacks to about 1 GiB, so the bounds leave room and still stop an archive made to fill a disk.

An archive that holds two names which some file system takes for one installs where the file system keeps them apart and fails where it folds them. The party that writes the index must keep such an archive out. Before it lists an archive for a host, it installs that archive with a tool of this spec on the default file system of that host, and it lists the archive only when the install passes.

A failure removes the download and the temporary folder, and nothing enters the cache. A program that a command needs and `bin/` lacks is not checked here: the command that starts it fails with `tool: program`.

### Where the index is

Every command that reads the index takes the option `--index LOCATION`, written as two arguments or as `--index=LOCATION`. `LOCATION` is one of:

| Form | Meaning |
|---|---|
| Starts with `https://` | A URL. The tool downloads the index from it. |
| Starts with `http://` or another scheme followed by `://` | Refused with `index: location` |
| Anything else | A local file path, absolute or relative to the current folder |

A command reads the index only when it must resolve or download something. A build whose lock pins packages and tools already in `<cache>` reads no index and needs no `--index`. A command that must read the index and has no `--index` fails with `index: location`, and the message names the option. It never falls back to the `index` value of `robco.lock`, which is for the record only. A missing local file, or a download that fails, gives `index: read`.

The lock records `LOCATION` as given. Studio's CI passes a local fixture index. A default index URL built into each release comes later. It will apply only when `--index` is absent.

### Reading the index

| Case | Result |
|---|---|
| The command must read the index and has no `--index`, or the location has a refused scheme | `index: location` |
| A local file that is missing or cannot be read, or a download that fails | `index: read`. The index could not be fetched or opened. |
| The bytes are there and are not UTF-8, are not JSON, or the top value is not an object | `index: syntax`. The index was fetched or opened, and it is not valid. |
| `format` is missing, is not a positive integer, or is larger than the tool knows | `index: format`. For a larger one the message asks for a newer tool. |
| A field the tool does not know, at the top, in an entry or in an archive object | Ignored |
| `packages` or `tools` is missing or is not an array, an entry is not an object, a field of an entry or of an archive object is missing, has the wrong type or breaks the form its table gives, or a `pipos` entry breaks a rule of [Which package carries which field](#which-package-carries-which-field) | `index: entry`, with the place, such as `packages[2].formats` |
| A `tools` entry whose `name` is a string other than `gcc` and `qemu` | The entry is skipped whole. See below. |
| Two `packages` entries with the same `name` and `version`, or two `tools` entries that were not skipped with the same `name` and with versions that are equal or [differ only in case](#names-that-differ-only-in-case) | `index: duplicate`. Two such versions would name one cache folder on a file system that folds case. |

The checks come in the order of the table: the location, the read, the syntax, `format`, then every entry of `packages` in the order of the array and every entry of `tools` in the order of the array, each field in the order of its table, and the duplicates last. The tool reports the first failure.

A skipped tool entry does not exist for this tool. No other field of it is checked. It is never resolved, never installed, never listed by `robco sdk list` and never written to a lock. It cannot be reached from a lock either: a lock may hold only `gcc` and `qemu`, as [Keys](./STUDIO_PROJECT.md#keys) says, and the tool installs a tool only when the locked `pipos` package names it. The reason for skipping in place of refusing: an index serves every version of the tool, and a later index may list a tool that only a later version needs. Refusing it would break every older version for a tool they never use. A change that an older version must not miss raises `format` of the index.

### A closed index

An index is closed. An index that is not closed is invalid. It is closed when each entry of `packages` meets two rules:

1. Each of its `requires` entries is met in the same index: some `packages` entry has that `name`, and fits by rules 2 and 3 of [Version and ABI rules](#version-and-abi-rules), with the `abi` of the `requires` entry.
2. Each tool it names in `tools` has a `tools` entry with that `name` and `version`, and that entry holds at least one archive.

Rule 4 plays no part here. The party that writes the index cannot know which formats a reader knows.

The party that writes an index checks that it is closed before it publishes the index. It must refuse to write an index that is not closed. This is the duty of the index writer alone.

A reader does not check the whole index for closure. That check would make every command pay for it. A reader meets an index that is not closed only through a resolution, as `sdk: no package` with the detail of [Resolving requires](#resolving-requires), or as `sdk: no tool`. When that detail names a requirement that a package listed in the index states, the index is broken, not the project.

A host is not part of closure. A tool may lack an archive for some host. A resolution on that host fails with `index: host`, by [Tools a package names](#tools-a-package-names).

## Version and ABI rules

A version is `X.Y.Z`. Versions compare part by part as integers, X first.

A `pipos` package fits a project when:

1. The project's `target.platform` is `pipos`.
2. The package's ABI major equals the project's ABI major.
3. The package's ABI minor is at least the project's ABI minor.
4. Every format in the package's `formats` is one the tool knows, by its name and by its value.

So a project with `abi = "1.3"` fits `pipos` 1.3.x and 1.4.x, and not 1.2.x or 2.0.x. A tape built for 1.3 loads on any 1.x kernel, because a Pip-OS loader checks only the ABI major. On a kernel older than 1.3, a call added after that kernel's minor returns `-PIP_ENOSYS`. See [Calls newer than the target ABI](./PIPOS_ABI.md#calls-newer-than-the-target-abi).

A `requires` entry fits by the same rules 2, 3 and 4, with its `abi` as the project's. Rule 1 does not apply to it.

A resolver applies all four rules to the index entries alone. It downloads no archive to decide. Rule 4 reads `formats` of the entry, which the archive's `sdk.json` must equal, by [What must equal the index entry](#what-must-equal-the-index-entry). An index entry without `formats` is refused with `index: entry` when the index is read, so a resolver never meets one.

A version that fails rule 4 is passed over like one that fails rule 2 or 3. So when the newest `pipos` uses a format that this tool does not know, the tool picks the newest version it can read, and pins that one.

No package fits: the tool fails with `sdk: no package`, with the detail of [Resolving requires](#resolving-requires).

When several versions of a package fit, the tool picks the highest version by the order above. The lock then pins it. A newer package that appears in the index later changes nothing until `robco update`, as [When the lock changes](./STUDIO_PROJECT.md#when-the-lock-changes) says. Packages that a package requires are picked by [Resolving requires](#resolving-requires).

A tool, `gcc` or `qemu`, is never picked by its version. The resolved `pipos` package names the version of each, as [Tools a package names](#tools-a-package-names) says, and the lock pins the archives of that version.

### Resolving requires

A resolution picks one version per package name. Two versions of one package never appear in one resolution. It works by name, over every requirement at once, and reads `requires` from the index entries alone. An archive's `sdk.json` must hold the same `requires`, by [What must equal the index entry](#what-must-equal-the-index-entry), so the resolver downloads nothing to read them.

A `requires` array never names its own package and never names one package twice: such an entry is refused where the index is read, with `index: entry`. So the resolver never meets a package that requires itself.

A requirement names a package and says which versions of it fit. There are two kinds:

| Requirement | Stated by | Fits a version when |
|---|---|---|
| The root | The project: `pipos` with `target.abi`. `robco sdk install`: the package of its argument. | For a project, rules 1 to 4 above. For `robco sdk install`, the form of its argument, by [robco sdk install](./STUDIO_CLI.md#robco-sdk-install), and rule 4. |
| A `requires` entry | The index entry of a picked version | Rules 2, 3 and 4, with the entry's `abi` |

The resolver keeps a set of requirements and one pick per name. It runs in passes:

1. The set holds the root requirement alone.
2. For each name that a requirement of the set names, the pick is the highest version in the index that fits every requirement of the set on that name.
3. The resolver adds to the set each `requires` entry of each picked version.
4. When step 3 added a requirement, it goes back to step 2. Otherwise the passes end.

The resolver does not search. For each name, the highest version that fits every requirement on it is the answer, or the resolution fails. A failure never falls back to an older version of a package picked in an earlier pass. The reason: a search costs complexity and brings surprise, such as a build that quietly takes an older SDK because a newer one is broken. The index is small and has one publisher, who keeps it closed by [A closed index](#a-closed-index).

A requirement stays in the set once added, even when a later pass passes over the version that stated it. So a pick only ever moves to a lower version, or to none, as the set grows. The set can hold only the root and `requires` entries of the index, so there are at most as many passes as that number, plus one. Each pass reads the whole set and every pick at once, so the result does not depend on the order of the index, of a `requires` array, or of the passes.

When the passes end, the resolution holds the root package and each package that a picked version requires, and each package those require, by name. A name in the set that no such chain reaches is left out. The lock lists the packages sorted by name in byte order, by [How the tool writes the lock](./STUDIO_PROJECT.md#how-the-tool-writes-the-lock). Each package of the resolution meets every requirement that a package of the resolution states on it.

| Case | Result |
|---|---|
| A requirement names a package that the index does not hold at any version | `sdk: no package` |
| At step 2, no version of a name fits every requirement on it | `sdk: no package` |

At a failure the passes stop. When several names fail in one pass, the detail names the first in byte order. The detail has this form:

```text
sdk: no package: <name>: <requirement>, <requirement>
```

It lists every requirement of the set on that name. The root comes first, as `manifest abi <abi>` or `command line <argument>`. Each `requires` entry follows as `<package> <version> abi <abi>`, the package and version that state it, sorted by package name and then by version. When a version met every requirement on the name but for rule 4, the detail ends with `; <version> needs a newer tool: <format> <value>`, for the highest such version and the first of its formats by name that the tool does not know. This holds for every name, the root's included: a project whose only fitting `pipos` uses a format that the tool does not know gets `sdk: no package: pipos: manifest abi 1.3; 1.4.0 needs a newer tool: flags 2`.

The example `requires` index at the end of [Examples](#examples) shows two paths that require one package.

Because the resolver never goes back, it can fail where an older pick would have worked. An index that is not closed causes this. Take a project with `abi = "1.3"`, where `pipos` 1.4.0 requires `gfx` at ABI 1.4, which the index does not hold, and `pipos` 1.3.0 requires `gfx` at ABI 1.3, which it holds. The resolver picks `pipos` 1.4.0 and fails, though `pipos` 1.3.0 would resolve. A closed index cannot hold that `pipos` 1.4.0 entry.

A closed index does not remove every such failure. This is the limit of version 1 of the resolver. Two cases remain:

| Case | Example |
|---|---|
| A required version fails rule 4 for this tool | `app` 2.0.0 requires `log` at ABI 1.5, and `log` 1.5.0 uses a format this tool does not know. `app` 1.0.0 requires `log` at ABI 1.0, which `log` 1.4.0 meets. The index is closed. The resolver picks `app` 2.0.0 and fails, and the detail says a newer tool is needed. |
| Two picked packages require one name at different ABI majors | `app` 2.0.0 requires `log` at ABI 2.0 and `ui` 1.0.0, and `ui` 1.0.0 requires `log` at ABI 1.0. `app` 1.0.0 requires `log` at ABI 1.0 alone. The index holds `log` 1.0.0 and `log` 2.0.0, so it is closed. The resolver picks `app` 2.0.0 and fails on `log`. |

The examples at the end of [Examples](#examples) show the index that is not closed and the first case.

## Hashes

Every hash is SHA-256, written as 64 lower case hex digits: in the index, in `sdk.json`, in `robco.lock` and in `.robco-archive`. A hash in another form, upper case included, breaks the form of its field and fails with the code of its file: `index: entry`, `package: manifest` or `lock: entry`. A tool writes the hashes it computes in the same form and compares hashes as strings, byte for byte.

| What | Checked against | When | On a mismatch |
|---|---|---|---|
| A downloaded package archive | The `sha256` and `size` of its index entry. With a lock, the tool downloads only the entry whose hash the lock pins, so the lock agrees. | After the download, before any extraction | Deletes the download. Fails with `package: hash`. |
| Each file of a package | Its `files` entry in `sdk.json` | After extraction, before the folder enters the cache | Deletes the extracted folder. Fails with `package: hash` and names the file. |
| A downloaded tool archive | The `sha256` and `size` of its archive object in the index. With a lock, as for a package. | After the download, before extraction | Deletes the download. Fails with `tool: hash`. |
| A package or a tool that the cache holds, in a command that read a lock | Its `.robco-archive`, against `sha256` of the `[[package]]` entry, or against the value of the running host in `[tool.archives]` | Before the tool uses the item, where it would have installed it | Fails with `lock: hash` and names the item and its folder. Changes nothing. |
| A package or a tool that the cache holds, in a command that resolved from the index, `robco sdk install` included | Its `.robco-archive`, against the `sha256` of the index entry | The same | Fails with `package: hash` or `tool: hash`, and names the item and its folder. Changes nothing. |
| A firmware file | `sdk.json` `firmware` | After the download | Deletes the file. Fails with `firmware: hash`. |

A tool never retries a mismatch from another location, and never installs a file that failed its check. A download that stops short counts as a mismatch. So does an archive or a file that cannot be fetched at all: a URL that does not answer or answers with an error, and a local path with no file. The code is the same, `package: hash`, `tool: hash` or `firmware: hash`, and the detail says that nothing was fetched. Only the index has a code of its own for this, `index: read`.

The two rows for an item in the cache never delete it. Another project may pin the archive the cache holds. The detail names the folder, and a person who wants the other archive deletes that folder and runs the command again.

A path that `files` lists and the archive does not hold counts as a file that failed its check: `package: hash`, with the path. A file that yields more bytes than its `size` is refused the same way, one byte past it.

The checks above are made once, at the install. A command that uses an installed package reads its files as they are and hashes none of them again. The record tells which archive the folder came from, and the cache is the person's own folder.

`robco new` reads the `templates` package with no lock and no index, so it compares no record and hashes no file.

## What a package must never contain

These rules bind the builder, and the checker holds them. A tool that installs does not search an archive for them.

- The Pi firmware files `bootcode.bin`, `start.elf` and `fixup.dat`, or any other file from `raspberrypi/firmware`. The checker refuses an entry whose last component is one of the three names, in any folder and in any case.
- A file under the GPL in any package whose files are compiled or linked into a tape: `pipos` and `templates` today. The checker refuses a `licences` entry of such a package that names an identifier starting with `GPL`, `LGPL` or `AGPL`. The `qemu` tool archive is the only download under the GPL.
- A file not listed in `sdk.json` `files`. A tool refuses this one too, by [The archive](#the-archive).
- A path, user name or host name of the machine that built it, in any file. The checker searches for the texts the build job gives it, by the table below.

The search for the texts of the build machine:

| Part | Rule |
|---|---|
| The texts | The job that builds gives them to the checker: the build folder, the host name and the user name. The checker searches a user name in the forms a tool writes it: `/home/NAME`, `/Users/NAME`, `\Users\NAME` and `NAME@`. |
| A short text | A text under 4 characters would match by chance. The checker refuses to run with one, or leaves it out with a note when the job asks for that. |
| What is searched | The bytes of `sdk.json` and of every file that `files` lists, as the archive stores them once inflated, each up to the size that `files` states |
| What is not searched | An entry that `files` does not list. The checker reads no such entry: it has no bound from a checked value for it, by [Limits](#limits). The archive fails all the same, since [The archive](#the-archive) refuses an unlisted entry. A file of a template over a limit is not read either, and is refused for the limit. |
| A hit | One failure line with the file, the text and the place |

So an archive passes the search only when every one of its files was read to its end and holds none of the texts.

## The package checker

One program checks a package archive against this spec before anyone publishes it.

| Rule | Detail |
|---|---|
| Where it lives | In RobCo-Core, as `tools/sdk_check.py`, beside this spec and `tools/rimg.py`. Every repository that builds a package already pins RobCo-Core, and the checker changes in the commit that changes this spec. |
| State today | It is `tools/sdk_check.py` in RobCo-Core. Pip-OS runs it through its RobCo-Core submodule. RobCo-Reel runs it through `tools/sdk_package.py check` of Pip-OS, at the RobCo-Core commit that its Pip-OS pins. RobCo-Reel lists `template.robco` in its template. |
| What it checks | Every rule of this spec that can be read from an archive: the archive rules, each table of `sdk.json`, the rows of its kind, the layout with "exactly", the size and SHA-256 of every file, `flags.json` by [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson), `boot.json` by [TESTING.md](./TESTING.md#bootjson), the whole of [The templates package](#the-templates-package) with the bytes of `holotape-c`, [Licences](#licences), and [What a package must never contain](#what-a-package-must-never-contain) |
| Kinds | `pipos` and `templates`, picked by `name` of `sdk.json`. An archive with another name is refused: the checker has no layout for it. |
| The kind a caller expects | A caller may state the kind it expects, with `--kind`. A name in `sdk.json` that differs is one more failure. The option never makes the checker read a package as another kind than its name picks. |
| The file name | The archive is named `<name>-<version>.zip`, with the name and the version of its `sdk.json` |
| Its output | One line for each broken rule, not only the first, and an exit status of 1 when there is one |
| What it cannot check | Whether a licence identifier is on the SPDX licence list: it runs with no network and carries no copy of the list, so it holds the form of [Licences](#licences) and the exact list of each kind. And whether a list is accurate for a file's bytes. |
| TOML | It reads `template.robco` and the scenario files of a template with a TOML 1.0 parser, which holds the builder to the forms that TOML 1.0 and 1.1 share, by [What the files of a template must hold](#what-the-files-of-a-template-must-hold). On Python older than 3.11 it uses `tomli`, which sets no limit on the digits of an integer. The size limit of each template file bounds that work. |

Who must run it:

| Who | When |
|---|---|
| The job that builds a package | On the archive it wrote, in the same job, before it uploads or publishes it. A job never publishes an archive the checker refused. |
| The CI of a repository that builds a package | On every change, on a package built from that change. So a rule is broken in a pull request and not at a release. |
| The party that writes an index | On each archive, before the index lists it, with the check of [A closed index](#a-closed-index) |

A tool that installs does not run the checker and does not rely on it. It makes the checks this spec marks for a tool on every archive, whoever checked it before. The two agree in one direction: an archive that the checker passes installs with a tool of the same spec. An archive that the checker passes and a tool refuses shows a fault in one of the two.

The other direction is open on purpose. These are the archives that a tool installs and the checker refuses, and the list is closed:

| The checker refuses, and a tool installs | Rule |
|---|---|
| A package that is neither `pipos` nor `templates` | The row of kinds above |
| A file name other than `<name>-<version>.zip` | The row of the file name above. A tool goes by the index entry. |
| A key that comes twice in one JSON object | [JSON forms](#json-forms) |
| A `pipos` package whose `built_from` names other repositories, or whose `licences` is another valid list | [Which package carries which field](#which-package-carries-which-field), [Licences of pipos](#licences-of-pipos) |
| A file beyond the two tables of the layout of `pipos`, other than one more header in `include/pipos/` | [Layout of pipos](#layout-of-pipos) |
| A header named `include/pipos/pipos.h` | [Layout of pipos](#layout-of-pipos) |
| A key of `linker_scripts` or `crt0_defines` beyond those of format 1, or an object without a `rom` key | [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson) |
| A `boot.json` key that format 1 does not define, in the top object or in a board entry | [What a tool accepts in boot.json](./TESTING.md#what-a-tool-accepts-in-bootjson): a tool ignores such a key. A board, a mode, a program and an argument are closed for both, `{sd}` outside `sd` included. |
| A licence prefix that covers no path, and an identifier of the GPL family in a `pipos` package. A tool refuses any expression other than `MIT` in a `templates` package, so it installs none with such an identifier. | [Licences](#licences), [What a package must never contain](#what-a-package-must-never-contain) |
| A firmware file name, and a text of the build machine | [What a package must never contain](#what-a-package-must-never-contain) |
| A `holotape-c` template that is not the one of this spec | [The one check](#the-one-check) |
| A `template.robco` or a scenario file of a template in a form that only TOML 1.1 has | [What the files of a template must hold](#what-the-files-of-a-template-must-hold) |
| A scenario file or a golden image of a template that breaks its rules, for a tool that reads no scenario file | The same section |

Any other archive that one of the two passes and the other refuses shows a fault in one of the two.

## Licences

`licences` says under which terms each file of the package comes. The builder must write an accurate list: a person who ships a tape or a device reads it to learn which notices to carry.

| Field | Type | Required | Meaning |
|---|---|---|---|
| `paths` | array of strings | Yes | One or more path prefixes in the archive |
| `spdx` | string | Yes | The terms of the files those prefixes cover, as a licence expression |

A prefix:

| Rule | Detail |
|---|---|
| Form | The empty string, or a [plain path](#plain-names). It does not end with `/`. |
| What it covers | `""` covers every path. A prefix `P` covers the path `P` itself and every path that starts with `P` and `/`. So a prefix is a whole file or whole folders: `lib` covers `lib/libpip.a` and does not cover `libs/x` or `library.h`. |
| Twice | No prefix comes twice in the whole list |
| Which entry holds for a file | The one with the longest prefix that covers the file. Since no prefix comes twice, there is exactly one. So a list states a default with `""` and names the files that differ. |
| Every file | Every path of `files` is covered by at least one prefix |
| Every prefix | Each prefix covers at least one path of `files`. The rule is per prefix, not per entry: an entry with one prefix that covers a file and one that covers nothing breaks it. It binds the builder, and the checker holds it. A tool that installs does not. |

A licence expression:

| Rule | Detail |
|---|---|
| Form | One identifier, or several joined by ` AND `: one space, `AND`, one space. No identifier comes twice in one expression. |
| An identifier | 1 to 64 characters from `A` to `Z`, `a` to `z`, `0` to `9`, `.`, `-` and `+`. A tool and the checker hold this form and no more. |
| Which identifiers | An identifier of the SPDX licence list, such as `MIT`, or one that starts with `LicenseRef-` and names terms that the list does not hold. This binds the builder alone. No tool and no checker carries the list or fetches it, so neither can tell a name of the list from another text of the same form. For `pipos` and `templates` the exact list of the kind names every identifier anyway. |
| What it means | Every licence whose terms hold for some part of the file. A file built from parts under several licences names each of them. |
| Left out on purpose | `OR`, `WITH` and parentheses. No package of the suite needs them. |

Licence texts:

| Rule | Detail |
|---|---|
| Where | `LICENSES/<identifier>.txt`, for every identifier that any `spdx` of the list names. Each is a file of the archive, listed in `files`. |
| Which text | The text as its publisher gives it, with its copyright notice, byte for byte from the source the layout names |
| The entry that covers a file of `LICENSES/` | It says nothing about the licence text itself |

Code of the compiler's own library:

| Rule | Detail |
|---|---|
| The case | The linker copies the routines of `libgcc` that a linked file calls into that file: a kernel, a ROM or a tape |
| Their terms | GPL-3.0-or-later with the GCC Runtime Library Exception 3.1. The exception lets the party that compiles convey the result under terms of its choice, when the compile used GCC with no plugin that is not under the GPL. |
| What the list says | Nothing. Those routines add no identifier to the `spdx` of the file they are in, and the package carries no text for them. The builder conveys the file under the terms the list names. |
| What the builder must hold to | It builds with the `gcc` tool the package names and with no compiler plugin |

What each party does:

| Party | Duty |
|---|---|
| The builder | Writes a list that is accurate for what it built. It finds out which parts went into each file, their own third-party parts included. |
| The checker | Holds the form, the texts, and the exact list of each kind: [Licences of pipos](#licences-of-pipos), and `MIT` alone for `templates`. It refuses a prefix that covers no path of `files`. It reads what `sdk.json` states and cannot read the licence of a file's bytes. |
| A tool that installs | Checks the form: both fields of every entry, each prefix, no prefix twice, every path of `files` covered, each expression, and a file `LICENSES/<identifier>.txt` in `files` for each identifier. For `templates` it also refuses any expression other than `MIT`. A failure is `package: manifest`. It does not refuse a prefix that covers nothing. |

### Licences of pipos

The `pipos` package holds compiled files, and two of them hold parts that are not under MIT. This table lists every part, as Pip-OS and RobCo-Core build the kernel today:

| Part | From | Files of the package that hold it | Terms | Identifier |
|---|---|---|---|---|
| The kernel, the SDK, the runner ROM, the firmware stub, the docs and the data files | Pip-OS and RobCo-Core | Every file | MIT | `MIT` |
| FatFs R0.16: `ff.c` and `ffunicode.c` | RobCo-Core `third_party/fatfs/` | `boot/PIPOS.IMG`, `boot/pipos.elf` | The FatFs licence: a BSD-style licence with one condition, which asks no notice of a copy in binary form | `LicenseRef-FatFs` |
| The glyph table of Fixedsys Excelsior 3.02, the console font | RobCo-Core `src/gfx/font8x16_fixedsys.c`, made from `third_party/fixedsys-excelsior/FSEX302.ttf` | `boot/PIPOS.IMG`, `boot/pipos.elf` | Its publisher's statement: released to the public domain, and under the Creative Commons Zero dedication where that is not possible. No formal licence text exists. | `LicenseRef-Fixedsys-Excelsior` |
| Routines of `libgcc` | The `gcc` tool | `boot/PIPOS.IMG`, `boot/pipos.elf`, `boot/RUNNER.ROM` | GPL-3.0-or-later with the GCC Runtime Library Exception 3.1 | None, by the rule above |

`lib/libpip.a` holds Pip-OS's `sdk/lib/` and five files of RobCo-Core's `src/lib/`, all MIT. It holds no FatFs and no font, and so does the runner ROM. The Spleen font of RobCo-Core is in no file: a kernel holds only the font its `robco_config.h` selects, and Pip-OS selects none, which gives Fixedsys Excelsior.

So the `licences` of a `pipos` package is exactly this list:

```json
[
  {"paths": [""], "spdx": "MIT"},
  {"paths": ["boot/PIPOS.IMG", "boot/pipos.elf"], "spdx": "MIT AND LicenseRef-FatFs AND LicenseRef-Fixedsys-Excelsior"}
]
```

and the package carries the three texts that [Layout of pipos](#layout-of-pipos) names: `LICENSES/MIT.txt`, `LICENSES/LicenseRef-FatFs.txt` and `LICENSES/LicenseRef-Fixedsys-Excelsior.txt`.

The checker compares the list as sets: the order of the entries, of the paths of an entry and of the identifiers of an expression does not count. A new third-party part in the kernel or in the SDK, and a kernel that selects another font, is a change to this section first.

The identifiers are `LicenseRef-` names because the SPDX list holds no identifier for the FatFs licence, and the font has no licence text to name. `LicenseRef-Fixedsys-Excelsior` claims no more than the two statements of its text file.

State: Pip-OS writes one `MIT` entry and no `LicenseRef-` text today. It runs the checker of this spec, `tools/sdk_check.py`, through its RobCo-Core submodule. The checker holds the exact list and refuses that package. No `pipos` package is published before Pip-OS writes this list and runs this checker.

### Licences of the other items

| Item | Licence |
|---|---|
| `templates`: every file | MIT. A template is copied into a person's project and becomes part of their tape. The rule is `MIT` in every entry, by [Which package carries which field](#which-package-carries-which-field). RobCo-Reel writes one entry: `{"paths": [""], "spdx": "MIT"}`. |
| `gcc`: the xPack archive. Its `libgcc` ends up in every tape. | GPL-3.0 with the GCC Runtime Library Exception for `libgcc`. The archive is not ours and is not repackaged. |
| `qemu`: our build | GPL-2.0, with its source archive in the same release |
| The Pi firmware | Not in any package. Fetched from its publisher under its own licence. |

## Examples

`sdk.json` of a `pipos` package. The commits and hashes are placeholders: no package is published yet. The firmware pins are those of `tools/fetch_firmware.sh` today.

The examples of this section show `pipos` at version 1.3.0, for ABI 1.3, and some show 1.4.0, for ABI 1.4. The version is a value like any other, and the rules they show hold for every later minor. No package of ABI 1.3 or 1.4 exists yet, and the fixtures of the tools use these numbers as examples too. Pip-OS ABI is 1.0, so the first `pipos` package has ABI 1.0 and version 1.0.0: its `abi` is the first two parts of its version. The `holotape-c` template targets ABI 1.0, so a project made from it fits every `pipos` 1.x of the examples below, by rule 3 of [Version and ABI rules](#version-and-abi-rules).

```json
{
  "format": 1,
  "name": "pipos",
  "version": "1.3.0",
  "abi": "1.3",
  "built_from": [
    {"repo": "Pip-OS", "commit": "1111111111111111111111111111111111111111"},
    {"repo": "RobCo-Core", "commit": "2222222222222222222222222222222222222222"}
  ],
  "formats": {"rimg": 1, "flags": 1, "boot": 1, "runner": 1},
  "requires": [],
  "tools": [
    {"name": "gcc", "version": "15.2.1-1.1"},
    {"name": "qemu", "version": "10.1.2"}
  ],
  "firmware": {
    "repo": "raspberrypi/firmware",
    "tag": "1.20260915",
    "commit": "6f0881cba8bea8ec24956a5718714730e9936ec5",
    "base_url": "https://raw.githubusercontent.com/raspberrypi/firmware/6f0881cba8bea8ec24956a5718714730e9936ec5/boot",
    "files": [
      {"name": "bootcode.bin", "sha256": "4245ec23b58158dc3e55f3e065eb4ecc0c0705d76c8db506e9f824941feee32e"},
      {"name": "start.elf", "sha256": "32f990801e7765bae6fe5cb940ba5eeff02dd0dac8dc5474db5b3fd345281790"},
      {"name": "fixup.dat", "sha256": "7853f2b51e4489f8b3ce6f9c52fd0afdda38c7383961524e0883d34afcb4827b"}
    ]
  },
  "licences": [
    {"paths": [""], "spdx": "MIT"},
    {"paths": ["boot/PIPOS.IMG", "boot/pipos.elf"], "spdx": "MIT AND LicenseRef-FatFs AND LicenseRef-Fixedsys-Excelsior"}
  ],
  "files": [
    {"path": "LICENSES/LicenseRef-FatFs.txt", "size": 1937, "sha256": "0000000000000000000000000000000000000000000000000000000000000019"},
    {"path": "LICENSES/LicenseRef-Fixedsys-Excelsior.txt", "size": 983, "sha256": "000000000000000000000000000000000000000000000000000000000000001a"},
    {"path": "LICENSES/MIT.txt", "size": 1073, "sha256": "0000000000000000000000000000000000000000000000000000000000000001"},
    {"path": "boot.json", "size": 4210, "sha256": "0000000000000000000000000000000000000000000000000000000000000002"},
    {"path": "boot/PIPOS.CFG", "size": 512, "sha256": "0000000000000000000000000000000000000000000000000000000000000003"},
    {"path": "boot/PIPOS.IMG", "size": 98304, "sha256": "0000000000000000000000000000000000000000000000000000000000000004"},
    {"path": "boot/RUNNER.ROM", "size": 4096, "sha256": "0000000000000000000000000000000000000000000000000000000000000005"},
    {"path": "boot/config.txt", "size": 160, "sha256": "0000000000000000000000000000000000000000000000000000000000000006"},
    {"path": "boot/fwstub.bin", "size": 1280, "sha256": "0000000000000000000000000000000000000000000000000000000000000007"},
    {"path": "boot/pipos.elf", "size": 524288, "sha256": "0000000000000000000000000000000000000000000000000000000000000008"},
    {"path": "docs/API.md", "size": 30000, "sha256": "0000000000000000000000000000000000000000000000000000000000000009"},
    {"path": "flags.json", "size": 700, "sha256": "000000000000000000000000000000000000000000000000000000000000000a"},
    {"path": "include/pipos/abi.h", "size": 2100, "sha256": "000000000000000000000000000000000000000000000000000000000000000b"},
    {"path": "include/pipos/crc32.h", "size": 2200, "sha256": "000000000000000000000000000000000000000000000000000000000000000c"},
    {"path": "include/pipos/crt0.h", "size": 2300, "sha256": "000000000000000000000000000000000000000000000000000000000000000d"},
    {"path": "include/pipos/heap.h", "size": 2400, "sha256": "000000000000000000000000000000000000000000000000000000000000000e"},
    {"path": "include/pipos/ini.h", "size": 2500, "sha256": "000000000000000000000000000000000000000000000000000000000000000f"},
    {"path": "include/pipos/pip.h", "size": 2600, "sha256": "0000000000000000000000000000000000000000000000000000000000000010"},
    {"path": "include/pipos/printf.h", "size": 2700, "sha256": "0000000000000000000000000000000000000000000000000000000000000011"},
    {"path": "include/pipos/selftest.h", "size": 2800, "sha256": "0000000000000000000000000000000000000000000000000000000000000012"},
    {"path": "include/pipos/string.h", "size": 2900, "sha256": "0000000000000000000000000000000000000000000000000000000000000013"},
    {"path": "include/pipos/syscall.h", "size": 3000, "sha256": "0000000000000000000000000000000000000000000000000000000000000014"},
    {"path": "lib/crt0.S", "size": 2600, "sha256": "0000000000000000000000000000000000000000000000000000000000000015"},
    {"path": "lib/holotape.ld", "size": 900, "sha256": "0000000000000000000000000000000000000000000000000000000000000016"},
    {"path": "lib/libpip.a", "size": 40000, "sha256": "0000000000000000000000000000000000000000000000000000000000000017"},
    {"path": "lib/rom.ld", "size": 900, "sha256": "0000000000000000000000000000000000000000000000000000000000000018"}
  ]
}
```

`sdk.json` of a `templates` package. It has no `abi`, no `tools` and no `firmware`.

```json
{
  "format": 1,
  "name": "templates",
  "version": "0.1.0",
  "built_from": [
    {"repo": "RobCo-Reel", "commit": "3333333333333333333333333333333333333333"}
  ],
  "formats": {"templates": 1, "project": 1, "scenario": 1},
  "requires": [],
  "licences": [
    {"paths": [""], "spdx": "MIT"}
  ],
  "files": [
    {"path": "LICENSES/MIT.txt", "size": 1073, "sha256": "0000000000000000000000000000000000000000000000000000000000000001"},
    {"path": "holotape-c/icon.pbm", "size": 2120, "sha256": "0000000000000000000000000000000000000000000000000000000000000002"},
    {"path": "holotape-c/src/main.c", "size": 1400, "sha256": "0000000000000000000000000000000000000000000000000000000000000003"},
    {"path": "holotape-c/template.robco", "size": 229, "sha256": "0000000000000000000000000000000000000000000000000000000000000004"},
    {"path": "holotape-c/tests/golden/start/ready.png", "size": 1900, "sha256": "0000000000000000000000000000000000000000000000000000000000000005"},
    {"path": "holotape-c/tests/start.toml", "size": 105, "sha256": "0000000000000000000000000000000000000000000000000000000000000006"},
    {"path": "templates.json", "size": 520, "sha256": "0000000000000000000000000000000000000000000000000000000000000007"}
  ]
}
```

`flags.json`, as Pip-OS's `pipos-app.mk` writes it today with a linker that knows `--no-warn-rwx-segments`. Every value has a form of [What a tool accepts in flags.json](#what-a-tool-accepts-in-flagsjson).

```json
{
  "format": 1,
  "cflags": [
    "-mcpu=arm1176jzf-s", "-marm", "-mfloat-abi=soft", "-mgeneral-regs-only",
    "-mno-unaligned-access", "-std=gnu11", "-ffreestanding", "-nostdlib",
    "-ffunction-sections", "-fdata-sections", "-fno-tree-loop-distribute-patterns",
    "-O2", "-g", "-Wall", "-Wextra"
  ],
  "include_dirs": ["include"],
  "ldflags": [
    "-mcpu=arm1176jzf-s", "-marm", "-mfloat-abi=soft", "-mgeneral-regs-only",
    "-mno-unaligned-access", "-nostdlib", "-Wl,--gc-sections", "-Wl,--no-warn-rwx-segments"
  ],
  "linker_scripts": {"holotape": "lib/holotape.ld", "rom": "lib/rom.ld"},
  "crt0": "lib/crt0.S",
  "crt0_defines": {
    "holotape-game": ["PIP_IMG_MAGIC=\"ROBCO78\"", "PIP_IMG_SUBTYPE=0"],
    "holotape-utility": ["PIP_IMG_MAGIC=\"ROBCO78\"", "PIP_IMG_SUBTYPE=1"],
    "rom": ["PIP_IMG_MAGIC=\"ROM1\"", "PIP_IMG_SUBTYPE=0"]
  },
  "libs": ["lib/libpip.a"],
  "system_libs": ["-lgcc"],
  "abi_define": "PIPOS_ABI_TARGET"
}
```

An index with both packages and both tools. The URLs and hashes are placeholders. A resolver for a project with `abi = "1.3"` on this index picks `pipos` 1.3.0, and writes the lock of [STUDIO_PROJECT.md](./STUDIO_PROJECT.md#examples).

```json
{
  "format": 1,
  "packages": [
    {
      "name": "pipos",
      "version": "1.3.0",
      "abi": "1.3",
      "requires": [],
      "tools": [
        {"name": "gcc", "version": "15.2.1-1.1"},
        {"name": "qemu", "version": "10.1.2"}
      ],
      "formats": {"rimg": 1, "flags": 1, "boot": 1, "runner": 1},
      "url": "https://example.invalid/robco/pipos-1.3.0.zip",
      "size": 812345,
      "sha256": "0000000000000000000000000000000000000000000000000000000000000001"
    },
    {
      "name": "templates",
      "version": "0.1.0",
      "requires": [],
      "formats": {"templates": 1, "project": 1, "scenario": 1},
      "url": "https://example.invalid/robco/templates-0.1.0.zip",
      "size": 20480,
      "sha256": "000000000000000000000000000000000000000000000000000000000000000a"
    }
  ],
  "tools": [
    {
      "name": "gcc",
      "version": "15.2.1-1.1",
      "archives": {
        "linux-x64": {"url": "https://example.invalid/gcc-linux-x64.tar.gz", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000003", "root": "xpack-arm-none-eabi-gcc-15.2.1-1.1"},
        "linux-arm64": {"url": "https://example.invalid/gcc-linux-arm64.tar.gz", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000002", "root": "xpack-arm-none-eabi-gcc-15.2.1-1.1"},
        "macos-x64": {"url": "https://example.invalid/gcc-macos-x64.tar.gz", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000005", "root": "xpack-arm-none-eabi-gcc-15.2.1-1.1"},
        "macos-arm64": {"url": "https://example.invalid/gcc-macos-arm64.tar.gz", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000004", "root": "xpack-arm-none-eabi-gcc-15.2.1-1.1"},
        "windows-x64": {"url": "https://example.invalid/gcc-windows-x64.zip", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000006", "root": "xpack-arm-none-eabi-gcc-15.2.1-1.1"}
      }
    },
    {
      "name": "qemu",
      "version": "10.1.2",
      "archives": {
        "linux-x64": {"url": "https://example.invalid/qemu-linux-x64.tar.gz", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000007", "root": ""},
        "macos-arm64": {"url": "https://example.invalid/qemu-macos-arm64.tar.gz", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000008", "root": ""},
        "windows-x64": {"url": "https://example.invalid/qemu-windows-x64.zip", "size": 1, "sha256": "0000000000000000000000000000000000000000000000000000000000000009", "root": ""}
      }
    }
  ]
}
```

`boot.json` has its example in [TESTING.md](./TESTING.md#bootjson).

A `requires` index, for [Resolving requires](#resolving-requires). `app` requires `net` and `ui`, and both require `log` at different ABIs. The entries show only the fields the resolver reads. `url`, `size` and `sha256` are left out.

```json
[
  {"name": "app", "version": "1.0.0", "abi": "1.0", "requires": [{"name": "net", "abi": "1.0"}, {"name": "ui", "abi": "1.0"}], "formats": {}},
  {"name": "net", "version": "1.0.0", "abi": "1.0", "requires": [{"name": "log", "abi": "1.4"}], "formats": {}},
  {"name": "ui", "version": "1.0.0", "abi": "1.0", "requires": [{"name": "log", "abi": "1.5"}], "formats": {}},
  {"name": "log", "version": "1.4.0", "abi": "1.4", "requires": [], "formats": {}},
  {"name": "log", "version": "1.5.2", "abi": "1.5", "requires": [], "formats": {}}
]
```

`robco sdk install app` on this index picks `app` 1.0.0, `log` 1.5.2, `net` 1.0.0 and `ui` 1.0.0. `log` 1.5.2 meets both `abi 1.4` and `abi 1.5`. Without the `log` 1.5.2 entry, no version of `log` meets both, and the command fails with:

```text
sdk: no package: log: net 1.0.0 abi 1.4, ui 1.0.0 abi 1.5
```

An index that is not closed, for [A closed index](#a-closed-index). `pipos` 1.4.0 requires `gfx` at ABI 1.4, and the index holds no such `gfx`. As above, the entries show only the fields the resolver reads. A `pipos` entry shows its four formats, which an index entry of `pipos` must name.

```json
[
  {"name": "pipos", "version": "1.3.0", "abi": "1.3", "requires": [{"name": "gfx", "abi": "1.3"}], "formats": {"rimg": 1, "flags": 1, "boot": 1, "runner": 1}},
  {"name": "pipos", "version": "1.4.0", "abi": "1.4", "requires": [{"name": "gfx", "abi": "1.4"}], "formats": {"rimg": 1, "flags": 1, "boot": 1, "runner": 1}},
  {"name": "gfx", "version": "1.3.0", "abi": "1.3", "requires": [], "formats": {}}
]
```

A project with `abi = "1.3"` on this index fails with:

```text
sdk: no package: gfx: pipos 1.4.0 abi 1.4
```

The index writer refuses to write this index. Without the `pipos` 1.4.0 entry, it is closed, and the project resolves to `gfx` 1.3.0 and `pipos` 1.3.0.

A closed index where the resolver still fails, the first case of the limit in [Resolving requires](#resolving-requires). `log` 1.5.0 carries `flags` 2, which this tool does not know.

```json
[
  {"name": "app", "version": "1.0.0", "abi": "1.0", "requires": [{"name": "log", "abi": "1.0"}], "formats": {}},
  {"name": "app", "version": "2.0.0", "abi": "2.0", "requires": [{"name": "log", "abi": "1.5"}], "formats": {}},
  {"name": "log", "version": "1.4.0", "abi": "1.4", "requires": [], "formats": {}},
  {"name": "log", "version": "1.5.0", "abi": "1.5", "requires": [], "formats": {"flags": 2}}
]
```

`robco sdk install app` on this index fails with:

```text
sdk: no package: log: app 2.0.0 abi 1.5; 1.5.0 needs a newer tool: flags 2
```

