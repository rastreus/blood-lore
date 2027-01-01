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
- Argument defaults zero every byte, including explicit padding. Keep borrowed byte buffers alive until COMPLETE. Only events listed in `texts_at` have string copying in `receive`. Extend that code before using new pointer-bearing events. A copied address expires when the callback returns.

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

The test suites cover the first item. The rest come from a separate probe of the live server on the same date, and have no regression test yet.

- **An online sync succeeds when the server is down.** Lore returns status 0 and resolves the target from local history. The first version of the binding dropped the flags that say so, which made this look like being up to date. `SyncResult.server_answered` now reports `remote_authorized` from `LORE_EVENT_REVISION_SYNC_TARGET`. The neighboring flags don't work for this: `remote_available` was 1 with the server down, and `local` was 1 on online syncs whose revisions were already held. `Status.remote_available` was false with the server down.
- Pushing after someone else has pushed fails with `41 The branch's latest revision has moved on; sync to bring in its new revisions` (`BranchAdvanced`). Without conflicts, the sync that follows commits the merge itself: it returned the new revision with `is_merge` false, and the next push worked.
- With `allow_fast_forward`, that push succeeds. The server makes a new revision, so `PushResult.revision` isn't the local commit, and the local repository stays on its own until the next sync.
- A sync with conflicting edits to one file succeeds with `is_merge` and `has_conflicts` true and `revision_number` 0. Resolving it needs Slice 3b.
- Pushing before the first commit fails with `-1 reconciling branch history: failed to find a branch point` (`Internal`). Pushing an unknown branch fails with 87 (`BranchNotFound`).
- Cloning a repository the server doesn't have fails with 79 (`NotFound`), not 89 (`RepositoryNotFound`). Cloning into a directory that already has one fails with 58 (`RepositoryAlreadyExists`).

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

### Slice 3b handoff

Use the divergence fixture in `check_assets` and the Slice 2 findings above for branch listing, creation, switching, fast-forward, conflict resolution and abort. The current merge test exercises reads after automatic sync. Explicit merge operations and branch-point filtering across named branches remain for 3b.
