import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from test_linux_fixed_base import BASE, dynamic_tags, mapped


R_X86_64_JUMP_SLOT = 7
R_X86_64_RELATIVE = 8
R_X86_64_IRELATIVE = 37
TABLES = ((7, 8), (23, 2))

SOURCE = """\
extern "C" {
[[noreturn]] void _exit(int);
int getpid();

static int state = 23;
static int *volatile storage = &state;
static int chosen() { return 42; }
static int fallback() { return -1; }
static auto resolve() -> int (*)() {
#ifdef RESOLVER_USES_PLT
    if (getpid() <= 0) return fallback;
#endif
    return *storage == 23 ? chosen : fallback;
}
static int selected() __attribute__((ifunc("resolve")));
#ifdef USE_POINTER
static int (*volatile select_slot)() = selected;
#endif

[[noreturn]] __attribute__((force_align_arg_pointer)) void _start() {
#ifdef USE_POINTER
    const int value = select_slot();
#else
    const int value = selected();
#endif
    _exit(value != 42 || getpid() <= 0);
}
}
"""


def relocation_tables(image):
    tags = dict(dynamic_tags(image))
    result = []
    for address_tag, size_tag in TABLES:
        if address_tag not in tags:
            result.append([])
            continue
        start = mapped(image, tags[address_tag])
        size = tags[size_tag]
        assert size % 24 == 0
        result.append([struct.unpack_from("<QQq", image, start + off) for off in range(0, size, 24)])
    return result


def run(*args, error=None):
    result = subprocess.run(args, capture_output=True, text=True, timeout=10)
    expected = 0 if error is None else 2
    assert result.returncode == expected, (args, result.returncode, result.stdout, result.stderr)
    if error is not None:
        assert error in result.stderr, (args, result.stderr)


def main():
    relinker = Path(sys.argv[1]).resolve()
    compiler = sys.argv[2]
    with tempfile.TemporaryDirectory(prefix="anyps5-irelative-") as directory:
        work = Path(directory)
        source = work / "probe.cpp"
        source.write_text(SOURCE, encoding="ascii")

        for name, use_pointer, eager_resolver in (("plt-resolver", False, False),
                                                  ("data-resolver", True, False),
                                                  ("eager-data-resolver", True, True)):
            original = work / name
            defines = ["-DUSE_POINTER"] if use_pointer else []
            if eager_resolver:
                defines += ["-DRESOLVER_USES_PLT", "-Wl,-z,now"]
            run(compiler, "-fPIE", "-pie", "-fplt", "-fno-stack-protector", "-nostartfiles",
                "-fuse-ld=bfd", "-Wl,--hash-style=both", *defines, source, "-o", original)
            run(original)
            before = relocation_tables(original.read_bytes())
            assert [info & 0xffffffff for _, info, _ in before[0]] == (
                [R_X86_64_RELATIVE, R_X86_64_IRELATIVE] if use_pointer else [R_X86_64_RELATIVE]), before
            ordinary_plt = [R_X86_64_JUMP_SLOT, R_X86_64_JUMP_SLOT]
            assert [info & 0xffffffff for _, info, _ in before[1]] == (
                ordinary_plt if use_pointer else [*ordinary_plt, R_X86_64_IRELATIVE]), before

            for mode, options, base in (("fixed", [], BASE), ("lazy", ["--lazy-binding"], 0)):
                output = work / (original.name + "-" + mode)
                if eager_resolver and mode == "lazy":
                    run(relinker, "--skip-sce-module", *options, original, output,
                        error="IRELATIVE data resolvers require the input's eager binding")
                    assert not output.exists()
                    continue
                run(relinker, "--skip-sce-module", *options, original, output)
                after = relocation_tables(output.read_bytes())
                for original_table, converted_table in zip(before, after):
                    originals = [(target + base, info, addend + base) for target, info, addend in original_table
                                 if info in (R_X86_64_RELATIVE, R_X86_64_IRELATIVE)]
                    actual = [entry for entry in converted_table if entry[1] in (R_X86_64_RELATIVE, R_X86_64_IRELATIVE)]
                    assert actual == originals, (mode, originals, actual)
                assert [target + base for target, info, _ in before[1] if info & 0xffffffff == R_X86_64_JUMP_SLOT] == [
                    target for target, info, _ in after[1] if info & 0xffffffff == R_X86_64_JUMP_SLOT], after
                run(output)

            for options, error in ((["--windows"], "Unsupported relocation type 0x25"),
                                   (["--macos"], "Unsupported relocation type 0x25"),
                                   (["unused-filter=1"], "IRELATIVE relocations require unused-filter=0")):
                unsupported = work / "unsupported"
                run(relinker, "--skip-sce-module", *options, original, unsupported, error=error)
                assert not unsupported.exists(), options


if __name__ == "__main__":
    main()
