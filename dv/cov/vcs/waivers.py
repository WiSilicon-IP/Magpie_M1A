#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Translate approved, bit-bounded toggle waivers to URG instance exclusions."""
import json,re,pathlib,collections
R=pathlib.Path(__file__).resolve().parents[3]; W=R/'flow/sim/work/m1-coverage-03'; out=R/'dv/cov/vcs/approved_toggle.el'
waivers=[x for f in (R/'dv/cov/waivers').glob('P*.json') for x in json.loads(f.read_text())['waivers'] if x.get('approved') is True and x.get('metric')=='toggle']
text=(W/'fullexclude.tgl').read_text(); sections=re.split(r'(?=// CHECKSUM: )',text); result=[]; counts=collections.Counter()
for section in sections[1:]:
 mod=re.search(r'ModuleName: (\w+)',section); inst=re.search(r'^// INSTANCE: (.+)$',section,re.M); checksum=re.search(r'^// CHECKSUM: (.+)$',section,re.M)
 if not(mod and inst and checksum): continue
 name=inst.group(1)
 if not re.match(r'tb_(?:random_lockstep|spike_lockstep|archtest)\.dut(?:\.|$)',name): continue
 matches=[]
 for sig,typ,decl in re.findall(r'^// Toggle (\S+) "(\w+) ([^"]+)"$',section,re.M):
  width=re.search(r'\[(\d+):(\d+)\]$',decl); bits=(int(width.group(2)),int(width.group(1))) if width else (0,0)
  for waiver in waivers:
   if waiver.get('module')!=mod.group(1)+'.v' or 'signal_re' not in waiver or 'bit_lo' not in waiver: continue
   if not re.search(waiver['signal_re'],sig+'[' if width else sig): continue
   lo=max(bits[0],waiver['bit_lo']); hi=min(bits[1],waiver.get('bit_hi',bits[1]))
   if lo>hi: continue
   sel=f' [{hi}:{lo}]' if width and hi!=lo else (f' [{lo}]' if width else '')
   matches.append(f'Toggle {sig}{sel} "{typ} {decl}"'); counts[waiver['waiver_id']]+=1
 if matches: result += [f'CHECKSUM: {checksum.group(1)}',f'ANNOTATION: "ModuleName: {mod.group(1)}"',f'INSTANCE: {name}',*sorted(set(matches)),'']
out.write_text('\n'.join(result)+'\n'); (R/'dv/cov/vcs/waiver_translation.json').write_text(json.dumps({'applied_candidates':dict(counts),'not_translated':[w['waiver_id'] for w in waivers if not counts[w['waiver_id']]],'scope':'core instances only; unit instances remain unwaived'},indent=2)+'\n')
