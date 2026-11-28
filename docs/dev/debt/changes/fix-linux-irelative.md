# relinker

## add Functional

- [Executable IRELATIVE relocations](../../../core/relinker/relinker/src/pipeline/RelinkerPipeline.cpp) preserve local IFUNC resolvers on Linux for standard x86-64 PIEs. The resolver remains in the original relocation table class and runs through the native loader. A PLT resolver entry must follow the last JUMP_SLOT entry so the original import indexes stay valid. Eager-bound inputs with data IRELATIVE and ordinary PLT imports require eager output because a data resolver may call an import before the lazy PLT is ready. Guest-module and non-Linux IRELATIVE relocations, named IFUNC bindings and unused-import filtering of executables with local IFUNC resolvers remain unsupported.
