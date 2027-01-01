import tempfile
import unittest
import zipfile
from pathlib import Path

from gradle_merge import import_apk, import_plugins


class MergeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.apk = self.root / 'input.apk'
        self.main = self.root / 'main'
        java = self.main / 'java/io/flutter/plugins/GeneratedPluginRegistrant.java'
        java.parent.mkdir(parents=True)
        java.touch()

    def fixture(self, skip=None):
        with zipfile.ZipFile(self.apk, 'w') as z:
            for lib in ('flutter', 'bridge', 'app', 'core_jni', 'concord'):
                if lib != skip:
                    z.writestr(f'lib/arm64-v8a/lib{lib}.so', b'fixture')
            z.writestr('assets/flutter_assets/AssetManifest.bin', b'test')
            z.writestr('assets/flutter_assets/../../../outside', b'test')
            z.writestr('lib/x86/libother.so', b'test')
            z.writestr('classes.dex', b'test')

    def test_selected_payload(self):
        self.fixture()
        import_apk(self.main, self.apk)
        self.assertEqual(len(list(self.main.rglob('*.so'))), 5)
        self.assertFalse((self.root / 'outside').exists())
        self.assertFalse((self.main / 'classes.dex').exists())
        self.assertEqual((self.main / 'assets/flutter_assets/AssetManifest.bin').read_bytes(), b'test')

    def test_missing_core(self):
        self.fixture(skip='concord')
        with self.assertRaises(KeyError):
            import_apk(self.main, self.apk)

    def test_plugin_repo(self):
        aar = self.root / 'sample.aar'
        aar.write_bytes(b'fixture')
        deps = import_plugins(self.main, {'aars': {'sample': str(aar)}, 'deps': [
            'io.flutter:flutter_embedding_release:1', 'io.flutter:arm64_v8a_release:1']})
        self.assertIn('local.flplugin:sample:1', deps)
        self.assertNotIn('arm64_v8a_release', deps)
        self.assertEqual((self.main / 'repo/local/flplugin/sample/1/sample-1.aar').read_bytes(), b'fixture')
