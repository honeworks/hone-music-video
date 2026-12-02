# Versioning and releases

This document says what a version number promises, how the next one is
chosen, and how a release reaches users. Part 1 is the same in every
project of this family; part 2 is this project's own.

## Part 1: the rules

### Semantic versioning

Versions follow [Semantic Versioning 2.0](https://semver.org):
`MAJOR.MINOR.PATCH`, for example `1.4.2`. The number is a promise about the
**public surface**, the things users rely on. Part 2 lists them for this
project. Anything not on that list can change in any release.

| Bump | When | Examples |
|---|---|---|
| **Major** (1.4.2 → 2.0.0) | Something on the public surface is removed, renamed or behaves differently, so a user may have to change their code, config, data or commands | an endpoint or flag removed, a default changed, a response field renamed, a file format the new version cannot read without help |
| **Minor** (1.4.2 → 1.5.0) | Something new is added and everything existing keeps working; or something is deprecated; or a minimum requirement goes up | a new endpoint, flag, option or function; a deprecation warning; Go, Node or Python minimum raised; a data migration that old versions cannot undo |
| **Patch** (1.4.2 → 1.4.3) | Nothing is added or changed on purpose: the code is brought back in line with its documentation | a bug fix, a security fix, a speed-up, a dependency update, a clearer error message |

When in doubt between two levels, take the higher one.

A few cases decided once, so they are not argued again:

- **A bug fix that changes documented behaviour** is a fix if the
  documentation was what we meant, and a breaking change if the bug was what
  we documented. Fixing behaviour to match the docs is a patch.
- **A security fix** is a patch even if it refuses something that used to
  work, when that something was the vulnerability. The changelog says so in
  bold.
- **Documentation only** needs no release: the documentation site publishes
  `main` as the `dev` version.
- **Tests, refactoring, CI and tooling** need no release on their own.

### Before 1.0

All projects start at `0.1.0`. While the major version is `0`, the levels
shift down by one (as Cargo and many others do):

- a breaking change bumps the **minor**: `0.4.2` → `0.5.0`;
- everything else, new features included, bumps the **patch**: `0.4.2` → `0.4.3`.

So `0.4.x` releases are always safe to take, and a new `0.y` means "read
the changelog first".

A project goes to `1.0.0` when its public surface is written down in part 2
and we are willing to keep it working for a while. That is a decision, not
a milestone in features.

### Deprecation

Nothing on the public surface disappears without warning. It is first
deprecated in a minor release (a patch before 1.0): it keeps working, the
documentation marks it, and using it logs or prints a warning naming its
replacement. It is removed no earlier than the next major (the next minor
before 1.0), and the changelog entry for the removal says what to use
instead.

### Prereleases

A version may carry a suffix: `2.0.0-rc.1` comes before `2.0.0`. Only
`-alpha.N`, `-beta.N` and `-rc.N` are used, because Python packages can
express exactly those (`2.0.0rc1`; `scripts/changelog.sh pep440` converts).
Prereleases are published but never become the default (`latest` on npm and
the image registries; pip skips them unless asked). Every major release
after 1.0 goes out as at least one release candidate first.

### The changelog decides

`CHANGELOG.md` follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Every pull request that changes what users get adds an entry under
`## [Unreleased]`, in one of six sections. CI checks this; a change nobody
can notice gets the `no-changelog` label instead.

| Section | Meaning | Bump (from 1.0) | Bump (before 1.0) |
|---|---|---|---|
| Removed | something on the public surface is gone | major | minor |
| Changed | existing behaviour differs; mark breaking entries **Breaking:** | major if any entry is breaking, otherwise minor | minor if breaking, otherwise patch |
| Added | something new | minor | patch |
| Deprecated | still works, will go | minor | patch |
| Fixed | behaviour brought back to what is documented | patch | patch |
| Security | a vulnerability closed | patch | patch |

The next version is the highest bump any entry asks for. Entries are
written for users: what they can now do or must now change, not which file
moved.

### How a release happens

The tag is the release, and nobody pushes it by hand:

1. **Choose.** The `/release` skill compares `main` with the latest tag:
   the `[Unreleased]` entries, the changes to the public surface it can see
   in the code, the commits. It proposes a version and the reasons for it,
   and flags anything that disagrees (say, only "Fixed" entries but a
   removed flag).
2. **Release pull request.** After the maintainer agrees, it opens a pull
   request that only renames `## [Unreleased]` to `## [X.Y.Z] - <date>`,
   starts a new empty `[Unreleased]`, updates the comparison links, and
   bumps the version in any file that holds one. Its title is
   `Release vX.Y.Z`. The maintainer reviews it and merges it. Closing it
   releases nothing.
3. **Tag.** On `main`, `.github/workflows/tag.yml` sees a merged
   `Release vX.Y.Z` commit, checks that the changelog's newest version is
   `X.Y.Z`, untagged and newer than every tag, and that every file holding
   the version agrees, then tags the merge commit `vX.Y.Z` and starts the
   release workflow. Any other commit to `main` releases nothing, even one
   that edits the changelog's version headings.
   Where a ruleset protects `v*` tags, the GitHub Actions app needs a
   bypass for creating them, or `tag.yml` is refused.
4. **Publish.** `.github/workflows/release.yml` runs all of CI on the tag,
   then publishes every artefact (part 2) and a GitHub release whose notes
   are that version's changelog section.
5. **Documentation.** The documentation site reads the tags: a new minor
   gets its own documentation version, a patch updates the docs of its
   minor.

A published version is never changed or reused. A broken release is fixed
by the next patch; a dangerous one is also yanked or deprecated on the
registries.

## Part 2: hone-music-video

### What is released

One Python package, `hone-music-video`, on PyPI (`pip install hone-music-video`, extras `separate` and
`align`), with the `hone-music-video` command, and a GitHub release with the same files and the changelog
section. The version is written in one place, `__version__` in `src/hone_music_video/__init__.py`;
`pyproject.toml` reads it. It requires `hone-flow>=0.1` and `hone-models>=0.1`; raising either lower
bound, or needing a new major of either, is a release decision here too.

### The public surface

1. **The Python API** (design §2.4): the names in `hone_music_video.__all__` (`create_project`, `start`,
   `resume`, `approve`, `reject`, `remake`, `assemble`, `export`, `costs`, the records, `Settings`,
   `Dashboard`, ...), the stage and gate names in `STAGES` and `GATES`, and the error classes in
   `errors.py` with what they mean.
2. **The `Models` port** (`hone_music_video.ports`: `Models`, `Generated`, `ImageInfo`): how every stage
   calls a model. Another implementation must still pass `hone_music_video.testing.check_models`;
   changing the port is breaking.
3. **The project folder** (design §4, `docs/README.md`): `project.json`, `input/`, `events.jsonl`,
   `runs/`, `current/` and the records in it, all with `format_version: "1"`. A new version opens,
   resumes and remakes projects written by every earlier version of the same major; a new optional
   field is minor and keeps `format_version`.
4. **The frame project file** (design §9, `frame/projects/<id>/project.toml` and `frame/shots.json` in a
   project, its format in `data/frame_guide/project-file.md`): the items and fields an owner edits by
   hand or with `frame edit`. A file a user wrote or edited must still import.
5. **Settings** (design §2.3, `docs/settings.md`): every key, its default and its range; unknown keys
   are refused, so removing or renaming one is breaking. The environment variables (`HONE_MV_NOTIFY_URL`,
   `HONE_MV_NOTIFY_KIND`, `HONE_MV_DASHBOARD_URL`, `HONE_FRAME_HOME`; `docs/operations.md`).
6. **The command line** (`docs/cli.md`): commands, flags, defaults and exit codes.
7. **The dashboard's HTTP API** (design §13.1, `docs/dashboard.md`): the routes under `/api/`, their
   answers and statuses, including the frame routes under `/api/projects/<id>/frame/`. The page itself
   is not, only what it does.
8. **The files for editors** (design §12.1): `edit.xml` and `edit.edl` open in DaVinci Resolve and
   Premiere.
9. The extras and the supported Python versions in `pyproject.toml`.

**Defaults that change outputs** (a default model in design §3.2, a planning prompt in
`data/prompts/`, the packaged `data/models.toml` and `data/workflows/`, the limits the planner is told)
change the video a user gets from the same song: such a change is minor and its changelog entry says so.

**Experimental**: the scenes the Hone Frame way (changes 0027 to 0033: the `hone_music_video.frame`
package, the `frame` commands, the Scenes view and its routes) are marked experimental in the README.
While they are, a change to them is minor and its changelog entry says so; the project file a user
wrote must still import.

Not on the public surface: modules starting with `_`, names not exported, the dashboard's HTML, CSS and
JavaScript (`dashboard_page/`), the frame guide's wording, log and event wording, examples and tests.
`hone_music_video.testing` is public, for other packages' tests.

### Where to check a change

| Surface | Look at |
|---|---|
| Python API, errors | `src/hone_music_video/__init__.py`, `src/hone_music_video/errors.py`, design §2.4 |
| Models port | `src/hone_music_video/ports.py`, `src/hone_music_video/testing/contract.py` |
| Project folder, records | `src/hone_music_video/project.py`, `src/hone_music_video/records.py`, design §4 |
| Frame project file | `src/hone_music_video/frame/project_file.py`, `src/hone_music_video/frame_toml.py` |
| Settings | `src/hone_music_video/settings.py`, `docs/settings.md` |
| Command line | `src/hone_music_video/cli.py`, `src/hone_music_video/_cli_frame.py`, `docs/cli.md` |
| HTTP API | `src/hone_music_video/_dashboard_api.py`, `src/hone_music_video/_dashboard_frame.py` |
| Defaults that change outputs | `src/hone_music_video/data/`, design §3.2 and §8 |
| Extras, Python versions | `pyproject.toml` |
