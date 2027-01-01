# Phase 0: can Blood call Lore?

Yes. Blood 0.0.30 calls Lore 0.16.0's C library directly. The spike makes an offline repository, stages and commits a file, and reads the commit back through both history and status. Nothing blocked it. It uses no C shim, no `std.Unsafe` and no `lore` command.

Run on 1 January 2027, on macOS 27.3 (arm64) with Apple clang 21.0.0.

## What ran

`sh spike.sh`, which builds `spike/main.blood` and runs it on a new directory (the long scratch path is shortened to `…` here):

```
1 version: 0.16.0+3224
  user directory: …/home/Library/Application Support/com.epicgames.lore
2 created: spike at …/repo, id 01a2d271ebfa77738436f8cee4e986cd
3 staged: note.txt, action 1
  committed: revision 1, 2302f7780a395df6e29d4e62ea7c3f8e95fcaa364d4e4573605efb330a317823
4 history: revision 1, 2302f7780a395df6e29d4e62ea7c3f8e95fcaa364d4e4573605efb330a317823
    message: Add a note from Blood
    created-by: spike@blood-lore.invalid
    committed-by: spike@blood-lore.invalid
  status: main at revision 1, 2302f7780a395df6e29d4e62ea7c3f8e95fcaa364d4e4573605efb330a317823
    files in the tree: 1, changed on disk: 0
5 a second commit is refused: 40, Nothing staged for commit
6 shutdown: 0
```

| Step | C functions | Result |
| --- | --- | --- |
| 1. Version | `lore_version`, `lore_user_directory` | ran |
| 2. Create an offline repository | `lore_repository_create_async` | ran |
| 3. Stage and commit | `lore_file_stage_async`, `lore_revision_commit_async` | ran |
| 4. Read it back | `lore_revision_history_async`, `lore_repository_status_async` | ran |
| 5. See an error cross over | `lore_revision_commit_async` with nothing staged | error 40, as the header defines it |
| 6. Shut down | `lore_shutdown` | 0, so every call had ended |

The program fails unless history and status both name the revision that commit returned, the message comes back, and the tree holds one unchanged file.

Also checked by hand, and not in the repository:

- The release build ran 25 times on new repositories without a failure.
- A separate C program, built against the same header, opened a repository the spike had made. It found the same revision, and wrote out `note.txt` with the text Blood had put in it. It also showed that Lore runs callbacks off the main thread.

Not tried: a server, more than one call at a time, large files, and any platform but macOS arm64.

## How Blood calls C

The source is `blood guide ffi` in the 0.0.30 toolchain. BloodKit already uses the same mechanism for Metal and CoreText.

- **Calls in:** `extern service`. Each operation names a C symbol, and the package lists the symbols it may use under `ffi.symbols` in `package.blood`. A program reaches them with `provide { lore.Capi }`, and a package that depends on `lore` needs `allow_ffi: true`.
- **Structs:** `@repr(C)`. A plain struct parameter is passed as `const S *`, and a `move` one by value. Lore needs both: arguments go by pointer and the callback configuration by value.
- **Callbacks:** `@c_fn("name")` gives a Blood function a C symbol, and an `extern service` operation marked `@c_symbol("name")` returns its address as a `std.ffi.CFn`.
- **Linking:** `libs`, `lib_dirs` and `ld_flags` in the manifest.

Blood can also export a C ABI (`@export`, `--emit staticlib` or `cdylib`). That isn't needed here.

Limits that matter to this project:

- Blood doesn't read C headers, so every declaration is written by hand. Nothing in the compiler would notice a wrong one.
- `lib_dirs` must stay inside the package, which is why the library sits in `lore/vendor/` and not at the root.
- `ffi.archives` can download and link a prebuilt library by digest, but it refuses Lore's tarball: `must contain an 'include' or 'lib' directory`. Lore puts the files at the top level.
- Native `blood test` binaries link Lore and can't find it, because they run from Blood's cache. Setting `DYLD_LIBRARY_PATH` didn't fix it reliably. The layout tests run with `--engine vm`. Tests that call Lore need an answer in Phase 1.
- The guide says an exported function in a fetched package can't `provide` services for itself. `receive` names its one service in `needs`, which the guide allows. This hasn't been tried from a fetched package.

## The library

The official release has everything, so nothing was built from source.

- Asset: `liblore-v0.16.0-aarch64-apple-darwin.tar.gz` from the [v0.16.0 release](https://github.com/EpicGames/lore/releases/tag/v0.16.0)
- SHA-256: `e9fed72e4d3fac85137971aabc8f3db59d1971633954ef63698f5479dc7790cf`, which matches the digest GitHub publishes for it
- Contents: `liblore.dylib` (48 MB, signed as `com.epicgames.lore`), `lore.h`, and Lore's license and notices. There is no static library.
- It calls itself `0.16.0+3224` and exports 356 functions, 172 of them `_async`.

The manifest:

```
libs: ["lore"]
lib_dirs: ["vendor/lib"]
ld_flags: ["-Wl,-rpath,@loader_path/lib"]
```

The link line Blood makes of it, with its object list shortened:

```
clang @objects.rsp -o spike --target=arm64-apple-macosx15.0 -Wl,-no_deduplicate \
  -F/System/Library/Frameworks -F/Library/Frameworks \
  -L<repo>/lore/vendor/lib -llore -Wl,-rpath,@loader_path/lib
```

The library's install name is `@rpath/liblore.dylib`, so a program needs `lib/liblore.dylib` beside it. `spike.sh` copies it there.

## Waiting for a call to end

An `_async` function returns at once. Its events arrive on Lore's own threads, one at a time for each call, and every call ends with `COMPLETE` and then `END`, even one Lore refuses to start. An event's memory is only lent until the callback returns.

The spike gives each call a pipe:

1. `Pump.open` makes the pipe. The write end goes to Lore as the callback's `user_context`.
2. `receive` runs on Lore's thread. It copies the event, follows the string pointers for the tags it knows, and writes it all to the pipe as one frame.
3. `Pump.wait` blocks on the read end until `END`, then closes both ends. If `COMPLETE` carried an error it fails with the code and message. Otherwise it returns the other events.

The two threads share no memory, so there is no lock to get wrong. `Pump` is a `linear struct`, so the compiler refuses a path that opens one and forgets it. That caught a real leak in the first draft.

It is simple, and has costs:

- The caller's thread is blocked for the whole call. There is no cancelling and no timeout.
- Events are returned together at the end, so there is no live progress.
- If the reader fell behind by more than a pipe's buffer, the callback would block one of Lore's threads. Here the reader does nothing but read.
- If the pipe breaks, `receive` traps and ends the program, because the other choice is a caller that waits for ever.

## What Lore did that we didn't expect

- **A missing path is a success.** Relative paths resolve against the process's own directory unless `working_directory` is set, whatever `repository_path` says. The first run staged nothing, and Lore completed with status 0. The only sign was a `PATH_IGNORE` event.
- **It makes a directory under the home folder** (`~/Library/Application Support/com.epicgames.lore`), even for an offline repository with its own store. `spike.sh` gives it a `HOME` in the scratch directory.
- **Event tags are mostly unnumbered in the header.** They were taken from clang, and could move between releases.

## Recommended shape for Phase 1

**Layers.** Keep the raw declarations (`Capi`, the argument structs) separate from the API people use. Consider generating the declarations and the layout tests from `lore.h`: there are 356 functions, and hand copying is where a silent mistake would come from.

**Calls.** One private function should own the order the spike repeats by hand: build arguments in an arena, open the pump, start, wait. Use the `_async` functions throughout, as lore-swift does. A `Repository` value should hold the path and identity, and always set `working_directory`.

**Errors.** One `lore.Error` with the code, the message and the trace. Name the codes a caller would act on (nothing staged, conflict, branch advanced, not found) and keep the number for the rest, since Lore can add codes. Treat `-1` as internal. Turn `PATH_IGNORE` into an error, or return the ignored paths, so that a stage of nothing can't look like a success.

**Strings and buffers.**
- Into Lore: copy strings into an arena that outlives the start of the call. Lore copies arguments before it returns.
- The exception is bytes lent through `lore_bytes_t` and `lore_bytes_mut_t`. Those must stay put until `COMPLETE`, so the pump should own them. Phase 2's in-memory commits depend on this.
- Out of Lore: copy everything in the callback and hand back owned values. Lore's strings have a length, and an empty one is a null pointer, so read the length first.
- Decode each event into a typed enum, in place of the spike's raw bytes and offsets.

**Progress.** Have `wait` take a closure and call it on the caller's thread for each event as it is read. The pipe already delivers them in order. Keep work out of `receive`. `event_interval_ms` sets how often Lore reports.

**Cancelling.** 0.16.0 has cancel tokens, but many functions say they don't take one yet. Add cancelling per function, and still wait for `END` afterwards.

**Shipping.** Publish Lore's library repackaged with `lib/` and `include/` directories and its notices, so `ffi.archives` can fetch it. Until then a project can't depend on `lore` by URL, because `lore/vendor/` isn't committed. (Since done: see [PHASE1.md](PHASE1.md#native-archive).)
