from pathlib import Path
import platform
import struct
import subprocess
import sys
import tempfile

from test_jmprel_table_bounds import fixture
from test_linux_fixed_base import BASE, dynamic_tags, mapped, relocations

R_X86_64_COPY = 5
STT_NOTYPE = 0
STT_OBJECT = 1
TARGETS = {(): "linux", ("--lazy-binding",): "lazy", ("--windows",): "windows", ("--macos",): "macos"}
ERROR = "Unsupported relocation type 0x5"

CASES = [
    ("copy-rela", fixture(linux=True, data_relocations=True, relocation_type=R_X86_64_COPY), True),
    ("copy-jmprel", fixture(linux=True, relocation_type=R_X86_64_COPY), True),
    ("glob-dat-rela", fixture(linux=True, data_relocations=True), False),
    ("jump-slot-jmprel", fixture(linux=True), False),
]

PROVIDER = """
.text
.globl guest_address, guest_alias_address
.type guest_address,@function
guest_address:
    mov guest_value@GOTPCREL(%rip),%rax
    ret
.type guest_alias_address,@function
guest_alias_address:
    mov guest_alias@GOTPCREL(%rip),%rax
    ret
.data
.globl guest_value
.type guest_value,@object
.size guest_value,16
guest_value:
    .long 42,43,44,45
.weak guest_alias
.set guest_alias,guest_value
.section .note.GNU-stack,"",@progbits
"""

CONSUMER = """
.text
.globl _start
_start:
    call guest_address@PLT
    lea guest_value(%rip),%rcx
    cmp %rax,%rcx
    jne .Lfailed
    call guest_alias_address@PLT
    lea guest_alias(%rip),%rcx
    cmp %rax,%rcx
    jne .Lfailed
    cmpl $42,(%rcx)
    jne .Lfailed
    cmpl $45,12(%rcx)
    jne .Lfailed
    xor %edi,%edi
    jmp .Lexit
.Lfailed:
    mov $1,%edi
.Lexit:
    mov $60,%eax
    syscall
.section .note.GNU-stack,"",@progbits
"""


def relink(relinker, work, name, image, flags):
    source = work / (name + ".elf")
    output = work / (name + ".out")
    source.write_bytes(image)
    result = subprocess.run([str(relinker), "--skip-sce-module", *flags, str(source), str(output)],
                            capture_output=True, text=True, timeout=20)
    return result, output


def fail_lines(result):
    return [line for line in result.stderr.splitlines() if line.startswith("FAIL: ")]


def checked_run(*command):
    result = subprocess.run(command, capture_output=True, timeout=10)
    assert result.returncode == 0, (command, result.returncode, result.stdout, result.stderr)


def copy_record(image):
    [(address, info, addend)] = [entry for entry in relocations(image) if entry[1] & 0xffffffff == R_X86_64_COPY]
    tags = dict(dynamic_tags(image))
    strings = mapped(image, tags[5])
    name, symbol_info, _, section, value, size = struct.unpack_from("<IBBHQQ", image, mapped(image, tags[6]) + (info >> 32) * 24)
    end = image.index(0, strings + name, strings + tags[10])
    assert section != 0 and value == address and addend == 0
    return address, image[strings + name:end], size, symbol_info & 15


def native_fixture(relinker, work, compiler):
    consumer_source = work / "consumer.s"
    consumer_source.write_text(CONSUMER)
    for label, symbol_type, provider_code, hash_styles in (
            ("object", STT_OBJECT, PROVIDER, ("sysv", "gnu")),
            ("notype", STT_NOTYPE, PROVIDER.replace(".type guest_value,@object\n", ""), ("gnu",))):
        case = work / label
        case.mkdir()
        provider_source = case / "provider.s"
        provider_source.write_text(provider_code)
        provider = case / "copy-provider.prx"
        checked_run(compiler, "-nostdlib", "-shared", "-Wl,-soname,copy-provider.prx", "-o", str(provider), str(provider_source))
        for hash_style in hash_styles:
            source = case / f"copy-{hash_style}.elf"
            checked_run(compiler, "-nostdlib", "-pie", f"-Wl,--hash-style={hash_style},-rpath,$ORIGIN", "-o", str(source), str(consumer_source), str(provider))
            checked_run(str(source))
            address, name, size, kind = copy_record(source.read_bytes())
            assert name == b"guest_value" and size == 16 and kind == symbol_type
            for base, options in ((BASE, ()), (0, ("--lazy-binding",))):
                output = case / f"copy-{hash_style}-{base:x}.out"
                checked_run(str(relinker), "--skip-sce-module", "--skip-syscall-check", "--rpath", "$ORIGIN", *options, str(source), str(output))
                output.chmod(0o755)
                checked_run(str(output))
                assert copy_record(output.read_bytes()) == (address + base, name, size, symbol_type)

    case = work / "versioned"
    case.mkdir()
    provider_source = case / "provider.s"
    provider_source.write_text(PROVIDER)
    versions = case / "provider.map"
    versions.write_text("COPY_1 { global: guest_value; };\n")
    provider = case / "copy-provider.prx"
    checked_run(compiler, "-nostdlib", "-shared", "-Wl,-soname,copy-provider.prx", f"-Wl,--version-script={versions}",
                "-o", str(provider), str(provider_source))
    source = case / "copy-versioned.elf"
    checked_run(compiler, "-nostdlib", "-pie", "-Wl,--hash-style=gnu,-rpath,$ORIGIN", "-o", str(source), str(consumer_source), str(provider))
    checked_run(str(source))
    image = source.read_bytes()
    assert copy_record(image)[1:] == (b"guest_value", 16, STT_OBJECT)
    for flags in ((), ("--lazy-binding",)):
        result, output = relink(relinker, case, "versioned", image, ("--skip-syscall-check", *flags))
        assert result.returncode == 2 and "Versioned or qualified COPY symbol is not supported: guest_value" in result.stderr, (
            flags, result.returncode, result.stdout, result.stderr)
        assert not output.exists()


def main():
    relinker = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="anyps5-copy-") as directory:
        work = Path(directory)
        for case, image, rejected in CASES:
            failures = {}
            for flags, target in TARGETS.items():
                name = f"{case}-{target}"
                result, output = relink(relinker, work, name, image, flags)
                if rejected:
                    assert result.returncode == 2 and ERROR in result.stderr and not output.exists(), (
                        name, result.returncode, result.stdout, result.stderr)
                    failures[target] = fail_lines(result)
                else:
                    assert result.returncode == 0 and output.exists(), (
                        name, result.returncode, result.stdout, result.stderr)
                    output.unlink()
            if rejected:
                assert failures["linux"] and all(lines == failures["linux"] for lines in failures.values()), (
                    case, failures)
        if sys.platform.startswith("linux") and platform.machine() in ("x86_64", "AMD64"):
            native_fixture(relinker, work, sys.argv[2])
    print("COPY relocation test passed")


if __name__ == "__main__":
    main()
