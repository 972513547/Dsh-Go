import 'package:flutter/cupertino.dart';

class PikoVpnPanel extends StatelessWidget {
  const PikoVpnPanel({super.key, required this.zh, required this.active,
    required this.pending, required this.suspended, required this.proxyOnly,
    required this.duration, required this.up, required this.down,
    required this.back, required this.checkIp});

  final bool zh, active, suspended, proxyOnly;
  final bool? pending;
  final String duration;
  final num up, down;
  final VoidCallback back, checkIp;

  String size(num bytes) {
    const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB'];
    var i = 0;
    while (bytes >= 1024 && i < units.length - 1) {
      bytes /= 1024;
      i++;
    }
    return '${bytes.toStringAsFixed(i == 0 ? 0 : 1)} ${units[i]}';
  }

  @override
  Widget build(BuildContext context) {
    final dark = MediaQuery.platformBrightnessOf(context) == Brightness.dark;
    final ink = Color(dark ? 0xffecf3ff : 0xff172943);
    final accent = Color(dark ? 0xff9fbfff : 0xff245ac4);
    final status = pending == true ? (zh ? '连接中' : 'Starting')
        : pending == false ? (zh ? '断开中' : 'Stopping')
        : suspended ? (zh ? '已暂停' : 'Paused')
        : active ? (zh ? '已开启' : 'On') : (zh ? '未开启' : 'Off');
    final tint = active ? Color(dark ? 0xff65dfbe : 0xff007557) : ink;
    Widget label(String text, Color color, double font) => FittedBox(
      fit: BoxFit.scaleDown, child: Text(text, maxLines: 1,
        style: TextStyle(color: color, fontSize: font, fontWeight: FontWeight.w600)));
    Widget metric(String title, num value) => Expanded(child: Column(
      mainAxisSize: MainAxisSize.min, children: [
        label(title, ink.withAlpha(180), 12), const SizedBox(height: 3),
        label(active ? size(value) : '—', ink, 15),
      ]));
    return ColoredBox(color: Color(dark ? 0xff101825 : 0xfff7f9fe),
      child: Padding(padding: const EdgeInsets.symmetric(horizontal: 14),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Row(children: [
            Expanded(child: CupertinoButton(padding: EdgeInsets.zero,
              onPressed: back, child: label(zh ? '← 返回 Piko' : '← Back to Piko', accent, 15))),
            Expanded(child: label('● VPN $status', tint, 14)),
            Expanded(child: CupertinoButton(padding: EdgeInsets.zero,
              onPressed: checkIp, child: label(zh ? 'IP 检测 ↗' : 'Check IP ↗', accent, 15))),
          ]),
          if (MediaQuery.viewInsetsOf(context).bottom == 0 && MediaQuery.sizeOf(context).height > 410)
            Container(margin: const EdgeInsets.only(bottom: 10),
              padding: const EdgeInsets.symmetric(vertical: 11, horizontal: 10),
              decoration: BoxDecoration(color: Color(dark ? 0xff1d2c42 : 0xffe6efff),
                borderRadius: BorderRadius.circular(18)),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                Row(children: [
                  Expanded(child: label(zh ? '本次连接时长' : 'Session time', ink, 13)),
                  Expanded(child: label(active ? duration : '--:--:--', tint, 16)),
                ]),
                const SizedBox(height: 10),
                Row(children: [metric(zh ? '↑ 上传' : 'Upload', up),
                  metric(zh ? '↓ 下载' : 'Download', down),
                  metric(proxyOnly ? (zh ? '仅代理合计' : 'Proxied') : (zh ? '本次合计' : 'Total'), up + down)]),
              ])),
        ])));
  }
}
