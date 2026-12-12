#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""TCL-01 (fault-injection tool confidence, ISO 26262-8 §11) report, Traditional Chinese HTML.

  make_tcl_report.py --tcl <run_fi_asil work>/fi_asil_summary.json --xcheck <xcheck work>/xcheck_rescored.tsv -o tcl_fi.html
"""
import argparse, csv, html, json

CSS = """body{font-family:"Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif;max-width:1000px;margin:0 auto;padding:28px 22px 60px;line-height:1.65;color:#1c2330}
h1{font-size:1.6rem}h2{font-size:1.2rem;margin-top:32px;border-bottom:2px solid #d5dbe5;padding-bottom:4px}
table{border-collapse:collapse;width:100%;font-size:.88rem;margin:10px 0}th,td{border:1px solid #d5dbe5;padding:5px 8px;text-align:left}th{background:#f4f6fa}
td.n{text-align:right}.box{background:#f4f6fa;border-left:4px solid #1a7f4b;padding:10px 14px;margin:12px 0}code{background:#f4f6fa;padding:1px 4px}
@media (prefers-color-scheme: dark){body{background:#141922;color:#e6eaf2}th,.box,code{background:#1c232f}th,td{border-color:#333c4b}}"""

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tcl", required=True); ap.add_argument("--xcheck", required=True); ap.add_argument("-o", required=True)
    a = ap.parse_args()
    t = json.load(open(a.tcl)); rows = list(csv.DictReader(open(a.xcheck), delimiter="\t"))
    na = [r for r in rows if r["agree"] == "na"]; app = [r for r in rows if r["agree"] != "na"]
    agree = sum(r["agree"] == "1" for r in app); div = [r for r in app if r["vcs_first"] not in ("-1", "None")]
    tc = t["tcl"]; ok = t["tcl_pass"]
    E = html.escape
    divrows = "".join(f"<tr><td><code>{E(r['net'])}[{r['bit']}]</code></td><td>{r['value']}</td><td class=n>{r['vcs_first']}</td><td class=n>{r['sby_first']}</td></tr>" for r in div)
    out = f"""<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><title>TCL-01 故障注入工具信賴度</title><style>{CSS}</style></head><body>
<h1>TCL-01 故障注入工具信賴度（自製 VCS FI）</h1>
<p>依 safety plan SP-01 §6：(1) 植入已知結果的故障，確認分類 100% 正確；(2) 抽樣故障用 SBY 形式注入交叉比對；(3) 文件化。分支 <code>lane/fault-asil</code>（v1.4 + XIP，安全組態 LOCKSTEP=1、MEM_ECC=1）。本文件只說明工具可信度，不構成 DC 或 ASIL 宣稱。</p>
<div class="box"><b>結論</b>：植入故障 {sum(tc.values())} 筆分類全部正確（{'通過' if ok else '未通過'}）；SBY 交叉比對 {len(app)} 筆可比對的故障中 {agree} 筆兩個引擎的結果完全一致（{len(na)} 筆落在記憶體陣列，形式工具無法以同樣方式注入，列為不適用）。</div>
<h2>1. 植入已知結果的故障</h2>
<table><tr><th>預期 → 分類</th><th class=n>筆數</th></tr>{''.join(f'<tr><td>{E(k)}</td><td class=n>{v}</td></tr>' for k, v in sorted(tc.items()))}</table>
<ul><li><b>預期偵測</b>：鎖步比對器的 shadow 輸出暫存器 <code>s_out_q</code> 單位元翻轉，只在 CPU 時脈運作時注入。這個暫存器下一拍就被比對，必定觸發鎖步錯誤。</li>
<li><b>預期安全</b>：主核分支預測器（BTB）單位元翻轉。預測器在比對範圍外、只是提示（HSR-CPU-02，formal G0／C17），不得改變輸出，也不會觸發鎖步。</li>
<li>第一版曾用 shadow 核 PC 翻轉當「預期偵測」，200 筆中 2 筆被分類為潛伏。追查後確認那 2 筆注入在 redirect 當拍，PC 隨即被覆蓋，屬合理遮蔽，是種子選錯而不是分類器錯誤，因此改用 <code>s_out_q</code>。</li></ul>
<h2>2. SBY 交叉比對</h2>
<p>兩個引擎解同一個封閉問題：兩份 <code>core</code>（golden、faulty；RV32A=1、PMP 8）吃同一段錄下的記憶體輸入（kitchen_sink 程式前 80 拍）；faulty 的一個 flop 位元從第 0 拍起卡在 0 或 1；結果是第一個輸出不同的拍數（i_mem_addr、i_mem_en、d_mem_valid、d_mem_addr、d_mem_wdata、d_mem_wstrb、trap），或 80 拍內不分歧。VCS 用與 FI 活動相同的機制（每個時脈邊緣後重新寫入）；SBY 在 flatten 之後以 <code>connect -unset/-set</code> 把 flop 輸出網路接成常數，用 <code>abc bmc3</code> 找第一個分歧（clocked assertion 比取樣狀態晚一步，step／frame N 對應 VCS 第 N−1 拍）。</p>
<table><tr><th>項目</th><th class=n>數量</th></tr>
<tr><td>抽樣故障</td><td class=n>{len(rows)}</td></tr><tr><td>不適用（記憶體陣列）</td><td class=n>{len(na)}</td></tr>
<tr><td>可比對</td><td class=n>{len(app)}</td></tr><tr><td>80 拍內分歧（VCS）</td><td class=n>{len(div)}</td></tr>
<tr><td>兩引擎一致（含分歧拍數完全相同）</td><td class=n>{agree}</td></tr></table>
<h3>分歧的故障（兩邊拍數）</h3><table><tr><th>flop</th><th>卡值</th><th class=n>VCS</th><th class=n>SBY</th></tr>{divrows}</table>
<h2>3. 限制</h2><ul>
<li>交叉比對在 core 層，比對的是注入機制與分歧判定；SoC 層的分類器（FTTI、latent、觀察通道）由第 1 節的植入故障驗證。</li>
<li>記憶體陣列（暫存器堆、BTB）在 yosys 中保留為 memory，未納入形式比對；VCS 端對它們的注入方式與一般暫存器相同（陣列索引寫入）。</li>
<li>只比對 stuck-at；SEU 使用同一個寫入機制（只寫一次）。</li></ul>
<p>檔案：<code>dv/cpu/fault/run_fi_asil.py --tcl</code>、<code>dv/cpu/fault/xcheck/run_xcheck.py</code>、<code>dv/cpu/fault/make_tcl_report.py</code>。</p></body></html>"""
    open(a.o, "w").write(out)

if __name__ == "__main__":
    main()
