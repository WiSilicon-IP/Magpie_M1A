#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-WiSilicon-Proprietary
# Copyright (c) 2026 WiSilicon. All rights reserved.
# Magpie_M1A — see LICENSE for terms.
"""Export a manifest-selected release from a revision or the worktree."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import scrub_release as scrub

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rev', default='HEAD'); ap.add_argument('--out', default='build/release'); ap.add_argument('--version'); ap.add_argument('--worktree', action='store_true'); ap.add_argument('--stamp', action='store_true')
    ap.add_argument('--force', action='store_true', help='replace an existing output tree')
    ap.add_argument('--prefix', help='prefix HDL design unit names in the exported tree')
    ap.add_argument('--draft', action='store_true', help='skip the Formality/SpyGlass/SBY sign-off gate (output marked RELEASE-DRAFT, not deliverable)')
    ap.add_argument('--upload-layout', help='apply this layout file (e.g. release/upload_layout.json) with tools/restructure.py')
    a = ap.parse_args()
    root = scrub.ROOT
    rev = scrub.git('rev-parse', '--verify', a.rev + '^{commit}').decode().strip()
    # A committed export uses the manifest committed at that revision; fall back to the worktree copy
    # only when the revision predates release/manifest.json (and say so in EXPORT_INFO.json).
    manifest_source = 'worktree:release/manifest.json'
    manifest = scrub.load_manifest()
    if not a.worktree:
        try:
            manifest = json.loads(scrub.git('show', rev + ':release/manifest.json').decode('utf-8'))
            manifest_source = rev[:12] + ':release/manifest.json'
        except subprocess.CalledProcessError:
            pass
    if a.worktree:
        paths = scrub.git('ls-files', '--cached', '--others', '--exclude-standard', '-z').decode().split('\0')[:-1]
        paths = [p for p in paths if (root / p).is_file() or (root / p).is_symlink()]
        selected, _ = scrub.selection(paths, manifest)
        for p in selected:
            if (root / p).is_symlink(): raise ValueError('selected symlink is not supported: ' + p)
        get = lambda p: (root / p).read_bytes()
    else:
        paths = scrub.files_at_rev(rev)
        tree = scrub.git('ls-tree', '-r', '-z', '--full-tree', rev).split(b'\0')
        symlinks = {entry.split(b'\t', 1)[1].decode('utf-8') for entry in tree if entry.startswith(b'120000 ') and b'\t' in entry}
        selected, _ = scrub.selection(paths, manifest)
        if symlinks.intersection(selected): raise ValueError('selected symlink is not supported: ' + sorted(symlinks.intersection(selected))[0])
        get = lambda p: scrub.rev_data(rev, p)
    paths, excluded = scrub.selection(set(paths), manifest)
    version = a.version or json.loads(get('ip.json').decode())['version']
    if not version or not all(c.isalnum() or c in '._-' for c in version) or version in ('.', '..'): ap.error('invalid version')
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    target = out / ('Magpie_M1A-v' + version + ('-dryrun' if a.worktree else ''))
    if target.exists() or target.is_symlink():
        if not a.force: ap.error('output already exists (use --force): ' + str(target))
        shutil.rmtree(target)
    temp = Path(tempfile.mkdtemp(prefix='.release-', dir=str(out)))
    try:
        hashes = []
        for path in paths:
            data = get(path); dest = temp / path; dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(data)
            hashes.append(hashlib.sha256(data).hexdigest() + '  ' + path)
        info = {'source_rev': rev, 'source_mode': 'worktree' if a.worktree else 'committed', 'manifest_source': manifest_source, 'file_count': len(paths), 'excluded_by_rule': excluded}
        if a.stamp: info['date_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        (temp / 'EXPORT_INFO.json').write_text(json.dumps(info, indent=2, sort_keys=True)+'\n')
        if a.worktree: (temp / 'RELEASE-DRYRUN').write_text('Uncommitted worktree export; not a release.\n')
        if a.prefix:
            map_path = temp / 'uniquify-map.json'
            rc = subprocess.call([sys.executable, str(root / 'tools/uniquify.py'), '--prefix', a.prefix, str(temp), '--map', str(map_path)])
            if rc: return rc
            info['prefix'] = a.prefix
            info['rename_map'] = 'uniquify-map.json'
            (temp / 'EXPORT_INFO.json').write_text(json.dumps(info, indent=2, sort_keys=True)+'\n')
        report_dir = temp / 'docs/release'
        report_dir.mkdir(parents=True, exist_ok=True)
        waiver_rc = subprocess.call([sys.executable, str(root / 'tools/check_waivers.py'), str(temp), '--html', str(report_dir / 'waivers.html')])
        # delivery layout gate: a missing item fails unless listed in release/layout.json accepted_gaps
        layout_rc = subprocess.call([sys.executable, str(root / 'tools/check_layout.py'), str(temp), '--html', str(report_dir / 'layout.html')])
        # customer open-source flow: delivered tops must pass Verilator --lint-only and --cc (gate)
        verilator_rc = subprocess.call([sys.executable, str(root / 'tools/check_verilator.py'), str(temp), '--html', str(report_dir / 'verilator.html')])
        # simplified customer / GitHub layout (release/upload_layout.json): applied after the checks that
        # are defined on the repository layout; every later gate runs on the restructured tree
        restructure_rc = 0
        if a.upload_layout:
            restructure_rc = subprocess.call([sys.executable, '-B', str(root / 'tools/restructure.py'), str(temp), '--layout', str(Path(a.upload_layout).resolve())])
            info['layout'] = 'upload (' + a.upload_layout + ')'
            (temp / 'EXPORT_INFO.json').write_text(json.dumps(info, indent=2, sort_keys=True)+'\n')
            report_dir = temp / 'docs/release'
            report_dir.mkdir(parents=True, exist_ok=True)
        # committed IP-XACT must match what config/magpie_soc.json (+ ip.json version) generates now
        ipxact_rc = 0
        if not a.prefix and (temp / 'tools/gen_ipxact.py').is_file() and (temp / 'ipxact').is_dir():
            with tempfile.TemporaryDirectory() as gen:
                rc = subprocess.call([sys.executable, '-B', 'tools/gen_ipxact.py', '--out', gen], cwd=str(temp), stdout=subprocess.DEVNULL,
                                     env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))   # no __pycache__ in the package
                stale = sorted(p.name for p in Path(gen).iterdir() if not (temp / 'ipxact' / p.name).is_file()
                               or (temp / 'ipxact' / p.name).read_bytes() != p.read_bytes())
                if rc or stale:
                    ipxact_rc = 1
                    print('IPXACT STALE: regenerate with python3 tools/gen_ipxact.py and commit: ' + ', '.join(stale or ['generator failed']))
                else:
                    print('IP-XACT: committed ipxact/ matches the config')
        # single configuration file must still describe the RTL / BSP / filelists (tools/gen_config.py --check)
        config_rc = 0
        if (temp / 'tools/gen_config.py').is_file() and (temp / 'config/magpie_soc.json').is_file():
            with tempfile.TemporaryDirectory() as gen:
                config_rc = subprocess.call([sys.executable, '-B', 'tools/gen_config.py', '--check', '--out', gen], cwd=str(temp),
                                            stdout=subprocess.DEVNULL, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
            print('CONFIG: config/magpie_soc.json matches the RTL, BSP and filelists' if config_rc == 0 else
                  'CONFIG STALE: config/magpie_soc.json no longer matches the RTL/BSP/filelists (python3 tools/gen_config.py --check)')
        hashes = [hashlib.sha256(p.read_bytes()).hexdigest() + '  ' + p.relative_to(temp).as_posix() for p in temp.rglob('*') if p.is_file() and p.name != 'MANIFEST.sha256']
        hashes.sort(key=lambda x: x.split('  ', 1)[1])
        (temp / 'MANIFEST.sha256').write_text('\n'.join(hashes)+'\n')
        temp.rename(target)
    finally:
        if temp.exists(): shutil.rmtree(temp)
    print('Exported {} files to {}'.format(len(paths), target), flush=True)
    scrub_rc = subprocess.call([sys.executable, str(root / 'tools/scrub_release.py'), str(target)])
    # the shipped leak checker, run the way a customer would: inside the package (walks files, no git)
    leak_rc = subprocess.call(['bash', 'tools/check_ip_leak.sh', '--release'], cwd=str(target)) if (target / 'tools/check_ip_leak.sh').is_file() else 0
    # Delivery sign-off (Hans 2026-11-26): Formality + SpyGlass + SBY must each have a PASS
    # recorded for exactly this RTL (release/signoff.json at the exported rev).
    signoff_rc = 0
    if a.draft:
        (target / 'RELEASE-DRAFT').write_text('Sign-off gate skipped (--draft): not a deliverable release.\n')
        print('SIGNOFF SKIPPED (--draft): output marked RELEASE-DRAFT')
    else:
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as sj:
            sj.write(scrub.git('show', rev + ':release/signoff.json').decode('utf-8') if not a.worktree
                     else (root / 'release/signoff.json').read_text(encoding='utf-8'))
        try:
            signoff_rc = subprocess.call([sys.executable, '-B', str(root / 'tools/check_signoff.py'), str(target)],
                                         env=dict(os.environ, SIGNOFF_JSON=sj.name))
        finally:
            os.unlink(sj.name)
    return int(bool(waiver_rc or scrub_rc or verilator_rc or ipxact_rc or signoff_rc or layout_rc or leak_rc or restructure_rc or config_rc))
if __name__ == '__main__': sys.exit(main())
