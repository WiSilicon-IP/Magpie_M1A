#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Prefix declared HDL design units in an exported tree."""
import argparse
import collections
import json
import os
from pathlib import Path
import re
import subprocess
import sys

TOKEN = re.compile(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|`[a-zA-Z_$][\w$]*|\\[^\s]+|[a-zA-Z_$][\w$]*|::|\S')
ID = re.compile(r'^[a-zA-Z_$][\w$]*$')
HDL = {'.v','.sv','.vh','.svh'}
DECL = {'module','interface','package'}

def tokens(s):
    return [m for m in TOKEN.finditer(s) if not (m.group().startswith(('//','/*','"','`')))]

def declared(ts):
    names = []
    for i,t in enumerate(ts[:-1]):
        if t.group() in DECL:
            j=i+1
            if ts[j].group() in ('automatic','static'): j+=1
            if j < len(ts) and ID.match(ts[j].group()): names.append(ts[j].group())
    return names

def balanced(ts, i):
    if i >= len(ts) or ts[i].group() != '(': return i
    depth=0
    for j in range(i,len(ts)):
        if ts[j].group() == '(': depth+=1
        elif ts[j].group() == ')':
            depth-=1
            if not depth: return j+1
    return len(ts)

def positions(ts, names):
    result=[]
    for i,t in enumerate(ts):
        name=t.group()
        if name not in names: continue
        prev=ts[i-1].group() if i else ''
        nxt=ts[i+1].group() if i+1 < len(ts) else ''
        kind=''
        if prev in DECL or (prev in ('automatic','static') and i>1 and ts[i-2].group() in DECL): kind='declaration'
        elif prev == 'bind': kind='bind'
        elif nxt == '::': kind='package reference'
        elif nxt == '.' and prev == '.' and i > 1 and ts[i-2].group() == '$root': kind='hierarchical root'
        elif nxt == '.':
            # A name followed by a dot is ambiguous with a signal or instance; only
            # hierarchical roots used in bind statements can be identified safely.
            if prev == 'bind': kind='hierarchical bind target'
        elif prev not in ('.','::','`'):
            j=i+1
            if nxt == '#': j=balanced(ts,j+1)
            if j < len(ts) and ID.match(ts[j].group()):
                j+=1
                while j < len(ts) and ts[j].group() == '[':
                    while j < len(ts) and ts[j].group() != ']': j+=1
                    j+=1
                if j < len(ts) and ts[j].group() == '(': kind='instance'
        if kind: result.append((t,kind))
    return result

def replace_hdl(s, mapping):
    ts=tokens(s); edits=positions(ts,set(mapping)); out=[]; last=0
    for t,kind in edits:
        out.extend((s[last:t.start()],mapping[t.group()])); last=t.end()
    out.append(s[last:]); return ''.join(out), edits

def lint(root, prefix):
    exe=os.path.expanduser('~/tools/src/verilator/bin/verilator'); results={}
    for top, fl in [('magpie_soc_top','soc/rtl/magpie_soc.f'),('cpu_m1_top','rtl/filelist.f')]:
        cmd=[exe,'--lint-only','-Wno-fatal','--top-module',(top if prefix and top.startswith(prefix) else prefix+top),'-f',fl]
        try:
            p=subprocess.run(cmd,cwd=str(root),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,universal_newlines=True)
            counts=dict(collections.Counter(re.findall(r'%Warning-([A-Za-z0-9_]+):',p.stdout)))
            results[top]={'command':cmd,'exit':p.returncode,'warnings':counts,'output':p.stdout}
        except OSError as e: results[top]={'command':cmd,'exit':127,'warnings':{},'output':str(e)}
    return results

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--prefix',required=True); ap.add_argument('tree'); ap.add_argument('--map'); ap.add_argument('--check',action='store_true'); a=ap.parse_args()
    if not re.match(r'^[A-Za-z_][A-Za-z0-9_$]*$',a.prefix): ap.error('prefix must be an identifier fragment')
    root=Path(a.tree).resolve(); repo=Path(__file__).resolve().parent.parent
    if root == repo or not root.is_dir() or (root/'.git').exists() or not (root/'EXPORT_INFO.json').is_file(): ap.error('tree must be an exported tree, never the repository')
    files=[p for p in root.rglob('*') if p.is_file() and p.suffix.lower() in HDL]
    allnames=set()
    for f in files: allnames.update(declared(tokens(f.read_text(encoding='utf-8'))))
    mapping={n:a.prefix+n for n in sorted(allnames) if not n.startswith(a.prefix)}
    if len(set(mapping.values()) | (allnames - set(mapping))) != len(allnames): ap.error('prefix would create a design-unit name collision')
    baseline=lint(root, '' if mapping else a.prefix) if a.check else None
    hierarchical = []
    # Units that are never instantiated anywhere are simulation/synthesis tops. A reference such as
    # "tb_magpie_soc.dut.x" (absolute hierarchical path starting at a top) must follow the rename.
    instantiated=set()
    for f in files:
        instantiated.update(t.group() for t,k in positions(tokens(f.read_text(encoding='utf-8')),set(mapping)) if k=='instance')
    tops=set(mapping)-instantiated
    for f in files:
        s=f.read_text(encoding='utf-8'); ts=tokens(s); toproots=[]
        # instance names declared in this file: "core.dbg_pc" where "core" is an instance of some
        # module (and only coincidentally also a module name) is a local hierarchical path, not a
        # reference to the module, so it must not be renamed and is not a failure.
        local_instances=set()
        for t,k in positions(ts,set(allnames)):
            if k!='instance': continue
            j=ts.index(t)+1
            if j < len(ts) and ts[j].group()=='#': j=balanced(ts,j+1)
            if j < len(ts) and ID.match(ts[j].group()): local_instances.add(ts[j].group())
        for i in range(len(ts)-1):
            if ts[i].group() in mapping and ts[i+1].group() == '.':
                prev=ts[i-1].group() if i else ''
                if prev != '.' and ts[i].group() in local_instances and ts[i].group() not in tops:
                    hierarchical.append({'file':str(f.relative_to(root)), 'line':s.count('\n',0,ts[i].start())+1, 'name':ts[i].group(), 'rooted':True, 'note':'local instance name, not renamed'})
                    continue
                rooted=(i>1 and prev=='.' and ts[i-2].group()=='$root') or (prev != '.' and ts[i].group() in tops)
                if prev != '.' and ts[i].group() in tops: toproots.append(ts[i])
                hierarchical.append({'file':str(f.relative_to(root)), 'line':s.count('\n',0,ts[i].start())+1, 'name':ts[i].group(), 'rooted':rooted})
        out,edits=replace_hdl(s,mapping)
        if toproots:   # replace_hdl did not touch these tokens; rename them on the original offsets
            spans=sorted([(t.start(),t.end(),mapping[t.group()]) for t in toproots]+[(t.start(),t.end(),mapping[t.group()]) for t,k in edits])
            buf=[]; last=0
            for a_,b_,new in spans: buf.extend((s[last:a_],new)); last=b_
            buf.append(s[last:]); out=''.join(buf)
        if out != s: f.write_text(out,encoding='utf-8')
    for f in root.rglob('ip.json'):
        data=json.loads(f.read_text(encoding='utf-8'))
        def walk(obj, active=False):
            if isinstance(obj, dict): return {k:walk(v, active or k in ('top_module','top_modules')) for k,v in obj.items()}
            if isinstance(obj,list): return [walk(v,active) for v in obj]
            return mapping.get(obj,obj) if active and isinstance(obj,str) else obj
        new=walk(data)
        if new != data: f.write_text(json.dumps(new,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    for f in root.rglob('*.xml'):
        s=f.read_text(encoding='utf-8')
        def xml(m): return m.group(1)+mapping.get(m.group(2),m.group(2))+m.group(3)
        s2=re.sub(r'(<(?:\w+:)?moduleName\s*>\s*)([\w$]+)(\s*</)',xml,s)
        s2=re.sub(r'(<(?:\w+:)?view\b[^>]*>[\s\S]*?</(?:\w+:)?view>)',lambda m:re.sub(r'(<(?:\w+:)?name\s*>\s*)([\w$]+)(\s*</)',xml,m.group()),s2)
        if s2 != s: f.write_text(s2,encoding='utf-8')
    script_ext={'.tcl','.sh','.mk','.py'}
    for f in root.rglob('*'):
        if not f.is_file() or (f.suffix not in script_ext and f.name not in ('Makefile','makefile')): continue
        try: s=f.read_text(encoding='utf-8')
        except UnicodeError: continue
        pat=r'(?m)((?:\bset\s+(?:top|TOP|top_name|TOP_NAME)\s+|\b(?:elaborate|current_design)\s+|--?top(?:-module)?[=\s]+|\bTOP\s*[:?+]?=\s*)["\x27{]?)([A-Za-z_$][\w$]*)'
        out=re.sub(pat,lambda m:m.group(1)+mapping.get(m.group(2),m.group(2)),s)
        if out != s: f.write_text(out,encoding='utf-8')
    result={'prefix':a.prefix,'renames':mapping,'hierarchical_references':hierarchical}
    failure=any(not h['rooted'] for h in hierarchical)
    if a.check:
        after=lint(root,a.prefix); result['lint_before']=baseline; result['lint_after']=after
        unprefixed=[]; stale=[]
        for f in files:
            ts=tokens(f.read_text(encoding='utf-8'))
            unprefixed.extend(str(f.relative_to(root))+':'+n for n in declared(ts) if not n.startswith(a.prefix))
            # old (unprefixed) names: this run's renames plus, on a re-run, the prefixed units' bare names
            old=set(mapping)|{n[len(a.prefix):] for n in allnames if n.startswith(a.prefix)}
            old-=allnames   # a bare name that is itself still a declared unit is not stale
            stale.extend(str(f.relative_to(root))+':'+t.group() for t,k in positions(ts,old) if k=='instance')
        result['unprefixed_declarations']=unprefixed; result['stale_instances']=stale
        failure=failure or bool(unprefixed or stale)
        notes=result.setdefault('lint_notes',[])
        def errors(out, strip=''):
            ls=[l for l in out.splitlines() if l.startswith('%Error')]
            return [l.replace(strip,'') if strip else l for l in ls]
        for top in after:
            b,c=baseline[top],after[top]
            if b['exit'] != c['exit'] or b['warnings'] != c['warnings']:
                failure=True
            elif b['exit']:
                # The RTL already fails Verilator before renaming (e.g. a tool limitation). The rename is
                # still verified if it changes nothing: identical errors once the prefix is removed.
                if errors(b['output']) != errors(c['output'], a.prefix):
                    failure=True
                else:
                    notes.append('%s: Verilator fails identically before and after renaming: %s' % (top, (errors(b['output']) or ['?'])[0]))
        for n in notes: print('NOTE', n)
        result['check_passed']=not failure
    dest=Path(a.map) if a.map else root/'uniquify-map.json'; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print('Renamed {} declarations; map: {}; {}'.format(len(mapping),dest,'FAIL' if failure else 'OK'))
    return int(failure)
if __name__=='__main__': sys.exit(main())
