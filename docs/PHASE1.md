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
