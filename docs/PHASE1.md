# Phase 1 foundation

[Phase 0](SPIKE.md) proved the offline workflow. The same spike now calls generated operations on Blood 0.0.30 with Lore 0.16.0 on macOS arm64.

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
- Argument defaults zero every byte, including explicit padding. Keep borrowed byte buffers alive until COMPLETE. Only the spike's event subset has string copying in `receive`. Extend that code before using new pointer-bearing events. A copied address expires when the callback returns.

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

The script prints the SHA-256 of `build/blood-liblore-v0.16.0-aarch64-apple-darwin.tar.gz`. For Git URL consumption, publish that file over HTTPS and pin the published archive's digest in `ffi.archives` for macOS arm64. Replace the local `vendor/lib` search path when switching to archive resolution. Test a clean external consumer with `allow_ffi: true` and the callback permissions it needs. The executable still needs the dylib in a sibling `lib/` directory at runtime. Ship both notices with it.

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

### Next slice (Slice 2)

- Remote operations: `push`, `clone`, `sync` with live progress callbacks built on `Pump.each` and `event_interval_ms`.
- `RevisionSpecifier` (hash, `branch@number`, `branch@LATEST`).
- Log event forwarding hook (currently skipped cleanly in `Pump.each`).
- Integration tests against a local `loreserver`.
