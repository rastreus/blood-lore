# Working in blood-lore

Blood 0.0.30 bindings for Lore 0.16.0. Read [docs/SPIKE.md](docs/SPIKE.md) first. `README.md` has the commands.

- Call Lore through its C API. Never run the `lore` command, and add no C source or shims.
- `lore/vendor/include/lore.h` is the authority. Blood can't check a foreign declaration against it, so take sizes, offsets and event tags from clang, and add each new struct to `lore/capi_tests.blood`.
- Spell out padding. Lore requires every byte of an argument struct to be zeroed.
- Keep the packages free of `std.Unsafe`.
- An event and everything it points to is gone when the callback returns. Copy inside `receive`, and do nothing slow there.
- A status of 0 doesn't mean every path was found. Look for `PATH_IGNORE`.
- Never commit `lore/vendor/` or `build/`.
- Run the spike after any change to `lore/`, and quote what it printed.
