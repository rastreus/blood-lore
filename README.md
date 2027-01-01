# blood-lore

[Lore](https://github.com/EpicGames/lore), from Blood.

Blood bindings for Lore, the version control system from Epic Games. They call Lore's own C library. This is not a port of Lore, it doesn't run the `lore` command, and it isn't affiliated with or endorsed by Epic Games.

The [Phase 1 bindings](docs/PHASE1.md) provide generated raw C declarations, a repackaged native archive, and the Slice 1 core Blood API (errors, hardened event pump, IDs/metadata, repository create/open, stage/unstage/stage_move, commit, status, history). Slice 2 adds push, clone, sync, revision specifiers and caller-thread progress and log callbacks. Slice 3a adds revision lookup, ancestry, paged history, file history and diffs. Slice 3b adds branches, branch diffs, merges, conflict reporting and resolution, revert, and cherry-pick. The Phase 0 spike remains intact.

For agents: read [AGENTS.md](AGENTS.md) before working in this repository, or point consumer agents at [skill/SKILL.md](skill/SKILL.md) to use `blood-lore` in another Blood project.

## Pins

| | Version | Where |
| --- | --- | --- |
| [Blood](https://blood-lang.org) | 0.0.30 | `workspace.blood` |
| Lore, repackaged for Blood | 0.16.0 | `ffi.archives` in `lore/package.blood`, by SHA-256 |
| Lore, as Epic Games publishes it | 0.16.0 | `fetch-lore.sh`, by SHA-256 |

[lore-swift](https://github.com/mattt/lore-swift), which covers nearly all of the C API, is the implementation to mirror.

## Use it from another project

You need an Apple silicon Mac with macOS 15 or later, Xcode Command Line Tools and Blood 0.0.30. You don't need this repository checked out, Python, or the `lore` command.

Add the package by Git URL. `COMMIT` is a full commit SHA from this repository, no older than the one that added `ffi.archives`:

```sh
blood pkg add github:rastreus/blood-lore@COMMIT --path lore --allow-ffi --allow-callback blood_lore_event
```

That writes this dependency to `package.blood` and the commit and content hash to `package.lock`:

```blood
Dep {
    name: "lore"
    source: .Git { url: "https://github.com/rastreus/blood-lore.git", rev: "COMMIT", path: "lore" }
    allow_ffi: true
    allow_callbacks: ["blood_lore_event"]
}
```

`allow_ffi` lets the package call C. `blood_lore_event` is the one function Lore calls back, and Blood won't lock the package until you approve it. In your `main`, `provide { lore.Live }` and call the API as [examples/quickstart/main.blood](examples/quickstart/main.blood) does. That program needs `caps: [.Env, .Stdio, .Fs]` in its own manifest.

Blood links Lore's library but doesn't copy it, and the program looks for it in `lib/` beside itself. Copy it there after building:

```sh
blood build app.main -o out/app
lore=${BLOOD_PKG_CACHE:-$HOME/.cache/blood/v1/pkgs}/native/b1f3b9f3d4537802c293b9c12e560e23b36fc4b017d056e7763a92441dad60d6
mkdir -p out/lib
cp "$lore/lib/liblore.dylib" "$lore/LICENSE.txt" "$lore/THIRD-PARTY-NOTICES.txt" out/lib/
out/app
```

Without that copy the program stops with `Library not loaded: @rpath/liblore.dylib`. `blood run` always stops there, because it builds into Blood's cache. Ship the two notices with the library.

| Command | What it fetches |
| --- | --- |
| `blood pkg add`, `blood pkg lock` | This repository, from Git. Not Lore's library. |
| `blood check` | Nothing more. |
| the first `blood build`, or `blood pkg fetch` | The 21 MB archive from this repository's `liblore-v0.16.0` release, checked against the SHA-256 in `lore/package.blood`. |
| later builds, in any project | Nothing. The archive is cached by its digest. |

## Compare revisions

Given a repository with commits on main, inspect changes since its first revision.

```blood
let base = lore.RevisionSpecifier.number(1, "main")
let head = repo.revision(lore.RevisionSpecifier.latest("main"))?
let tip = lore.RevisionSpecifier.id(head.id)
let revisions = repo.history_between(base, tip)?
let files = repo.diff(base, tip, lore.DiffOptions { patches: true })?
for file in files {
    if file.modified() { std.sys.Stdio.eprintln("Modified ${file.change.path}") }
    if file.patch is .Some(text) { std.sys.Stdio.eprintln(text) }
}
```

Ranges follow the first parent, newest first, excluding the base. Use `history_page` and its `next` options to fetch a page at a time. For binary assets, omit the diff options to get actions, paths and content addresses without generating patches. See the [consumer examples](skill/SKILL.md#compare-asset-revisions-slice-3a) and [verified findings](docs/PHASE1.md#slice-3a-revisions-history-and-diffs).

## Branches and merges

Create branches, preview conflicts with `branch_diff`, merge branches, inspect typed `MergeConflict` entries, resolve by side or custom content, commit, or abort:

```blood
let _ = repo.create_branch("feature")?
let _ = repo.switch_branch("main")?
let merged = repo.merge_branch("feature", lore.MergeOptions { message: .Some("Merge feature") })?
if merged.has_conflicts() {
    let paths = merged.conflict_paths()
    let _ = repo.resolve_conflicts(paths, .Theirs)?
    let _ = repo.commit("Resolve feature merge")?
}
```

`sync()` can leave a repository in a conflicted merge (`SyncResult.has_conflicts == true`, `revision_number == 0`). Use `merge_conflicts()`, `resolve_conflicts(...)`, and `commit(...)` (or `abort_merge()`) to finish or roll back. On Lore 0.16.0 sync-staged merges, `.Mine` and `.Theirs` are inverted relative to the `~mine` and `~theirs` sidecar files: see [Slice 3b notes](docs/PHASE1.md#slice-3b-branches-and-merges).

## Remote operations

Create the source with a repository URL as its name and an online configuration. Inside a function with `lore.Capi`, `lore.Sys` and `std.sys.Stdio` available, a first push and checkout look like this once the source has a commit.

```blood
let sent = source.push()?
lore.configure_logging(lore.LORE_LOG_LEVEL_INFO)?
let copy = lore.Repository.clone_with(url, path, lore.Repository.CloneOptions {}) { event =>
    match event {
        .Progress(p) => std.sys.Stdio.eprintln("Cloned ${p.files_cloned} of ${p.files_to_clone}")
        .Log(entry) => std.sys.Stdio.eprintln(entry.message)
    }
}?
let synced = copy.sync(lore.SyncOptions {
    revision: .Some(lore.RevisionSpecifier.latest(sent.branch))
})?
```

Use `Repository.Config { offline: false, event_interval_ms: 50 }` for an online source with a 50 ms interval. Zero lets Lore choose. Clone defaults to online and a local store. The plain calls are `push`, `Repository.clone_from` and `sync`. Their `push_with`, `Repository.clone_with` and `sync_with` counterparts deliver live updates and return the same result after the pipe drains. Keep callbacks short. An online `sync` still succeeds when the server can't be reached, using the revisions already held locally, so check `SyncResult.server_answered` before treating it as up to date. `push` and clone fail with `Disconnected` instead. See [the round trip](tests/integration/server.blood) and [Slice 2 notes](docs/PHASE1.md#slice-2-remote-operations).

## Build and run

You need an Apple silicon Mac with macOS 15 or later, Xcode Command Line Tools, Python 3.9+ and Blood 0.0.30. The first run downloads two 21 MB archives: Lore's own release, which `fetch-lore.sh` unpacks into `lore/vendor/`, and the repackaged one pinned in `lore/package.blood`, which Blood links. You don't need Rust, a Lore server or the `lore` command.

```sh
sh examples/quickstart.sh
```

To check a change:

```sh
export PATH="$HOME/.blood/bin:$PATH"
sh fetch-lore.sh                               # once, and again when the Lore pin moves
python3 tools/generate.py --check              # omit --check to regenerate declarations and tests
blood check lore spike quickstart integration
blood lint lore spike quickstart integration
blood test lore --engine vm                    # struct layouts, errors, IDs, and event decoders
sh spike.sh                                    # Phase 0 spike
sh examples/quickstart.sh                      # Slice 1 API walkthrough
sh test-native.sh                              # real-library integration suite
```

### Local server test

Place Epic’s `loreserver-v0.16.0-aarch64-apple-darwin.tar.gz` under `build/` or set `LORESERVER_ARCHIVE` to its local path. With the library already cached, run `python3 test-server.py`. It verifies the archive, starts a temporary server on loopback, runs Blood against it, stops it, and runs Blood again to check what each call does without it. The runner never fetches the server. Last verified 2027-01-01 on Blood 0.0.30: see [what it proves](docs/PHASE1.md#verification).

## Layout

- `lore/`: the bindings. Clang supplies the declarations in `capi.blood` and layout checks in `capi_tests.blood`. `events.blood` pumps events from Lore's threads over a pipe. `error.blood`, `ids.blood`, `types.blood`, `decode.blood`, `library.blood`, `call.blood`, and `repository.blood` provide the Slice 1 core API, with VM unit tests in `*_tests.blood`. `remote.blood` implements Slice 2. `revisions.blood` and `diff.blood` implement Slice 3a. `branches.blood` and `merges.blood` implement Slice 3b.
- `examples/quickstart/`: end-to-end walkthrough of the Slice 1 API.
- `tests/integration/`: native real-library integration suite (workaround while `blood test --engine native` cannot stage `liblore.dylib` beside its cached runtime dylib).
- `spike/`: the Phase 0 program.
- `skill/SKILL.md`: agent skill for consuming `blood-lore` in other Blood projects.
- `AGENTS.md`: guide for agents working in this repository.
- `docs/SPIKE.md`: what the spike found, and the shape it recommends for Phase 1.
- `docs/PHASE1.md`: generated declarations, repackaged archive, API notes through Slice 3b and Slice 4 handoff.
- `fetch-lore.sh`: rebuilds the Blood native archive in `build/` from Lore's release and installs it under `lore/vendor/`, which supplies the generator's header and the library the scripts copy beside each program. Both directories are ignored.

## Plan

0. **Spike.** Done: see [docs/SPIKE.md](docs/SPIKE.md).
1. **Core bindings**, in the order lore-swift covers the API:
   1. errors, create, stage, commit, status — **Done**: see [docs/PHASE1.md](docs/PHASE1.md)
   2. push, clone, sync with progress and logs — **Done**: verified against a live `loreserver` 0.16.0 on 2027-01-01
   3. **Done** — revisions, history and diffs (3a); branches and merges (3b)
   4. **Next** — metadata and dependencies
   5. revision trees and the content store
   6. locks, notifications, authentication
   7. links, layers, shared stores, the background service, maintenance
2. **Provenance and in-memory commits.** A Blood-idiomatic layer for recording how a file was made, and for committing bytes that never touch a working tree.
3. **Integration demos**, with bloodshot-style assets and blood-sound renders.

## License

MIT, see [LICENSE](LICENSE). Lore is also MIT, copyright Epic Games, Inc.: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
