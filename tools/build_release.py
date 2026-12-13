#!/usr/bin/env python3
"""Build and smoke-test native Windows/Linux distribution archives."""
from pathlib import Path
import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import patcher


def run(args):
    result=subprocess.run([str(x) for x in args],cwd=ROOT,check=True,timeout=240)
    return result


def runtime_licenses():
    dest=ROOT/'build/runtime-licenses'; dest.mkdir(parents=True,exist_ok=True)
    for path in (ROOT/'licenses').iterdir():
        if path.is_file(): shutil.copy2(path,dest/path.name)
    python_notice=next((path for path in [Path(sys.base_prefix)/'LICENSE.txt',Path(sys.base_prefix)/'LICENSE'] if path.is_file()),ROOT/'licenses/Python-LICENSE-fallback.txt')
    shutil.copy2(python_notice,dest/'Python-LICENSE.txt')
    distribution=importlib.metadata.distribution('pyinstaller')
    copying=next(distribution.locate_file(path) for path in distribution.files if str(path).endswith('COPYING.txt'))
    shutil.copy2(copying,dest/'PyInstaller-COPYING.txt')
    shutil.copy2(ROOT/'THIRD_PARTY_NOTICES.md',dest/'THIRD_PARTY_NOTICES.md')
    return dest


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--skip-build',action='store_true'); args=parser.parse_args()
    suffix='.exe' if sys.platform=='win32' else ''
    target='windows-x86_64' if sys.platform=='win32' else 'linux-x86_64'
    if platform.machine().lower() not in ('amd64','x86_64'):
        raise SystemExit('This recipe publishes x86_64 artifacts only.')
    runtime=runtime_licenses()
    if not args.skip_build:
        run([sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--clean','--name','kremiere','patcher.py'])
        command=[sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--clean','--name','kremiere-launcher']
        if sys.platform=='win32': command.append('--windowed')
        command += ['--hidden-import','native_qml_patch']
        for name in ['SourceSans3-Regular.ttf.b64','LICENSE.md','PROVENANCE.json']:
            command += ['--add-data',str(ROOT/'assets/fonts'/name)+os.pathsep+'assets/fonts']
        for name in ['LICENSE','PROVENANCE.json']:
            command += ['--add-data',str(ROOT/'assets/icons'/name)+os.pathsep+'assets/icons']
        for svg in sorted((ROOT/'assets/icons').glob('*.svg')):
            command += ['--add-data',str(svg)+os.pathsep+'assets/icons']
        for name in ['kremiere.dll','PROVENANCE.json']:
            candidate=ROOT/'assets/native'/name
            if candidate.is_file(): command += ['--add-data',str(candidate)+os.pathsep+'assets/native']
        command += ['--add-data',str(runtime)+os.pathsep+'runtime-licenses']
        run(command+['launcher.py'])
    with tempfile.TemporaryDirectory(prefix='kremiere-release-smoke-') as name:
        temp=Path(name)
        launcher=ROOT/'dist'/('kremiere-launcher'+suffix)
        for flag, key in [('--status','patcher_version'),('--verify-ui','gui_initialized'),('--verify-workflows','workflow_hub_initialized')]:
            report=temp/(flag[2:]+'.json'); run([launcher,flag,'--output',report])
            data=json.loads(report.read_text(encoding='utf-8')); assert data[key]
            assert data['patcher_version']==patcher.PATCHER_VERSION
            if flag=='--verify-workflows':
                assert data['workflow_recipes']==8
                assert data['svg_title_exported'] is True
            if flag=='--verify-ui':
                assert data['native_palette']=='Kremiere Dark'
                assert data['native_palette_groups']>=9
            if flag=='--verify-ui' and sys.platform=='win32': assert data['font_family']=='Source Sans 3'
            if flag=='--verify-ui':
                assert {'Python-LICENSE.txt','PyInstaller-COPYING.txt','Tcl-license.terms','Tk-license.terms'}.issubset(data['runtime_licenses'])
        cfg=temp/'data'; cfg.mkdir(); gui=temp/'gui'; gui.mkdir()
        rc=cfg/'kdenliverc'; original=b'[Shortcuts]\nselect_tool=X\n'; rc.write_bytes(original)
        cli=ROOT/'dist'/('kremiere'+suffix)
        base=[cli,'--config-dir',cfg,'--kxmlgui-dir',gui]
        run(base+['apply','--screen-size','1366x768']); run(base+['verify']); run(base+['rollback'])
        assert rc.read_bytes()==original
        if sys.platform.startswith('linux'):
            env=dict(os.environ,XDG_DATA_HOME=str(temp/'desktop-data'))
            subprocess.run([str(launcher),'--install-desktop'],cwd=ROOT,env=env,check=True,timeout=60)
            assert (temp/'desktop-data/applications/kremiere.desktop').is_file()
    output=ROOT/'release'; output.mkdir(exist_ok=True)
    name=f'Kremiere-{patcher.PATCHER_VERSION}-{target}'
    stage=ROOT/'build'/name; stage.mkdir(parents=True,exist_ok=True)
    for binary in ['kremiere','kremiere-launcher']:
        path=stage/(binary+suffix); shutil.copy2(ROOT/'dist'/(binary+suffix),path); path.chmod(0o755)
    for file in ['README.md','LICENSE','NOTICE.md','THIRD_PARTY_NOTICES.md']:
        shutil.copy2(ROOT/file,stage/file)
    docs=stage/'docs'; docs.mkdir(exist_ok=True)
    for file in (ROOT/'docs').glob('*.md'): shutil.copy2(file,docs/file.name)
    shutil.copy2(ROOT/'assets/fonts/LICENSE.md',stage/'SourceSans3-LICENSE.md')
    shutil.copytree(runtime,stage/'licenses',dirs_exist_ok=True)
    (stage/'BUILD_INFO.json').write_text(json.dumps({'version':patcher.PATCHER_VERSION,'platform':target,'python':platform.python_version(),'source_commit':os.environ.get('GITHUB_SHA','local')},indent=2)+'\n',encoding='utf-8')
    artifacts=[]
    if suffix:
        archive=output/(name+'.zip')
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            for path in stage.rglob('*'):
                if path.is_file(): z.write(path,name+'/'+path.relative_to(stage).as_posix())
        with zipfile.ZipFile(archive) as z: assert z.testzip() is None
        direct=output/f'Kremiere-Launcher-{patcher.PATCHER_VERSION}-windows-x86_64.exe'
        shutil.copy2(stage/'kremiere-launcher.exe',direct); artifacts.append(direct)
    else:
        archive=output/(name+'.tar.gz')
        with tarfile.open(archive,'w:gz') as tar: tar.add(stage,arcname=name)
    artifacts.append(archive)
    checksums=output/('SHA256SUMS-'+target+'.txt')
    checksums.write_text(''.join(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n' for path in artifacts),encoding='utf-8')
    for path in artifacts: print('PACKAGED',path)


if __name__=='__main__': main()
