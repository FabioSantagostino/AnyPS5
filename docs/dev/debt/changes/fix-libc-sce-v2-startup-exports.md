# libc

## add Functional

- [Versioned stream and random exports](../../../core/libs/prx/libc/src/LocaleSupport.cpp) (`std::__sce_v2::setw`, `_BADOFF`, `_Fiopen` and `_Random_device`) have not been compared across SDK versions. Width, open-mode bits and the entropy forward follow the title-shipped libc analysis by AlxcBTW in [#9526](https://github.com/boykopovar/AnyPS5/pull/9526). The data sentinel matches its unversioned counterpart and the [PPSA03671 import audit](https://github.com/boykopovar/AnyPS5/pull/9447#issuecomment-6739996079). A null stream passed to the width callback throws where the analysed libc faults.
- [Versioned CPU count and compatibility clock](../../../core/libs/prx/libc/src/Time.cpp) follow the module-start affinity count and realtime microseconds reported by AlxcBTW in [#9447](https://github.com/boykopovar/AnyPS5/pull/9447). The CPU count uses AnyPS5's registered guest startup mask, so launch contexts with a different affinity than the modeled default are not represented. [#11164](https://github.com/boykopovar/AnyPS5/pull/11164) records the related unversioned console measurement.
