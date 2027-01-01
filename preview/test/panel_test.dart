import 'dart:io';
import 'package:flutter/cupertino.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:panel_preview/vpn_panel.dart';

void main() {
  testWidgets('session values, off state and controls', (tester) async {
    final font = File('font.otf').readAsBytesSync();
    for (final name in ['.SF Pro Text', '.SF Pro Display', 'Preview']) {
      await (FontLoader(name)..addFont(Future.value(ByteData.sublistView(font)))).load();
    }
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = const Size(800, 1200);
    var back = false, checked = false;
    Widget panel(bool on) => PikoVpnPanel(zh: true, active: on,
      pending: null, suspended: false, proxyOnly: false, duration: '01:23:46',
      up: 12 * 1048576, down: 384 * 1048576,
      back: () => back = true, checkIp: () => checked = true);
    const key = ValueKey('example');
    await tester.pumpWidget(CupertinoApp(debugShowCheckedModeBanner: false,
      home: Center(child: RepaintBoundary(key: key, child: SizedBox(width: 390,
        child: DefaultTextStyle(style: const TextStyle(fontFamily: 'Preview', color: Color(0xff172943)),
          child: ColoredBox(color: const Color(0xfff7f9fe), child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Padding(padding: EdgeInsets.all(14),child: Text('Piko + FlClash    0.2.6 (2011)    示例数据')),
            panel(true), const SizedBox(height: 12, child: ColoredBox(color: Color(0xffd3ddeb), child: SizedBox.expand())),
            panel(false),
          ]))))))));
    await tester.pumpAndSettle();
    expect(find.text('396.0 MiB'), findsOneWidget);
    expect(find.text('01:23:46'), findsOneWidget);
    expect(find.text('● VPN 未开启'), findsOneWidget);
    await expectLater(find.byKey(key), matchesGoldenFile('panel.png'));
    await tester.tap(find.text('IP 检测 ↗').first);
    await tester.tap(find.text('← 返回 Piko').first);
    await tester.pumpAndSettle();
    expect(back && checked, isTrue);
  });
}
