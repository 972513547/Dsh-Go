"""Prepare disposable FlClash and Piko checkouts before Flutter compilation."""
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
import shutil
import argparse

android = Path('fl/android')
src = android / 'app/src/main'
kt = src / 'kotlin/com/follow/clash'
piko = Path('piko/app/src/main')
changes = {}


def patch(path, old, new):
    text = changes.get(path, path.read_text(encoding='utf8'))
    if text.count(old) != 1:
        raise ValueError(f'{path}: expected exactly one {old!r}; use clean sources')
    changes[path] = text.replace(old, new)


def isolate():
    home = Path('fl/lib/pages/home.dart')
    patch(home, "import 'package:flutter/foundation.dart';", """import 'package:fl_clash/host/generated/host_api.dart' show TakeoverOn;
import 'package:fl_clash/common/web_page.dart' show openWebPage;
import 'package:fl_clash/pages/vpn_panel.dart';
import 'package:flutter/foundation.dart';""")
    patch(home, '    return HomeBackScopeContainer(', '''    final content = HomeBackScopeContainer(''')
    patch(home, '\n  }\n}\n\nbool _usesRootNavigator', '''
    if (!system.isAndroid) return content;
    final chinese = Localizations.localeOf(context).languageCode == 'zh';
    return ColoredBox(
      color: SurfaceLevel.page.colorOf(context.colorScheme),
      child: SafeArea(
        bottom: false,
        left: false,
        right: false,
        child: Column(
          children: [
            SafeArea(
              top: false, bottom: false,
              child: Consumer(builder: (context, ref, _) {
                final run = ref.watch(runStateProvider);
                final active = run.running && run.tun is TakeoverOn && !run.suspended;
                final total = ref.watch(totalTrafficProvider);
                final onlyProxy = ref.watch(appSettingProvider.select((s) => s.onlyStatisticsProxy));
                return PikoVpnPanel(
                  zh: chinese, active: active, pending: run.pendingRun,
                  suspended: run.suspended, proxyOnly: onlyProxy,
                  duration: getTimeText(ref.watch(runTimeProvider)),
                  up: total.up, down: total.down,
                  back: () => ref.read(systemActionProvider.notifier).handleClose(false),
                  checkIp: () async { await openWebPage(Uri.parse('https://ip.skk.moe/')); },
                );
              }),
            ),
            Expanded(child: content),
          ],
        ),
      ),
    );
  }
}

bool _usesRootNavigator''')
    patch(home, 'await ref.read(systemActionProvider.notifier).handleClose();',
          'await ref.read(systemActionProvider.notifier).handleClose(!system.isAndroid);')
    device = Path('fl/plugins/system/android/src/main/kotlin/com/follow/clash/system/Device.kt')
    patch(device, '        currentActivity()?.moveTaskToBack(true)', '''        val activity = currentActivity() ?: return
        if (activity.isTaskRoot) {
            val launch = activity.packageManager.getLaunchIntentForPackage(activity.packageName) ?: return
            activity.startActivity(launch)
        }
        activity.finish()''')
    # FilesProvider and clearAppData must never see Piko's files or cache.
    path = Path('fl/lib/common/path.dart')
    patch(path, 'class AppPath {', '''Future<Directory> _hostDirectory(Future<Directory> Function() resolve) async {
  final base = await resolve();
  if (!Platform.isAndroid) return base;
  return Directory(join(base.path, 'flclash')).create(recursive: true);
}

class AppPath {''')
    for getter in ('getApplicationSupportDirectory', 'getApplicationCacheDirectory', 'getTemporaryDirectory'):
        patch(path, f'      {getter};', f'      () => _hostDirectory({getter});')
    host = kt / 'HostLink.kt'
    for directory in ('filesDir', 'cacheDir'):
        patch(host, f'application.{directory}.path',
              f'File(application.{directory}, "flclash").apply {{ mkdirs() }}.path')
    patch(host, '"mitm/ca.crt"', '"flclash/mitm/ca.crt"')
    patch(kt / 'Ext.kt', '"service.json"', '"flclash/service.json"')
    provider = android / 'service/src/main/java/com/follow/clash/service/FilesProvider.kt'
    patch(provider, 'context?.filesDir?.canonicalFile',
          'context?.filesDir?.resolve("flclash")?.apply { mkdirs() }?.canonicalFile')


def library():
    if '_hostDirectory' not in Path('fl/lib/common/path.dart').read_text():
        raise ValueError('Run host.py before compiling Flutter')
    patch(kt / 'FlClashApplication.kt', 'class FlClashApplication :', 'open class FlClashApplication :')
    patch(piko / 'kotlin/dev/piko/PikoApplication.kt', 'class PikoApplication : Application(),',
          'class PikoApplication : com.follow.clash.FlClashApplication(),')
    ns = 'http://schemas.android.com/apk/res/android'
    ET.register_namespace('android', ns)
    ET.register_namespace('tools', 'http://schemas.android.com/tools')
    name = '{' + ns + '}name'
    manifest = src / 'AndroidManifest.xml'
    tree = ET.parse(manifest)
    app = tree.find('application')
    app.attrib.clear()
    for node in app:
        if node.get(name, '').startswith('.'):
            node.set(name, 'com.follow.clash' + node.get(name))
    activity = app.find(f"activity[@{name}='com.follow.clash.MainActivity']")
    activity.set('{' + ns + '}label', '@string/flclash_app_name')
    activity.set('{' + ns + '}icon', '@mipmap/flclash_ic_launcher')
    for rule in activity.findall('intent-filter'):
        if any(a.get(name) == 'android.intent.action.MAIN' for a in rule.findall('action')):
            activity.remove(rule)
    ET.indent(tree)
    xml = ET.tostring(tree.getroot(), encoding='unicode')
    if 'LAUNCHER' in xml or 'flutterEmbedding' not in xml:
        raise ValueError('Unexpected Flutter manifest')
    changes[manifest] = xml.replace('@string/app_name', '@string/flclash_app_name') + '\n'
    changes[src.parent / 'debug/AndroidManifest.xml'] = '<manifest />\n'
    patch(android / 'common/src/main/res/values/strings.xml', 'name="app_name"', 'name="flclash_app_name"')
    for file in ('VpnService.kt', 'FilesProvider.kt'):
        patch(android / 'service/src/main/java/com/follow/clash/service' / file,
              'CommonR.string.app_name', 'CommonR.string.flclash_app_name')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--library', action='store_true')
    args = parser.parse_args()
    (library if args.library else isolate)()
    backup = Path('.host-originals') / ('library' if args.library else 'flutter')
    moves = {}
    if args.library:
        for file in (src / 'res').glob('mipmap*/ic_launcher*'):
            moves[file] = file.with_name('flclash_' + file.name)
        if not moves or any(p.exists() for p in moves.values()):
            raise ValueError('Expected original launcher resources')
    for path in [*changes, *moves]:
        original = backup / path
        original.parent.mkdir(parents=True, exist_ok=True)
        if not original.exists():
            shutil.copy2(path, original)
    for path, text in changes.items():
        if path.suffix == '.xml':
            ET.fromstring(text)
        with NamedTemporaryFile('w', dir=path.parent, encoding='utf8', delete=False) as output:
            output.write(text)
        shutil.copymode(path, output.name)
        Path(output.name).replace(path)
    for path, target in moves.items():
        path.rename(target)
    print(f'Host: patched {len(changes)}, renamed {len(moves)}; originals in {backup.resolve()}')
