# Working in blood-lore

Blood 0.0.30 bindings for Lore 0.16.0. Read [docs/SPIKE.md](docs/SPIKE.md) and [docs/PHASE1.md](docs/PHASE1.md) before changing `lore/`. For using `blood-lore` in another Blood project, see [skill/SKILL.md](skill/SKILL.md).

## What this project is (and is not)

- Direct Blood bindings over Epic Games' Lore C library (`liblore.dylib` / `lore.h`) via `extern service` and `@c_fn`.
- **Not** a port of Lore, **never** shells out to the `lore` CLI, adds **no** C source or shims, and uses **no** `std.Unsafe`.
- **Not** affiliated with or endorsed by Epic Games.
- Follows [lore-swift](https://github.com/mattt/lore-swift) with idiomatic Blood bindings. See [Phase 1 coverage](docs/PHASE1.md#phase-1-coverage) for the raw-only families. Uses a linear pipe-based `Pump`, `fails { lore.Error }`, and offline-first defaults.
- Supported platform: Apple silicon Mac (`macos-arm64`), macOS 15+, Xcode Command Line Tools (`clang`), Python 3.9+, Blood 0.0.30.

## Version pins

| Component | Version | Where pinned | Digest / tag |
| --- | --- | --- | --- |
| Blood | `0.0.30` | `workspace.blood` | `toolchain: "0.0.30"` |
| Lore repackaged archive | `0.16.0` | `lore/package.blood` (`ffi.archives`) | tag `liblore-v0.16.0`, SHA-256 `b1f3b9f3d4537802c293b9c12e560e23b36fc4b017d056e7763a92441dad60d6` |
| Lore upstream release | `0.16.0` | `fetch-lore.sh` | SHA-256 `e9fed72e4d3fac85137971aabc8f3db59d1971633954ef63698f5479dc7790cf` |
| `loreserver` (optional local test) | `0.16.0` | `test-server.py` | SHA-256 `d1b34e49ed2e888c38aae05e5e8bb8139525ecf2682195aed9a57041a66bf0ce` |

## Layout

- `lore/` — the published package:
  - Generated (do not edit): `capi.blood` (356 functions, 424 constants), `capi_tests.blood` (524 struct layout checks).
  - Hand-written: `package.blood`, `library.blood`, `error.blood`, `events.blood`, `text.blood`, `call.blood`, `ids.blood`, `types.blood`, `decode.blood`, `repository.blood`, `remote.blood`, `revisions.blood`, `diff.blood`, `branches.blood`, `merges.blood`, `metadata.blood`, `dependencies.blood`, `storage.blood`, `tree.blood`, `contents.blood`, `locks.blood`, `notifications.blood`, `auth.blood`, `mounts.blood`, `shared.blood`, `service.blood`, `maintenance.blood`, `provenance.blood`, `batch.blood`.
  - Unit tests (VM): `*_tests.blood` (`capi_tests.blood`, `spike_layout_tests.blood`, `error_tests.blood`, `ids_tests.blood`, `decode_tests.blood`, `remote_tests.blood`, `branches_tests.blood`, `merges_tests.blood`, `metadata_tests.blood`, `storage_tests.blood`, `tree_tests.blood`, `locks_tests.blood`, `notifications_tests.blood`, `auth_tests.blood`, `maintenance_tests.blood`, `provenance_tests.blood`, `batch_tests.blood`).
  - Ignored local vendor directory: `lore/vendor/` (header for `tools/generate.py`, dylib copied beside built binaries by repo scripts).
- `tools/` — `generate.py` (clang JSON AST and record layouts -> `lore/capi.blood` + `lore/capi_tests.blood`), `repack.py` (normalizes upstream tarball into `lib/`, `include/`, notices).
- `examples/quickstart/` + `examples/quickstart.sh` — end-to-end Slice 1 walkthrough.
- `examples/bloodshot/` + `examples/bloodshot.sh` — minimal Phase 2 demo in the shape of `bloodshot` (synthesizes a 256×256 PPM frame, not the real renderer).
- `examples/blood-sound/` + `examples/blood-sound.sh` — minimal Phase 2 demo in the shape of `blood-sound` (synthesizes a 16 s WAV and measures `.lore` growth, not the real app).
- `tests/integration/` (`main.blood`, `server.blood`, `revisions.blood`, `branches.blood`, `metadata.blood`, `storage.blood`, `locks.blood`, `auth.blood`, `mounts.blood`, `maintenance.blood`, `phase2.blood`, `identity.py`) + `test-native.sh` + `test-server.py` — real-library native integration suite and optional loopback server harness. `identity.py` is the stand-in OpenID Connect provider for the server that checks tokens.
- `spike/` + `spike.sh` — Phase 0 spike (kept intact as a smoke test).
- `skill/SKILL.md` — agent skill for consuming `blood-lore` in downstream Blood projects.
- `docs/SPIKE.md`, `docs/PHASE1.md` — architecture, verified Lore behaviors, API notes, and slice handoffs.
- `docs/index.html`, `site.css`, `site.js`, `llms.txt`, `blood-lore-intro.mp4` (the hosted copy of the film in `media/intro/`) and its poster `blood-lore-intro.png`, `card.png`, `logo.svg` (dark backgrounds), `logo-light.svg`, `favicon.svg` — the GitHub Pages site, served from `main` `/docs` with no build step. Pages serves every file with `max-age=600`, and a reload can take new HTML with the old cached stylesheet, so when `site.css` changes, set its `?v=` in `index.html` to the first 8 digits of `shasum -a 256 docs/site.css`. Its code blocks must compile, as must the ones in `README.md` and `skill/SKILL.md`.
- `fetch-lore.sh` — downloads, verifies, repacks into `build/`, and installs `lore/vendor/`.
- `build/` — ignored outputs, repacked archive, and scratch directories.

## Commands

```sh
export PATH="$HOME/.blood/bin:$PATH"
sh fetch-lore.sh                               # once, and when the Lore pin moves
python3 tools/generate.py --check              # omit --check to regenerate capi.blood & capi_tests.blood
blood check lore spike quickstart bloodshot blood_sound integration
blood lint lore spike quickstart bloodshot blood_sound integration
blood test lore --engine vm                    # ABI layouts, errors, IDs, decoders, provenance, batch
sh spike.sh                                    # Phase 0 spike
sh examples/quickstart.sh                      # Slice 1 walkthrough
sh examples/bloodshot.sh                       # Phase 2 bloodshot-shaped demo
sh examples/blood-sound.sh                     # Phase 2 blood-sound-shaped demo
sh test-native.sh                              # real-library integration suite
```

Optional loopback server test (never downloads the server): place `loreserver-v0.16.0-aarch64-apple-darwin.tar.gz` under `build/` or set `LORESERVER_ARCHIVE` to its path, then run `python3 test-server.py`. It runs two servers at once, one that takes everyone and one that demands tokens.

### Native test caveat

`blood test lore --engine native` does **not** work in Blood 0.0.30. The test runner links a cached `libblood_rt_dev.dylib` referencing `@rpath/liblore.dylib` without staging `lib/liblore.dylib` beside it, and `DYLD_LIBRARY_PATH` / `DYLD_FALLBACK_LIBRARY_PATH` do not propagate reliably into dyld lookup. Run pure/ABI tests with `blood test lore --engine vm`, and real-library tests with `sh test-native.sh` (which builds `tests/integration/` and copies `liblore.dylib` into `build/lib/`).

## Laws you must not break

- **Never replace a published `liblore` release asset.** Older commits pin its SHA-256 in `lore/package.blood`. For a new Lore version, run `fetch-lore.sh`, publish the repacked archive under a new release tag, and update `url` and `sha256` together.
- **Never hand-edit `lore/capi.blood` or `lore/capi_tests.blood`.** `lore/vendor/include/lore.h` is the authority. Change `tools/generate.py` and regenerate so `python3 tools/generate.py --check` stays clean.
- **Never commit `lore/vendor/`, `build/`, or `.blood/`.**
- **No C source or shims, no `lore` CLI calls, no `std.Unsafe`.**
- **Zero every byte of argument structs.** Spell out padding and initialize with `..Struct {}` — Lore rejects non-zero padding bytes.
- **Copy everything inside `receive` and do nothing slow there.** An event and every pointer inside it expires when `blood_lore_event` returns (`lore/events.blood`). Extend `texts_at` (and blob/trace copying) before reading new pointer-bearing events. For future APIs that lend bytes (`lore_bytes_t` / `lore_bytes_mut_t`), keep those buffers stationary until `COMPLETE`.
- **Add new struct layout checks to `lore/capi_tests.blood` via `tools/generate.py`.** Blood cannot verify foreign declarations against `lore.h`.

## Traps already paid for

- **`working_directory` pinning and `PathIgnored`.** Lore resolves relative paths against the process cwd unless `working_directory` is set. `build_globals` (`lore/call.blood`) pins both `repository_path` and `working_directory` to the normalized absolute `repo.path`. Missing paths fail inside Lore (`code -1`, `Invalid path`). Paths outside the repository return status `0` plus `LORE_EVENT_PATH_IGNORE`; `Repository.stage` turns that into `Error.Kind.PathIgnored` (call `stage_with` with `allow_ignored: true` to inspect `StageResult.ignored` instead).
- **Consumer `allow_ffi` + `allow_callbacks`.** In-workspace packages (`spike`, `quickstart`, `integration`) only need `allow_ffi: true`. External Git consumers must declare both `allow_ffi: true` and `allow_callbacks: ["blood_lore_event"]`, or `blood pkg lock` rejects `lore`.
- **Dylib beside the binary (and `blood run`).** `lore/package.blood` links `-Wl,-rpath,@loader_path/lib`, and Blood 0.0.30 does not copy dylibs from `ffi.archives` beside built binaries. Every runnable binary aborts with `Library not loaded: @rpath/liblore.dylib` unless `lib/liblore.dylib` is copied beside it. `blood run` always fails for the same reason.
- **Online sync succeeds with the server down.** Lore returns status 0 and uses local history. In `LORE_EVENT_REVISION_SYNC_TARGET`, `remote_available` only means a remote is configured, and `local` is also set on ordinary online syncs. Only `remote_authorized` tells them apart, exposed as `SyncResult.server_answered`.
- **Identity-less commits succeed silently.** In an offline repository, Lore 0.16.0 commits with `identity: .None` without failing with `MissingIdentity` (110) — the commit simply has no `created-by` metadata.
- **Per-user directory under `HOME`.** Lore creates `~/Library/Application Support/com.epicgames.lore` even for offline `.Local` repositories. Repo scripts isolate `HOME` inside `build/scratch/`.
- **Slice 3a reads.** Use `revision`, `revision_detail`, `find_revision`, `parents`, `first_parent`, `is_ancestor`, `history_page`, `history_between`, `file_history` and `diff`. History cursors pin the first unseen ID and clear the branch name. Lore refuses both together. File history may exceed its limit. Keep draining without attaching excess metadata. A changed file can have action `.Keep`. See [Slice 3a](docs/PHASE1.md#slice-3a-revisions-history-and-diffs) before changing traversal or diff decoding.
- **Slice 3b branches & merges.** Lore archives branches instead of hard-deleting (`DeleteCurrent` 48, `DeleteDefault` 49). `Status.merged_revision` stays set after a committed merge. `merge_conflicts()` returns empty (no error) when no merge is open. On a `sync()`-staged conflicted merge in Lore 0.16.0, `.Mine` writes the server version (`~theirs`) and `.Theirs` writes the local version (`~mine`). A branch previously passed to `merge_into` stayed in `remote_branches()` after `archive_branch` even though `local=1, remote=1`. When resolving with a side, `LORE_EVENT_FILE_STAGE_FILE` puts `from_path` at text index 0 and `path` at index 1. See [Slice 3b](docs/PHASE1.md#slice-3b-branches-and-merges).
- **Slice 4 metadata and dependencies.** Stage files first. Revision setters affect only the next commit. File maps can include Lore's own `dependencies` entry. The text setters reject binary and address values with `NotSupported` (9). Branch and repository writes require a server (`NoRemote` 111 offline). In `receive`, copy the nested tag strings after the fixed path strings. A recursive listing returned empty tags at depth 1, so read direct edges for labels. See [Slice 4](docs/PHASE1.md#slice-4-metadata-and-dependencies) and the shared fixture in `tests/integration/metadata.blood`.
- **Slice 5 revision trees and content store.** `ContentStore` and `Tree` are `linear struct` handles (`close` / `close_quiet`). Blood reserves `copy`, so the method is `copy_content`. `memchr` (`Sys.byte_ptr`) obtains stationary slice pointers without `std.Unsafe`; pin buffers past `Pump.each`. Empty `dest` on `get_into` / `get_published_into` must guard against Lore treating zero-len `BytesMut` as `GET_DATA` delivery. `Tree.resolve` missing path returns `code 3 (InvalidArguments): invalid arguments: path does not resolve to a node`. `Tree.add` assigns a fresh `file_id` context: `read_file` / `stored_content_at` match across contexts by hash, while `obliterate_at` needs the exact stored `(hash, context)`. `Tree.set_metadata` accepts all 7 variants including `.Binary` and `.Address` (Slice 4 text setters stay `NotSupported`). After `Tree.commit`, `push()` reports `already_pushed=true` until `sync(id)` updates the working copy. On a clone, local-only `list_tree` of an un-checked-out revision fails with `code 3`, and local `read_file` fails with `code 80 (AddressNotFound)` (even with the file on disk and `payload=2080` header metadata) — open a remote-backed `ContentStore` (`open_store(.{ remote: .Some(url) })`) for both. See [Slice 5](docs/PHASE1.md#slice-5-revision-trees-and-direct-content-access).
- **Slice 6 locks, notifications and logins.** Locks are advisory: Lore accepts a push of a file somebody else has locked. Without authentication every client is `<unknown>` and owns every lock, so lock tests need the token-checking server. `unlock` with a path that has no lock fails with `LockNotFound` because Lore reports success and releases an unpredictable part of the rest: never assert which. `NOTIFICATION_SUBSCRIBED` can come after `COMPLETE`, and a duplicate subscription shows only as an `END` without it. Lore reads an empty remote URL as the server of the repository in the cwd, hence `require_url`. See [Slice 6](docs/PHASE1.md#slice-6-locks-notifications-and-authentication).
- **Slice 7.** Link sources must be directories. A layer-only commit returns the unchanged parent revision. LIST reports the parent of the shared store, CREATE and INFO report the store. Copy nested arrays in `send_registry` before returning. Preserve partition, hash and context. A successful GC can leave an orphan and a false verification result only means no healed staged state. See [Slice 7](docs/PHASE1.md#slice-7-links-layers-shared-stores-service-and-maintenance).
- **Phase 2 in-memory commits and provenance.** `lore_revision_tree_*` has revision-level metadata only (no per-node metadata or tree-level `file_dependency_add`). Calling `add_file_dependencies` directly after an unsynced `commit_batch` fails with `82 (FileNotFound)`. Passing a `BatchOptions.branch` whose branch point differs from the base revision fails with `3 (InvalidArguments)`. `ContentStore.put([], ...)` succeeds with the all-zero address. **Native `.Address` metadata on `push`:** Lore 0.16.0 loads any native `MetadataValue.Address` in revision metadata as a fragment payload during `push` (`push.rs:3338`) and fails with `80 (AddressNotFound)` if not present in the store — store real addresses returned by `store.put` / `commit_batch` (or `.Hash` + `.Context` pairs via `to_file_metadata`). See [Phase 2](docs/PHASE1.md#phase-2-in-memory-batch-commits-typed-provenance-and-demos).
- **Service isolation.** Run offline integration through `test-native.sh`. It sets a unique socket, isolates HOME and clears inherited overrides. Never give tests a runnable service executable. The service is independent of library shutdown. Keep external-directory previews dry-run only.
- **Online calls never time out.** Once a process has connected, an online call made after the server goes away, even `status`, waits until it returns. Put stopped-server checks in a new process, which fails fast with 28.
- **`LORE_AUTH_STORE=fallback`.** Without it Lore puts the token store's key in the login keychain. Set it, with a scratch `HOME`, in anything that touches logins.
- **Naming and lifecycle.** Blood 0.0.30 rejected `Repository.clone` with `not_built_yet: ownership`, so the method is `Repository.clone_from` (and `clone_with`). Call `lore.shutdown()` at most once after all calls finish; later calls fail with `Error.Kind.ShutDown` (193).

## Verification before calling work done

1. Run every command in [Commands](#commands) above (do not weaken any test or check).
2. Run `sh spike.sh` after any change to `lore/` and quote what it printed in your report.
3. Run `python3 test-server.py` if the pinned `loreserver` archive is available locally; otherwise report it as pending.
4. Check `git status` — confirm no `lore/vendor/`, `build/`, or `.blood/` files are staged or untracked.
5. Commit by explicit path; do not push unless asked.

## Next work

Phase 1 and Phase 2 are complete. See [Phase 2 notes](docs/PHASE1.md#phase-2-in-memory-batch-commits-typed-provenance-and-demos) for verified behaviors and measured demo results. Remaining optional work includes wiring `blood-lore` into real downstream apps (`bloodshot`, `blood-sound`, BloodKit), upstream Lore enhancements (per-node tree metadata, `Address` metadata push semantics, online timeouts), or binding any of the 33 raw-only operation families when needed.
