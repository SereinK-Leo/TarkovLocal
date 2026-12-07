import json
import subprocess
import sys
import unittest
import zipfile
from unittest.mock import patch
from pathlib import Path
from package import ROOT,STAGING,TOP,validate,source_files

class ReleaseTests(unittest.TestCase):
    def test_clean_root_and_only_two_user_documents(self):
        validate(STAGING);self.assertEqual({p.name for p in STAGING.iterdir()},TOP)
        self.assertEqual({p.name for p in STAGING.glob('*.html')},{'使用说明.html','更新日志.html'})
    def test_source_leak_fails_closed(self):
        leak=STAGING/'_internal'/'test_accidental.py'
        try:
            leak.write_text('test',encoding='utf8')
            with self.assertRaises(ValueError):validate(STAGING)
        finally:leak.unlink()
    def test_unreviewed_report_fails_closed(self):
        leak=STAGING/'_internal'/'验证结果.json'
        try:
            leak.write_text('{}',encoding='utf8')
            with self.assertRaises(ValueError):validate(STAGING)
        finally:leak.unlink()
    def test_resources_and_manifest_are_exact(self):
        manifest=json.loads((STAGING/'_internal'/'release-manifest.json').read_text(encoding='utf8'))
        actual={p.relative_to(STAGING).as_posix() for p in STAGING.rglob('*') if p.is_file()}-{'_internal/release-manifest.json'}
        self.assertEqual(actual,set(manifest['files']))
        internal=STAGING/'_internal'
        self.assertFalse((internal/'maps').exists())
        for name in ('maps.json','points.json','points-pve.json','points-pvp.json',
                     'tasks-catalog.json','task-map-catalog.json','builtin-task-objectives.json'):
            self.assertFalse((internal/name).exists(),name)
    def test_offline_docs_have_navigation_and_public_version(self):
        for p in STAGING.glob('*.html'):
            text=p.read_text(encoding='utf8');self.assertIn('charset="utf-8"',text);self.assertIn('<nav>',text);self.assertNotIn('<script',text)
            self.assertEqual(text.count('<h1 '),1)
        history=(STAGING/'更新日志.html').read_text(encoding='utf8')
        version=json.loads((ROOT/'release'/'version.json').read_text(encoding='utf8'))['version']
        self.assertIn(version,history)
    def test_help_opens_the_same_manual(self):
        sys.path[:0]=[str(ROOT/path) for path in ('prototypes/qt-map','outputs/TarkovLocal','standards/map-data/v0.1')]
        from live_bridge import Bridge
        with patch('PySide6.QtGui.QDesktopServices.openUrl') as opener:
            Bridge.openDocument(object(),'使用说明')
            self.assertEqual(Path(opener.call_args[0][0].toLocalFile()).resolve(),(STAGING/'使用说明.html').resolve())
    def test_corresponding_source_matches_the_allowlist(self):
        version=json.loads((ROOT/'release'/'version.json').read_text(encoding='utf8'))['version']
        path=STAGING/'licenses'/f'TarkovLocal-{version}-对应源代码.zip'
        entries=dict(source_files())
        if (ROOT/'.git').exists():
            tracked=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode('utf8').split('\0')
            self.assertEqual(set(entries),set(tracked)-{''})
        with zipfile.ZipFile(path) as archive:
            files={'TarkovLocal-source/'+name:source for name,source in entries.items()}
            self.assertEqual(set(archive.namelist()),set(files))
            for name,source in files.items():
                self.assertEqual(archive.read(name),source.read_bytes(),name)

if __name__=='__main__':unittest.main(verbosity=2)
