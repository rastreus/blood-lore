# Phase 1 foundation

[Phase 0](SPIKE.md) proved the offline workflow. The same spike now calls generated operations on Blood 0.0.30 with Lore 0.16.0 on macOS arm64. For repository rules and commands see [AGENTS.md](../AGENTS.md); for using `blood-lore` in downstream Blood projects see [skill/SKILL.md](../skill/SKILL.md).

## Regeneration

Run from the repository root with Python 3.9+ and Apple clang.

```sh
sh fetch-lore.sh
python3 tools/generate.py
python3 tools/generate.py --check
```

The generator reads `lore/vendor/include/lore.h` directly with clang targeting arm64 macOS 15. It uses the JSON AST for types, signatures and enum values, advancing implicit enumerators from the last explicit value. Clang's record layouts supply sizes, alignments and field offsets. The generator checks the version, macro definitions and coverage counts. The check mode compares both outputs without writing them.

- `lore/capi.blood` declares all 356 functions, including 172 synchronous and 172 asynchronous operations plus 12 utilities. Drop the `lore_` prefix to get the service method, for example `Capi.repository_create_async`. The package passes configuration structs by pointer and the callback by value. Typedefs resolve to their underlying types. Pointer fields hold 64-bit addresses. The 424 constants include 423 values from 25 enums (262 event tags) and the interface version.
- `lore/capi_tests.blood` checks every named struct's size, alignment and field offsets for 524 structs. The original two spike tests remain in `lore/spike_layout_tests.blood` with their independent expected values. Run `blood test lore --engine vm`.
- Argument defaults zero every byte, including explicit padding. Keep borrowed byte buffers alive until COMPLETE. String copying in `receive` uses `texts_at` and a separate nested-array path for shared stores and service status. Extend that code before using new pointer-bearing events. A copied address expires when the callback returns.

### Four marked skips

No function is skipped. Search for `// SKIP` in the generated file.

| C construct | Blood representation and reason |
| --- | --- |
| `lore_metadata_t` anonymous union | Aligned storage of 48 bytes. The tag determines which member can be read safely. |
| `lore_event_t` anonymous union | Aligned storage of 296 bytes. The callback must select by tag and copy live data before returning. |
| `LORE_STORE_INVALID` | C compound literal macro. Use the zero-initialized `Store {}`. |
| `LORE_REVISION_TREE_INVALID` | C compound literal macro. Use `RevisionTree {}`. |

## Native archive

The upstream archive is flat. The spike already arranged files locally under `lore/vendor/`. The fetch script now verifies the same upstream SHA-256, repacks the four files with normalized tar metadata and installs from that archive. The archive root and `lore/vendor/` have the same contents.

```text
lib/liblore.dylib
include/lore.h
LICENSE.txt
THIRD-PARTY-NOTICES.txt
```

The script prints the SHA-256 of `build/blood-liblore-v0.16.0-aarch64-apple-darwin.tar.gz` and says so if it isn't the pinned one. `lore/package.blood` pins the published copy of that file:

```blood
archives: [Archive {
    target: "macos-arm64"
    url: "https://github.com/rastreus/blood-lore/releases/download/liblore-v0.16.0/blood-liblore-v0.16.0-aarch64-apple-darwin.tar.gz"
    sha256: "b1f3b9f3d4537802c293b9c12e560e23b36fc4b017d056e7763a92441dad60d6"
}]
```

What Blood 0.0.30 does with it:

- `blood pkg lock` and `blood check` don't touch the archive. The first `blood build` downloads it, or `blood pkg fetch` does so ahead of time. It lands in `native/<sha256>/` in the package cache, and later builds in any project reuse it.
- The pin applies to builds in this repository too. Once a package declares `archives`, Blood won't link without the archive, even if `lib_dirs` names a directory that has the library. So `lib_dirs: ["vendor/lib"]` is gone: it did nothing here, and made the linker warn about a missing directory in every consumer.
- `lore/vendor/` still supplies the header for `tools/generate.py` and the library that `spike.sh`, `examples/quickstart.sh` and `test-native.sh` copy beside the programs they build.
- Blood doesn't copy the library beside a program it builds. A consumer copies it from the package cache, with both notices: see [the README](../README.md#use-it-from-another-project). `blood run` can't work for the same reason. Blood could fix both by copying the dylibs from a package's `archives` into `lib/` beside its output.

When the Lore version moves, run `fetch-lore.sh`, publish the new file from `build/` under a new release tag, then change `url` and `sha256` together. Never replace a published file: older commits still pin its digest.

The offline spike exercises eight symbols. Layout checks and symbol coverage alone do not verify the behavior of other calls.

## Slice 1: core bindings

Ported from `lore-swift` into idiomatic Blood, targeting offline-first local workflows (the shape `bloodshot` needs first). No C shims, no `std.Unsafe`, and no `lore` CLI calls were added. `lore/capi.blood` and `lore/capi_tests.blood` remain untouched and generator-clean.

### Public API surface

- **Library & layer** (`lore/library.blood`): `INTERFACE_VERSION`, `Live` (`{ Capi, Sys }`), `version()`, `user_directory()`, `shutdown()`.
- **Errors** (`lore/error.blood`): `Error { code, kind, message, trace }`, `Error.TraceLocation`, `Error.Kind` (42 named Lore codes + `PathIgnored` + `Other`), `Error.Category` (9 registry ranges + `Other`), `Error.from_code`, `Error.with_trace`, `Error.category`, `impl std.Show for Error`.
- **Event pump** (`lore/events.blood`): hardened `receive` (null/zero-length guards, `LORE_EVENT_COMPLETE` trace copying, binary metadata blob copying, `LORE_EVENT_FILE_UNSTAGE_FILE`, `LORE_EVENT_REPOSITORY_STATUS_FILE.from_path`, `LORE_EVENT_REVISION_INFO_DELTA`), 16-byte frame header, lossy UTF-8 decoding in `next`, EOF-safe `take`, `Pump.open_or_fail()`, `Pump.each(move p, on_event)` (infallible caller-thread callback, always drains to `END`), and `Pump.collect(move p)`. Legacy `Pump.wait` and `Failure` stay in place for `spike/`.
- **IDs & metadata** (`lore/ids.blood`): `RevisionId`, `BranchId`, `RepositoryId`, `ContentAddress` (`Copy`, `Eq`, `std.Hash`, `std.Show`, `from_bytes`, `from_hex`, `to_hex`; pure-Blood hex via `std.enc.hex_digit_lower` so VM tests run without SIMD/runtime intrinsics), and `MetadataValue` (7 variants + `as_str`/`as_u64`/`as_bool`).
- **Domain types** (`lore/types.blood`): `StoreLocation`, `FileAction`, `NodeKind`, `MergeSide`, `FileChange`, `StageOptions`, `StageResult`, `FileStatus`, `StatusOptions`, `Status`, `Revision` (`message`, `timestamp_ms`, `creator`, `committer`), `HistoryOptions`.
- **Repository** (`lore/repository.blood`): `Repository.Config`, `Repository.CreateOptions`, `Repository.create`, `Repository.open`, `Repository.stage`, `Repository.stage_with`, `Repository.stage_move`, `Repository.unstage`, `Repository.commit`, `Repository.status`, `Repository.status_with`, `Repository.history`, `Repository.history_with`.

### Deliberate changes from `lore-swift`

| Area | `lore-swift` | `blood-lore` | Why |
| --- | --- | --- | --- |
| Concurrency | `async throws` + `AsyncThrowingStream` | Blocking pipe + linear `Pump.each` / `Pump.collect` | Matches Blood's ownership model with zero shared memory between Lore's worker threads and Blood, and guarantees pipe cleanup on every exit path. |
| Errors | `LoreError` with `Code` struct | `Error { code, kind, message, trace }` | Idiomatic Blood `fails { lore.Error }`: callers match `Error.Kind` variants while `code` preserves unnamed/future Lore numeric codes verbatim. |
| `Repository.open` | Value-only `init(path:)` | Validating `Repository.open(path, config)` | Fails fast with `RepositoryNotFound` (89) on bad paths, normalizes to an absolute path, and caches `RepositoryId` for multi-repo commit event matching. |
| Defaults | `offline: false`, `StoreLocation.automatic` | `offline: true`, `StoreLocation.Local` | Slice 1 is local/offline-first; avoids touching a server or global shared-store config unless asked. |
| Ignored paths | Silent on `LORE_EVENT_PATH_IGNORE` | `stage` fails with `Error.Kind.PathIgnored`; `stage_with(allow_ignored: true)` returns `StageResult.ignored` | Enforces the spike finding that Lore can return status 0 while ignoring paths. |
| Status counts | Not exposed | `Status.tree_directories`, `Status.tree_files` | Exposed directly by `LORE_EVENT_REPOSITORY_STATUS_COUNT` (used by `spike` and useful to asset pipelines). |
| `blood-anything` CLI | Scalar-function port tool | Manual port following `blood-anything` discipline | `blood-anything`'s automatic CLI targets pure scalar functions, not Swift+C FFI bindings; we preserved behavioral parity, recorded findings against real Lore 0.16.0, and kept pure decoders unit-tested under the VM. |

### Verified Lore 0.16.0 behaviors (Slice 1)

- With `working_directory` pinned to the repository root, staging a missing path fails inside Lore itself with `code -1 (Kind.Internal): Invalid path <name>` for both `scan: true` and `scan: false`.
- Staging a path outside the repository (absolute or `../...`) causes Lore to return status 0 with `LORE_EVENT_PATH_IGNORE`; `Repository.stage` turns that into `Error.Kind.PathIgnored` and `Repository.stage_with(allow_ignored: true)` returns it in `StageResult.ignored`.
- `.loreignore` skips matching files when staging `["."]`.
- In an offline repository with `HOME` isolated, committing with `identity: .None` succeeded in Lore 0.16.0 with no `created-by` metadata rather than failing with code 110 (`MissingIdentity`). `Error.Kind.MissingIdentity` is still mapped for configurations/servers that enforce it.

### Native test runner status

`blood test lore --engine native` is still blocked in Blood 0.0.30: the test runner links a cached `libblood_rt_dev.dylib` under `~/.cache/blood/v1/ws/.../dev-provider/<hash>/` referencing `@rpath/liblore.dylib` without staging `lib/liblore.dylib` beside it. `DYLD_LIBRARY_PATH` and `DYLD_FALLBACK_LIBRARY_PATH` do not propagate into the runner's dyld lookup. Until Blood supports staging native package dylibs for tests:

- Pure-Blood and ABI layout tests run via `blood test lore --engine vm`.
- Real-library integration tests run via `sh test-native.sh` (`tests/integration/`), which copies `liblore.dylib` into `build/lib/` beside the built test binary.

## Slice 2 remote operations

The manual port follows lore-swift’s `Repository+Remote.swift`, `Repository+Create.swift`, `RevisionSpecifier.swift` and the log dispatch in `Library.swift`. Blood 0.0.30’s porting tool has no Swift FFI frontend. The reference integration cases informed the assertions in `tests/integration/server.blood`.

| Plain call | With live updates | Result |
| --- | --- | --- |
| `repo.push(options)` | `repo.push_with(options) { update => … }` | `PushResult` with remote, branch, optional sent revision and number, count and already-pushed flag |
| `Repository.clone_from(url, path, options)` | `Repository.clone_with(url, path, options) { update => … }` | `Repository` validated by offline open, including its cached ID |
| `repo.sync(options)` | `repo.sync_with(options) { update => … }` | `SyncResult` with optional revision, number, merge and conflict flags, and whether the server answered |

Plain calls accept omitted options. `PushOptions` selects a branch and optionally allows a fast-forward merge. `Repository.CloneOptions` selects a store, configuration and revision. `SyncOptions` selects a revision and optionally discards local changes. Defaults preserve local changes and use the latest revision on the current branch (default branch for clone). Blood rejected `Repository.clone` with `not_built_yet: ownership`, hence `clone_from`.

- `RevisionSpecifier.number(2, "main")` produces `main@2`, `latest("main")` produces `main@LATEST`, and omitting the branch gives `@2` or `@LATEST`. `id(revision.id)` uses the full hash. Use `RevisionSpecifier { raw: text }` for other Lore syntax such as `branch@hash`. Lore parses it.
- Swift streams finish with a result event. Blood calls block and return that result directly. The infallible callback receives `Update<T>` values in order, either `.Progress(T)` or `.Log(LogEntry)`. `PushProgress` counts fragments and bytes, `CloneProgress` counts files and bytes, and `SyncProgress` counts updates, deletions and bytes written. Counts stay unsigned. Clone includes the final count from CLONE_END. A quick operation can finish between periodic reports. `Repository.Config.event_interval_ms` sets the cadence, with zero selecting Lore’s default.
- Push filters link and layer results using the flags and cached repository ID while forwarding all fragment progress. Sync prefers the last resulting revision and falls back to the target when already up to date.
- `configure_logging(LORE_LOG_LEVEL_DEBUG)` sets process-wide severity. Use `LORE_LOG_LEVEL_NONE` to disable. The hook is per call, avoiding Swift’s global handler and lock. `Pump.each_including_logs` shares the drain loop with `Pump.each`. Raw callers can use `event.log_entry()` for level, category, timestamp, location and message. Plain calls and Slice 1 helpers still discard logs. All decoding and host work runs on the reader thread after `receive` copies the payload. A slow callback can fill the pipe and stall Lore.
- Clone defaults to online with a local store. Create and open keep their offline defaults. Use `offline: false` and the full repository URL as the create name for an online source. Sync honors offline mode. In direct probes Lore 0.16.0+3224 returned `111 No remote configured` for push without a remote and `28 Disconnected from server` for clone with the offline flag and a closed loopback port. The binding rejects explicit offline push and clone with `InvalidArguments` before starting either call.

### Verification

`sh test-native.sh` exercised real offline sync by number, ID (no-op) and latest, with progress and copied debug logs, plus push without a remote and the offline guards. VM tests exercise interleaved push results, both clone count layouts, large counters, sync flags, logging and specifier formatting.

`python3 test-server.py` requires the local server archive named in the README. The SHA-256 from lore-swift’s release script is `d1b34e49ed2e888c38aae05e5e8bb8139525ecf2682195aed9a57041a66bf0ce`. The test binds QUIC, gRPC and HTTP to 127.0.0.1, checks readiness and runs a separate Blood process with isolated HOME and stores.

**Verified 2027-01-01** against Epic's `loreserver` 0.16.0 on macOS arm64 with Blood 0.0.30. One run proves:

1. A repository created in Blood pushes main@1. The result carries the commit's ID, and a repeat push reports it as already pushed.
2. A clone at main@1 has the same repository ID, revision ID and file bytes, with a complete final file count.
3. After a second commit and push, the clone syncs to main@LATEST. The ID, number 2, file bytes and clean status all match, `server_answered` is true, and a repeat sync returns the same result.
4. The runner stops the server and starts a new Blood process on the same repositories. Sync stays at main@2 with `server_answered` false, push and clone fail with 28 (`Disconnected`), and a commit made meanwhile is kept.

### Verified Lore 0.16.0 behaviors (Slice 2)

Every item below now has a live regression test in `tests/integration/server.blood` (`python3 test-server.py`), verified 2027-01-01 against `loreserver` 0.16.0 on macOS arm64.

- **An online sync succeeds when the server is down.** Lore returns status 0 and resolves the target from local history. The first version of the binding dropped the flags that say so, which made this look like being up to date. `SyncResult.server_answered` now reports `remote_authorized` from `LORE_EVENT_REVISION_SYNC_TARGET`. The neighboring flags don't work for this: `remote_available` was 1 with the server down, and `local` was 1 on online syncs whose revisions were already held. `Status.remote_available` was false with the server down.
- **Confirmed:** pushing after someone else has pushed fails with `41 The branch's latest revision has moved on; sync to bring in its new revisions` (`BranchAdvanced`). Without conflicts, the sync that follows commits the merge itself: it returned `revision_number: 3` with `is_merge: false`, `has_conflicts: false`, and two parents on the resulting revision, and the next push worked.
- **Confirmed:** with `allow_fast_forward`, that push succeeds. The server makes a new revision, so `PushResult.revision` differs from the local commit, and the local repository stays on its own commit until the next sync.
- **Confirmed:** a sync with conflicting edits to one file succeeds with `is_merge: true`, `has_conflicts: true`, `server_answered: true`, and `revision_number: 0`. Slice 3b resolves and aborts these merges directly (see [Slice 3b](#slice-3b-branches-and-merges)).
- **Confirmed:** pushing before the first commit fails with `-1 reconciling branch history: failed to find a branch point` (`Internal`). Pushing an unknown branch fails with 87 (`BranchNotFound`).
- **Confirmed:** cloning a repository the server doesn't have fails with 79 (`NotFound`), not 89 (`RepositoryNotFound`). Cloning into a directory that already has one fails with 58 (`RepositoryAlreadyExists`).

## Slice 3a revisions, history and diffs

The manual port follows lore-swift’s `Repository+Revisions.swift` and `Repository+Files.swift`. All repository reads honor the caller’s offline configuration and propagate `lore.Error`. Default revision arguments denote the working copy’s current revision. Use `RevisionSpecifier.latest()` to ask for the branch tip.

| Call | Behavior |
| --- | --- |
| `revision(spec)`, `revision_detail(spec)` | Resolve the ID, number, ordered parent IDs and typed metadata. Detail adds `RevisionDelta` entries with a `FileChange`, size, modified and merged flags relative to the first parent. Directories are included. |
| `find_revision(query)` | Search the current branch’s first-parent history by positive `.Number(n)` or `.Metadata { key, value }`. Omit the value with `.None` for key search. Return the newest matching revision or `.None`. |
| `first_parent(rev)`, `parents(rev)` | Resolve a loaded revision’s parent IDs in Lore order. A root yields `.None` and an empty vector respectively. |
| `is_ancestor(base, tip, first_only)` | Inclusive reachability, following both merge parents unless first_only is true. Iterative traversal visits each distinct ancestor at most once, with a revision lookup per visited node. |
| `history_page(options)` | Return `HistoryPage { revisions, next }`. Pass next back unchanged. The page size defaults to 50 and accepts 1 through 4294967294. One extra entry supplies the next start ID without repeating the boundary or chasing a moving tip. Date and only_branch carry forward. |
| `history_between(base, tip)` | Return the first-parent range (base, tip] newest first, in requests of up to 129 entries including lookahead. Equal endpoints give an empty vector. A base outside that chain fails with InvalidArguments. |
| `file_history(path, options)` | Return `FileRevision` entries with revision metadata, change, size and content address. Options include start specifier, branch, positive limit and initial search depth. |
| `diff(source, target, options)` | Return `FileDiff` entries with action, node kind, current and previous paths in `change`, old and new addresses, and optional patch. Paths default to all. Request patches explicitly, with context_lines (default 3), ignore_whitespace_eol and ignore_whitespace_inline. |

`history_updates`, `history_between_with`, `is_ancestor_with` and `file_history_with` deliver `Update<HistoryProgress>` with revision counts. Ancestry reports visited nodes. Range counts exclude the base and lookahead. `diff_with` counts entries via `Update<DiffProgress>`. These counts come from the binding. Calls using the log-aware pump also forward logs, while individual revision lookups discard logs. Keep callbacks short. For bounded memory, consume history pages individually. A range still accumulates its whole result.

### Verified Lore 0.16.0 behaviors (Slice 3a)

Verified on 2027-01-01 with 0.16.0+3224. The shared native and loopback cases are in `tests/integration/revisions.blood`.

- Direct lookup of `@9999` on the two-revision fixture returned 88 (`RevisionNotFound`), message `revision not found: @9999`. The number search instead failed with `-1 no revision found`. Like Swift, the binding maps only that internal error and message to a search miss.
- A page continuation with both the branch name and revision hash failed with `-1 cannot specify both revision and branch in history options`. History now rejects that combination as InvalidArguments. The cursor uses the hash alone and retains only_branch.
- File history with length 1 on a file edited twice exceeded the requested length. The reader caps output and ignores trailing entries and their metadata while draining through END.
- A text edit returned Keep and distinct addresses. A whitespace-only edit with both whitespace flags set still returned a changed path and distinct addresses with no patch. The binary fixture returned the literal patch `Binary files differ\n`. The binding preserves Lore’s text, including the newline. Missing addresses on additions and deletions decode as `.None`.
- The loopback clone compared main@1 to pushed and synced main@2 and returned the expected removed and inserted text. A separate repository with non-overlapping changes on two clients produced a two-parent revision on sync. Both online and offline reads resolved the parents in order. The second parent was reachable only with all-parent traversal.

## Slice 3b branches and merges

The manual port follows `lore-swift`'s `Repository+Branches.swift` and `Repository+Merges.swift`. `lore/events.blood` copies strings for 17 additional branch/merge/revert/cherry-pick events; `lore/call.blood` adds `force_remote` to `build_globals`; `Status` exposes `merged_revision` (offset 120 in `LORE_EVENT_REPOSITORY_STATUS_REVISION`) and `Status.has_conflicts()`.

| Area | Public API | Behavior |
| --- | --- | --- |
| Branches (`lore/branches.blood`) | `Branch`, `Branch.Location`, `BranchInfo`, `SwitchBranchOptions`, `ArchiveBranchOptions` | Typed local/remote branch metadata and options. |
| | `branches(including_archived)`, `remote_branches()` | List local branches (optionally archived) or non-archived server branches (`force_remote: true`). |
| | `create_branch(name, category)`, `switch_branch(name, options)`, `branch_info(name)` | Create switches to the new branch; `branch_info` reads parent branch and branch point. |
| | `archive_branch(name, options)`, `protect_branch(name)`, `unprotect_branch(name)` | Lore archives branches instead of hard-deleting them (`DeleteCurrent` 48, `DeleteDefault` 49). Protect/unprotect require a server (`NoRemote` 111 offline). |
| | `reset_branch(revision, branch)`, `branch_latest_revisions(branch, limit)` | Move a branch's local latest pointer and list prior latest pointers newest first (limit >= 1). |
| Merges (`lore/merges.blood`) | `MergeConflict`, `MergeOptions`, `MergeResult`, `BranchDiffOptions`, `BranchDiffChange`, `BranchDiffConflict`, `BranchDiff` | Conflicts are returned as typed data (`base_path`/`mine_path`/`theirs_path` helpers for `~base`/`~mine`/`~theirs` sidecars). |
| | `branch_diff(source, target, options)` | Predict changes (including `auto_merged`) and conflicts between two branches (`auto_merge` defaults to `true`). |
| | `merge_branch(name, options)`, `merge_into(target, message, ignore_links)` | Local merge (auto-commits when clean and `committing: true`) and server-side merge into target branch. |
| | `merge_conflicts()`, `resolve_conflicts(paths, side)`, `unresolve_conflicts(paths)`, `restart_merge(paths)`, `stage_merged(paths)`, `abort_merge()` | Inspect, resolve (`.Merged`, `.Mine`, `.Theirs`), re-open, restart, re-stage, or abort an open merge or revert. |
| | `revert(spec, options)`, `cherry_pick(spec, options)` | Revert or cherry-pick a revision using the same `MergeResult` shape; `resolve_conflicts`/`abort_merge` dispatch to revert C APIs when `status.merged_revision` is `.None` (with `"Invalid merge type"` fallback to merge). |

### Verified Lore 0.16.0 behaviors (Slice 3b)

Verified on 2027-01-01 with Lore 0.16.0+3224 offline (`tests/integration/branches.blood`) and against `loreserver` 0.16.0 (`tests/integration/server.blood`):

- **`create_branch` on an empty repository** fails with `code -1 (Internal): Unable to create a branch without a previous revision, commit something first`. Duplicate branch fails with `57 (BranchAlreadyExists)`. Missing branch fails with `87 (BranchNotFound)` on `switch_branch`/`branch_diff` and `79 (NotFound)` on `branch_info`.
- **Archive protections**: archiving the active branch fails with `48 (DeleteCurrent)`; archiving the default branch fails with `49 (DeleteDefault)`. Unmerged remote branch (`temp-arch`) disappears from `remote_branches()` after `archive_branch`. **Quirk:** a branch (`feature`) that was previously passed to `merge_into("main", ...)` remained in `remote_branches()` (both on `bob` and a fresh clone) with `is_archived: false`, even though `LORE_EVENT_BRANCH_ARCHIVE` reported `local=1, remote=1` and `alice.branches()` hid it.
- **`Status.merged_revision` stays populated after a committed merge** (`is_some=true`). `assemble_merge_result` therefore only clears `source_revision` (for linked-repo stops) when `revision.is_none()`.
- **`merge_conflicts()` with no merge in progress** succeeds and returns 0 entries rather than failing. `resolve_conflicts`, `abort_merge`, and `stage_merged` with no merge fail with `-1 (Internal)`.
- **Conflict markers block `.Merged` resolution**: `resolve_conflicts(["a.txt"], .Merged)` skips a file that still contains conflict markers and returns `[]`.
- **Sync-staged merge `.Mine`/`.Theirs` inversion persists in Lore 0.16.0**: on a two-writer conflict staged by `sync()`, the sidecar files were `~mine='bob'` (local) and `~theirs='alice'` (server), while `resolve_conflicts(["shared.txt"], .Mine)` wrote `'alice'` and `.Theirs` wrote `'bob'`. Resolving by writing custom content and calling `resolve_conflicts(..., .Merged)` works as expected and produces the exact merged tree bytes on both writers after `commit`, `push`, and `sync`. `abort_merge()` cleanly restores Bob's pre-merge commit and file bytes.
- **Offline `merge_into("main", ...)` while on `main`** returned `code -1 (Internal): Cannot merge a branch with itself`. Online `protect_branch` caused pushes to fail with `NotAuthorized` (code 17).
- **`FILE_STAGE_FILE` text index**: resolving with `.Mine` or `.Theirs` emits `LORE_EVENT_FILE_STAGE_FILE` where text index `0` is `from_path` and index `1` is `path`; `collect_conflict_action_paths` reads index `1`.

## Slice 4 metadata and dependencies

The metadata design follows lore-swift’s `Repository+Metadata.swift`, `Repository+Revisions.swift`, `Repository+Branches.swift` and `Repository+Info.swift`. Dependency operations follow the three `lore_file_dependency_*_async` declarations in Lore 0.16.0 directly. All methods need `Capi` and `Sys` and fail with `lore.Error`. See the [render example](../skill/SKILL.md#provenance-commits-for-generated-assets).

### Typed metadata

Values use the same `Map<str, lore.MetadataValue>` as `Revision.metadata`. The map readers accept an optional final key and return a map even for one key. Use `.lookup(key)` for an optional value. Optional parameters below default to `.None`.

| Repository methods | Semantics |
| --- | --- |
| `revision_metadata(revision, key)`, `set_revision_metadata(values)`, `clear_revision_metadata()` | Read by optional `RevisionSpecifier`. Writes and clears act on the next commit only. |
| `file_metadata(path, key, revision)`, `file_metadata_list(path, revision)` | Return `Option<MetadataValue>` for one key or a map for the whole file. Omit the revision for the working state. |
| `set_file_metadata(paths, values)`, `clear_file_metadata(path)` | Stage the same record on multiple paths or clear a single file’s metadata. Stage the files before attaching records. |
| `branch_metadata(branch, key)`, `set_branch_metadata(values, branch)`, `clear_branch_metadata(keys, branch)` | Branch defaults to current. Use `.Some("main")` to name one explicitly. |
| `repository_metadata(key)`, `set_repository_metadata(values)`, `clear_repository_metadata(keys)` | Like branch metadata, values are mutable on the server. For both scopes, omitted keys clear all user keys, `.Some(["seed"])` selects keys and `.Some([])` is a safe no-op. |

The binding sorts keys and builds parallel text and format arrays. File writes repeat the entries for each path and pass a u32 count per path. Strings use the existing NUL-checked arena. Numbers are unsigned decimal, booleans are `true` or `false`, and fixed-size hashes and contexts use lowercase hexadecimal (32 and 16 bytes respectively). Readers handle all seven variants. As in Swift, the setters reject `.Binary` and `.Address` with `NotSupported` (9). The C header defines binary input here as a file path whose contents Lore stores by address. Raw bytes belong to the revision tree API.

### File graph

- `add_file_dependencies(path, dependencies, force)` and `remove_file_dependencies(path, dependencies)` take one source and a vector of `FileDependency { path, tags }` targets. Tags default to empty. A generated output points to its inputs. Add defaults to cycle checking. Pass `true` for force only to skip that check.
- `file_dependencies(paths, options)` returns a flat vector of `DependencyEntry { root, path, tags, depth }`. Root identifies the query file, including during recursive traversal. `DependencyOptions` defaults to the working view, direct dependencies, no tag filter. Set `revision`, `recursive`, `reverse` (dependents), `tags` or `depth_limit` (zero means unlimited).
- `receive` copies fixed strings and each nested tag string before returning to Lore. The tag array starts at byte 32 for add/remove entries and 16 for list entries. The reader groups entries between FILE and FILE_END and decodes depth at byte 32. No callback pointer is followed on the reader thread.

### Verified Lore 0.16.0 behaviors (Slice 4)

Verified 2027-01-01 with Blood 0.0.30, Lore 0.16.0+3224 and loopback loreserver 0.16.0. Both suites use [the same assertions](../tests/integration/metadata.blood).

- Before staging custom revision values, the default read returned the current revision’s metadata. After setting values, it returned just the staged record. Clearing before the first commit left an empty map. Staging again for main@2 put all six keys on that revision and none on main@1 or main@3. Explicit reads by ID and key matched the commit result.
- Two staged files received identical values. Clearing one left the other intact. A missing file key yielded `.None`. Adding dependencies introduced an extra `dependencies` key on the frame. Preserve that entry when comparing complete maps.
- The staged frame initially pointed to both scene and paint. Removing the untagged shortcut left `frame.png → world.scene → paint.png`. The first edge’s input tags `["scene", "input"]` came back as `["input", "scene"]`. Direct queries reported depth 0 and the scene’s `texture` tag. The same paint target in a recursive frame query had depth 1 and **no tags**. Reverse lookup found the scene. Closing the cycle from paint to frame failed offline with code 3 (`InvalidArguments`), message `invalid arguments: node 1 -> 2 -> ... -> 1`.
- Offline branch and repository reads returned built-in names. All four set/clear operations failed with `111 No remote configured` (`NoRemote`). An offline open of a configured clone also refused a branch write. The binding propagates Lore’s error and trace.
- After pushing through main@3, a fresh clone matched the full main@2 revision map, the frame map including graph data, all typed values and both tagged edges. The writer set branch and repository values directly on the server after push. The clone read them, selectively cleared seed while keeping scene, then cleared all user keys. Another fresh clone confirmed scene was gone from both scopes.

## Slice 5 revision trees and direct content access

The manual port follows `lore-swift`'s `ContentStore.swift`, `RevisionTree.swift`, and `Repository+Contents.swift`. Both `ContentStore` and `Tree` are `linear struct` handles: callers must consume them via `close` or `close_quiet`, so a handle cannot leak or be used after close. Blood's borrow/linear checker enforces handle cleanup on every `?` exit path.

### Public API surface

| Module | Types & functions |
| --- | --- |
| Content store (`lore/storage.blood`) | `ContentHash` (`from_bytes`, `from_hex`, `from_revision_id`, `bytes`, `to_hex`, `is_zero`, `Show`), `ContentChunk`, `ByteRange`, `ContentStore` (linear), `KeyType` (all 10 variants), `OpenOptions`, `PutOptions`, `PutResult`, `GetOptions`, `PublishedContent`, `SwapResult`, `Entry`, `ObliterationResult`. |
| | `Repository.open_store`, `ContentStore.open_in_memory`, `ContentStore.close`, `ContentStore.close_quiet`, `ContentStore.flush`. |
| | Immutable: `put`, `put_file`, `stored_content`, `get_into`, `get`, `get_chunks`, `get_file`, `copy_content` (renamed from `copy` because Blood reserves `copy`), `upload`, `obliterate`. |
| | Published (resolved): `publish`, `publish_file`, `get_published`, `get_published_into`, `get_published_chunks`, `get_published_file`. |
| | Mutable KV: `mutable_load`, `mutable_store`, `compare_and_swap`, `mutable_list`. |
| Revision trees (`lore/tree.blood`) | `Tree` (linear), `NodeId` (`root()`), `StagedAction` (`from_raw`, `Show`), `Node`, `Entry`, `WalkOptions`, `ResolvedPath`, `Info`, `Parent`, `NewNode` (`directory`, `file`), `Modification`, `Move`, `CommitOptions`. |
| | Load/close: `Repository.load_tree`, `Repository.load_empty_tree`, `ContentStore.load_tree`, `ContentStore.load_empty_tree`, `Tree.close`, `Tree.close_quiet`. |
| | Read/walk (no checkout): `info`, `resolve`, `node`, `path`, `children`, `lookup`, `walk` (deterministic pre-order depth-first sorted by `name`), `list`, plus one-shot `Repository.{walk_tree,list_tree,tree_node}`. |
| | Edit/metadata/commit: `add` (with `.Entry(idx)` batch parent chaining and reserved mode-bit check), `delete`, `modify`, `move_nodes`, `metadata`, `metadata_value`, `set_metadata` (all 7 `MetadataValue` variants including `.Binary` and `.Address`), `clear_metadata`, `commit`. |
| Repository contents (`lore/contents.blood`) | `FileHash`, `StoredContent`, `ObliterationResult`. |
| | `content_hashes`, `stored_content`, `stored_content_at`, `write_contents`, `write_contents_at`, `obliterate`, `obliterate_at`. |
| | Direct reads: `read_file`, `read_file_into`, `read_file_chunks`, `read_content`, `read_content_into`, `read_content_chunks`. |
| Errors & events | Added `Error.Kind` variants `InvalidAddress` (5), `InvalidNodeHierarchy` (8), `PayloadNotFound` (81), `Oversized` (118). Added `memchr` to `lore/package.blood` (`Sys.byte_ptr`) to pass stationary slice pointers with zero `std.Unsafe`. Extended `receive` with all Slice 5 `texts_at`, `blob_offset`, and `trace_offset` entries and 32 KiB stack-buffered `send_remote_bytes`. |

### Stationary buffers and honest copy accounting

No C shims and no `std.Unsafe` were added. Where Lore borrows caller memory (`lore_bytes_t` / `lore_bytes_mut_t`), `slice_ptr` obtains the slice start pointer via C11 `memchr(s, s[0], 1)` and `keep_bytes` / `keep_mut_bytes` pin the buffer past `Pump.each` through `LORE_EVENT_END`.

| Path | Blood copies / allocations | Why |
| --- | --- | --- |
| `put`, `publish` | **0 payload copies** | Passes stationary `Bytes { ptr, len }` straight to Lore and pins until `LORE_EVENT_END`. |
| `put_file`, `publish_file`, `get_file`, `get_published_file`, `write_contents{,_at}` | **0 Blood payload copies** | Lore reads/writes the filesystem directly. |
| `get_into`, `get_published_into`, `read_file_into`, `read_content_into` | **0 pipe payload copies** | Lore writes directly into caller's `mut dest` via `BytesMut`; rejects undersized or empty `dest` with `Oversized` (118). |
| `get`, `read_file`, `read_content` | **1 allocation, 0 pipe payload copies** | Queries fragment/node size first, allocates one `Vec<u8>`, then calls `get_into`. |
| `get_chunks`, `get_published_chunks`, `read_file_chunks`, `read_content_chunks`, `get_published` | **1 pipe copy per chunk** | `receive` streams Lore's leaf fragment through a 32 KiB stack buffer into the pipe (no heap copy inside `receive`); `next()` allocates one `Vec<u8>` per chunk (`get_published` pre-sizes once on `GET_HEADER` and copies chunks into it). |
| `Tree.set_metadata` (`.Binary`) | **1 owned copy (`pinned_blobs`)** | Copies binary metadata values into `pinned_blobs` so every payload stays stationary in contiguous memory across the async call through `LORE_EVENT_END` (revision metadata is capped at 1 MiB by Lore). |

### Binary and address metadata finding

Lore 0.16.0's `lore_revision_tree_metadata_set` accepts the tagged `lore_metadata_t` union directly, so **`Tree.set_metadata` / `Tree.metadata` round-trip all 7 `MetadataValue` variants including raw `.Binary` bytes and `.Address`** (verified offline and across `push` + `clone` on `loreserver`). Slice 4's text-based `Repository.set_revision_metadata` and `Repository.set_file_metadata` keep their `NotSupported` (9) rejection for `.Binary` and `.Address`, because Lore interprets binary text input there as a filesystem path and Lore 0.16.0 exposes no raw-bytes file-metadata setter.

### Verified Lore 0.16.0 behaviors (Slice 5)

Verified 2027-01-01 with Blood 0.0.30, Lore 0.16.0+3224, and loopback `loreserver` 0.16.0 (`tests/integration/storage.blood`):

- **4 MiB chunked transfer**: `ContentStore.open_in_memory` stored 4 MiB (`4 * 1024 * 1024` bytes) of deterministic xorshift32 bytes, read it back byte-identical via `get`, range `get_into` (`offset: 1500000, length: 131072`), and streaming `get_chunks` (47 chunks in memory; 52 chunks over loopback clone). Undersized and empty destination buffers failed with `Oversized` (118) with source traces copied; past-end offsets failed with `InvalidArguments`.
- **Empty `dest` guard**: `lore.h` treats `BytesMut { ptr: 0, len: 0 }` as "no buffer supplied" (switching to `GET_DATA` delivery), so `get_into` / `get_published_into` check `stored_content_result` and fail `Oversized` (118) when `dest` is empty and the requested range is non-empty.
- **`Tree.resolve` missing path**: returned `code 3 (Kind.InvalidArguments): invalid arguments: path does not resolve to a node`. `Tree.lookup` maps that message (plus `NodeNotFound`, `FileNotFound`, `InvalidPath`) to `.None`.
- **Tree node context vs stored address on `obliterate_at`**: `Tree.add` assigns a fresh `file_id` context to the node even when `store.put` used a zero context. `read_file`, `read_content`, `write_contents`, and `stored_content_at` all match across contexts by hash, whereas `obliterate_at(node.address)` failed with `AddressNotFound` (80) and required the exact stored `(hash, context)` address (`same=false, node_err=true`).
- **`Tree.commit` identity**: `Tree.commit` with `identity: .None` left `created-by` unset (`<none>`).
- **`push` after `Tree.commit` before `sync`**: `Tree.commit` advances the branch in the store while leaving the working copy on `main@1`. Calling `writer.push()` immediately returned `already_pushed=true` with neither `r1` nor `r2` as the sent revision. Calling `writer.sync(SyncOptions { revision: .Some(RevisionSpecifier.id(r2.id)) })` before `writer.push()` pushed `main@2` cleanly.
- **Cloned repositories and remote `ContentStore`**:
  - On a clone at `main@2`, local-only `list_tree(main@1)` failed with `code 3 (InvalidArguments): parent node id is unknown or not a directory`; opening `clone_v2.open_store(.{ remote: .Some(remote) })` and calling `load_tree(main@1)` walked `main@1` cleanly (`len=1 ok=true`) without checking it out.
  - On a clone at `main@2`, `media/big.bin` existed on disk (4,194,304 bytes) and `stored_content("media/big.bin")` reported `match_made=true` with `payload_size=2080` (fragment list/header, not leaf payloads). Local-only `read_file("media/big.bin")` failed with `code 80 (AddressNotFound)`, whereas reading through a remote-backed `ContentStore` (`open_store(.{ remote: .Some(remote) })`) returned all 4 MiB byte-identical (whole, 64 KiB range, and 52 streaming chunks).
  - On a clone at `main@1` (working copy lacking `media/big.bin`), a remote-backed `ContentStore` fetched `media/big.bin` straight from `loreserver` by address, byte-identical.
  - Both `.Binary` and `.Address` revision metadata written via `Tree.set_metadata` survived `push` and `clone`.
- **Two-writer and stopped-server regressions**: all untouched existing cases in `tests/integration/server.blood` stayed green.

## Slice 6 locks, notifications and authentication

The port follows lore-swift's `Repository+Locks.swift`, `Repository+Notifications.swift` and `Authentication.swift`.

### Public API surface

| Calls | Semantics |
| --- | --- |
| `repo.lock(paths, branch)` | `LockResult { acquired, already_owned }`. All or nothing. Branch defaults to the current one. |
| `repo.unlock(paths, branch)` | The paths released. Fails with `LockNotFound` (91) if any has no lock. |
| `repo.lock_status(paths, branch)`, `repo.locks(query)` | `Vec<FileLock>` with path, owner and time. Only `locks` reports the branch. `LockQuery` filters by branch, owner or path. |
| `repo.subscribe()` | A linear `Subscription`, with `next(timeout_ms)`, `each`, `is_open` and `close`. It delivers the same `Update<T>` as push, clone and sync, here `Update<Notification>`, so log entries arrive in order with the changes. |
| `repo.unsubscribe()` | Ends this process's subscription to the repository, whoever opened it. |
| `Notification` | `BranchCreated`, `BranchDeleted`, `BranchPushed`, `FilesLocked`, `FilesUnlocked`, `RepositoryRenamed`. |
| `lore.log_in`, `repo.log_in`, `lore.log_in_at` | Store a token for a server, the repository's server, or a named authentication service. |
| `lore.log_in_client` | Log in with a client ID and secret. |
| `lore.log_in_interactively`, `repo.log_in_interactively` | Report `LoginProgress` (`ApprovalRequested`, `Pending`) until the user approves. |
| `repo.log_out`, `lore.log_out_at`, `lore.clear_credentials` | Drop stored logins. Only `repo.log_out` revokes refresh tokens. |
| `lore.credentials`, `lore.local_users`, `repo.local_users` | Read the token store. Tokens come back only if you ask for them. |
| `repo.users`, `repo.authorization` | Names from the server's directory, and the authorization token that calls present, with its claims. |
| `Repository.Config.identity_token`, `.access_token` | Present a token on each call and store nothing. |

`Token` shows as `Token(redacted)`. `reveal` gives the text.

### Deliberate changes from lore-swift

- C's release call takes an owner and an owner ID. Lore ignored both, even with the force flag, so `unlock` has neither.
- lore-swift returns an empty list from a release that included a path without a lock. That hides a request that may have been partly carried out, so `unlock` fails.
- A second subscription fails with `AlreadyExists`. In C it only ends without an error.
- Interactive login always sets `no_browser`. The caller shows the page. Login can't be cancelled, and C's `auth_mode` isn't exposed.

### Lock scenario

`check_two_client_locks` in [`locks.blood`](../tests/integration/locks.blood) runs alice and bob on two clones against a server that checks their tokens:

1. Alice locks `a.bin`. Bob sees her lock, with her name, the branch and the time.
2. Bob's lock on `b.bin` and `a.bin` together fails, and takes nothing. His unlock fails too, as does one that names alice and sets force.
3. Bob commits and pushes `a.bin` anyway. The push works and the lock stays.
4. Alice releases, bob acquires, and alice sees bob's lock. Her subscription reports each step with who did it.
5. A new process finds bob's lock and hands it back to alice.

### Verified Lore 0.16.0 behaviors (Slice 6)

Verified 2027-01-01 with Blood 0.0.30, Lore 0.16.0+3224 and loopback `loreserver` 0.16.0. Each has a regression test unless marked *probe*.

**Locks**

- **Locks aren't enforced.** See step 3 above.
- **A server without authentication can't tell clients apart.** Every owner is `<unknown>`. A second client that locks a held file is told it already owns it, and can release it.
- Locking a held file fails with `-1 resource already locked`, and releasing somebody else's with `-1 resource locked by somebody else`. Neither uses the registry's `LockNotOwned` (45). A refused request took nothing in 160 of 160 tries (*probe*).
- **Releasing a mix of held and unheld paths is unpredictable** (*probe*). Lore reported success and no released paths in all 460 tries, but had often released something. With two held paths among four, 220 tries kept both 117 times, released both 37 times and released one 66 times. Lore doesn't say which. Requests for held paths alone released all of them in 60 of 60.
- A file must be staged or committed: others fail with 83 (`NodeNotFound`), even offline. Locking on a missing branch fails with 87 (`BranchNotFound`), and `locks` on one with `-1 branch not found` (*probe*). `locks` with both an owner and a path fails with 3 (`InvalidArguments`).
- Each branch has its own locks. An unpushed branch can have them too.
- Without a remote, lock calls fail with 111 (`NoRemote`).

**Notifications**

- A client hears about its own changes. Locking a file you already hold also sends `FilesLocked`, with no paths and no branch.
- Lore keeps one subscription for each repository in a process, clones included.
- `NOTIFICATION_SUBSCRIBED` can arrive just after `COMPLETE`. `subscribe` waits for both and keeps any change that arrives meanwhile.
- 240 unread notifications neither stalled other calls nor got lost. A reader that never reads will still fill the pipe in the end.
- When the server stops, the subscription ends without an error.
- Offline, `subscribe` fails with `-1 notifications not available when offline`. `unsubscribe` gives the same message, even online, if there is nothing to end.

**Logins**

- Lore stores expired and forged tokens without complaint. Using them fails with 16 (`NotAuthenticated`) and 17 (`NotAuthorized`). It does refuse malformed tokens, and ones whose domains don't cover the service (-1).
- A denied login fails with 16, and one nobody approves with `-1 … expired before it was approved`.
- Online, `repo.local_users` renews an expired token through its refresh token.
- A server without authentication refuses logins with 9 (`NotSupported`), and `users` returns IDs as names.
- Lore reads an empty server URL as the server of whatever repository the process is in, so the binding refuses one.

**When the server goes away** (*probe*)

- A process that was already connected doesn't get an error. `status`, `locks`, `lock`, `push` and `sync` were all still waiting after 45 seconds, with and without a subscription. When the server came back after 15 seconds, they all returned within a second. The push then failed with `-1 … Branch main already exists, use switch instead`.
- Offline calls in the same process carried on normally.
- A new process fails fast with 28 (`Disconnected`), as in [Slice 2](#verification).

### What of authentication isn't proven

The tests log in to a real `loreserver`, which checks tokens from [a stand-in OpenID Connect provider](../tests/integration/identity.py) on loopback. These parts are checked only against the header's shape:

- Epic's own `ucs-auth` service. Its URLs are stored and listed, but nothing was sent to one.
- Per-user permissions on a repository. Alice and bob could both use the one they shared.
- Exchanging another kind of token for a `lore` one. Only the refusal of an unknown kind was seen.
- `Session.is_service_account` and `refresh_expires_ms` with a value set by a real provider.

### Verification

`sh test-native.sh` covers the token store and the offline failures. `python3 test-server.py` runs the open server and the token-checking server at the same time. Both set `LORE_AUTH_STORE=fallback`, so the token store's key stays out of the login keychain.

## Slice 7 links, layers, shared stores, service and maintenance

Verified on macOS arm64 with Blood 0.0.30 and Lore 0.16.0+3224. The manual port follows lore-swift’s Repository+Links, Repository+Layers, Repository+Commit, SharedStore, BackgroundService and Repository+Maintenance. The local blood-anything tool has no Swift frontend. The C header governs layouts and the native tests establish behavior. All calls use `Capi` and `Sys` and propagate `lore.Error`.

### Mounts and commits

[Mount tests](../tests/integration/mounts.blood) use a source repository called materials and a game that consumes it. Both additions fail with 111 (`NoRemote`) on an offline repository without a server. Empty listings work offline.

| Repository calls | Verified behavior |
| --- | --- |
| `add_link(source, path, source_path, pin, create_branches)`, `links()`, `link_info(path)` | A URL mounts the root by default. The returned ID is the pin. Info separates the pin, remote tip, staged change and count of staged files inside the mount. The new mount reports `.Added`. After commit and push, a second checkout gets the same link and bytes. |
| `update_link(path, pin)`, `remove_link(path)` | An up-to-date link returns `.None`. After a source push, updating returns the new ID and stages `.Modified`. Committing removal clears the listing. |
| `staged_links()`, `commit(message, link_messages)` | Editing a mounted asset reports one staged file under its mount. The optional string map keys messages by **mount path**. The source and parent received different messages and the parent pinned the new source revision. |
| `add_layer(source, path, source_path, metadata_key)`, `layers()`, `remove_layer(path, options)` | A name worked. A URL failed with 79 (`NotFound`), a duplicate with 56 (`AlreadyLinked`). Layer files appeared on disk, left parent status clean and were absent from a clone. `LayerRemoval` defaults both purge and discard to false. |

A source **directory** works with a repository name, an explicit older revision ID and branching disabled. Only its subtree appears under the mount. A file as `source_path` failed with 3 (`InvalidArguments`), “source path asset is not a directory in linked repository materials” followed by its ID. The header has no independent single-file link call. Its six `lore_link_*` and three `lore_layer_*` operations take repository globals. There is no layer constructor for combining arbitrary open `Tree` or `ContentStore` handles.

A layer-only commit reports the source revision. Blood returns the unchanged parent revision in this case. After the parent pushed, syncing the source retrieved the edited bytes. Keep mount paths when indexing links, since one repository ID need not identify a unique mount. The optional metadata filter and destructive layer removal flags are passed through to Lore. Their effects were not tested.

### Shared storage and addresses

Use `lore.create_shared_store(remote, directory, make_default, config)` once, then pass **the original directory** as `.Shared(.Some(directory))` to create or clone. The remote is optional for offline use. `lore.shared_stores(true)` includes registered instance IDs and paths. `lore.shared_configuration()` lists defaults and existence flags. `lore.set_shared_store_automatic(enabled)` persists a user preference. Explicit local storage remains the binding default.

- CREATE and INFO report the final `shared_store` directory. LIST reports its parent. Blood appends the last component for LIST. The server store has an extra directory named for the server. `receive` copies every nested string, ID and existence byte before returning. Registry values own no store handle.
- [Offline tests](../tests/integration/maintenance.blood) create two different repository IDs in one store. B’s linear `open_store()` handle read A’s bytes using the address from A’s `put` and A’s partition. Close the handle on success and error. No separate shared-store open function exists.
- `repo.store_entries(address, StoreQuery)` distinguishes `.Address`, `.HashInRepository`, `.HashInOtherRepository` and `.NotFound`. Changing just the context yielded a same-repository hash match. Querying from B yielded an other-repository hash match. Deleting with the wrong context failed with 80 (`AddressNotFound`), leaving the exact entry intact. Deleting with the original hash and context succeeded. Preserve the partition and full address when caching generated frames and stems.
- On loopback a pushed asset returned local and server entries. Setting `check_server: false` returned only the local one. Both checkouts saw two `instances()` with IDs matching the shared registry. Moving one checkout’s `.lore` aside made `prune_stale_instances()` return that checkout with `.NoCheckout`. Its file survived and the next prune was empty. `update_instance_path()` also ran on a live offline checkout.

### Verification and reclamation

`configuration_value(key)` reads a setting. `state_dump(revision, path, max_depth)` reports the repository, revision, tree hash, size and nodes. `verify_state(path, heal)` follows Swift and runs locally. Its Boolean means the END event contained a nonzero `healed_staged_state` hash. A false result says nothing about the availability of every payload. The wrapper does not return per-fragment diagnostics or attempt remote recovery.

1. The test committed a five-byte asset and wrote four more bytes through `ContentStore.put` without ever referencing them in a tree. After closing the handle, the orphan had an exact local entry with payload. Verification and a path-specific heal reported no healed state.
2. `flush()`, `collect_garbage()` and `release_stores()` succeeded. Reopening via the query showed the same orphan entry. Only explicit `obliterate_at` changed it to `.NotFound`. The committed bytes remained readable. This small fixture proves no immediate reclamation guarantee. It did not exercise storage pressure.
3. In a separate disposable repository the test obliterated a committed file’s payload. Both verification modes returned false. Reading the revision still failed with 80 after each call.

The public header exposes `lore_repository_gc` and `lore_repository_verify_state_args_t.heal`. It defines COMPACTION_BEGIN, PROGRESS and END event data, with no independent compact or repair function. There is no basis for reporting bytes reclaimed from a successful GC status.

### Background service

The header exposes process controls and settings. It has no daemon entry point or owned process handle. `lore.start_service()` requests an independently configured executable. `lore.shutdown()` ends the library session. An application that manages the service must coordinate `stop_service(force)` separately with other clients.

The native harness isolates HOME and the service socket and clears inherited overrides. It never supplies a runnable executable. `service_status()` reported stopped, with no executable or messages. Normal and forced stop succeeded. With `set_service_executable` pointing at a nonexistent file, start failed with 32 (`ServiceUnavailable`) and “No such file or directory”. Clearing it produced 32 and “no service executable set”. `set_service_automatic(true)` made even offline creation fail with 32. Turning it off restored creation.

`preview_external_directory(path)` uses `service_set_external_directory` with dry run fixed on. It returned logs and created no destination. Actual relocation can stop and restart a service and move every virtual instance’s external files. That operation, adoption and abandonment stay raw. Live startup, running-service shutdown and real mounts remain unverified. The loopback `loreserver` is a different program.

## Phase 1 coverage

All seven planned slices are complete. The generated ABI declares **356 of 356 functions**, including both forms of 172 operations and 12 utilities. See [the four representation exceptions](#four-marked-skips). Counting distinct `Capi.*_async` calls in the handwritten package gives **139 of 172 operation families**. This counts a family once even for partial options or event coverage. The wrappers use the async form through the linear pump. The synchronous duplicates stay raw. Seven utilities are used for version, user directory, shutdown, logging and the three cancellation calls. Event-type lookup, allocator replacement, thread limits and both compression settings stay raw because the pump reads tags directly and the package leaves process-wide tuning to the host.

The remaining **33 families** have generated declarations only. Names below omit the common `lore_` prefix and async suffix.

| Group | Raw only | Reason |
| --- | --- | --- |
| File tooling (10) | `file_audit`, `file_diff`, `file_dirty`, `file_dirty_copy`, `file_dirty_move`, `file_info`, `file_reset`, `file_reset_to_last_merged`, `file_unmergeable_set`, `file_unmergeable_show` | Separate audit, working-copy and policy operations beyond the tested status, revision diff and file APIs. |
| Administration (7) | `repository_delete`, `repository_info`, `repository_list`, `repository_rename`, `repository_instance_clone`, `repository_instance_delete`, `repository_instance_move` | Server administration and checkout relocation have distinct lifecycle and permission requirements. Registration maintenance and ordinary clone do not cover them. |
| Revision operations (3) | `revision_amend`, `revision_bisect`, `revision_restore` | History rewriting, diagnosis and restore have separate semantics from commit, revert and verification. |
| Direct graph (9) | `revision_graph_branch_{archive,create,list,metadata_get,metadata_set,push,resolve,sync}`, `revision_graph_revision_resolve` | Lower-level graph access bypasses the checkout APIs tested here. |
| Scope administration (4) | `scope_archive`, `scope_create`, `scope_info`, `scope_rename` | Outside the repository and asset workflows in this phase. |

### Downstream verification

A scratch consumer locked `798dfdda6d355f708667c3ab0199fe072babc820` from a local bare Git URL with a fresh package cache. All 18 Blood blocks in the skill and six in the README were included in the builds. The shared-store example ran offline and the link example pushed to the token-checking server. The quickstart and the package and main from Pages also built and ran. The GitHub URL will need the local commits published before other machines can fetch that pin.

### Phase 2 handoff

Build a helper over `ContentStore.put` and `Tree` for a batch of named byte buffers, with explicit base revision, branch and partition. Return the committed revision and original stored addresses, keep buffers stationary and close both linear handles on every exit. Test empty, repeated and multi-megabyte inputs, failed writes and advancing the checkout before push. Keep staging and direct tree writes distinct.

Define a versioned provenance record for source revision, input addresses, tool version, settings, seed and output hash. Round-trip it through typed metadata and tagged dependencies where supported. Verify how direct tree writes represent dependencies before promising parity with staging. Demonstrate a bloodshot frame and a blood-sound stem, then read each back by revision in a fresh consumer and compare bytes and provenance. Keep the helpers usable from BloodKit without a UI dependency.

## Phase 2: in-memory batch commits, typed provenance, and demos

Phase 2 builds the generated-asset workflow directly on top of Slice 4 (`lore/metadata.blood`, `lore/dependencies.blood`) and Slice 5 (`lore/storage.blood`, `lore/tree.blood`), with no C shims, no `std.Unsafe`, and no UI dependency (usable directly from BloodKit, `bloodshot`, and `blood-sound`).

### Public API surface

| Module | Types & functions |
| --- | --- |
| Typed provenance (`lore/provenance.blood`) | `PROVENANCE_SCHEMA_VERSION` (`1`), `ProvenanceInput` (`of`, `to_dependency`), `Provenance` (`output`, `generator`, `generator_version`, `project`, `seed`, `settings`, `source_revision`, `output_hash`, `output_address`, `inputs`, `extra`), `Provenance.WriteOptions` (`attach_to_revision`, `force_dependencies`). |
| | Pure helpers: `Provenance.validate`, `Provenance.to_file_metadata`, `Provenance.to_tree_metadata`, `Provenance.to_dependencies`, `Provenance.from_metadata`, `Provenance.from_revision`. |
| | Repository helpers: `Repository.stage_provenance`, `Repository.file_provenance`, `Repository.revision_provenance`. |
| In-memory batch commits (`lore/batch.blood`) | `BatchFile` (`of`, `text`), `BatchBase` (`Current`, `Empty`, `Revision`), `BatchOptions` (`base`, `branch`, `partition`, `metadata`, `provenance`, `put_options`, `store_options`, `remote_write`, `second_parent`, `sync_checkout`, `deletes`), `BatchFileResult` (exact `put` `address`, `node_id`, storage flags), `BatchCommitResult` (`file`). |
| | Pure validation: `normalize_batch_path` (rejects empty, leading/trailing `/`, `\\`, NUL, empty/`.`/`..` segments). |
| | Commit entry point: `Repository.commit_batch(message, files, options)` — writes every buffer straight through `ContentStore.put` (stationary pointers, zero intermediate payload copies), builds directories/adds/modifies/deletes in batched `Tree` calls, auto-fills missing `output_hash`, `output_address`, and input `ContentAddress` values, closes both linear handles on every exit path, and optionally syncs the checkout when `sync_checkout: true`. |

### Why staged provenance and in-memory batch commits stay distinct

Inspecting `lore/vendor/include/lore.h` confirms that Lore 0.16.0's `lore_revision_tree_*` API carries **revision-level metadata only** (`lore_revision_tree_metadata_set`), with no per-node metadata setter and no tree-level `file_dependency_add`. Meanwhile Slice 4's `lore_file_metadata_*` and `lore_file_dependency_*` operate on **staged working-copy files** and reject `.Binary` and `.Address` with `NotSupported` (9).

Both paths therefore share the exact same `"provenance.*"` schema (`PROVENANCE_SCHEMA_VERSION = 1`):

- `to_tree_metadata` (used by `commit_batch`) stores `output_address` and `input.$i.address` as native `.Address` values and allows `.Binary` and `.Address` inside `extra`.
- `to_file_metadata` (used by `stage_provenance`) encodes `output_address` and `input.$i.address` as `.Hash` + `.Context` pairs so Slice 4's text setters accept them without error, and rejects `.Binary`/`.Address` inside `extra` with `NotSupported` (9).
- `from_metadata` decodes both representations transparently back into identical `Provenance` structs, ignoring non-`provenance.*` keys such as `"message"`, `"created-by"`, and `"dependencies"`.

### Verified Lore 0.16.0 behaviors (Phase 2)

Verified 2027-01-01 with Blood 0.0.30, Lore 0.16.0+3224, and loopback `loreserver` 0.16.0 (`tests/integration/phase2.blood`):

- **0-byte `ContentStore.put`**: succeeded and returned the all-zero address `0000...0000-0000...0000` with `store_entries` reporting 1 entry. `read_file` returned `[]`.
- **`add_file_dependencies` after an unsynced `commit_batch`**: failed with `code 82 (FileNotFound): file not found: renders/shot01/frame.bin`. Native Lore dependency edges require staged/synced working-copy files.
- **Branch-point check on `Tree.commit`**: passing `BatchOptions.branch: .Some("lookdev")` with a base revision (`s1`) that did not match `lookdev`'s branch point (`s2`) failed with `code 3 (InvalidArguments): branch <id> branches from <s2>, not from <s1>` (`lore/src/revision_tree/commit.rs:282:24`). Using `base: .Revision(s2)` succeeded.
- **Native `.Address` metadata on `push`**: Lore 0.16.0 treats any native `MetadataValue.Address` stored in revision metadata as a live fragment payload reference during `push`. Pushing a revision with synthetic address `5151...51-5252...52` in `provenance.extra.ref` failed with `code 80 (AddressNotFound)` (`lore-revision/src/branch/push.rs:3338:14`). Pushing revisions containing real stored addresses (auto-filled `output_address`, `tree.lookup` `input.address`, and rev 1's `frame1_res.address` in rev 2's `extra.ref`) succeeded and round-tripped identically across a fresh clone.
- **Consecutive `commit_batch` without `sync_checkout`**: `BatchBase.Current` resolves the branch's live tip rather than the working-copy revision, so rev 2 chained cleanly onto rev 1 (`parents == [r1.id]`) with zero working-tree files created.
- **Server round-trip**: both in-memory `commit_batch` provenance (including `.Binary` and real `.Address` in `extra`) and staged `stage_provenance` (including `output_address`, `source_revision`, `output_hash`, tagged `inputs` with addresses & revisions, and native forward/reverse Lore dependency edges) survived `push` and a fresh `Repository.clone_from` byte-for-byte.

### Runnable demonstrations (`examples/`)

Neither demo pretends to be the real `bloodshot` or `blood-sound` application; each is a minimal deterministic program in their shape:

- **`examples/bloodshot/`** (`sh examples/bloodshot.sh`): synthesizes a 200-byte scene description (`scenes/orbit.scene`) and a 196,623-byte 256×256 RGB PPM frame (`renders/frame_0001.ppm`). Commits both in one revision purely from memory via `commit_batch` (0 files on disk), reads both back byte-for-byte and asserts exact `revision_provenance` equality; then performs a staged commit via `stage_provenance` and verifies exact `file_provenance`, `revision_provenance`, and forward/reverse native Lore dependency edges (`[scene]`).
- **`examples/blood-sound/`** (`sh examples/blood-sound.sh`): synthesizes a 16-second 44.1 kHz 16-bit stereo PCM WAV (`audio/theme.wav`, **2,822,444 bytes**) with deterministic multi-harmonic tones and subtle dither, commits rev 1 from memory with `projects/theme.bsound`, flushes and measures `.lore`, then edits a 0.25-second slice in the middle (**44,100 bytes**, 1.5% of the WAV), commits rev 2 referencing rev 1's `source_revision` and WAV address, flushes and measures `.lore` again.
  - `.lore` after rev 1: **2,833,991 bytes** (100.4% of one WAV)
  - `.lore` after rev 2: **2,967,111 bytes**
  - **Rev 2 growth: 133,120 bytes (4.7% of one WAV)**
  - Both takes verified byte-for-byte with exact provenance, history (`2` revisions, `r2.parents == [r1.id]`), and diff (`audio/theme.wav` modified with new address).

### Downstream consumer verification

A scratch consumer locked `b609e28fd934ed88e75c8a658c3c8e6e4f9a7caa` from a local bare Git clone with a fresh `BLOOD_PKG_CACHE` (`build/proof777.sh`). All 19 Blood blocks in `skill/SKILL.md`, all 7 in `README.md`, `docs/index.html`'s `package.blood` and `main.blood`, `examples/quickstart/main.blood`, `examples/bloodshot/main.blood`, `examples/blood-sound/main.blood`, and the Slice 6/7 token-checking server example built and ran cleanly.
