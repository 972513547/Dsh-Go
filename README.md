# Piko + FlClash Android arm64 集成工程（实验版）

这是增量源码和构建脚本，不是 APK。上游依赖按 build.sh 内固定提交下载，需联网。Piko 114a491b86af（https://github.com/NihilDigit/piko ，AGPL-3.0-or-later），FlClash 7fe521aa8125（https://github.com/concord-net/FlClash ，GPL-3.0）。保留上游版权和许可；公开发布合并包前须提供对应源码、构建脚本和第三方许可。

## 构建

把本目录内容（含隐藏目录 .github）放在自己的 GitHub 仓库根目录，在 Actions 选择 Build integrated Android arm64 → Run workflow。成功后下载 Artifacts。未在 GitHub 上实际执行。

或在 Linux x86_64 装好 Flutter 3.50.3、Rust/rustup、CMake、libclang、Android SDK 37.1、NDK r28c、apkanalyzer、JDK 17/25，按工作流设置 JAVA17_HOME、JAVA25_HOME、ANDROID_HOME、ANDROID_NDK_HOME，执行 bash build.sh。每次在独立 build.* 目录操作，输出 out/Piko-FlClash-arm64.apk。请勿上传 build.*（可能含签名文件）。

默认临时测试签名，包名 dev.piko，不能覆盖官方版或不同密钥构建的旧版。不要为试装删除现用应用；用独立测试设备。长期更新请自行保存固定签名，按 Piko 约定设置 ANDROID_KEYSTORE_PATH、ANDROID_KEYSTORE_PASSWORD、ANDROID_KEY_ALIAS、ANDROID_KEY_PASSWORD。两上游的独立更新包不能替换本合并包。

## 已实现的集成路径及限制

entry.patch 增加设置→网络→FlClash。host.py 先调整数据路径，在 Flutter 编译后合并 Application 与资源。gradle_merge.py 提取 Flutter 资源、原生库、插件并生成五个 Android 库模块，保留 VPN、代理、磁贴和配置链接。没有内置订阅，也不会代用户确认 VPN。两个模块共享 Android UID，目录区分不是系统沙箱隔离，分应用代理也不能把二者当作两个应用。清单新增查询应用、位置、开机启动等权限，按需授权。

只完成脚本语法、静态工程生成和补丁检查；实际编译、Gradle 插件导出、R8、APK 内容检查、真机测试均待验证。验收时检查单图标、冷启动、设置入口与返回、订阅导入、节点选择和延迟、VPN 授权/撤销、后台切网、磁贴与通知、网盘播放下载、清理 FlClash 不影响 Piko 账户和缓存。回退：停止 VPN，保留原版，弃用测试工程。
