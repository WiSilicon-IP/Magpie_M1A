# Magpie M1A v2.0 RTL

The CPU uses a three-stage F/X/W pipeline. Use [m1a_core.core](m1a_core.core) for the core and [m1a_top.core](m1a_top.core) for native, DCLS and AXI-Lite wrappers. The compatible filelists [core.f](core.f) and [filelist.f](filelist.f) resolve from the repository root.

[SoC RTL](../soc/rtl) includes CLINT and debug. [Older wrappers](../soc/legacy) are retained for reference.

```bash
fusesoc --cores-root . run --target=lint wisilicon:m1a:top
verilator --lint-only -Wno-fatal -f rtl/filelist.f --top-module cpu_m1_top
```
