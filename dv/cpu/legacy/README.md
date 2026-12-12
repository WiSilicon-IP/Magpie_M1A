# M1A legacy directed suite on m1a3

## Task 10(A) 結果

全 manifest 共 89 案。P1.6 step 5 啟用 28 個原 class (b) 案例，並擴充既有的 `line_csr_bypass`。新增 28 案中 25 PASS、3 FAIL；`line_csr_bypass` PASS。RV32A runner 另外執行 Task 9 的五個原子操作案例和 PMP／bus-error 子項。

| Runner | 可執行 | PASS | FAIL | BLOCKED |
| --- | ---: | ---: | ---: | ---: |
| `run.py` | 60 | 57 | 3 | 29 |
| `run_rv32a.py` | 65 | 62 | 3 | 24 |

[cases.tsv](cases.tsv) 記錄 89 案分類及驗收內容。[results.json](results.json) 保留 base runner 的 leanflow 欄位 `test`、`status`、`rc`、`log`、`classification`、`detail` 和 RTL SHA-256。BLOCKED 案例的 `rc` 和 `log` 為 `null`。本輪保存 [base 執行摘要](runs/task10-final-base.log) 和 [RV32A 結果](../../../../../.codex-tmp/task10-final-rv32a/results.json)。

## 執行

在 `SOC/Magpie_M1A` repo 根目錄，使用由 `~/project/codex.sh` 提供的 VCS license 環境。

```bash
python3.12 dv/cpu/legacy/run_debug.py -j 2
python3.12 dv/cpu/legacy/run_debug.py --rv32a <new work directory> -j 2
```

`run_debug.py` 把 debug cases 註冊到原 `run.py` 和 `run_rv32a.py`，再呼叫所選 runner 的完整 manifest 流程。兩個既有腳本維持原樣。命令應依序執行，單輪最多兩個 workers。需要 VCS、RISC-V GCC/binutils 和 Spike；`vcs_env.sh` 載入 `flow/lib/env.sh`，debug VCS compile 和 simv 都使用 `+vcs+lic+wait`。Base runner 仍接受 `--timeout`。

Base runner 在 `runs/vcs-*/` 保存 RTL 快照、compile log、sim log 和結果。RV32A runner 在命令指定的新工作目錄保存同樣的回歸資料。Debug 的輸出為個案子目錄內的 `debug_build.log`、`debug_sim.log`，JTAG 另附 `soc_sources.json`。一般 core 案例仍保存 `dut_commit.trace` 和 `events.trace`。任何可執行案例失敗時，命令回傳 1。

定向重現使用新的 `runs/` 子目錄。

```bash
python3.12 dv/cpu/legacy/run_debug.py --directed dv/cpu/legacy/runs/task10-debug-repro cnd_f_debug_irq cnd_g_triggerstall dbg_cause_priority
```

## Harness 與驗收範圍

- `tb_legacy.sv` 以共用 instruction/data RAM 接 OBI，接受 request 後下一週期回 `rvalid`，並依 `d_be` 寫 byte lanes。RAM alias mask 依舊 bench 設定。commit 直接取自 `c_*`，同一週期先記錄 W retire，再處理 X trap。firmware 內處理的 illegal trap 可繼續執行。
- 保留適用的 legacy firmware、linker scripts、Spike checker 和 gate assertions，包括 `directed_lockstep` 40 筆、`csr_fwd` 164 筆、`muldiv_hazard` 45 筆，以及 `a2_zb_zicond` 的 reserved-encoding 子測試。這裡的 Spike lockstep 是架構 trace 比對。
- `mepc_directed` 逐筆核對五個 trap 的 PC、cause、handler CSR 回讀和 `mepc` mask。 `bp_ras_cov` 核對六個 MMIO signature。 `cnd_f_illegal` 和 `tgl_high_pc` 核對原 firmware 的 pass signature。 `mimpid_read_instruction` 載入原 bench 兩個指令字，以固定 `RESET_PC=0x100` 與 `c_*` 檢查 `MIMPID`。
## Task 8 新啟用的案例

| 案例 | 驗收 |
| --- | --- |
| `bus_err` | 保留原 firmware 的六個 fetch／data faults 與 handler 檢查。OBI response 延遲組合為 (0,0)、(1,0)、(0,1)、(2,3)、(3,1)，另跑一組 `BUS_ERR_EN=0`。核對 trap PC、cause、mtval、W-stage data trap、faulting PC 無 commit、load destination、`minstret` 及 younger store 無 OBI side effect。延遲組合 (0,1) 要求觀察到 younger store 在 X 等待。 |
| `cnd_e_pmp_fetch` | 保留首半字與跨 word 後半字 execute fault，逐筆比對 PC、cause、mtval 及無 commit。 |
| `cnd_e_ras_pmp` | 沿用原 firmware，確認 F-stage `fd_ras_ret` 的 return PC 與預測目標，並比對 PMP fault 和無 return commit。 |
| `csr_ro_unimpl` | `PMP_ENTRIES=0/4/8` 各驗證 4096 CSR × 6 access forms，共 73,728 次。用 commit/trap ports 取代 v1.x WB 探針，並核對 illegal instruction 的 mtval 及 PMP 初始讀值。未實作的 trigger CSR 依 m1a3 預期為 illegal。 |
| `line_csr_bypass` | 以不同 PMP CSR 值驗證 0–3 個 intervening instructions 的讀回。v1.x 的 `id_csr_addr`／`wb_csr_we` 碰撞在 m1a3 改驗 X-stage 寫入後 refetch 到下一條指令。 |
| `mem2_pmp` | 保留 NA4／TOR load deny、NAPOT store deny、entry priority、no-match 與 fetch checks。驗證 data fault 無 OBI request，另測 misalignment 優先。 |
| `pmp_directed` | 共用移植後的 permission firmware，另驗證 locked cfg、locked addr 和 locked TOR predecessor。 |
| `pmp_napot` | 沿用原 NAPOT 單元 bench，例化 `pmp`。 |
| `tgl_pmp_csr` | 沿用原 firmware 的 PMP address/config bit patterns、相鄰讀寫與 lock readback。 |

`cnd_e_pmp_fetch`、`mem2_pmp`、`pmp_directed` 原有大幅重疊的 firmware，移植後共用 `pmp_access.S`。新增的九案用原 firmware signatures、trap/commit trace 或 unit assertions 驗收。獨立的 [pmp_lockstep.py](../pmp/pmp_lockstep.py) 保有 90 案 Spike PMP 覆蓋。

## P1.6 step 5 驗收

| 案例 | 移植內容 |
| --- | --- |
| `cnd_c_trigger`、`dbg2_trigger`、`dbg_trigger_slots`、`debug_trigger` | 在 X 核對跨 word 的 32-bit 指令、aligned execute、兩個 data slots、size filtering、hit0、WARL、resume 抑制及 OBI side effects。 |
| `cnd_c_trigger_pipe`、`trigger_mmode`、`line_csr_bypass` | 前兩案沿用原 firmware 的 M-mode CSR/WARL 自檢。Trigger CSR bypass 用 `csrrw` 回傳舊值及後續 0–3 條間隔的讀回驗收；`line_csr_bypass` 另驗 halted `tinfo` 寫入無效，並保留已移植的 PMP 子測試。 |
| `cnd_e_dual_trigger`、`cnd_e_ras_trigger` | 同一 X load 的雙命中僅標記 execute slot。保留 RAS 預測錯誤的 return、debug DPC、resume 正確目標及 wrong-path 抑制。 |
| `cnd_e_dret`、`cnd_g_dret` | 原 firmware 驗證跨 word 指令、壓縮 return 及非法 DRET。用 older load 的 OBI response 等待驗證 CSR 位於 X 時無副作用，解除等待後先退休 CSR，再處理 DRET trap。 |
| `cnd_e_resume`、`fv_dbg_resume_stall` | 驗證 running resume 無作用，並透過 `ibus_pipe2legacy` 保留 stale fetch：resume pulse 使 hart 離開 debug，舊 response 釋放後才從新 DPC 執行。 |
| `dbg_abstract`、`debug_mvd`、`dbg_csr_mmode_illegal` | 透過 `dm_acc_*` 驗證 halted access、running rejection、taken branch 單步、GPR 和 CSR readback。非法 CSR 案覆蓋四個 debug CSR 的六種 access forms，核對 trap PC、cause、mtval。 |
| `dbg_ebreak`、`dbg_cause_priority`、`dbg_step_stepie`、`cnd_f_debug_irq` | 驗證 EBREAK 的兩種模式、改 DPC 後 resume、X 邊界 cause 仲裁、同步 trap 與 IRQ 的單步行為，以及 halted IRQ 靜止。 |
| `debug_jtag` | 真實 `magpie_soc_top(CPU_V2=1)`。由 TAP 讀 IDCODE/DTMCS，透過 DTM/DMI/DM 驗 halt、resume、GPR 讀寫、DPC 及 running access 的 `cmderr`。 |
| `cnd_e_amo_trigger`、`cnd_g_triggerstall`、`fv_amo_halt_trap` | 核對 LR/SC、連續 AMO、同時存在 older OBI 等待與 trigger、fetch fault 優先於該指令的 side effects，以及 AMO 開始後必須先完成。以 OBI read/write 與 commit/trap 順序取代舊 MEM/WB stall probes。 |
| `fv_dbg_mret_dpc` | 在 MRET 執行前 halt 時驗證 DPC 為 MRET 本身，單步執行 MRET 後驗證 DPC 為 mepc，且目標指令尚未退休。 |
| `wfi_debug_haltreq`、`wfi_debug_irq_priority`、`wfi_step_nop`、`wfi_wake_stall` | 驗 combinational wake、WFI 只退休一次、WFI 單步無 sleep，以及 successor fetch 等待。停住 successor 的 OBI grant，使驗收點明確落在 X；有中斷時另驗 IRQ mepc 與 handler。 |

## 失敗重現與軟體可見差異

- **`cnd_f_debug_irq`**。在 `DPC=0` 放 `0x00100073`（EBREAK），設 `dcsr.ebreakm=1`、`mie.MEIE=1`、`mstatus.MIE=1`，拉高 `meip` 後 resume。預期 external IRQ cause `0x8000000b`，實測 `TRAP pc=00000000 cause=00000003 mtval=00000000`（mtval 與 PC 同為 0）。`core.v:591–604` 允許 IRQ 阻止 debug entry，但 trap cause/mtval 仍優先取 `x_exc`。Handler 會讀到 breakpoint cause。
- **`cnd_g_triggerstall`**。設 `x1=0x100`、`x2=1`，PC 0 放 `amoadd.w x3,x2,(x1)`，在 slot 2 設 `tdata1=0x60001041`、`tdata2=0x100`，resume。v1.x legacy 預期 load watchpoint 在 read beat 前 halt，實測 `OBI pc=00000000 addr=00000100 we=0`。`core.v:549–550` 將 AMO 分到 store match；v1.x 的 `rtl/core.v:1503` 將 AMO 也分到 load match。Store-only AMO watchpoint 通過。
- **`dbg_cause_priority`**。以 `dcsr.step=1` 單步 NOP，在 PC 4 首次進 X 時給 `dm_halt_req`。DPC 正確為 4，`dcsr.cause` 實測為 4，v1.x 同邊界優先序預期為 3。`core.v:538–540,559–562` 使用已鎖存的 `halt_pend`；若 halt pulse 提早到達並鎖存，原本的 2 > 1 > 3 > 4 測試通過。
- **LR/SC**。執行 LR、由 execute trigger 在 SC 前 halt，再保留 trigger 並單步 resume。進入 debug mode 會清除 reservation（與 v1.x `rtl/core.v:1645–1648` 相同），resume 後 SC 回傳 1 且不發 store。
- **IRQ、WFI 與 stepping**。WFI 同時收到 haltreq 與已啟用的 MTIP 時，v2.0 先退休 WFI，再於 successor 取 IRQ，接著 halt 在 handler 首指令。v1.x 原案例停在 WFI successor。開 `stepie` 後由 IRQ 結束本次 step，m1a3 停在 handler 首指令，v1.x 原案例的 DPC 是 handler 加 4。
- **Trigger CSR 與 DRET**。m1a3 `csrrw` 回傳修改前的 trigger CSR；相鄰讀取看到更新值。DRET 和四個 debug CSR 在 M-mode 指令流均導致 illegal instruction；debugger 透過 halted abstract access 讀寫 debug CSR。

## 未結項目

- 兩個 runner 共有 24 個 BLOCKED 案例，包含 18 個 class (c) 的 v1.x 結構／stimulus 移植，以及 6 個 class (b) 的 SoC wrapper／DTCM／power-IRQ／reset PC pin／WFI pulse wake 案例。Base runner 另將五個 RV32A-only 案例列為 BLOCKED；RV32A runner 執行它們。
- `bus_err` 的 SoC wrapper 子項，以及 `line_csr_bypass` 原本以 reserved SYSTEM funct3=100 觸發 v1.x forwarding 的結構子項仍待移植。RV32A runner 執行 AMO bus-error 和 PMP 子項。
- [cases.tsv](cases.tsv) 與 [results.json](results.json) 列出逐案理由。

## 檔案

| 檔案 | 用途 |
| --- | --- |
| `.gitignore` | 排除產生的 VCS 工作目錄與 Python cache |
| `README.md` | 執行與結果報告 |
| `cases.tsv` | 全 89 項分類與理由 |
| `results.json` | 最終 VCS 及分類結果 |
| `run.py`、`run_rv32a.py` | 建置、執行、檢查與結果輸出 |
| `run_debug.py` | 註冊 debug cases、提供定向重現入口 |
| `tb_legacy_debug.sv` | X 邊界、OBI 交易、commit/trap、trigger 與 abstract access |
| `tb_legacy_debug_jtag.sv` | SoC JTAG TAP、DTM/DMI/DM coverage |
| `tb_legacy.sv` | m1a3 OBI testbench 與 PMP trace |
| `tb_bus_err.sv` | OBI response latency、error injection 與精確 trap 檢查 |
| `tb_csr_ro_unimpl.sv` | CSR legality sweep |
| `bus_err.S` | 原 bus-error firmware 加上 younger-store stimulus |
| `line_csr_pmp.S` | PMP CSR write/read 間隔測試 |
| `pmp_access.S` | 共用 PMP access 與 lock directed firmware |
| `vcs_env.sh` | 載入共用環境並執行工具 |
