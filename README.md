<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo.svg">
    <img src="docs/logo-light.svg" width="208" alt="A red drop inside three crossing orbits">
  </picture>
</p>

# blood-lore

Version big files from [Blood](https://blood-lang.org), with [Lore](https://github.com/EpicGames/lore).

Lore is the open source version control system from Epic Games, built for projects that combine code with large binary assets. blood-lore calls its C library directly. It isn't a port, and it never runs the `lore` command. It isn't affiliated with or endorsed by Epic Games.

| | Version | Pinned in |
| --- | --- | --- |
| Blood | 0.0.30 | `workspace.blood` |
| Lore, repackaged for Blood | 0.16.0 | `lore/package.blood`, by SHA-256 |
| Lore, as Epic Games publishes it | 0.16.0 | `fetch-lore.sh`, by SHA-256 |

Working today: create, open, stage, commit, status, history, diffs, branches, merges, revert, cherry-pick, push, clone, sync, typed metadata, tagged file dependencies, revision trees, direct content store access, **in-memory batch commits**, **typed provenance helpers**, file locks, notifications, logins, links, layers, shared stores, service controls and maintenance.

For agents: read [AGENTS.md](AGENTS.md) before working in this repository, or point consumer agents at [skill/SKILL.md](skill/SKILL.md) to use `blood-lore` in another Blood project.

## Use it from another project

You need an Apple silicon Mac with macOS 15 or later, Xcode Command Line Tools and Blood 0.0.30.

Add the package, pinned to this commit or a later one:

```sh
blood pkg add github:rastreus/blood-lore@b609e28fd934ed88e75c8a658c3c8e6e4f9a7caa --path lore --allow-ffi --allow-callback blood_lore_event
```

`--allow-ffi` lets the package call C. `blood_lore_event` is the one function Lore calls back, and Blood won't lock the package until you approve it. Add `caps: [.Fs, .Stdio]` to `package.blood` for this `main.blood`:

```blood
namespace app

pub fn main() needs { std.sys.Fs, std.sys.Stdio } fails { lore.Error, std.sys.IoError } {
    provide { lore.Live } {
        std.sys.Fs.make_dir_all("media")?
        let repo = lore.Repository.create("media", lore.Repository.CreateOptions {
            name: "media"
            config: .{ identity: .Some("artist@studio.invalid") }
        })?
        std.sys.write_text("${repo.path}/scene.json", "{}\n")?
        let _ = repo.stage(["scene.json"])?
        let rev = repo.commit("Add opening scene")?
        std.sys.Stdio.eprintln("revision ${rev.number}: ${rev.id}")
        lore.shutdown()?
    }
}
```

Blood links Lore's library but doesn't copy it beside your program. Copy it after building, and ship the two notices with it:

```sh
blood build app.main -o out/app
lore=${BLOOD_PKG_CACHE:-$HOME/.cache/blood/v1/pkgs}/native/b1f3b9f3d4537802c293b9c12e560e23b36fc4b017d056e7763a92441dad60d6
mkdir -p out/lib
cp "$lore/lib/liblore.dylib" "$lore/LICENSE.txt" "$lore/THIRD-PARTY-NOTICES.txt" out/lib/
out/app
```

Without that copy the program stops with `Library not loaded: @rpath/liblore.dylib`. `blood run` always stops there, because it builds into Blood's cache. The first `blood build` downloads the library, 21 MB, and checks its SHA-256. Later builds in any project reuse it.

## What you can do

Each example assumes an open `repo`. The [skill](skill/SKILL.md) has more, with errors and performance advice, and the [API notes](docs/PHASE1.md) record how Lore behaved when tested.

### Compare revisions

```blood
let base = lore.RevisionSpecifier.number(1, "main")
let head = repo.revision(lore.RevisionSpecifier.latest("main"))?
let tip = lore.RevisionSpecifier.id(head.id)
let revisions = repo.history_between(base, tip)?
std.sys.Stdio.eprintln("${revisions.len()} revisions since the first")
for file in repo.diff(base, tip)? {
    std.sys.Stdio.eprintln("${file.change.action} ${file.change.path}")
}
```

A diff gives actions, paths and content addresses. For text files, pass `lore.DiffOptions { patches: true }` to get patches too.

### Branch and merge

```blood
let _ = repo.create_branch("feature")?
let _ = repo.switch_branch("main")?
let merged = repo.merge_branch("feature", lore.MergeOptions { message: .Some("Merge feature") })?
if merged.has_conflicts() {
    let _ = repo.resolve_conflicts(merged.conflict_paths(), .Theirs)?
    let _ = repo.commit("Resolve feature merge")?
}
```

`branch_diff` previews conflicts and `abort_merge` backs out. A `sync` can also leave a merge to resolve. In those, Lore 0.16.0 swaps `.Mine` and `.Theirs`: see [the notes](docs/PHASE1.md#slice-3b-branches-and-merges).

### Push, clone and sync

Here `source` is a repository created with its server URL as the name and `offline: false` in its configuration.

```blood
let sent = source.push()?
let copy = lore.Repository.clone_with(url, path, lore.Repository.CloneOptions {}) { event =>
    if event is .Progress(p) { std.sys.Stdio.eprintln("Cloned ${p.files_cloned} of ${p.files_to_clone}") }
}?
let synced = copy.sync(lore.SyncOptions { revision: .Some(lore.RevisionSpecifier.latest(sent.branch)) })?
if !synced.server_answered { std.sys.Stdio.eprintln("No server. Using local history.") }
```

An online `sync` succeeds even when the server can't be reached, so check `server_answered`. Push and clone fail with `Disconnected` instead.

### Lock files and hear about changes

Here `team` is a repository opened with `offline: false`.

```blood
let feed = team.subscribe()?
let heard: Option<lore.Error> = try {
    let _ = team.lock(["hero.png"])?
    for held in team.locks()? { std.sys.Stdio.eprintln("${held.owner} has ${held.path}") }
    let _ = team.unlock(["hero.png"])?
    while feed.next(.Some(1000))? is .Some(update) {
        if update is .Progress(change) { std.sys.Stdio.eprintln("$change") }
    }
    .None
} catch { e => .Some(e) }
lore.Subscription.close(move feed)
if move heard is .Some(e) { fail e }
```

A lock stops other people locking the file. It doesn't stop them changing or pushing it: Lore 0.16.0 accepts the push. Locks also need a server that authenticates, because one that doesn't treats everyone as the same user.

### Log in

`lore.log_in_interactively` reports a page and code for the user to approve, and never opens a browser itself. `lore.log_in` takes a token and `lore.log_in_client` a client secret. Lore stores the login for later calls. To store nothing, set `identity_token` in the repository's configuration. See [Slice 6](docs/PHASE1.md#slice-6-locks-notifications-and-authentication) for what was tested and what wasn't.

### Walk trees and read or write bytes directly

```blood
let store = repo.open_store()?
let data: Vec<u8> = [1, 2, 3, 4]
let rev_opt: Option<lore.Revision> = .None
let err: Option<lore.Error> = try {
    let put = store.put(data, repo.id)?
    let tree = store.load_tree()?
    let terr: Option<lore.Error> = try {
        let _ = tree.add([lore.Tree.NewNode.file("blob.bin", .Node(lore.Tree.NodeId.root()), put.address, data.len())])?
        rev_opt = .Some(tree.commit(lore.Tree.CommitOptions { message: .Some("Direct blob commit") })?)
        .None
    } catch { e => .Some(e) }
    lore.Tree.close_quiet(move tree)
    terr
} catch { e => .Some(e) }
lore.ContentStore.close_quiet(move store)
if move err is .Some(e) { fail e }
if move rev_opt is .Some(rev) {
    let entries = repo.list_tree(.Some(lore.RevisionSpecifier.id(rev.id)))?
    let back = repo.read_file("blob.bin", .Some(lore.RevisionSpecifier.id(rev.id)))?
    let _ = (entries.len(), back.len())
}
```

Both `ContentStore` and `Tree` are `linear` handles: close them on every path. `put` and `get_into` pass stationary buffers straight to Lore with zero payload copies, `get` / `read_file` allocate once using `get_into`, and `get_chunks` / `read_file_chunks` stream leaf fragments. `Tree.set_metadata` accepts all 7 `MetadataValue` variants including raw `.Binary` and `.Address`. See [Slice 5](docs/PHASE1.md#slice-5-revision-trees-and-direct-content-access) for copy accounting and verified clone/remote behavior.

### Commit generated assets from memory with provenance

```blood
let prov = lore.Provenance {
    output: "renders/frame.ppm"
    generator: "my-renderer"
    project: .Some("scenes/orbit.scene")
    seed: .Some(4242)
    settings: .Some("width=256,height=256,samples=16")
    inputs: [lore.ProvenanceInput.of("scenes/orbit.scene", ["scene"])]
}
let batch = repo.commit_batch(
    "Render frame from memory",
    [
        lore.BatchFile.text("scenes/orbit.scene", "seed = 4242\n"),
        lore.BatchFile.of("renders/frame.ppm", [80, 54, 10]),
    ],
    lore.BatchOptions { provenance: .Some(prov) },
)?
let spec = lore.RevisionSpecifier.id(batch.revision.id)
assert repo.revision_provenance(.Some(spec))? == batch.provenance
```

`commit_batch` writes every buffer straight into Lore's content store in one revision without touching the working tree, auto-fills `output_hash`, `output_address`, and input addresses, and returns the exact addresses from `ContentStore.put`. Pass `sync_checkout: true` before pushing. For staged working-copy files with per-file metadata and native Lore dependency edges, call `repo.stage_provenance(prov)` and read back with `repo.file_provenance(path, spec)`. See the [provenance section of the skill](skill/SKILL.md#provenance-commits-for-generated-assets-phase-2--start-here) and [Phase 2 notes](docs/PHASE1.md#phase-2-in-memory-batch-commits-typed-provenance-and-demos).

### Record how an asset was made

The [worked provenance examples](skill/SKILL.md#provenance-commits-for-generated-assets-phase-2--start-here) cover both in-memory batch commits (`commit_batch` + `revision_provenance`) and staged commits (`stage_provenance` + `file_provenance` + `add_file_dependencies`). Underneath, `set_file_metadata`, `set_revision_metadata`, and `add_file_dependencies` remain available directly.

Use `file_dependencies` with `reverse: true` to find the assets affected by a changed input. Direct edges carry tags. Branch and repository labels live on the server, so offline edits to those labels fail with `NoRemote` (111). See [Slice 4](docs/PHASE1.md#slice-4-metadata-and-dependencies) for the full API and verified behavior.

### Share assets and inspect storage

Use `repo.add_link(url, "vendor/materials")` to pin a repository in a game. Commit and push the mount to include it in clones. Use `repo.add_layer("materials", "overlay")` for a checkout-local overlay. A commit of only overlay files advances the source repository.

The [shared-store example](skill/SKILL.md#links-layers-and-shared-stores-slice-7) reads one repository’s bytes from another. Keep the original partition, hash and context. `store_entries` distinguishes exact addresses from hash matches.

Use `state_dump` to inspect a tree and `verify_state` to check local state. Garbage collection can leave unreferenced bytes intact. Service controls require a separate executable for startup. Tests cover stopped status, stop and failed starts only. See the [verified findings](docs/PHASE1.md#slice-7-links-layers-shared-stores-service-and-maintenance).

## Made for media

Blood programs already make pictures, music and games. Lore stores big files in chunks and reuses the ones it has, so keeping every version is practical.

- **[bloodshot](https://github.com/anomalyco/bloodshot) scenes.** Commit a scene, its textures and its rendered frames as one revision, with a numeric seed and the render settings on each frame. Each frame then leads back to what made it.
- **[blood-sound](https://github.com/anomalyco/blood-sound) music.** Store the project and mix names on an export, link it to its stems, and use `file_history` to find an earlier take.
- **Games.** Textures, meshes, levels and audio are the work Lore was built for. Branch a level, preview the conflicts, and pick a side for files no one can merge by hand.
- **[BloodKit](https://github.com/rastreus/bloodkit) creations.** Version the textures, masks and captures in the same revision as the code that draws them direct to Metal.

None of them need a plugin: blood-lore versions the files they write. If you're making something with it, [open an issue](https://github.com/rastreus/blood-lore/issues) and show us.

## Work on blood-lore

You also need Python 3.9 or later. You don't need Rust, a Lore server or the `lore` command.

```sh
export PATH="$HOME/.blood/bin:$PATH"
sh fetch-lore.sh                               # once, and again when the Lore pin moves
python3 tools/generate.py --check              # omit --check to regenerate declarations and tests
blood check lore spike quickstart bloodshot blood_sound integration
blood lint lore spike quickstart bloodshot blood_sound integration
blood test lore --engine vm                    # struct layouts, errors, IDs, decoders, provenance, batch
sh spike.sh                                    # Phase 0 spike
sh examples/quickstart.sh                      # core API walkthrough
sh examples/bloodshot.sh                       # minimal bloodshot-shaped demo (synthesized PPM)
sh examples/blood-sound.sh                     # minimal blood-sound-shaped demo (synthesized WAV)
sh test-native.sh                              # real-library integration suite
```

`fetch-lore.sh` downloads Lore's own release, another 21 MB, for the generator's header and the library these scripts use.

To test against a server, place Epic's `loreserver-v0.16.0-aarch64-apple-darwin.tar.gz` under `build/` or set `LORESERVER_ARCHIVE` to its path, then run `python3 test-server.py`. It checks the archive and runs two temporary servers on loopback, one of which demands logins from a stand-in identity provider. Then it stops them and tests what calls do without one. It never downloads the server. Last verified 2027-01-01: see [what it proves](docs/PHASE1.md#verification).

| Path | What's there |
| --- | --- |
| `lore/` | The package. `capi.blood` and `capi_tests.blood` are generated. |
| `examples/quickstart/` | The core API from create to shutdown. |
| `examples/bloodshot/` | Minimal demo in the shape of `bloodshot` (synthesizes a deterministic 256×256 PPM frame, not the real renderer). |
| `examples/blood-sound/` | Minimal demo in the shape of `blood-sound` (synthesizes a deterministic 16 s WAV and measures `.lore` growth, not the real app). |
| `tests/integration/` | Tests against the real library and server. |
| `spike/` | The first proof that Blood could call Lore, [written up here](docs/SPIKE.md). |
| `tools/` | The declaration generator and archive repackager. |
| `docs/` | Design notes, and the [website](https://rastreus.com/blood-lore/). |

## Plan

**Phase 1 and Phase 2 are complete.** All 356 C functions have generated declarations, and the typed bindings use 139 of 172 operation families (see the [coverage inventory](docs/PHASE1.md#phase-1-coverage) for the remaining 33). Phase 2 adds in-memory batch commits (`lore/batch.blood`), versioned typed provenance helpers (`lore/provenance.blood`), and two minimal runnable demos (`examples/bloodshot/` and `examples/blood-sound/`). See [Phase 2 notes](docs/PHASE1.md#phase-2-in-memory-batch-commits-typed-provenance-and-demos) for verified Lore 0.16.0 findings and measured WAV storage numbers.

## Thanks

To **Mattt**, whose [post announcing lore-swift](https://x.com/mattt/status/2116159688052208052) on 30 October 2026 started this project. He was making a videogame with his kids and hit the limits of Git LFS. In his trial, about 1,300 files totaling 395 MB took 4.8 MiB in a Lore store, against 375 MiB for `.git` with LFS. Five small edits to a 32 MB WAV grew the Lore server by 1.9 MiB, against 155 MiB for LFS. The post made Russell consider Lore, and then Lore with Blood.

It also made the case for Lore's provenance: files and revisions can carry typed metadata in immutable history, and files can declare tagged dependencies on each other.

To **[lore-swift](https://github.com/mattt/lore-swift)**, the elder sibling and the model for this port. It covers nearly all of Lore's C API. If you write Swift, use it.

To **Epic Games and everyone who works on [Lore](https://lore.org)**, for building it and releasing it under MIT. And to **the [Blood](https://github.com/anomalyco/blood) team**, for a language that can call it without a line of C.

## License

MIT, see [LICENSE](LICENSE). Lore is also MIT, copyright Epic Games, Inc.: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
