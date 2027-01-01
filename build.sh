#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
base=$PWD
python3 -m unittest -v test_merge
work=$(mktemp -d "$base/build.XXXXXXXX")
echo "Build workspace: $work"
checkout() {
  git init -q "$work/$1"
  git -C "$work/$1" fetch --depth 1 "https://github.com/$2.git" "$3"
  git -C "$work/$1" checkout -q --detach FETCH_HEAD
  test "$(git -C "$work/$1" rev-parse HEAD)" = "$3"
}
checkout piko NihilDigit/piko 114a491b86af1ffda794eade53ba42df3e247fd0
checkout fl concord-net/FlClash 7fe521aa8125e8c4d75bacdaeb2084bf137f00a3
cd "$work"
git -C fl -c url.https://github.com/.insteadOf=git@github.com: submodule update --init --recursive --depth 1
git -C piko apply "$base/entry.patch"
cp "$base"/{host,gradle_merge}.py .
python3 host.py
cp "$base/vpn_panel.dart" fl/lib/pages/vpn_panel.dart
(
  cd fl
  export JAVA_HOME=${JAVA17_HOME:?Set JAVA17_HOME}
  export PATH="$JAVA_HOME/bin:$PATH"
  bash concord/tool/fetch_ca_bundle.sh
  flutter pub get
  cache="$base/.fl-intermediate"
  inputs=(build/app/outputs/flutter-apk/app-arm64-v8a-release.apk android/gradlew
    android/gradle/wrapper/gradle-wrapper.jar android/app/src/main/java/io/flutter/plugins/GeneratedPluginRegistrant.java)
  if [[ ${FL_CACHE_HIT:-} == true ]]; then
    echo 'Restoring FlClash arm64 build (skipping Rust and Flutter compilation)'
    (cd "$cache" && sha256sum -c SHA256SUMS)
    for path in "${inputs[@]}"; do
      mkdir -p "$(dirname "$path")"
      cp "$cache/$path" "$path"
    done
    printf 'flutter.sdk=%s\nsdk.dir=%s\nflutter.buildMode=release\n' "$(dirname "$(dirname "$(realpath "$(command -v flutter)")")")" "$ANDROID_HOME" > android/local.properties
  else
    dart tool/package.dart android --arch arm64
    if [[ ${GITHUB_ACTIONS:-} == true ]]; then
      mkdir -p "$cache"
      cp --parents "${inputs[@]}" "$cache/"
      sha256sum "${inputs[@]}" > "$cache/SHA256SUMS"
    fi
  fi
)
python3 host.py --library
apks=(fl/build/app/outputs/flutter-apk/app-arm64-v8a-release.apk)
test -s "${apks[0]}"
JAVA_HOME="$JAVA17_HOME" PATH="$JAVA17_HOME/bin:$PATH" python3 gradle_merge.py "${apks[0]}"
cd piko
export JAVA_HOME=${JAVA25_HOME:?Set JAVA25_HOME}
export PATH="$JAVA_HOME/bin:$PATH"
if [[ -z ${ANDROID_KEYSTORE_PATH:-} ]]; then
  export ANDROID_KEYSTORE_PATH="$work/test-key.p12" ANDROID_KEY_ALIAS=test
  ANDROID_KEY_PASSWORD=$(openssl rand -hex 20)
  export ANDROID_KEY_PASSWORD ANDROID_KEYSTORE_PASSWORD="$ANDROID_KEY_PASSWORD"
  keytool -genkeypair -keystore "$ANDROID_KEYSTORE_PATH" -storepass:env ANDROID_KEYSTORE_PASSWORD -alias test -keyalg RSA -keysize 3072 -validity 3650 -dname CN=LocalTest
fi
bash gradlew :app:assembleRelease -Ppiko.enableAbiSplits=false --no-configuration-cache --max-workers=2 --stacktrace
out=(app/build/outputs/apk/release/*.apk)
test "${#out[@]}" = 1
python3 "$base/check.py" "${out[0]}"
mkdir -p "$base/out"
cp "${out[0]}" "$base/out/Piko-FlClash-arm64.apk"
