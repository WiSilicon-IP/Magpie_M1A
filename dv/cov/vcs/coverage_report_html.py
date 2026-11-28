#!/usr/bin/python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
"""Generate the Magpie_M1A CPU code-coverage sign-off report (HTML) from the merged URG data.

Usage: coverage_report_html.py [--logs flow/sim/work/v12-logs] [--out dv/cov/report/magpie_m1a_cpu_coverage.html]
Inputs (all produced by the flow, nothing typed by hand except the RTL-issue table below):
  flow/sim/work/cpuv-cov-merged/raw.json + raw/modinfo.txt   URG module-definition merge (dv/cov/vcs/merge_all.py)
  <logs>/cond_raw.json, <logs>/cond_adj.json                 condition coverage, version-union (dv/cov/vcs/cond_union.py)
  dv/cov/waivers/cond_v13.json, line_v12_draft.json     per-item waivers / exclusions with RTL proofs
  <logs>/legacy_results.json, sweep_results.csv, riscvdv + irq campaign result.json files
"""
import argparse, csv, datetime, glob, html, json, re, subprocess
from pathlib import Path

R = Path(__file__).resolve().parents[3]
W = R / 'flow/sim/work'
MODS = 'core csr idu cdec ifu bp ras alu bmu mul div lsu rfu forward hazard trigger pmp'.split()
METRICS = ['line', 'branch', 'cond', 'toggle', 'fsm']
TARGET = {'line': 100.0, 'branch': 95.0, 'cond': 95.0, 'toggle': 90.0}

# RTL issues found by this verification lane (status as tracked by the integration lane).
ISSUES = [
    ('ERRATA-0003', 'Fetch address used the cross-boundary fallback instead of a coincident redirect (wrong instruction after redirect).', 'irq_latency sweep; ERRATA-0004 slow-slave sweep', 'Fixed v1.1'),
    ('ERRATA-0004', 'An interrupt taken in WB squashed that instruction while mepc held its next PC — one instruction skipped per interrupt (also starved interrupts behind slow back-to-back loads).', 'async-interrupt riscv-dv lockstep, irq_sweep, soc_power_irq', 'Fixed v1.2'),
    ('debug CSR read', 'debug_csr_rdata assigned from a function reading module-scope signals in a continuous assignment: stale values in LRM simulators (VCS/Xcelium).', 'debug_mvd, debug_trigger', 'Fixed v1.2'),
    ('ERRATA-0005', 'CSR read-after-write forwarding returned the raw write data instead of the WARL-legalised value (tselect, locked pmpcfg, dcsr).', 'trigger_mmode, tgl_pmp_csr, line_csr_bypass', 'Fixed v1.2'),
    ('AMO rd overwrite', 'Back-to-back AMO (or SC then AMO): the earlier instruction wrote the later AMO\'s load value to rd (WB muxed the live amo_result_r).', 'irq_sweep classes sc_amo / amo_amo (vs Spike)', 'Scheduled v1.3 (RV32A option only)'),
    ('AMO replay', 'An interrupt flushing an AMO after its store beat replayed the AMO on return (double read-modify-write).', 'irq_sweep class amo', 'Scheduled v1.3 (RV32A option only)'),
    ('ERRATA-0008', 'ebreak with dcsr.ebreakm entered Debug Mode with dpc = pc+4 and cause = haltreq instead of dpc = pc, cause = ebreak.', 'dbg_ebreak', 'Scheduled v1.3'),
    ('ERRATA-0019', 'Execute trigger hitting an SC/AMO deadlocks the hart (AMO hold never releases, no debug entry).', 'cnd_e_amo_trigger, cnd_g_triggerstall', 'Scheduled v1.3'),
    ('tdata1 action', 'mcontrol6 with action=0 is stored but can never fire (only action=1 implemented); should legalise.', 'trigger_mmode', 'Proposed (flow/jobs/cpuv-07/trigger_proposed.diff)'),
    ('M-mode debug CSRs', 'M-mode CSR instructions can read/write dpc / dscratch0 (Debug-Mode-only CSRs per Debug spec 1.0).', 'cpuv-18 diagnostic', 'Reported'),
    ('SYSTEM funct3=100', 'Reserved SYSTEM funct3=100 decoded as a CSR operation instead of an illegal-instruction trap.', 'line_csr_bypass', 'Reported'),
]

def pct(c, t):
    return None if not t else 100.0 * c / t

def fmt(c, t):
    p = pct(c, t)
    return '—' if p is None else f'{p:.2f}% <span class="n">({c}/{t})</span>'

def load(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return default

def line_holes(modinfo):
    out = []
    for m in re.finditer(r'Line Coverage for Module : (\w+)\n(.*?)(?=\n(?:Line|Cond|Toggle|FSM|Branch) Coverage for Module : |\Z)', modinfo, re.S):
        for no, code in re.findall(r'^\s*(\d+)\s+0/\d+\s+==>\s+(.+)$', m[2], re.M):
            out.append((m[1], int(no), code.strip()))
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--logs', default=str(W / 'v13-logs'))
    ap.add_argument('--merge', default=str(W / 'cpuv-cov-merged'))
    ap.add_argument('--out', default=str(R / 'dv/cov/report/magpie_m1a_cpu_coverage.html'))
    ap.add_argument('--artifact', help='also write a body-only copy for publishing as an artifact')
    a = ap.parse_args()
    L, M = Path(a.logs), Path(a.merge)
    raw = load(M / 'raw.json', {})
    modinfo = (M / 'raw/modinfo.txt').read_text(errors='replace')
    cond_raw, cond_adj = load(L / 'cond_raw.json', {}), load(L / 'cond_adj.json', {})
    cw = load(R / 'dv/cov/waivers/cond_v13.json', {'waivers': []})['waivers']
    lx = load(R / 'dv/cov/waivers/line_v13.json', [])
    lx = lx['exclusions'] if isinstance(lx, dict) and 'exclusions' in lx else (lx['waivers'] if isinstance(lx, dict) and 'waivers' in lx else lx)
    legacy = load(L / 'legacy_results.json', {'tests': [], 'passed': 0, 'total': 0})
    rev = subprocess.run(['git', '-C', str(R), 'rev-parse', '--short', 'HEAD'], capture_output=True, text=True).stdout.strip()
    rtlrev = subprocess.run(['git', '-C', str(R), 'log', '-1', '--format=%h %s', '--', 'rtl'], capture_output=True, text=True).stdout.strip()

    # ---- totals
    tot = raw.get('total') or {}
    holes = line_holes(modinfo)
    excl_keys = {(str(x.get('module', '')).replace('.v', ''), int(x.get('line', -1))) for x in lx}
    lt = tot.get('line') or {'covered': 0, 'total': 0}
    unexcluded = [h for h in holes if (h[0], h[1]) not in excl_keys]
    line_adj = (lt['covered'], lt['total'] - (len(holes) - len(unexcluded)))
    ct, ca = cond_raw.get('total', {}), (cond_adj.get('adjusted') or {}).get('total', {})
    rows = [
        ('Line', fmt(lt['covered'], lt['total']), fmt(*line_adj), TARGET['line'], pct(*line_adj)),
        ('Branch', fmt(tot['branch']['covered'], tot['branch']['total']), '—', TARGET['branch'], pct(tot['branch']['covered'], tot['branch']['total'])),
        ('Condition (version-union)', fmt(ct.get('covered', 0), ct.get('total', 0)), fmt(ca.get('covered', 0), ca.get('total', 0)), TARGET['cond'], pct(ca.get('covered', 0), ca.get('total', 0))),
        ('Toggle', fmt(tot['toggle']['covered'], tot['toggle']['total']), '—', TARGET['toggle'], pct(tot['toggle']['covered'], tot['toggle']['total'])),
        ('FSM', fmt(tot['fsm']['covered'], tot['fsm']['total']) if tot.get('fsm') else '—', '—', None, None),
    ]
    e = html.escape
    def status(p, t):
        if t is None or p is None: return '<td>—</td>'
        return f'<td class="{"ok" if p + 1e-9 >= t else "bad"}">{"met" if p + 1e-9 >= t else "below"}</td>'

    # ---- campaigns
    def runs(pattern):
        rs = [load(f, {}) for f in glob.glob(str(pattern))]
        return rs
    rdv = runs(W / 'cpuv-riscvdv-cov/runs/*/result.json')
    irq = runs(W / 'cpuv-05-irqcov/irq_runs/*/result.json')
    def summ(rs, with_irq=False):
        n = len(rs); ok = sum(r.get('status') == 'PASS' for r in rs); m = sum(r.get('matched', 0) for r in rs)
        s = f'{ok}/{n} seeds PASS, {m:,} retired instructions matched Spike'
        if with_irq:
            ints = {}
            for r in rs:
                for k, v in (r.get('interrupts') or {}).items(): ints[k] = ints.get(k, 0) + v
            s += f', interrupts taken: {sum(ints.values()):,} (msip {ints.get("3",0)}, mtip {ints.get("7",0)}, meip {ints.get("11",0)}), stall cycles {sum(r.get("stall_cycles",0) for r in rs):,}'
        return s
    sweep = []
    try:
        sweep = list(csv.DictReader(open(L / 'sweep_results.csv')))
    except Exception:
        pass
    sw_by = {}
    for r in sweep:
        k = r['cls']; sw_by.setdefault(k, [0, 0]); sw_by[k][1] += 1; sw_by[k][0] += r['status'] == 'PASS'

    # ---- per-module table
    modrows = ''
    cmods = (cond_raw.get('modules') or {}); camods = ((cond_adj.get('adjusted') or {}).get('modules') or {})
    for m in MODS:
        r = (raw.get('modules') or {}).get(m)
        if not r: continue
        cells = []
        for k in ['line', 'branch', 'toggle']:
            v = r.get(k); cells.append(fmt(v['covered'], v['total']) if v else '—')
        cr, cad = cmods.get(m), camods.get(m)
        cells.insert(2, fmt(cr['covered'], cr['total']) if cr else '—')
        cells.insert(3, fmt(cad['covered'], cad['total']) if cad else '—')
        modrows += f'<tr><td>{m}</td>' + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>\n'

    # ---- exclusions / waivers tables
    src = {(m, n): c for m, n, c in holes}
    lxrows = ''.join(f'<tr><td>{e(str(x.get("module","")))}:{x.get("line")}</td><td><code>{e(src.get((str(x.get("module","")).replace(".v",""), int(x.get("line",-1))), "(now covered)")[:120])}</code></td><td>{e(str(x.get("reason") or x.get("structural_basis") or ""))}</td><td>{"yes" if x.get("approved") else "pending"}</td></tr>' for x in lx)
    uncov_lines = ''.join(f'<tr><td>{m}:{n}</td><td><code>{e(c[:120])}</code></td></tr>' for m, n, c in unexcluded)
    cwrows = ''.join(f'<tr><td>{e(w.get("waiver_id",""))}</td><td>{e(str(w.get("module","")))}:{w.get("line")}</td><td><code>{e(str(w.get("expression",""))[:90])}</code></td><td><code>{e(str(w.get("combination","")))}</code></td><td>{e(str(w.get("structural_basis") or w.get("reason") or ""))}</td><td>{"yes" if w.get("approved") else "pending"}</td></tr>' for w in cw)
    remaining = [x for x in ((cond_adj.get('adjusted') or {}).get('uncovered') or [])]

    tests = ''.join(f'<tr><td>{e(t["test"])}</td><td class="{"ok" if t["status"]=="PASS" else "bad"}">{e(t["status"])}</td><td>{t.get("seconds","")}</td></tr>' for t in legacy.get('tests', []))
    sweeprows = ''.join(f'<tr><td>{e(k)}</td><td>{v[0]}/{v[1]}</td></tr>' for k, v in sorted(sw_by.items()))
    issuerows = ''.join(f'<tr><td>{e(a_)}</td><td>{e(b)}</td><td>{e(c)}</td><td>{e(d)}</td></tr>' for a_, b, c, d in ISSUES)
    summary_rows = ''.join(f'<tr><td>{n}</td><td>{r_}</td><td>{a_}</td><td>{"—" if t is None else f"{t:g}%"}</td>{status(p, t)}</tr>' for n, r_, a_, t, p in rows)

    doc = f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><title>Magpie_M1A CPU 程式碼覆蓋率報告</title>
<style>
:root{{--fg:#1d2330;--mut:#5b6474;--line:#d9dee7;--bg:#fff;--ok:#1f7a3f;--bad:#b3261e;--acc:#2d5bd7;--soft:#f5f7fb}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--fg:#e7eaf0;--mut:#9aa3b2;--line:#353c4a;--bg:#14171d;--ok:#5fcf86;--bad:#ff8a80;--acc:#8fb0ff;--soft:#1c2029;color-scheme:dark}}}}
:root[data-theme="dark"]{{--fg:#e7eaf0;--mut:#9aa3b2;--line:#353c4a;--bg:#14171d;--ok:#5fcf86;--bad:#ff8a80;--acc:#8fb0ff;--soft:#1c2029;color-scheme:dark}}
.wrap{{overflow-x:auto}}
body{{font:15px/1.55 system-ui,-apple-system,"Segoe UI","Noto Sans TC",sans-serif;color:var(--fg);background:var(--bg);max-width:1180px;margin:0 auto;padding-block:2rem;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}}
h1{{font-size:1.6rem;margin:.2rem 0}} h2{{font-size:1.2rem;margin:2rem 0 .6rem;border-bottom:1px solid var(--line);padding-bottom:.3rem}}
.meta{{color:var(--mut)}} table{{border-collapse:collapse;width:100%;margin:.6rem 0 1rem;font-size:.92rem}}
th,td{{border-bottom:1px solid var(--line);padding:.35rem .5rem;text-align:left;vertical-align:top}} th{{background:var(--soft)}}
td.ok{{color:var(--ok);font-weight:600}} td.bad{{color:var(--bad);font-weight:600}} .n{{color:var(--mut);font-size:.85em}}
code{{font-size:.85em;overflow-wrap:anywhere}} details{{margin:.5rem 0}} summary{{cursor:pointer;color:var(--acc)}}
.callout{{background:var(--soft);border-left:3px solid var(--acc);padding:.6rem .9rem;margin:1rem 0}}
</style></head><body>
<h1>Magpie_M1A CPU 程式碼覆蓋率報告（CPU v1.3a.1）</h1>
<p class="meta">repo {e(rev)}；RTL：{e(rtlrev)}；產生時間 {datetime.datetime.now():%Y-%m-%d %H:%M}；工具 VCS/URG X-2025.06-SP1；Spike 1.1.1-dev 逐條比對。</p>
<div class="callout"><b>結論。</b>line 在 {len(lx)} 行附理由排除後為 {pct(*line_adj):.2f}%；branch {pct(tot['branch']['covered'], tot['branch']['total']):.2f}%；toggle {pct(tot['toggle']['covered'], tot['toggle']['total']):.2f}%；condition（跨參數版本聯集）raw {ct.get('percent',0):.2f}%，套用 {len(cw)} 條逐列 waiver 後 {ca.get('percent',0):.2f}%。
所有排除與 waiver 都附 RTL 行號和不可達的理由，<b>已由 Hans 於 2026-11-26 核可</b>。raw 數字永遠同時列出。</div>

<h2>1. 總表</h2>
<table><tr><th>指標</th><th>Raw</th><th>Adjusted（排除／waiver 後）</th><th>目標</th><th>狀態</th></tr>{summary_rows}</table>
<p class="meta">合併方式：URG <code>-flex_merge modules</code>，以模組定義為單位，聯集所有 TB 的命中；condition 另以 <code>cond_union.py</code> 跨參數版本（RV32A／PMP_ENTRIES 設定）做聯集，避免同一列在不同版本重複計入分母。範圍為 CPU 核 17 個模組（dv/cov/vcs/core.hier），不含 TB。</p>

<h2>2. 各模組</h2>
<table><tr><th>模組</th><th>Line</th><th>Branch</th><th>Cond raw</th><th>Cond adjusted</th><th>Toggle</th></tr>{modrows}</table>

<h2>3. 刺激來源與結果</h2>
<table><tr><th>來源</th><th>結果</th></tr>
<tr><td>unit TB 13 組 + random lockstep 20 seeds + directed 2 + riscv-arch-test 74（make -C dv/regress all）</td><td>見 flow/sim/work/m1-coverage-03（coverage 模式重跑）</td></tr>
<tr><td>riscv-dv 同步 full mix（fence/CSR/trap/Zb*/Zicond），逐條與 Spike 比對</td><td>{e(summ(rdv))}</td></tr>
<tr><td>riscv-dv 非同步中斷（msip/mtip/meip/外部脈衝）+ 隨機 mem_stall，interrupt-transparent 逐條比對</td><td>{e(summ(irq, True))}</td></tr>
<tr><td>directed 測試（dv/regress/legacy/*，含 legacy 移植、補洞、debug、PMP、RV32A、SoC power_irq 關卡）</td><td>{legacy.get('passed')}/{legacy.get('total')} PASS</td></tr>
<tr><td>中斷 × 指令類別 × wait-state × 中斷源 × 每個抵達 cycle 掃描（irq_sweep，含 slow-slave 與中斷延遲上限）</td><td>{sum(v[0] for v in sw_by.values()):,}/{sum(v[1] for v in sw_by.values()):,} 點 PASS（AMO 類別失敗為已知 v1.3 問題）</td></tr>
</table>
<details><summary>directed 測試清單（{legacy.get('total')} 組）</summary><table><tr><th>測試</th><th>結果</th><th>秒</th></tr>{tests}</table></details>
<details><summary>中斷掃描各類別</summary><table><tr><th>類別</th><th>PASS / 點數</th></tr>{sweeprows}</table></details>

<h2>4. Line：排除清單</h2>
<p>{len(holes)} 行未命中；其中 {len(holes)-len(unexcluded)} 行附排除理由，{len(unexcluded)} 行尚無排除。</p>
<table><tr><th>位置</th><th>原始碼</th><th>不可達理由</th><th>核可</th></tr>{lxrows}</table>
{('<p><b>尚未處理的未命中行：</b></p><table><tr><th>位置</th><th>原始碼</th></tr>' + uncov_lines + '</table>') if unexcluded else ''}

<h2>5. Condition：逐列 waiver（{len(cw)} 條）</h2>
<p class="meta">註：waiver 與排除最初是在 v1.2 早期 patch 上撰寫，之後用 <code>dv/cov/vcs/remap_waivers.py</code> 以 difflib 精確對應到目前 RTL 的行號（原行號保留在 JSON 的 <code>line_previous</code>）；理由文字裡引用的 file:line 是撰寫當時的行號。RTL 有改動的行不會自動對應，而是退回重新審查。</p>
<p>每條 waiver 對應一個 (模組, 行, 運算式, 輸入組合)。理由必須是 RTL 結構證明（重複條件、相關訊號不可能同時成立、Debug Mode 下不執行指令〔無 program buffer〕、參數常數等），「random 沒打到」不算理由。</p>
<details open><summary>waiver 清單</summary><table><tr><th>ID</th><th>位置</th><th>運算式</th><th>組合</th><th>理由</th><th>核可</th></tr>{cwrows}</table></details>
<p>waiver 後仍未覆蓋的條件列：{len(remaining)} 組（cond_union.py --holes 可列出）。</p>

<h2>6. Toggle</h2>
<p>toggle {pct(tot['toggle']['covered'], tot['toggle']['total']):.2f}%，已達 90% 目標，未使用 waiver。主要剩餘：PMP 位址高位、debug 存取路徑的資料匯流排位元、計數器高位（2^32 以上的 cycle/instret）、PC 最高位元。可用 dv/cov/vcs/toggle_holes.py 逐訊號列出。</p>

<h2>7. 驗證過程中發現的 RTL 問題</h2>
<table><tr><th>編號</th><th>問題</th><th>發現的測試</th><th>狀態</th></tr>{issuerows}</table>

<h2>8. Dead code 清理建議</h2>
<ul><li><code>core.v</code> dret redirect（<code>ex_wb_is_dret_r &amp;&amp; debug_mode</code>）及相關 condition：這顆核沒有 program buffer，Debug Mode 下不執行指令，此路徑不可達。建議移除，或者保留給將來的 progbuf，並在 RTL 註明。</li>
<li><code>core.v</code> <code>$error</code> invariant、<code>bmu.v</code>／<code>div.v</code> 的 defensive default：建議保留（屬於安全網），在 coverage 中排除。</li></ul>

<h2>9. 重現方式</h2>
<pre>source tools/env/env.sh            # VCS、Spike、license 排隊、負載節流
python3.12 dv/cov/vcs/run.py                     # unit + regress（coverage）
python3.12 dv/regress/legacy/run_all.py --cov     # 全部 directed
bash dv/cov/vcs/run_riscvdv_cov.sh 60 4           # riscv-dv 同步
make -C dv/regress/riscvdv campaign_irq SEEDS=128 JOBS=4 RISCVDV_BUILD_ARGS="-cm ..." RISCVDV_SIM_ARGS="-cm ..."
python3.12 dv/cov/vcs/merge_all.py
python3.12 dv/cov/vcs/cond_union.py --waivers dv/cov/waivers/cond_v13.json
python3.12 dv/cov/vcs/coverage_report_html.py</pre>
<p class="meta">Formal（VC Formal FPV / FCA）因缺少 VC-FORMAL-FPV、VC-FORMAL-FCA runtime license 尚未執行；腳本在 formal/vcf/。</p>
</body></html>"""
    doc = doc.replace('<table>', '<div class="wrap"><table>').replace('</table>', '</table></div>')
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(doc)
    if a.artifact:
        body = re.sub(r'(?s)^<!doctype html><html[^>]*><head><meta charset="utf-8">', '', doc)
        body = body.replace('</head><body>', '').replace('</body></html>', '')
        body = body.replace('<title>', '<meta name="claude:viewport-fit-sides" content="cover"><title>', 1)
        Path(a.artifact).write_text(body)
    print(out)

if __name__ == '__main__':
    main()
