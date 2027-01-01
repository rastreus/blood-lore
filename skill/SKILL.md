---
name: blood-lore
description: Version large or binary assets in Blood projects using blood-lore (Lore 0.16.0 C API bindings). Use when a Blood project needs to commit generated assets directly from memory with commit_batch, record and round-trip typed Provenance records and tagged file dependencies, create or open a Lore repository, compare revisions, page through history, create/switch/archive branches, merge branches and resolve conflicts, stage/commit/inspect game assets, bloodshot scene renders, or blood-sound audio revisions, push/clone/sync against a Lore server, walk revision trees or read/write content directly via ContentStore without a checkout, lock files, watch a repository for pushes and locks, log in to a Lore server, mount repositories, share stores, inspect service status, verify local state, handle PathIgnored or NothingStaged, or add the lore Git dependency and stage liblore.dylib.
---

# Using `blood-lore`

Blood 0.0.30 bindings over Epic Games' Lore 0.16.0 C library (`liblore.dylib`). Requires an Apple silicon Mac (macOS 15+), Xcode Command Line Tools, and Blood 0.0.30. Consumers do not need the `lore` CLI, Rust, Python, or a checkout of `blood-lore`.

Not affiliated with or endorsed by Epic Games.

## When to use it

- **Game assets** (textures, meshes, levels, packed bundles) — the workload Lore was built for.
- **`bloodshot` outputs** — scene renders, frame sequences, and checkpoints tied to render parameters.
- **`blood-sound` media** — music files, stems, samples, and their revisions.

## Add the dependency

`COMMIT` is a full commit SHA from `rastreus/blood-lore` (`b609e28fd934ed88e75c8a658c3c8e6e4f9a7caa` or later for Phase 2 in-memory batch commits and typed provenance helpers; `798dfdda6d355f708667c3ab0199fe072babc820` for all of Phase 1). Earlier slice milestones: Slice 1 `368bd7a023917d623a754e67dae7c08613e1563c`, Slice 2 `467fafb0527f2e43e0ec4e0526c405956d5d373d`, Slice 4 `e8e92307fb076b3ef7ecde4046c1373739bc47eb`, Slice 5 `e914f4f4f4aff922ba81db421bc18d3cf2d99d5a`, Slice 6 `a837615f2246abca7d43c20d7bc7c053103ee669`.

```sh
blood pkg add github:rastreus/blood-lore@COMMIT --path lore --allow-ffi --allow-callback blood_lore_event
```

In `package.blood`, external consumers must approve both FFI and the `blood_lore_event` callback:

```blood
Package {
    name: "app"
    entry: "app.main"
    caps: [.Env, .Stdio, .Fs]
    deps: [Dep {
        name: "lore"
        source: .Git { url: "https://github.com/rastreus/blood-lore.git", rev: "COMMIT", path: "lore" }
        allow_ffi: true
        allow_callbacks: ["blood_lore_event"]
    }]
}
```

The `lore` package itself requests `caps: []`. Add `.Env`, `.Stdio`, and `.Fs` only for what your own program calls.

### Stage `liblore.dylib` beside the binary

Blood 0.0.30 downloads and verifies the archive into the package cache on the first `blood build` (or `blood pkg fetch`), but does **not** copy the dylib beside your binary. Copy it and the two notices into `lib/` next to the output:

```sh
blood build app.main -o out/app
lore=${BLOOD_PKG_CACHE:-$HOME/.cache/blood/v1/pkgs}/native/b1f3b9f3d4537802c293b9c12e560e23b36fc4b017d056e7763a92441dad60d6
mkdir -p out/lib
cp "$lore/lib/liblore.dylib" "$lore/LICENSE.txt" "$lore/THIRD-PARTY-NOTICES.txt" out/lib/
out/app
```

Without `out/lib/liblore.dylib`, launch fails with `Library not loaded: @rpath/liblore.dylib`. `blood run` always fails for the same reason because it executes from Blood's cache. Note that Lore creates `~/Library/Application Support/com.epicgames.lore` even for offline repositories; set `HOME` to a scratch directory in tests.

## Core API patterns

Every call requires `lore.Capi` and `lore.Sys`. Provide `lore.Live` once in `main`, and call `lore.shutdown()?` once after all Lore operations finish:

```blood
pub fn main() -> u8 needs { std.sys.Env, std.sys.Fs, std.sys.Stdio } fails { std.sys.IoError } {
    provide { lore.Live } {
        try {
            run(".")?
            lore.shutdown()?
            0
        } catch {
            lore.Error { code, kind, message, trace } => {
                let err = lore.Error { code, kind, message, trace }
                std.sys.Stdio.eprintln("$err")
                1
            }
            _ => ?
        }
    }
}
```

### Create and open (offline-first)

`Repository.Config` defaults to `offline: true` and `StoreLocation.Local`. Pass an explicit `identity` — in Lore 0.16.0, offline commits with `identity: .None` succeed silently without `created-by` metadata.

```blood
let config = lore.Repository.Config {
    identity: .Some("artist@studio.invalid")
    offline: true
}
let created = lore.Repository.create(dir, lore.Repository.CreateOptions {
    name: "assets"
    description: .Some("Project media")
    store: .Local
    config: config.clone()
})?
let repo = lore.Repository.open(dir, config)?
```

`Repository.open` normalizes `dir` to an absolute path, validates the repository with an offline status read, and caches `repo.id`. Every subsequent call pins both `repository_path` and `working_directory` to `repo.path`.

### Stage, unstage, move, and commit

Paths are relative to `repo.path`. Batch files in one call:

```blood
let staged = repo.stage(["textures/hero.png", "audio/theme.wav"])?
let _ = repo.unstage(["audio/theme.wav"])?
let rev = repo.commit("Add hero texture")?

// Track a move already performed on disk:
std.sys.Fs.rename("${repo.path}/textures/hero.png", "${repo.path}/textures/hero_v2.png")?
repo.stage_move("textures/hero.png", "textures/hero_v2.png")?
let moved = repo.commit("Rename hero texture")?
```

To inspect ignored paths instead of failing with `Error.Kind.PathIgnored`, pass `allow_ignored: true`:

```blood
let res = repo.stage_with([".", "../outside.txt"], lore.StageOptions {
    scan: true
    allow_ignored: true
})?
// res.staged holds accepted FileChange entries; res.ignored holds ignored paths.
```

### Status and history

```blood
let status = repo.status()?
let quick = repo.status_with(lore.StatusOptions {
    paths: ["textures/hero_v2.png"]
    scan: false
    count: false
})?

let recent = repo.history(.Some(5))?
let filtered = repo.history_with(lore.HistoryOptions {
    branch: .Some("main")
    limit: .Some(10)
    only_branch: true
    ..lore.HistoryOptions {}
})?
for entry in recent {
    let msg = entry.message() ?? ""
    let who = entry.creator() ?? ""
    std.sys.Stdio.eprintln("${entry.number} ${entry.id} $who: $msg")
}
```

`history` rejects `.Some(0)` with `InvalidArguments` (Lore treats `0` as unbounded; pass `.None` for full history). `Revision` also exposes `.committer()`, `.timestamp_ms()`, `.parents`, `.branch_id`, and `.metadata: Map<str, MetadataValue>`.

### Compare asset revisions (Slice 3a)

After the two commits above, compare the rename with the initial import. Resolve latest once and use the ID to keep subsequent reads on the same snapshot.

```blood
let base = lore.RevisionSpecifier.number(1, "main")
let detail = repo.revision_detail(lore.RevisionSpecifier.latest("main"))?
let tip = lore.RevisionSpecifier.id(detail.revision.id)
let direct = repo.first_parent(detail.revision)?
let parents = repo.parents(detail.revision)?
let related = repo.is_ancestor(base, tip)?
let imported = repo.find_revision(.Metadata { key: "message", value: .Some("Add hero texture") })?
let range = repo.history_between(base, tip)?
let page = repo.history_page(lore.HistoryOptions { limit: .Some(1), only_branch: true })?
if page.next is .Some(cursor) {
    let older = repo.history_page(cursor)?
    std.sys.Stdio.eprintln("Older revisions: ${older.revisions.len()}")
}
let versions = repo.file_history("textures/hero_v2.png")?
let changes = repo.diff_with(base, tip, lore.DiffOptions {}) { update =>
    if update is .Progress(p) { std.sys.Stdio.eprintln("Compared ${p.entries} entries") }
}?
for file in changes {
    std.sys.Stdio.eprintln("${file.change.action} ${file.change.path}")
}
```

- Use `repo.revision()` for the checked-out revision or pass a specifier. Detail adds first-parent deltas with size, modification and merge flags. Roots have no parents. Ancestry includes equality and both merge parents. Pass `true` as the third argument for first-parent ancestry.
- `history_between(base, tip)` returns newest first, excluding base. It fails with `InvalidArguments` if base lies outside the first-parent chain. Page until `next` is `.None`. Choose either `branch` or `from_revision` for history, and use `since_ms` for a time cutoff. Search by `.Number(n)` or metadata returns the newest match or `.None`.
- Use `repo.diff(base, tip)` for asset manifests. Compare `old_address` and `new_address` or call `file.modified()` for an in-place edit (Lore action `.Keep`). Check `change.previous_path` for moves and copies. For text, pass `lore.DiffOptions { paths: ["scene.json"], patches: true, context_lines: 3 }` as the third argument. A patch is optional and can contain a binary marker. Keep patches off for large media.

### Provenance commits for generated assets (Phase 2 — start here)

Generated assets should commit themselves, with provenance, from inside the program that produced them. `blood-lore` offers two distinct workflows sharing the same versioned `lore.Provenance` record (`PROVENANCE_SCHEMA_VERSION == 1`):

1. **In-memory batch commits (`repo.commit_batch`)** — commit many byte buffers directly from memory in one revision without touching a working tree. Auto-fills `output_hash`, `output_address`, and input `ContentAddress` values from the store/tree. Stores provenance as typed **revision** metadata (native `.Address` plus optional `.Binary` / `.Address` in `extra`).
2. **Staged file provenance (`repo.stage_provenance`)** — on a staged working tree, writes typed **per-file** metadata (encoding addresses as `.Hash` + `.Context` pairs so Lore's text setters accept them), registers native Lore `FileDependency` edges, and attaches the same record to the next revision.

```blood
fn commit_generated_batch(repo: lore.Repository, scene: str, frame: Vec<u8>, seed: u64, settings: str) -> lore.BatchCommitResult needs {
    lore.Capi, lore.Sys
} fails { lore.Error } {
    let prov = lore.Provenance {
        output: "renders/frame_0001.ppm"
        generator: "my-renderer"
        generator_version: .Some("0.1.0")
        project: .Some("scenes/orbit.scene")
        seed: .Some(seed)
        settings: .Some(settings.clone())
        inputs: [lore.ProvenanceInput.of("scenes/orbit.scene", ["scene"])]
    }
    let batch = repo.commit_batch(
        "Render frame_0001",
        [
            lore.BatchFile.text("scenes/orbit.scene", scene),
            lore.BatchFile.of("renders/frame_0001.ppm", frame),
        ],
        lore.BatchOptions {
            base: .Current
            provenance: .Some(prov)
        },
    )?
    // Read back without a checkout:
    let spec = lore.RevisionSpecifier.id(batch.revision.id)
    let back = repo.revision_provenance(.Some(spec))?
    assert back == batch.provenance
    batch
}
```

```blood
fn commit_render_staged(repo: lore.Repository, rel_path: str, bytes: Vec<u8>, scene: str, seed: u64, settings: str) -> lore.Revision needs {
    std.sys.Fs, lore.Capi, lore.Sys
} fails { lore.Error, std.sys.IoError } {
    std.sys.Fs.write("${repo.path}/$rel_path", bytes)?
    let _ = repo.stage([rel_path.clone()])?
    let prov = lore.Provenance {
        output: rel_path.clone()
        generator: "my-renderer"
        project: .Some(scene.clone())
        seed: .Some(seed)
        settings: .Some(settings.clone())
        inputs: [lore.ProvenanceInput.of(scene, ["scene"])]
    }
    repo.stage_provenance(prov.clone())?
    let rev = repo.commit("Render $rel_path")?
    let spec = lore.RevisionSpecifier.id(rev.id)
    assert repo.file_provenance(rel_path, .Some(spec))? == .Some(prov)
    rev
}
```

- **Keep staging and direct tree commits distinct.** Lore 0.16.0's `lore_revision_tree_*` API has no per-node metadata setter and no tree-level `file_dependency_add`. Calling `add_file_dependencies` directly after an unsynced `commit_batch` fails with `FileNotFound` (82). Sync the checkout first or use `stage_provenance`.
- **Native `.Address` metadata on `push`.** Lore 0.16.0 treats any native `.Address` in revision metadata as a live fragment payload reference during `push` and fails with `AddressNotFound` (80) if absent from the store. Use real addresses returned by `commit_batch` / `store.put` (auto-filled by `commit_batch` when left `.None`).
- **Branch point rule.** Setting `BatchOptions.branch` on a base revision requires that revision to be the branch's tip or exact branch point; otherwise Lore fails with `InvalidArguments` (3).
- **Consecutive in-memory commits.** `BatchBase.Current` reads the target branch's live tip (not the working-copy revision), so repeated `commit_batch` calls chain cleanly without `sync_checkout: true`. Pass `sync_checkout: true` before `repo.push()` so the push sends the new revision.
- **0-byte files.** `ContentStore.put([], ...)` succeeds in Lore 0.16.0 and returns the all-zero address; `read_file` returns `[]`.
- **Missing provenance.** Both `file_provenance` and `revision_provenance` return `.None` when `"provenance.schema"` is absent.
- **For `blood-sound`-style audio**, set `project` and `inputs` with `["project"]` / `["previous-take"]` tags and record `source_revision` on subsequent takes (see `examples/blood-sound/main.blood`).

For low-level metadata and dependency graph calls directly:

| Task | Calls and defaults |
| --- | --- |
| Read or drop staged revision values | `repo.revision_metadata()?` shows the pending record once set. Use `repo.clear_revision_metadata()?` to discard it. For immutable history pass `.Some(lore.RevisionSpecifier.id(rev.id))` to `revision_metadata`. The next commit consumes the record. |
| Inspect a file | `repo.file_metadata(path, "seed")?` returns `Option<lore.MetadataValue>`. `repo.file_metadata_list(path)?` returns a map. Both accept an optional revision last. `clear_file_metadata(path)` stages a full clear. Lore includes dependencies in the file map. |
| Follow edges | `repo.file_dependencies([path.clone()], .{ recursive: true })?` returns entries with `root`, `path`, `depth` and `tags`. Direct depth is zero. Query direct edges for labels. Options also include `reverse`, `tags`, `depth_limit` and `revision`. Pass the same target shape to `remove_file_dependencies` as to `add_file_dependencies`. |
| Manage server labels | `branch_metadata()` and `repository_metadata()` read maps. Use `set_branch_metadata(record)` or `set_repository_metadata(record)` online. `clear_branch_metadata(.Some(["mix"]))` and `clear_repository_metadata(.Some(["mix"]))` remove selected keys. Omitting keys clears all user keys. Branch methods accept an optional branch (current by default). Offline writes fail with `.NoRemote` (111). |

Write `.String`, `.Number` (u64), `.Bool`, `.Hash` (32 bytes) or `.Context` (16 bytes). Reads also support `.Binary` and `.Address`. The text setters reject both with `.NotSupported` (9). Lore would interpret a binary input as a file path. `Provenance.to_file_metadata` encodes `output_address` and `input.address` as `.Hash` + `.Context` pairs automatically, and rejects `.Binary`/`.Address` in `extra` with `.NotSupported` (9).

### Branches and merges (Slice 3b)

Create and switch branches, inspect branch diffs, handle conflicts as data in `MergeResult`, resolve by side (`.Mine` / `.Theirs`) or custom merged content (`.Merged`), and commit or abort.

```blood
let _ = repo.create_branch("lighting-pass", .Some("work"))?
std.sys.write_text("${repo.path}/scene.txt", "warm\n")?
let _ = repo.stage(["scene.txt"])?
let _ = repo.commit("Warm lighting")?
let _ = repo.switch_branch("main")?
std.sys.write_text("${repo.path}/scene.txt", "cool\n")?
let _ = repo.stage(["scene.txt"])?
let _ = repo.commit("Cool lighting")?

let preview = repo.branch_diff("lighting-pass", "main")?
let local_branches = repo.branches()?
let _ = preview.conflicts.len()
let _ = local_branches.len()

let merged = repo.merge_branch("lighting-pass", lore.MergeOptions { message: .Some("Merge lighting") })?
if merged.has_conflicts() {
    let open = repo.merge_conflicts()?
    for c in open {
        std.sys.Stdio.eprintln("Conflict: ${c.path} (${c.mine_path()}, ${c.theirs_path()})")
    }
    let paths = merged.conflict_paths()
    let _ = repo.resolve_conflicts(paths, .Theirs)?
    let _ = repo.commit("Resolve lighting merge")?
}
repo.archive_branch("lighting-pass")?
```

- `repo.create_branch(name, category)` creates the branch at the current revision and switches to it. `repo.archive_branch(name)` archives it (Lore does not hard-delete branches; `.DeleteCurrent` 48 and `.DeleteDefault` 49 protect active/default branches). Use `repo.branches(true)` to include archived branches, and `repo.remote_branches()` to list server branches.
- When `repo.sync()` returns `has_conflicts: true` (`revision_number == 0`), inspect with `repo.merge_conflicts()` / `repo.status()?.has_conflicts()`, resolve with `repo.resolve_conflicts(paths, side)` (for `.Merged`, write conflict-free content first — Lore skips files still holding markers), then call `repo.commit(message)` or `repo.abort_merge()`.
- **Lore 0.16.0 sync-merge quirk:** on a merge staged by `sync()`, `.Mine` applies the server version (`~theirs`) and `.Theirs` applies the local version (`~mine`). On local `merge_branch` merges, `.Mine` and `.Theirs` match `~mine` and `~theirs`.
- `repo.revert(spec, options)` and `repo.cherry_pick(spec, options)` return the same `MergeResult`. `repo.resolve_conflicts`, `repo.unresolve_conflicts`, `repo.restart_merge`, and `repo.abort_merge` handle both branch merges and reverts.

### Remote operations (Slice 2)

For `push` and `clone_from`, set `offline: false`. Create a source repository with its full repository URL as `name`.

```blood
let config = lore.Repository.Config {
    identity: .Some("build@studio.invalid")
    offline: false
    event_interval_ms: 50
}
let source = lore.Repository.create(src_dir, lore.Repository.CreateOptions {
    name: url.clone()
    config: config.clone()
})?
// After staging and committing on source:
let sent = source.push()?

lore.configure_logging(lore.LORE_LOG_LEVEL_INFO)?
let copy = lore.Repository.clone_with(url, dst_dir, lore.Repository.CloneOptions {
    revision: .Some(lore.RevisionSpecifier.number(1, "main"))
    config: config.clone()
}) { update =>
    match update {
        .Progress(p) => std.sys.Stdio.eprintln("Cloned ${p.files_cloned}/${p.files_to_clone}")
        .Log(entry) => std.sys.Stdio.eprintln(entry.message)
    }
}?
let synced = copy.sync_with(lore.SyncOptions {
    revision: .Some(lore.RevisionSpecifier.latest("main"))
}) { update =>
    if update is .Progress(p) {
        std.sys.Stdio.eprintln("Updated ${p.files_updated}/${p.files_to_update}")
    }
}?
lore.configure_logging(lore.LORE_LOG_LEVEL_NONE)?
```

Plain variants: `repo.push(options)`, `lore.Repository.clone_from(url, path, options)`, `repo.sync(options)`. `clone_from` / `clone_with` default to online and `StoreLocation.Local`. `sync` honors `repo.config.offline` (useful for switching between local revisions by number, ID, or `latest`).

**An online `sync` succeeds even when the server can't be reached.** It falls back to the revisions already held locally. Check `synced.server_answered` before treating the result as up to date (added after `00870536f8dea6da139379088fc4faf832efd436`, so pin a later commit). `push` and clone fail with `.Disconnected` (28) instead. `push` fails with `.BranchAdvanced` (41) when someone else pushed first: `sync`, then push again.

`RevisionSpecifier` constructors:
- `RevisionSpecifier.number(2, "main")` -> `main@2` (omit branch for `@2`)
- `RevisionSpecifier.latest("main")` -> `main@LATEST`
- `RevisionSpecifier.id(rev.id)` -> full 64-char hex hash
- `RevisionSpecifier { raw: "main@<prefix>" }` -> passed directly to Lore

### Revision trees and direct content store access (Slice 5)

`ContentStore` and `Tree` are `linear struct` handles: close them on every path with `close` or `close_quiet`.

```blood
fn write_and_walk_direct(repo: lore.Repository, bytes: Vec<u8>) -> Vec<u8> needs {
    lore.Capi, lore.Sys
} fails { lore.Error } {
    let store = repo.open_store()?
    let rev_opt: Option<lore.Revision> = .None
    let err: Option<lore.Error> = try {
        let put = store.put(bytes, repo.id)?
        let tree = store.load_tree()?
        let terr: Option<lore.Error> = try {
            let _ = tree.add([
                lore.Tree.NewNode.directory("media", .Node(lore.Tree.NodeId.root())),
                lore.Tree.NewNode.file("asset.bin", .Entry(0), put.address, bytes.len()),
            ])?
            let meta = Map.new<str, lore.MetadataValue>()
            meta.insert("raw", .Binary([0, 1, 2, 255]))
            meta.insert("asset", .Address(put.address))
            tree.set_metadata(meta)?
            rev_opt = .Some(tree.commit(lore.Tree.CommitOptions { message: .Some("Direct media commit") })?)
            .None
        } catch { e => .Some(e) }
        lore.Tree.close_quiet(move tree)
        terr
    } catch { e => .Some(e) }
    lore.ContentStore.close_quiet(move store)
    if move err is .Some(e) { fail e }
    let .Some(rev) = rev_opt else { fail lore.Error.from_code(-1, "missing revision") }
    let spec = lore.RevisionSpecifier.id(rev.id)
    let _ = repo.list_tree(.Some(spec.clone()))?
    repo.read_file("media/asset.bin", .Some(spec))?
}
```

- **No checkout required:** `repo.list_tree(spec, prefix, opts)`, `repo.walk_tree(...)`, `repo.tree_node(path, spec)`, `repo.read_file(path, spec, range)`, `repo.read_file_into(path, mut dest, offset, spec)`, and `repo.read_file_chunks(...)` inspect trees and bytes directly. On a cloned repository, open `repo.open_store(lore.ContentStore.OpenOptions { remote: .Some(remote_url) })` to walk other revisions or fetch payloads the local clone only holds as headers.
- **After `Tree.commit`:** the working copy stays on the previous revision. Call `repo.sync(lore.SyncOptions { revision: .Some(lore.RevisionSpecifier.id(rev.id)) })` before `repo.push()` so the push sends the new revision.
- **Binary & address metadata:** `Tree.set_metadata` accepts all 7 `MetadataValue` variants including raw `.Binary` and `.Address`. The Slice 4 text setters (`set_revision_metadata`, `set_file_metadata`) still reject `.Binary` and `.Address` with `.NotSupported` (9).
- **Direct store operations:** `ContentStore.open_in_memory()` / `repo.open_store()` expose `put`, `put_file`, `get`, `get_into`, `get_chunks`, `get_file`, `copy_content`, `upload`, `obliterate`, `publish` / `get_published*`, `mutable_load` / `mutable_store` / `compare_and_swap` / `mutable_list`, and `flush`. Repository helpers also expose `content_hashes`, `stored_content{,_at}`, `write_contents{,_at}`, and `obliterate{,_at}`. Note that `obliterate_at` requires the exact stored `(hash, context)` address, not the synthesized `file_id` context assigned by `Tree.add`.

### Locks, notifications and logins (Slice 6)

Locks and notifications need a repository opened with `offline: false`.

```blood
fn edit_exclusively(repo: lore.Repository, path: str, bytes: Vec<u8>) needs {
    std.sys.Fs, std.sys.Stdio, lore.Capi, lore.Sys
} fails { lore.Error, std.sys.IoError } {
    let _ = repo.lock([path.clone()])?
    for held in repo.lock_status([path.clone()])? { std.sys.Stdio.eprintln("${held.owner} has ${held.path}") }
    std.sys.Fs.write("${repo.path}/$path", bytes)?
    let _ = repo.stage([path.clone()])?
    let _ = repo.commit("Edit $path")?
    let _ = repo.push()?
    let _ = repo.unlock([path.clone()])?
}
```

- **A lock is advisory.** It stops other users locking the file. Lore 0.16.0 still lets them commit and push it, so check `lock_status` before editing.
- **Locks need a server that authenticates.** Without that every client is `<unknown>`, and can release anyone's lock.
- `lock` is all or nothing. If somebody else holds a path it fails with `.Internal` (-1) and "resource already locked". A file must be staged or committed first (`.NodeNotFound`, 83). Locks belong to a branch: pass one as the second argument, or the current one is used.
- **Release only paths you hold.** `unlock` fails with `.LockNotFound` (91) if any path has no lock, and Lore may or may not have released the others. Read `lock_status` afterwards.
- `repo.locks(.{ owner: .Some("alice") })` filters by `branch`, `owner` or `path`. Lore refuses `owner` with `path`.

```blood
fn watch(repo: lore.Repository) needs { std.sys.Stdio, lore.Capi, lore.Sys } fails { lore.Error } {
    let feed = repo.subscribe()?
    let err: Option<lore.Error> = try {
        while feed.next(.Some(2000))? is .Some(update) {
            match update {
                .Progress(.FilesLocked { paths, user_id, .. }) => std.sys.Stdio.eprintln("$user_id locked $paths")
                .Progress(.BranchPushed { revision_number, user_id, .. }) => std.sys.Stdio.eprintln("$user_id pushed $revision_number")
                _ => ()
            }
        }
        .None
    } catch { e => .Some(e) }
    lore.Subscription.close(move feed)
    if move err is .Some(e) { fail e }
}
```

- `Subscription` is a `linear struct`: close it on every path. `next` returns `.None` when its time runs out or the subscription ended, and `is_open` tells which. `each` waits until your closure returns false or the subscription ends, and `repo.unsubscribe()` on another thread ends it.
- It reports your own changes too. A process can have one subscription for each repository, clones included. Another fails with `.AlreadyExists` (59).
- A subscription ends quietly when its server stops. Subscribe again, then `sync` to catch up.

```blood
fn sign_in(url: str) -> lore.User needs { std.sys.Stdio, lore.Capi, lore.Sys } fails { lore.Error } {
    lore.log_in_interactively(url, true) { update =>
        if update is .Progress(.ApprovalRequested { url: page, user_code }) {
            std.sys.Stdio.eprintln("Open $page and enter ${user_code ?? "no code"}")
        }
    }?
}
```

- It blocks until the user approves, and never opens a browser. `true` reuses a login that is still valid.
- Without a user: `lore.log_in(url, lore.Token.of(text))`, or `lore.log_in_client(url, id, secret)`. To store nothing, set `identity_token` or `access_token` in `Repository.Config` and leave `identity` out.
- Lore stores a token without checking it. The first call that uses a bad one fails with `.NotAuthenticated` (16) or `.NotAuthorized` (17).
- `repo.log_out()` also revokes the refresh token. `lore.log_out_at(service)` and `lore.clear_credentials()` only forget it. `lore.credentials()` lists what is stored. Showing a `Token` prints `Token(redacted)`.
- Set `LORE_AUTH_STORE=fallback` in tests and CI, or Lore puts the store's key in the login keychain.

**Online calls have no time limit.** If the server goes away while a process is connected, the next online call, `status` included, waits until the server is back. Use an `offline: true` handle for work that shouldn't wait.

### Links, layers and shared stores (Slice 7)

For a game that must ship with a specific materials library, use a **link**. Here `game` is a clean online checkout with an initial commit and `library_url` names a pushed repository on the same server. The default source path is its root. You can also pin a directory within the source. A single file fails with `InvalidArguments`.

```blood
let pin = game.add_link(library_url, "vendor/materials")?
let info = game.link_info("vendor/materials")?
assert info.link.revision == .Some(pin)
let _ = game.commit("Pin materials")?
let _ = game.push()?
```

Check `links()` for pins and `staged_links()` for edited files inside mounts. Commit after `update_link(path)` returns a new ID or after `remove_link(path)`. The optional second argument to `commit` maps mount paths to source commit messages.

For a local overlay, use `game.add_layer("materials", "overlay")?` with the source name. A full URL failed with `NotFound`. The overlay stays out of clones. Staging and committing only its files advances the source while the parent keeps its revision. Inspect `layers()` and remove with `remove_layer("overlay")`. Leave purge and discard off unless you intend to lose files.

For shared offline storage, start with a fresh scratch `root` and create the store once. Pass the same parent directory to each repository. Preserve the original partition and the entire address when handing a generated asset to another process.

```blood
let pool = "$root/cache"
let shared = lore.create_shared_store(.None, .Some(pool.clone()))?
let location = lore.StoreLocation.Shared(.Some(pool))
std.sys.Fs.make_dir_all("$root/frames")?
std.sys.Fs.make_dir_all("$root/stems")?
let frames = lore.Repository.create("$root/frames", .{ name: "frames", store: location.clone() })?
let stems = lore.Repository.create("$root/stems", .{ name: "stems", store: location.clone() })?
let writer = frames.open_store()?
let put = writer.put([0, 255, 8], frames.id) catch { e => {
    lore.ContentStore.close_quiet(move writer)
    fail e
} }
lore.ContentStore.close(move writer)?
let reader = stems.open_store()?
let bytes = reader.get(put.address, frames.id) catch { e => {
    lore.ContentStore.close_quiet(move reader)
    fail e
} }
lore.ContentStore.close(move reader)?
assert bytes == [0, 255, 8]
assert frames.store_entries(put.address)?[0].found == .Address
assert !frames.verify_state()?
std.sys.Stdio.eprintln("Shared store at ${shared.path}")
```

- Inspect `lore.shared_stores(true)`, `lore.shared_configuration()` and `repo.instances()`. A hash-only match in `store_entries` does not establish an exact context match. Keep the address from `put`.
- `state_dump()` describes the tree. `verify_state()` returns whether Lore healed staged state. Missing bytes can remain missing even with `verify_state(.None, true)`. Close handles before `flush()`, `collect_garbage()` and `release_stores()`. GC can leave unreferenced content intact.
- Query `lore.service_status()` before coordinating service ownership. `start_service()` requires a separately configured executable. Only refusal and stopping an absent service were tested. Never start one from a test. Automatic service and shared-store settings persist beyond the call.

Phase 1 and Phase 2 are complete. See [coverage and limitations](../docs/PHASE1.md#phase-1-coverage) and [Phase 2 notes](../docs/PHASE1.md#phase-2-in-memory-batch-commits-typed-provenance-and-demos).

## Performance guidance

Grounded in how the binding works — measure your own workload before optimizing further:

- **Batch staging over per-file calls.** Each `stage` call opens an OS pipe, marshals arguments in an arena, starts an async Lore call, and drains until `END`. Pass all changed paths in one `repo.stage(paths)` call (or `"."` with `.loreignore`) instead of looping one path at a time.
- **Control scanning and tree counts.** Pass `StageOptions { scan: false }` when staging explicit known files (such as freshly generated outputs). Pass `StatusOptions { paths, scan: false, count: false }` when you only need staged state or the head revision without scanning the working tree or counting every node.
- **Reuse `Repository` handles.** `Repository.open` runs an offline status read on every call to validate the path and cache `RepositoryId`. Open once per session and pass the handle around.
- **Tune `event_interval_ms` and keep callbacks cheap.** Events cross from Lore's worker thread to the caller over an OS pipe via `receive`, and `*_with` invokes your closure on the caller thread as frames are read. Raise `Repository.Config.event_interval_ms` (for example `50`–`250`; `0` lets Lore choose) for large transfers, and never block or run heavy I/O inside the callback — falling behind fills the pipe buffer and stalls Lore's thread. Leave `configure_logging` at `LORE_LOG_LEVEL_NONE` outside diagnostics.
- **Cap concurrency when needed.** Set `Repository.Config.max_connections` to limit parallel storage connections (`None` uses Lore's default).
- **Prefer direct `ContentStore` and `Tree` calls for large media.** `put`, `put_file`, `get_into`, `get_file`, and `write_contents` avoid Blood payload copies (stationary pointers pinned until `LORE_EVENT_END`). `get` / `read_file` allocate once and use `get_into`. `get_chunks` / `read_file_chunks` stream leaf fragments through a 32 KiB stack buffer inside `receive` (one `Vec<u8>` allocated per chunk on the caller thread). `Tree.set_metadata` makes one owned copy of `.Binary` payloads (`pinned_blobs`) for the call.
- **Generated content.** Use `ContentStore.put` + `Tree` for commits that skip the working tree (then `sync` before `push`), or write outputs once and batch-stage with `scan: false`.

## Error handling

Functions fail with `lore.Error { code: i32, kind: Error.Kind, message: str, trace: Vec<Error.TraceLocation> }`. `code` preserves raw numeric codes from Lore; `err.category()` groups them by registry range; `std.Show` formats the message and trace.

Treat `NothingStaged` and `PathIgnored` as normal control flow rather than crashes:

```blood
let committed: Option<lore.Revision> = try {
    .Some(repo.commit("Auto-save")?)
} catch {
    lore.Error { kind: .NothingStaged, .. } => .None
    err => fail err
}
```

```blood
let staged = try {
    repo.stage(paths)?
} catch {
    lore.Error { kind: .PathIgnored, message, .. } => {
        std.sys.Stdio.eprintln("Skipped ignored input: $message")
        []
    }
    err => fail err
}
```

Other `Error.Kind` variants callers commonly handle: `.RepositoryNotFound` (89), `.RepositoryAlreadyExists` (58), `.NoRemote` (111), `.NodeNotFound`, `.Disconnected` / `.NotConnected`, `.BranchAdvanced`, `.Divergent`, `.Conflict`, `.LocalModifications`, `.InvalidArguments`, and `.ShutDown` (193). Avoid swallowing unrelated `lore.Error` variants.
