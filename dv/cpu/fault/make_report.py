#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Build the lane/fault HTML report (Traditional Chinese) from the campaign data.

  make_report.py --cov all.json --cov-base base.json --fi-gate gate/fi_summary.json
                 --fi-nightly nightly/fi_summary.json --facts facts.json -o report.html

facts.json carries the hand-checked numbers that are not in the JSON outputs (suite status,
triage, sweep counts, gate runtime). All tables are generated; the narrative is fixed text.
"""
import argparse, html, json

E = html.escape
KIND_ZH = {"br_taken": "分支（實際跳）", "br_not_taken": "分支（實際不跳）", "jal": "JAL", "jalr": "JALR",
           "ras": "RET（RAS）", "alu": "ALU／LUI／AUIPC", "load": "load", "store": "store", "amo": "AMO",
           "lr": "LR", "sc": "SC", "csr": "CSR", "fence": "FENCE", "fence_i": "FENCE.I", "mret": "MRET",
           "ecall_ebreak": "ECALL／EBREAK", "wfi": "WFI", "muldiv": "MUL／DIV", "illegal": "非法指令"}
EV_ZH = {"clean": "回復直接生效", "mem_stall": "記憶體等待中", "wb_irq": "WB 進中斷", "wb_sync_trap": "WB 同步例外",
         "wb_data_trap": "WB 資料例外", "wb_mret": "WB 為 MRET", "wb_dret": "WB 為 DRET", "dbg_halt": "debug 暫停",
         "dbg_step": "單步進入 debug", "wb_trigger": "WB trigger", "wfi_enter": "進入 WFI", "wfi_wake": "WFI 喚醒",
         "dbg_resume": "debug 恢復", "self_pmp": "自身 PMP 錯誤", "self_misalign": "自身未對齊",
         "self_trigger": "自身資料 trigger", "irq_pending": "中斷待處理", "haltreq": "haltreq 拉起",
         "ebreak_dbg": "EBREAK 進 debug", "amo_hold": "AMO 兩拍保持", "win_irq": "回復後 1–3 拍進中斷",
         "win_halt": "回復後 1–3 拍 debug 暫停", "win_trap": "回復後 1–3 拍例外"}

CSS = """
:root { --fg:#1c2330; --mut:#5b6677; --line:#d5dbe5; --bg:#ffffff; --soft:#f4f6fa; --acc:#0b5cad; --ok:#1a7f4b; --warn:#a05a00; --bad:#b3261e; }
@media (prefers-color-scheme: dark) { :root { --fg:#e6eaf2; --mut:#9aa6b8; --line:#333c4b; --bg:#141922; --soft:#1c232f; --acc:#6db3ff; --ok:#5fd08f; --warn:#f0b35a; --bad:#ff8a80; } }
body { font-family:"Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif; color:var(--fg); background:var(--bg); line-height:1.65; max-width:1120px; margin:0 auto; padding:28px 22px 60px; }
h1 { font-size:1.7rem; margin:0 0 4px; } h2 { font-size:1.25rem; margin:38px 0 10px; padding-bottom:6px; border-bottom:2px solid var(--line); }
h3 { font-size:1.05rem; margin:22px 0 6px; } p, li { font-size:.96rem; } .meta { color:var(--mut); font-size:.88rem; }
.box { background:var(--soft); border:1px solid var(--line); border-left:4px solid var(--acc); border-radius:6px; padding:12px 16px; margin:14px 0; }
.box.warn { border-left-color:var(--warn); } .box.ok { border-left-color:var(--ok); } .box.bad { border-left-color:var(--bad); }
table { border-collapse:collapse; width:100%; margin:10px 0 16px; font-size:.86rem; }
th, td { border:1px solid var(--line); padding:5px 8px; vertical-align:top; text-align:left; } th { background:var(--soft); }
td.n, th.n { text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; } .tw { overflow-x:auto; }
code { background:var(--soft); padding:1px 5px; border-radius:4px; font-size:.86em; }
.p { color:var(--ok); font-weight:700; } .w { color:var(--warn); font-weight:700; } .b { color:var(--bad); font-weight:700; }
table.mx td, table.mx th { padding:2px 3px; text-align:center; font-size:.74rem; min-width:22px; }
table.mx th.k { text-align:left; white-space:nowrap; } td.hit { background:color-mix(in srgb, var(--ok) 28%, transparent); }
td.hole { background:color-mix(in srgb, var(--bad) 22%, transparent); } td.wv { color:var(--mut); } td.opt { color:var(--mut); }
.vt { writing-mode:vertical-rl; transform:rotate(180deg); white-space:nowrap; font-weight:500; }
"""

def pct(a, b): return f"{100.0 * a / b:.1f}%" if b else "–"

def matrix(cov, base):
    K, Ev = cov["kinds"], cov["events"]
    tot, btot = {}, {}
    for h in cov["hits"].values():
        for c, n in h.items(): tot[c] = tot.get(c, 0) + n
    for h in base["hits"].values():
        for c, n in h.items(): btot[c] = btot.get(c, 0) + n
    out = ['<div class="tw"><table class="mx"><tr><th class="k">MEM 指令 ＼ 同拍事件</th>']
    out += [f'<th><span class="vt">{E(EV_ZH[e])}</span></th>' for e in Ev] + ["</tr>"]
    for k in K:
        out.append(f'<tr><th class="k">{E(KIND_ZH[k])}</th>')
        for e in Ev:
            c = f"{k}:{e}"; g = cov["goal"][c][0]; n = tot.get(c, 0); b = btot.get(c, 0)
            if g == "W": out.append('<td class="wv" title="waived">·</td>')
            elif n: out.append(f'<td class="hit" title="{c}: {n} 次（基線 {b}）">{"●" if b else "○"}</td>')
            elif g == "R": out.append(f'<td class="hole" title="{c}: 0">✕</td>')
            else: out.append('<td class="opt"></td>')
        out.append("</tr>")
    out.append("</table></div>")
    return "\n".join(out)

def fi_table(s, rows):
    cls = ["safe", "corrected", "detected", "detected_bist", "detected_exc", "latent", "sdc", "hang"]
    zh = {"safe": "safe", "corrected": "ECC 修正", "detected": "安全機制偵測", "detected_bist": "自測偵測",
          "detected_exc": "例外／匯流排錯誤", "latent": "潛伏", "sdc": "SDC", "hang": "hang"}
    o = ['<div class="tw"><table><tr><th>campaign／組態</th><th class="n">筆數</th>'] + [f'<th class="n">{zh[c]}</th>' for c in cls] + ["</tr>"]
    for key, label in rows:
        t = s["table"].get(key)
        if not t: continue
        n = sum(t.values())
        o.append(f"<tr><td>{E(label)}</td><td class='n'>{n}</td>" +
                 "".join(f"<td class='n{' b' if c in ('sdc','hang','latent') and t.get(c) and not key.endswith('ls0') and not key.startswith('stuck') and not key.startswith('bus_err') else ''}'>{t.get(c, 0) or ''}</td>" for c in cls) + "</tr>")
    o.append("</table></div>")
    return "\n".join(o)

ROWS = [("seu_pair/ls0", "SEU 主核 flop，LOCKSTEP=0（無安全機制）"), ("seu_pair/ls1", "同一組 SEU，LOCKSTEP=1"),
        ("seu_shadow/ls1", "SEU shadow 核"), ("seu_checker/ls1", "SEU 延遲線／比對器"),
        ("stuck/ls0", "stuck-at 控制訊號，LOCKSTEP=0"), ("stuck/ls1", "stuck-at 控制訊號，LOCKSTEP=1"),
        ("latent/ls1", "安全機制本身 stuck-at ＋ 開機自測"), ("ecc/ls1", "記憶體位元翻轉（MEM_ECC=1）"),
        ("bus_stall/ls0", "AXI 隨機等待"), ("bus_err/ls0", "讀取回 SLVERR 且資料錯一位"),
        ("bp_chaos/ls0", "預測器 chaos，LOCKSTEP=0"), ("bp_chaos/ls1", "預測器 chaos，LOCKSTEP=1")]

def unit_table(s, flops):
    by = s["dc"]["by_unit"]; o = ['<div class="tw"><table><tr><th>單元</th><th class="n">flop 數</th><th class="n">注入</th><th class="n">LS0 危險</th><th class="n">LS1 偵測</th><th class="n">殘餘</th><th class="n">DC</th><th class="n">LS0 safe 但 LS1 報警</th></tr>']
    for u, nfl in sorted(flops.items(), key=lambda x: -x[1]):
        c = by.get(u, {})
        d, det, res = c.get("dangerous", 0), c.get("detected", 0), c.get("residual", 0)
        o.append(f"<tr><td><code>{E(u)}</code></td><td class='n'>{nfl}</td><td class='n'>{c.get('n', 0)}</td><td class='n'>{d}</td><td class='n'>{det}</td>"
                 f"<td class='n{' b' if res else ''}'>{res}</td><td class='n'>{pct(det, d)}</td><td class='n'>{c.get('detected_safe', 0)}</td></tr>")
    o.append("</table></div>")
    return "\n".join(o)

def main():
    ap = argparse.ArgumentParser()
    for a in ("--cov", "--cov-base", "--fi-gate", "--fi-nightly", "--facts", "-o"): ap.add_argument(a, required=True)
    a = ap.parse_args()
    cov, base = json.load(open(a.cov)), json.load(open(a.cov_base))
    fg, fn, F = json.load(open(a.fi_gate)), json.load(open(a.fi_nightly)), json.load(open(a.facts))
    req = cov["summary"]["required"]; reqhit = cov["summary"]["required_hit"]; breq = base["summary"]["required_hit"]
    nonbr = ["alu", "load", "store", "amo", "lr", "sc", "csr", "fence", "fence_i", "mret", "ecall_ebreak", "wfi", "muldiv"]
    base_nonbr = sum(n for h in base["hits"].values() for c, n in h.items() if c.split(":")[0] in nonbr)
    dc = fn["dc"]; t1 = fn["table"].get("seu_pair/ls1", {}); t0 = fn["table"].get("seu_pair/ls0", {})
    n_pair = sum(t0.values()); flops = fn["flops"]["by_unit"]; ftot = fn["flops"]["total"]
    ecc = fn["ecc"]
    H = []
    w = H.append
    w(f"""<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Magpie M1A 推測執行 × 事件覆蓋稽核與故障注入測試集</title><style>{CSS}</style></head><body>
<h1>Magpie M1A 推測執行 × 事件覆蓋稽核與故障注入測試集</h1>
<p class="meta">日期 {E(F['date'])} ・ 分支 <code>lane/fault</code>（{E(F['commit'])}），基於 <code>lane/dcls</code> 698b4d7（develop 6743dd9 v1.3b ＋ LOCKSTEP／MEM_ECC ＋ ERRATA-0028 修正 775c5e3）並併入 <code>lane/formal</code> a811775 ・ 未 push、未併入 develop。<br>
RTL 未修改：本線找到的 RTL 問題一律以 errata 候選交給 integration lane。製程以「28 nm STDCELL_SVT」表示。</p>
<div class="box warn"><b>用語（2026-11-27 決議）</b>：雙核鎖步（LOCKSTEP）與記憶體 SEC-DED（MEM_ECC）是本 IP <b>提供的安全機制、預設關閉</b>。本報告中的偵測率與 DC 都是這組測試集在模擬中的實測結果，<b>不構成 DC 或 ASIL 宣稱</b>；正式的 FMEDA 與 DFA 是後續工作。</div>

<div class="box ok"><b>摘要</b><ul>
<li><b>ERRATA-0028 為什麼會漏網</b>：現有回歸（unit、random lockstep、riscv-dv、arch-test、legacy 87 個、SoC、sw、errata）在「非分支指令在 MEM 級、且自己的預測回復正在生效」這一整列的命中次數是 <b>{base_nonbr}</b>。full-tag BTB 不會在非分支指令上命中，所以 line coverage 100% 仍完全沒有走到這些組合。</li>
<li><b>新的覆蓋模型</b>：19 種 MEM 指令 × 23 種同拍事件（原 241 個 required cell）＋ SoC 層 2 × 11。其中 45 格由 formal lane 以無界 PDR 證明不可達、改為 waived，可達的分母為 {req}。基線 {breq}/{req}（{pct(breq, req)}）；加上 chaos、debug storm、irq storm、directed 掃描，以及用 formal 找到的 77 條 cover trace 做成的 directed 重播之後 <b>{reqhit}/{req}（{pct(reqhit, req)}）</b>。</li>
<li><b>找到 1 個真的 RTL 問題</b>（ERRATA-0029，Hans 已決定在 v1.4 修正；原定的 v1.3c 已併入 v1.4）：分支位置被改寫成 LR.W 之後，BTB 舊項目讓 LR 每次被預測為 taken，回復時清掉 reservation，SC 永遠失敗，破壞 LR/SC 前進保證。用真實預測器就能重現，不需要故障注入。</li>
<li><b>故障注入</b>：nightly profile {sum(sum(v.values()) for v in fn['table'].values())} 筆。主核 flop SEU（依 netlist 的 {ftot} 顆 flop 均勻抽樣）在 LOCKSTEP=0 時有 {t0.get('sdc',0)+t0.get('hang',0)+t0.get('detected_exc',0)} 筆會造成錯誤（SDC／hang／例外），同一組故障在 LOCKSTEP=1 時偵測 {dc['paired_detected']}/{dc['paired_dangerous']}，配對偵測率 {pct(dc['paired_detected'], dc['paired_dangerous'])}（實測，非宣稱）。ECC：1-bit {ecc.get('1-bit',{}).get('corrected',0)} 筆修正、0 筆 SDC；2-bit {ecc.get('2-bit',{}).get('detected',0)} 筆偵測、0 筆 SDC。</li>
<li><b>Merge gate</b>：<code>tools/run_merge_gate.sh</code> 新增 <code>fault</code> 與 <code>spec_dir</code> 兩步，合計約 {E(F['gate_runtime'])}。長的部分（全套覆蓋 × 4 種刺激、legacy 掃描、約 4,000 筆故障注入）放在 <code>dv/cpu/fault/run_fault_nightly.sh</code>。</li>
</ul></div>
""")
    # 1
    w("""<h2>1. 範圍與做法</h2>
<p>這份報告回應三件事：(1) 找出「推測執行 × 其他事件」沒有被功能覆蓋到的組合並補測試；(2) 設計故障注入測試集，把結果分成 safe、detected、silent data corruption（SDC），並在與 DCLS／ISO 26262 有關的地方算診斷覆蓋率（DC）；(3) 便宜的部分接進 merge gate，長的部分做成 nightly。</p>
<p>所有新東西都只在 testbench 側：用 <code>bind</code> 掛進現有設計，用環境變數或 plusarg 開關，<b>不加 RTL define、不需要重新編譯</b>就能在同一個 simv 裡換參數。現有的測試腳本大多不轉發額外的編譯選項，所以加了一個 PATH shim（<code>dv/cpu/fault/shim/vcs</code>），只在編譯含有 core 時才附加觀察器與注入器檔案。</p>
""")
    # 2
    w(f"""<h2>2. 覆蓋模型</h2>
<h3>2.1 core 層：<code>dv/cpu/cov/spec_cross_cov.sv</code></h3>
<p>每拍檢查 MEM 級是否有一條指令「自己的預測回復正在生效」（<code>ex_mem_mispredict_r</code> 或 RAS 錯誤，且沒有被 trigger／取指 PMP 擋下）。若有，就記錄這條指令的類別（kind，19 種）和同一拍發生的事件（event，23 種，可多選）。另外記錄回復生效後 1–3 拍內的中斷、debug 暫停和例外（錯誤路徑還在管線裡的窗口），以及 EX 級被預測為 taken 的指令類別（注入端）。輸出是 SV covergroup（urg 可讀）加上一份每格命中次數的 TSV。</p>
<p>每格有三種目標：R（required，必須命中）、O（參考）、W（waived，結構上不可能，附理由）。例如 DRET 在非 debug 模式是非法指令、debug 模式下不會有預測回復；WFI 進入時會清掉 MEM，所以「睡眠中喚醒」那一欄是 W。單步（dcsr.step）原本也被假設為 W，但 debug storm 實際打到了「單步 × 預測回復」，所以改回 R。formal lane 對當時 122 個未命中的格子逐一分類：45 格用無界 PDR 證明不可達（ECALL／EBREAK 在 M1A 解碼為非法指令所以整列不可能、AMO／LR／SC × WB／debug 21 格、非記憶體指令 × 回復後例外 12 格），清單在 <code>dv/cpu/cov/data/xcells_unreachable.json</code>，報表自動視為 waived；其餘 77 格可達。</p>
<p><b>格子的定義</b>：一格代表「MEM 級的預測回復已武裝，且同一拍發生該事件」，不論最後哪一個轉向勝出。例如 WB 的例外優先於 MEM 的回復時，這一格測的是「較舊的事件勝出、較新的回復被丟掉」這條路徑。formal lane 指出 FENCE、FENCE.I、MRET、WFI 在 MEM 時都會與 WB 事件重疊，但多半是 WB 事件勝出；我們保留「同時存在」的定義，因為 ERRATA-0028 正是這類優先序互動造成的。</p>
<h3>2.2 SoC 層：<code>dv/cpu/cov/soc_spec_cov.sv</code></h3>
<p>主核「回復生效中」或「回復後窗口」兩種狀態，各自和 SBA 存取、ECC 修正／不可修正、I-side／D-side 匯流排錯誤、watchdog reset、安全 reset、鎖步不一致、PLIC 中斷、系統 reset 交叉。</p>
<h3>2.3 合併報表：<code>dv/cpu/cov/spec_cov_report.py</code></h3>
<p>以 <code>label=glob</code> 的形式合併多組 TSV（只算主核，shadow 核看到的是同一串指令），印出矩陣、各來源的貢獻，<code>--require</code> 指定的 cell 沒命中就回傳失敗，merge gate 用這個功能。</p>
""")
    # 3
    w("""<h2>3. 刺激：怎麼把缺口補起來</h2>
<div class="tw"><table><tr><th>工具</th><th>做什麼</th><th>開關</th></tr>
<tr><td><code>dv/cpu/fault/bp_chaos_bind.sv</code></td><td>在 <code>bp</code> 的輸出端強制預測。6 種模式：0 近距離 taken、1 反轉真實預測、2 關閉預測器（參考）、3 遠距離 taken（錯誤路徑取指打到空洞）、4 只往回跳（給記憶體範圍外是 X 的 testbench）、5 指定 PC 每次都 taken</td><td><code>BP_CHAOS</code>、<code>BP_CHAOS_MODE</code>、<code>BP_CHAOS_PCS</code>、<code>BP_CHAOS_OFF</code></td></tr>
<tr><td><code>dv/cpu/fault/dbg_storm_bind.sv</code></td><td>隨機 haltreq、單步 1–3 條、resume；dcsr 只經抽象 CSR 存取寫入，對架構狀態不可見，所以 Spike 比對仍然成立。不會作用在鎖步 shadow 核</td><td><code>DBG_STORM</code>、<code>DBG_STEP_PCT</code></td></tr>
<tr><td>riscv-dv irq campaign</td><td>既有 harness，加上高密度中斷與 D-port 等待（<code>+IRQ_DENSITY=12 +STALL_DENSITY=40</code>），結果仍和 Spike 比對</td><td><code>rdv_storm</code> suite</td></tr>
<tr><td><code>dv/cpu/fault/mispredict_sweep.sh</code></td><td>對一個自我檢查的 legacy 測試，把每一個 PC 各預測錯一次（8 個一組，失敗再二分）</td><td>測試名稱</td></tr>
<tr><td><code>dv/cpu/fault/directed/</code></td><td>directed 測試：<code>kitchen_sink</code>（每類指令各一條、四種刻意例外，逐 PC 用 ±8 兩種目標誤預測）、<code>lrsc_stale_btb</code>（ERRATA-0029 重現）</td><td><code>run.sh</code></td></tr>
<tr><td><code>dv/cpu/fault/xreplay/</code></td><td>formal 種子的 directed 測試：把 lane/formal 的 77 條 cover trace（2–16 拍，從 reset 起）轉成逐拍輸入向量，在 <code>tb_xreplay.v</code> 上重播，觀察器必須命中目標格。77/77 命中，27 秒</td><td><code>run.sh</code></td></tr>
<tr><td><code>dv/cpu/fault/run_spec_cov.sh</code></td><td>把上面的觀察器與注入器掛進全部既有 suite 一起跑</td><td>suite 名稱</td></tr>
</table></div>
""")
    # 4
    rows = "".join(f"<tr><td>{E(r['label'])}</td><td>{E(r['setting'])}</td><td class='n'>{r['req']}</td><td>{E(r['note'])}</td></tr>" for r in F["cov_runs"])
    w(f"""<h2>4. 缺口稽核結果</h2>
<h3>4.1 各刺激的貢獻</h3>
<div class="tw"><table><tr><th>來源</th><th>設定</th><th class="n">命中 required</th><th>說明</th></tr>{rows}
<tr><th colspan="2">合計</th><th class="n">{reqhit}/{req}</th><th>{pct(reqhit, req)}</th></tr></table></div>
<h3>4.2 矩陣（● 基線就有、○ 新刺激才命中、✕ required 未命中、· waived）</h3>
{matrix(cov, base)}
<p class="meta">滑鼠停在格子上可看命中次數。非分支各列在基線是空白，這就是 ERRATA-0028 的盲區。</p>
<h3>4.3 剩下的缺口與處理</h3>
<ul>{''.join(f'<li>{x}</li>' for x in F['holes'])}</ul>
<p>SoC 層：{len(cov['soc']['required']) - len(cov['soc']['holes'])}/{len(cov['soc']['required'])}；未命中 {E(', '.join(cov['soc']['holes']) or '無')}。</p>
""")
    # 5
    frow = "".join(f"<tr><td><code>{E(u)}</code></td><td class='n'>{n}</td><td class='n'>{pct(n, ftot)}</td></tr>" for u, n in sorted(flops.items(), key=lambda x: -x[1]))
    w(f"""<h2>5. 故障注入測試集設計</h2>
<p>EDA_Server 沒有故障模擬器（Z01X 一類），所以用 VCS 的模擬注入：由 <code>dv/cpu/fault/run_fi.py</code> 從 v1.3b-final 的 <code>cpu_m1_top</code> 合成網表抽出全部 {ftot} 顆 flop 並對回 RTL 變數（168 個暫存器，全部對得上），產生注入用的 SV task，一個組態只編一次 simv。每筆故障用 plusarg 指定時間與位置，在時脈邊緣後 1 ns 寫入（SEU），或從某一拍起 <code>force</code> 到結束（stuck-at）。</p>
<div class="tw"><table><tr><th>單元</th><th class="n">flop</th><th class="n">比例</th></tr>{frow}</table></div>
<h3>5.1 故障模型</h3>
<div class="tw"><table><tr><th>campaign</th><th>故障</th><th>組態</th><th>期待</th></tr>
<tr><td>seu_pair</td><td>主核任一 flop 翻一位，依 flop 數均勻抽樣；同一組故障分別跑 LOCKSTEP=0 與 1</td><td>LS0／LS1</td><td>LS0 看故障本身的影響；LS1 必須偵測所有 LS0 有害的故障</td></tr>
<tr><td>seu_shadow／seu_checker</td><td>shadow 核 flop、輸入／輸出延遲線、比對器暫存器</td><td>LS1</td><td>不得 SDC、不得 hang（只能 safe 或報警）</td></tr>
<tr><td>stuck</td><td>23 個關鍵控制訊號（redirect、stall、valid、中斷、debug、WFI、PMP、bus request、時脈閘控、PLIC／CLINT 線…）stuck-at-0／1</td><td>LS0／LS1</td><td>LS1 須偵測</td></tr>
<tr><td>latent</td><td>安全機制本身（比對 enable、mismatch、雙軌錯誤旗標、送往安全單元的 lockstep／ECC 訊號）stuck-at，再跑開機自測 <code>safety</code></td><td>LS1</td><td>自測或安全機制要發現（ISO 26262 潛伏故障）</td></tr>
<tr><td>ecc</td><td>ROM／SRAM 39 位元字翻 1／2／3 位；五分之四打在 golden run 之後會被讀到的字，五分之一隨機</td><td>LS1＋MEM_ECC</td><td>1-bit 修正、2-bit 偵測、3-bit 可能誤修正（SEC-DED 本來就如此）</td></tr>
<tr><td>bus_stall</td><td>CPU I／D 兩個 AXI 埠隨機插入等待（valid、ready 一起拉低，合法的 wait state）</td><td>LS0</td><td>功能不變</td></tr>
<tr><td>bus_err</td><td>某一筆讀取回 SLVERR，同時資料錯一位（從端偵測到錯誤的情境）</td><td>LS0</td><td>觀察：CPU 是否會靜默吃下錯誤資料</td></tr>
<tr><td>bp_chaos</td><td>預測器 chaos，速率 1/97 到 1/7、反轉、關閉、遠距離</td><td>LS0／LS1</td><td>永遠 safe、不得報警（預測只是提示，且預測器在比對範圍外）</td></tr>
</table></div>
<h3>5.2 結果分類</h3>
<p>每筆和同組態、同測試的 golden run 比較。golden 另外跑五次時序擾動（等待 1/3、1/2、關閉預測器、chaos 1/3、每拍都預測 taken）：寫入串流在擾動下會變的測試（計時器值寫進 mtimecmp 或推進堆疊，例如 clint、timer、can），只比較不受時序影響的部分，避免把時序差異誤判為 SDC。</p>
<div class="tw"><table><tr><th>類別</th><th>判定</th></tr>
<tr><td>safe</td><td>沒有報警、韌體 PASS、CPU 資料埠的寫入位址串與資料串和 golden 相同</td></tr>
<tr><td>ECC 修正</td><td>同 safe，且 ECC 修正計數增加</td></tr>
<tr><td>安全機制偵測</td><td>鎖步不一致或 ECC 不可修正（<code>safety_err_o</code> 離開 01）；記錄注入到報警的延遲</td></tr>
<tr><td>例外／匯流排錯誤</td><td>沒有安全報警，但 CPU 多了 golden 沒有的例外或 SoC 記到匯流排錯誤，且韌體報告失敗</td></tr>
<tr><td>SDC</td><td>沒有任何報警，但韌體失敗或寫入串流不同</td></tr>
<tr><td>hang</td><td>沒有報警、跑不完（產品上要靠 watchdog）；保守地算成危險未偵測</td></tr>
</table></div>
<p><b>DC 的算法</b>：配對 DC = LS1 偵測到的筆數 ÷ 同一組故障在 LS0 會造成 SDC／hang／例外的筆數（safe 故障不計，符合 ISO 26262-5 的定義）。另外列出「LS0 safe 但 LS1 仍報警」的筆數，那是鎖步比較的是輸出差異而不是結果差異所造成的良性報警。</p>
""")
    # 6
    w(f"""<h2>6. 故障注入結果</h2>
<h3>6.1 nightly profile（seed {fn.get('seed')}，{sum(sum(v.values()) for v in fn['table'].values())} 筆，注入階段 {fn.get('elapsed_s')} 秒）</h3>
{fi_table(fn, ROWS)}
<p class="meta">LS0 那幾列的 SDC／hang 是故障本身的影響（沒有安全機制），不是缺陷；紅字只標在有安全機制宣稱覆蓋、卻出現 SDC／hang／潛伏的地方。</p>
<h3>6.2 主核 SEU 依單元的 DC（LOCKSTEP=1）</h3>
{unit_table(fn, flops)}
<p>配對結果：注入 {n_pair} 筆，LS0 危險 {dc['paired_dangerous']} 筆，LS1 偵測 {dc['paired_detected']} 筆，殘餘 {dc['paired_residual']} 筆，配對偵測率 {pct(dc['paired_detected'], dc['paired_dangerous'])}（實測，非宣稱）。分支預測器（占 flop 的 {pct(flops.get('u_bp', 0), ftot)}）的 SEU 全部 safe，與「預測器在比對範圍外、只是提示」的設計一致。</p>
<h3>6.3 ECC</h3>
<div class="tw"><table><tr><th>翻轉位數</th>{''.join(f'<th class="n">{c}</th>' for c in ('safe','corrected','detected','sdc','hang'))}</tr>
{''.join(f"<tr><td>{k}</td>" + ''.join(f"<td class='n'>{v.get(c, 0)}</td>" for c in ('safe','corrected','detected','sdc','hang')) + '</tr>' for k, v in sorted(ecc.items()))}</table></div>
<p>1-bit 與 2-bit 沒有 SDC。3-bit 的 SDC 是 SEC-DED 的已知限制（三位錯誤可能被當成單位錯誤「修正」成另一個值），報告列出供 FMEDA 參考。ROM 的 2-bit 錯誤會觸發安全 reset，重開機後又讀到同一個壞字，形成重開機迴圈（分類為 detected、但 run 以 timeout 結束）；這是設計行為，系統層需要決定重開幾次後停在安全狀態。</p>
<h3>6.4 gate profile（merge gate 每次都跑）</h3>
{fi_table(fg, ROWS)}
<p>gate 的判定規則：SEU 在 LS1、shadow、checker 不得 SDC／hang；predictor chaos 不得有任何差異或報警；匯流排等待不得 SDC／hang；ECC 1-bit 不得報不可修正，1／2-bit 不得 SDC。</p>
""")
    # 7
    w(f"""<h2>7. 發現</h2>
<div class="box bad"><b>ERRATA-0029（RTL，於 v1.4 修正；原定 v1.3c 已併入 v1.4）：BTB 舊項目讓 LR/SC 永遠無法成功</b>
<ul>
<li><b>現象</b>：一個位址原本是會跳的分支，之後被改寫成 <code>LR.W</code>（bootloader 載入、overlay、自我修改程式碼；store ＋ <code>fence.i</code>，沒有 reset）。從此每次執行這條 LR 都被預測為 taken，它自己的回復把 reservation 清掉，接著的 <code>SC.W</code> 必定失敗。重試迴圈永遠不會成功，違反 A 擴充對受限 LR/SC 迴圈的前進保證。</li>
<li><b>原因</b>：(1) <code>core.v</code> 約 1437 行在任何 <code>pc_redirect</code> 時清 <code>amo_res_valid</code>，包含 MEM 級的預測回復；(2) BTB 只在分支／JAL 更新，非分支被預測 taken 時不會把項目作廢；(3) <code>fence.i</code> 不清 BTB（valid 只在 reset 時清）。同一機制也讓 stale 位址上的任何非分支指令每次執行都多一次 flush（效能問題）。</li>
<li><b>重現</b>：<code>bash dv/cpu/fault/directed/run.sh</code> → <code>lrsc_stale_btb [real]</code> 失敗碼 0x77（SC 連續失敗 40/40，46 次 MEM 級回復），關掉預測器時 PASS。用 chaos 時 legacy 的 <code>rv32a_directed</code>、<code>tgl_amo_addr</code>、<code>mem2_atomic</code> 也因同一原因失敗（LR 或 LR 與 SC 之間的指令被誤預測）。</li>
<li><b>建議修法</b>（實際修法由 integration 在 v1.4 決定）：只在 WB 級的轉向（trap、中斷、mret、debug）清 reservation，不在 MEM 級的預測回復清（和 775c5e3 的 <code>pc_redirect_kills_mem</code> 同一思路）；並且在 EX 發現非分支被預測 taken 時送一次 BTB 作廢更新，或在 <code>fence.i</code> 時清 BTB valid。測試已標成 <code>XFAIL-REAL</code>，修好之後會自動印出 XPASS 提醒拿掉標記。</li>
</ul></div>
<div class="box warn"><b>O-2（CPU，已知規劃項）：CPU 沒有精確的匯流排錯誤例外</b>
<p>bus_err campaign 中，I-side 讀到 SLVERR 加錯誤資料時，CPU 會照樣執行那個錯的指令字；SoC 的 bus-error 單元有記錄，但只有在韌體開了 berr 中斷時才會被發現。gate profile 的 8 筆裡有 {fg['table'].get('bus_err/ls0', {}).get('sdc', 0)} 筆 SDC，nightly 的比例見 6.1。這與 v1.3+ 已核准的 ibus_err／dbus_err 項目一致，建議在 FMEDA 裡把「匯流排從端偵測到的錯誤」的覆蓋歸給 SoC berr 中斷，並在 bring-up 韌體預設開啟。</p></div>
<div class="box warn"><b>O-3（SoC，觀察）：錯誤路徑上的投機取指錯誤會被記錄並發中斷</b>
<p>chaos 模式 3（遠距離目標）下，被丟棄的錯誤路徑取指打到未映射位址，SoC bus-error 單元照樣記錄（<code>berr_fetch</code>）並發 <code>irq_berr</code>，所以 SoC 測試 <code>bus_errors</code> 失敗（BERR_STAT／BERR_ADDR 被蓋掉）。真實預測器的目標來自 BTB 裡實際跳過的位址，正常情況下不會發生；但 BTB 不在 DCLS 比對範圍、也沒有同位檢查，BTB 目標被 SEU 打到時就會產生假的匯流排錯誤中斷，ROM 最後一條指令之後的循序預取也可能碰到。建議：I-side 錯誤只在該取指真的被執行時才報（需要 CPU 的 ibus_err 路徑），或在轉向待處理時遮蔽 <code>berr_fetch</code>。</p></div>
<h3>7.1 測試平台方面的發現</h3>
<div class="tw"><table><tr><th>發現</th><th>影響</th><th>處理</th></tr>
{''.join(f"<tr><td>{x[0]}</td><td>{x[1]}</td><td>{x[2]}</td></tr>" for x in F['tb_findings'])}
</table></div>
""")
    # 8
    w(f"""<h2>8. Merge gate 與 nightly</h2>
<div class="tw"><table><tr><th>位置</th><th>內容</th><th>時間</th></tr>
<tr><td><code>tools/run_merge_gate.sh</code> step <code>fault</code> → <code>dv/cpu/fault/run_fault_gate.sh</code></td><td>SoC 15 個測試 × 2 種 chaos（LOCKSTEP=1、MEM_ECC=1），不得有鎖步／ECC 報警；SoC chaos 必須命中 ERRATA-0028 那幾格（load／store × 直接生效／記憶體等待，以及 CSR、ALU、ALU × 中斷、MRET）；gate 故障注入（約 230 筆）</td><td>{E(F['gate_fault_runtime'])}</td></tr>
<tr><td>step <code>spec_dir</code> → <code>dv/cpu/fault/directed/run.sh</code></td><td>directed 測試與 kitchen_sink 逐 PC 誤預測掃描（354 次）；<code>lrsc_stale_btb</code> 在修好前為 XFAIL</td><td>{E(F['gate_dir_runtime'])}</td></tr>
<tr><td>step <code>spec_xrep</code> → <code>dv/cpu/fault/xreplay/run.sh</code></td><td>77 條 formal 種子重播，每條都必須命中目標格</td><td>約 27 秒</td></tr>
<tr><td>整合 lane 另外加入</td><td><code>dv/cpu/regress/run_bp_chaos.sh</code>（core 層 random lockstep、directed、arch-test 在 chaos 下）</td><td>由 integration 維護</td></tr>
<tr><td><code>dv/cpu/fault/run_fault_nightly.sh</code></td><td>全部 suite × 4 種刺激的覆蓋、directed、9 個 legacy 測試的逐 PC 掃描、nightly 故障注入（約 4,000 筆）、合併報表</td><td>約 3–4 小時（受 CPU 70% 規則限制）</td></tr>
</table></div>
<p>所有腳本在啟動每批模擬前都呼叫 <code>magpie_throttle</code>（1 分鐘 load &lt; 0.7 × 64），simv 都帶 <code>+vcs+lic+wait</code>，平行度 ≤ 4。</p>
""")
    # 9
    w("""<h2>9. 限制與後續</h2><ul>""" + "".join(f"<li>{x}</li>" for x in F["limits"]) + "</ul>")
    w("""<h2>附錄 A. 檔案</h2><div class="tw"><table><tr><th>檔案</th><th>用途</th></tr>""" +
      "".join(f"<tr><td><code>{E(p)}</code></td><td>{E(d)}</td></tr>" for p, d in F["files"]) + "</table></div>")
    w("""<h2>附錄 B. 常用指令</h2><pre><code>""" + E("\n".join(F["commands"])) + "</code></pre></body></html>")
    open(a.o, "w").write("\n".join(H))

if __name__ == "__main__":
    main()
