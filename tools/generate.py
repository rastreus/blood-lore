"""Generate Lore's raw Blood API and its ABI checks from the pinned Darwin header."""
import argparse
import json
import re
import subprocess
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "lore"
HEADER = PACKAGE / "vendor/include/lore.h"
BANNER = """// Generated from Lore 0.16.0 by python3 tools/generate.py. Do not edit.
namespace lore
"""
# Preserve the spike's public type and field names.
NAMES = {
    "string": "Text", "string_array": "Texts", "global_args": "Globals",
    "repository_create_args": "CreateArgs", "file_stage_args": "StageArgs",
    "revision_commit_args": "CommitArgs", "repository_status_args": "StatusArgs",
    "revision_history_args": "HistoryArgs", "event_callback_config": "Callback",
    "event": "EventData",
}
FIELDS = {("Text", "string"): "at", ("Text", "length"): "len",
          ("Texts", "ptr"): "at", ("Callback", "user_context"): "context"}
SCALARS = {"uint8_t": "u8", "uint16_t": "u16", "uint32_t": "u32",
           "uint64_t": "u64", "int32_t": "i32", "int64_t": "i64",
           "int": "i32", "uintptr_t": "u64"}
CALLBACK = "void (*)(const struct lore_event_t *, uint64_t)"


def clang(*flags):
    return subprocess.check_output([
        "clang", "-target", "arm64-apple-macosx15.0", "-x", "c", "-fsyntax-only",
        "-Wno-pragma-once-outside-header",
        *(arg for flag in flags for arg in ("-Xclang", flag)), HEADER
    ], text=True)


def layouts():
    dump = clang("-fdump-record-layouts-complete", "-fdump-record-layouts-simple")
    pattern = (r"Type: struct (lore_\w+)\s+Layout: <ASTRecordLayout\s+"
               r"Size:(\d+)\s+DataSize:\d+\s+Alignment:(\d+)\s+FieldOffsets: \[([\d, ]+)\]>")
    result = {}
    for name, size, align, offsets in re.findall(pattern, dump):
        bits = [int(x) for x in [size, align, *offsets.split(",")]]
        if any(n % 8 for n in bits):
            raise ValueError(f"non-byte layout in {name}")
        size, align, *offsets = [n // 8 for n in bits]
        result[name] = size, align, offsets
    return result


def typename(name):
    stem = name.removeprefix("lore_").removesuffix("_t")
    return NAMES.get(stem, "".join(word.capitalize() for word in stem.split("_")))


def members(node, kind):
    for item in node.get("inner", []):
        if item["kind"] == kind:
            yield item.get("name"), item["type"]["qualType"]


def scalar(t):
    if t.startswith("enum lore_"):
        return "i32" if t == "enum lore_error_code_t" else "u32"
    return SCALARS[t]


def field_type(t, abi, aliases, remaining):
    """Blood type, default expression and occupied bytes, excluding following padding."""
    t = aliases.get(t, t)
    if t == CALLBACK:
        return "std.ffi.CFn<fn(std.ffi.Ptr<EventData>, u64) -> ()>", None, 8
    if t.endswith(" *"):
        return "u64", "0", 8
    if t.startswith("union lore_"):
        # The active member depends on the tag. Keep the storage aligned and zeroed.
        if remaining % 8:
            raise ValueError(t)
        return f"[u64; {remaining // 8}]", f"[0; {remaining // 8}]", remaining
    if match := re.fullmatch(r"(.+)\[(\d+)\]", t):
        elem, default, size = field_type(match[1], abi, aliases, remaining)
        return f"[{elem}; {match[2]}]", f"[{default}; {match[2]}]", size * int(match[2])
    if t.startswith("struct lore_"):
        name = t.split()[1]
        return typename(name), typename(name) + " {}", abi[name][0]
    typ = scalar(t)
    return typ, "0", int(typ[1:]) // 8


def record(node, abi, aliases, out, tests):
    name = node["name"]
    blood = typename(name)
    size, align, offsets = abi[name]
    fields = list(members(node, "FieldDecl"))
    if len(fields) != len(offsets):
        raise ValueError(name)
    derive = " @derive(Copy)" if size <= 64 else ""
    out.extend(["", f"/// {name}", "@repr(C)" + derive, f"pub struct {blood} {{"])
    tests.extend(["", f'test "{name} layout" {{', f"    assert std.mem.size_of<{blood}>() == {size}",
                  f"    assert std.mem.align_of<{blood}>() == {align}"])
    end = 0
    for (field, t), offset in zip(fields, offsets):
        if offset < end:
            raise ValueError(f"overlapping fields in {name}")
        if offset > end:
            padding(out, end, offset - end)
        if field is None:
            out.append(f"    // SKIP {name} anonymous union members. The tag selects the active member.")
            field = "payload"
        field = FIELDS.get((blood, field), field)
        typ, default, width = field_type(t, abi, aliases, size - offset)
        init = "" if default is None else " = " + default
        out.append(f"    pub {field}: {typ}{init}")
        tests.append(f'    assert std.mem.offset_of<{blood}>("{field}") == {offset}')
        end = offset + width
    if end > size:
        raise ValueError(name)
    if end < size:
        padding(out, end, size - end)
    out.append("}")
    tests.append("}")


def padding(out, offset, count):
    zeros = r"\x00" * count
    out.append(f'    pub pad_{offset}: [u8; {count}] = b"{zeros}"')


def function(node, aliases):
    name = node["name"]
    result = node["type"]["qualType"].split("(")[0].strip()
    params = []
    for param, t in members(node, "ParmVarDecl"):
        t = aliases.get(t, t)
        mode = ""
        if t == "const struct lore_event_t *":
            typ = "std.ffi.Ptr<EventData>"
        elif t.startswith("const struct lore_") and t.endswith(" *"):
            typ = typename(t.split()[2])
        elif t.startswith("struct lore_"):
            mode = "move "
            typ = typename(t.split()[1])
        elif "(*)" in t:
            # Allocator callbacks can take or return NULL.
            ret, args = t.split("(*)")
            ptr = "Option<std.ffi.MutPtr<u8>>"
            types = [ptr if p == "void *" else scalar(p) for p in args[1:-1].split(", ")]
            typ = f"std.ffi.CFn<fn({', '.join(types)}) -> {ptr if ret.strip() == 'void *' else '()'}>"
        else:
            typ = scalar(t)
        params.append(f"{mode}{param}: {typ}")
    suffix = ""
    if result != "void":
        typ = "std.ffi.CStr" if result == "const char *" else scalar(aliases.get(result, result))
        suffix = " -> " + typ
    return f'    fn {name[5:]}({", ".join(params)}){suffix} = "{name}"'


def generate():
    # Preprocessor macros do not appear in the AST. Account for all three explicitly.
    macros = dict(re.findall(r"^#define (LORE_\w+) (.+)$", HEADER.read_text(), re.M))
    if macros != {
        "LORE_INTERFACE_VERSION": '"0.16.0"',
        "LORE_STORE_INVALID": "(lore_store_t){ .handle_id = 0 }",
        "LORE_REVISION_TREE_INVALID": "(lore_revision_tree_t){ .handle_id = 0 }",
    }:
        raise ValueError("unexpected Lore macros, expected the pinned 0.16.0 header")
    nodes = [n for n in json.loads(clang("-ast-dump=json"))["inner"]
             if n.get("name", "").startswith("lore_")]
    aliases = {n["name"]: n["type"]["qualType"] for n in nodes if n["kind"] == "TypedefDecl"}
    abi = layouts()
    out, tests, functions = [BANNER], [BANNER], []
    out.extend(['pub const LORE_INTERFACE_VERSION: str = "0.16.0"',
                "// SKIP LORE_STORE_INVALID compound literal. Use Store {}.",
                "// SKIP LORE_REVISION_TREE_INVALID compound literal. Use RevisionTree {}."])
    for n in nodes:
        if n["kind"] == "EnumDecl":
            out.extend(["", "// " + n["name"]])
            value = -1
            for item in n["inner"]:
                value = int(item["inner"][0]["value"]) if item.get("inner") else value + 1
                out.append(f"pub const {item['name']}: {scalar('enum ' + n['name'])} = {value}")
        elif n["kind"] == "RecordDecl":
            record(n, abi, aliases, out, tests)
        elif n["kind"] == "FunctionDecl":
            functions.append(function(n, aliases))
        elif n["kind"] != "TypedefDecl":
            raise ValueError(n["name"])
    out.extend(["", "pub shareable extern service Capi {", *functions, "}"])
    constants = sum(line.startswith("pub const ") for line in out)
    skips = sum("SKIP " in line for line in out)
    records = sum(line.startswith("test ") for line in tests)
    counts = len(functions), records, constants, skips
    if counts != (356, 524, 424, 4):
        raise ValueError(f"unexpected Lore 0.16.0 coverage: {counts}")
    print(f"{len(functions)} functions, {records} layouts, {constants} constants, {skips} skips")
    return {"capi.blood": out, "capi_tests.blood": tests}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on stale generated files")
    args = parser.parse_args()
    for filename, lines in generate().items():
        path = PACKAGE / filename
        content = "\n".join(lines) + "\n"
        if args.check:
            if path.read_text() != content:
                raise SystemExit(f"stale {path}")
        else:
            path.write_text(content)
