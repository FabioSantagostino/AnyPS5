# relinker

## change [Windows executable exports]

- [Windows executable exports](../../../core/relinker/elfpatcher/src/windows/WindowsExportBuilder.cpp) omit absolute ELF symbols, as the guest-module writer does: a PE export RVA cannot represent an arbitrary absolute value. Dynamic lookup of those symbols remains unsupported. Standard ELF executable export discovery for Windows requires a SysV or GNU dynamic hash table when `DT_OS_SYMTABSZ` is absent. GNU IFUNC, GNU unique and versioned definitions are omitted from the PE export table.
