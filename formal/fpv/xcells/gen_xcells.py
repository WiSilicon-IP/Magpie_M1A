#!/usr/bin/env python3.12
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Reproduce the fault observer's sampling logic for its merged required holes."""
import json, re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
SPEC = ROOT.parent / 'fault/dv/cov/spec_cross_cov.sv'
MERGE = ROOT.parent / 'fault/flow/sim/work/spec/all.json'
HEADER = '// SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary\n// Copyright (c) 2026 WiSilicon. All rights reserved.\n// Magpie_M1A — see LICENSE for terms.\n'
s = SPEC.read_text()
d = json.loads(MERGE.read_text())
assert (d['summary']['required'], d['summary']['required_hit']) == (241, 119)
kind_block = s.split('cp_kind: coverpoint k {', 1)[1].split('}', 1)[0] # braces occur in bins; use covergroup boundary below
kind_block = s.split('cp_kind: coverpoint k {',1)[1].split('cp_event:',1)[0]
event_block = s.split('cp_event: coverpoint e {',1)[1].split('kind_x_event:',1)[0]
kinds = dict(re.findall(r'bins\s+(\w+)\s*=\s*\{(K_\w+)\}', kind_block))
events = dict(re.findall(r'bins\s+(\w+)\s*=\s*\{(E_\w+)\}', event_block))
assert list(kinds) == d['kinds'] and list(events) == d['events']
constants = re.findall(r'\b([KE]_\w+)\s*=\s*(\d+)',s.split('function automatic integer classify',1)[0])
classify = re.search(r'    function automatic integer classify.*?    endfunction',s,re.S).group()
assigns = dict(re.findall(r'assign ev_now\[(E_\w+)\]\s*=\s*(.*?);',s))
assert len(assigns) == len(events)
ports = re.findall(r'input\s+(?:\[.*?\]\s*)?(\w+)\s*[,\n]',s.split(');',1)[0])
# Alias exactly the observer inputs to core signals, preserving its classifier and overrides.
alias = ''
for p in ports:
    if p in ('clk','resetn'): continue
    width = '[31:0] ' if p in ('ex_mem_instr_r','if_ex_instr') else ''
    alias += f'  wire {width}{p} = fv_core.u_core.{p};\n'
preamble = HEADER + 'module unr_props(input wire clk, input wire resetn);\n' + alias
preamble += '  localparam integer ' + ', '.join(f'{k}={v}' for k,v in constants) + ';\n' + classify + '\n'
preamble += '''  wire mem_armed_bp = ex_mem_valid_r && ex_mem_mispredict_r && !ex_mem_trigger_hit_r && !ex_mem_pmp_if_fault_r;
  wire mem_armed = resetn && !debug_mode && (mem_armed_bp || mem_ras_mispredict);
  integer kind_c;
  always @* begin
    kind_c = classify(ex_mem_instr_r);
    if (ex_mem_illegal_r) kind_c = K_ILLEGAL;
    if (kind_c == K_BR_T && !ex_mem_is_branch_taken_r) kind_c = K_BR_NT;
    if (mem_ras_mispredict) kind_c = K_RAS;
  end
  reg [1:0] win_cnt = 0;
  integer win_kind = 0;
  wire win_open = win_cnt != 0;
  always @(posedge clk) begin
    if (!resetn) win_cnt <= 0;
    else if (mem_armed && pc_redirect && redirect_from_mem && !core_mem_stall) begin
      win_cnt <= 3; win_kind <= kind_c;
    end else if (win_open) win_cnt <= win_cnt - 1;
  end
'''
window = {'win_irq':'wb_take_irq', 'win_halt':'debug_halt_enter', 'win_trap':'(wb_take_sync_trap || wb_take_data_trap)'}
cells=[]
for idx, hole in enumerate(d['summary']['holes']):
    k,e = hole.split(':')
    config = 'a1p8' if k in ('amo','lr','sc') and e == 'self_pmp' else 'a1p0' if k in ('amo','lr','sc') else 'a0p8' if e == 'self_pmp' else 'a0p0'
    expr = f"resetn && win_open && (win_kind == {kinds[k]}) && {window[e]}" if e in window else f"mem_armed && (kind_c == {kinds[k]}) && ({assigns[events[e]]})"
    label = f'X{idx}_{k}_{e}'
    line = next(i for i,x in enumerate(s.splitlines(),1) if re.search(r'\bbins\s+'+e+r'\s*=',x))
    kline = next(i for i,x in enumerate(s.splitlines(),1) if re.search(r'\bbins\s+'+k+r'\s*=',x))
    cells.append(dict(idx=idx, **{'class':k}, event=e, sv_expr=expr, source_line=line, class_source_line=kline, config=config, label=label))
assert len(cells)==122
(OUT/'cells.json').write_text(json.dumps(cells,indent=2)+'\n')
for cfg in sorted({c['config'] for c in cells}):
    body = ''.join(f"  {c['label']}: cover property (@(posedge clk) {c['sv_expr']});\n" for c in cells if c['config']==cfg)
    (OUT/f'cover_{cfg}.sv').write_text(preamble + body + 'endmodule\n')
print('generated',len(cells),'cells:', {cfg:sum(c['config']==cfg for c in cells) for cfg in sorted({c['config'] for c in cells})})
