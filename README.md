# blood-lore

[Lore](https://github.com/EpicGames/lore), from Blood.

Blood bindings for Lore, the version control system from Epic Games. They call Lore's own C library. This is not a port of Lore, it doesn't run the `lore` command, and it isn't affiliated with or endorsed by Epic Games.

The [Phase 1 foundation](docs/PHASE1.md) provides generated raw C declarations and a repackaged native archive. The offline spike creates a repository, commits a file and reads it back. The higher-level Blood API is still to come.

## Pins

| | Version | Where |
| --- | --- | --- |
| [Blood](https://blood-lang.org) | 0.0.30 | `workspace.blood` |
| Lore | 0.16.0 | `fetch-lore.sh`, by SHA-256 |

[lore-swift](https://github.com/mattt/lore-swift), which covers nearly all of the C API, is the implementation to mirror.

## Build and run

You need an Apple silicon Mac with macOS 15 or later, Xcode Command Line Tools, Python 3.9+ and Blood 0.0.30. The first run downloads Lore's 21 MB library from its GitHub release. You don't need Rust, a Lore server or the `lore` command.

```sh
sh spike.sh
```

To check a change:

```sh
export PATH="$HOME/.blood/bin:$PATH"
sh fetch-lore.sh                   # once, and again when the Lore pin moves
python3 tools/generate.py --check  # omit --check to regenerate declarations and tests
blood check lore spike
blood lint lore spike
blood test lore --engine vm        # struct layouts against the header
sh spike.sh
```

## Layout

- `lore/`: the bindings. Clang supplies the declarations in `capi.blood` and layout checks in `capi_tests.blood`, and `events.blood` brings a call's events back from Lore's threads.
- `spike/`: the Phase 0 program.
- `docs/SPIKE.md`: what the spike found, and the shape it recommends for Phase 1.
- `fetch-lore.sh`: builds a Blood native archive in `build/` and installs it under `lore/vendor/`. Both directories are ignored. Git URL consumers still need a published archive and manifest pin.

## Plan

0. **Spike.** Done: see [docs/SPIKE.md](docs/SPIKE.md).
1. **Core bindings**, in the order lore-swift covers the API:
   1. errors, create, stage, commit, status
   2. push, clone, sync, with progress
   3. revisions, history, diffs
   4. branches and merges
   5. metadata and dependencies
   6. revision trees and the content store
   7. locks, notifications, authentication
   8. links, layers, shared stores, the background service, maintenance
2. **Provenance and in-memory commits.** A Blood-idiomatic layer for recording how a file was made, and for committing bytes that never touch a working tree.
3. **Integration demos**, with bloodshot-style assets and blood-sound renders.

## License

MIT, see [LICENSE](LICENSE). Lore is also MIT, copyright Epic Games, Inc.: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
