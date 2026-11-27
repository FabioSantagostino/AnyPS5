# relinker

## add Functional

- [Executable COPY relocations](../../../core/relinker/elfpatcher/src/linux/LinuxElfPatcher.cpp) are supported only for unversioned, nonempty data objects in standard ELF PIEs converted to Linux. Relocations naming versioned or module-qualified symbols, copies with overlapping relocation targets, and copies whose names are exported by a converted guest module are refused. Without `DT_OS_SYMTABSZ`, executable dynamic exports outside COPY definitions and their aliases are still omitted. PE, Mach-O and guest module COPY relocations remain unsupported. Console behavior is unmeasured.
