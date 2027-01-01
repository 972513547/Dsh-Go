from pathlib import Path
import sys, subprocess, zipfile, xml.etree.ElementTree as ET

apk = Path(sys.argv[1])
with zipfile.ZipFile(apk) as z:
    assert z.testzip() is None
    for lib in ('app', 'flutter', 'concord', 'core_jni', 'mpv'):
        assert z.getinfo(f'lib/arm64-v8a/lib{lib}.so').file_size, lib
    assert 'assets/flutter_assets/AssetManifest.bin' in z.namelist()
    assert not any(p.endswith('.apk') for p in z.namelist())
root = ET.fromstring(subprocess.check_output(['apkanalyzer', 'manifest', 'print', apk]))
a = '{http://schemas.android.com/apk/res/android}'
app = root.find('application')
assert app.get(a+'name') == 'dev.piko.PikoApplication'
activities = {x.get(a+'name') for x in app.findall('activity')}
assert {'dev.piko.MainActivity', 'com.follow.clash.MainActivity'} <= activities
vpn = [s for s in app.findall('service') if s.get(a+'permission') == 'android.permission.BIND_VPN_SERVICE']
assert len(vpn) == 1 and vpn[0].get(a+'name').endswith('.VpnService')
assert len([x for x in root.iter('category') if x.get(a+'name') == 'android.intent.category.LAUNCHER']) == 1
print('APK contents and manifest OK')
