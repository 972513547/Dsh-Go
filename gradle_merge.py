"""Merge a previously built FlClash release into a fresh Piko CI checkout."""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

FL = Path('fl')
HOST = Path('piko')
ANDROID = FL / 'android'
OUT = HOST / 'flclash'
BUILD = 'build.gradle.kts'
MODULES = ('app', 'common', 'core', 'service', 'system')


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected exactly one occurrence: {old}')
    return text.replace(old, new)


def update(file, text):
    backup = file.with_name(file.name + '.pre-flclash')
    if backup.exists():
        raise FileExistsError(backup)
    shutil.copy2(file, backup)
    with tempfile.NamedTemporaryFile(dir=file.parent, mode='w', delete=False) as tmp:
        tmp.write(text)
    Path(tmp.name).replace(file)


INIT = r'''
import org.gradle.api.artifacts.component.ProjectComponentIdentifier
import org.gradle.api.artifacts.component.ModuleComponentIdentifier
import org.gradle.api.artifacts.result.ResolvedDependencyResult
gradle.projectsEvaluated {
    def root = gradle.rootProject
    if (root.projectDir != new File(System.getProperty('merge.android'))) return
    def app = root.project(':app')
    def plugins = root.subprojects.findAll {
        it.plugins.hasPlugin('com.android.library') && !(it.name in ['common','core','service','system'])
    }
    app.tasks.register('exportFlutterPlugins') {
        dependsOn plugins.collect { it.tasks.named('bundleReleaseAar') }
        doLast {
            def result = app.configurations.releaseRuntimeClasspath.incoming.resolutionResult
            def deps = result.allDependencies.findAll { edge ->
                edge instanceof ResolvedDependencyResult && !edge.constraint &&
                edge.from.id instanceof ProjectComponentIdentifier &&
                edge.selected.id instanceof ModuleComponentIdentifier &&
                (edge.from.id.projectPath != ':system' || edge.selected.id.group == 'io.flutter')
            }.collect { it.selected.id.displayName }.unique().sort()
            def aars = plugins.collectEntries { p ->
                [(p.name): p.tasks.named('bundleReleaseAar').get().outputs.files.files.find { it.name.endsWith('.aar') }.absolutePath]
            }
            new File(System.getProperty('merge.file')).text = groovy.json.JsonOutput.toJson([deps: deps, aars: aars])
        }
    }
}
'''


def export_plugins():
    with tempfile.TemporaryDirectory() as d:
        script = Path(d).resolve() / 'export.gradle'
        data = script.with_suffix('.json')
        script.write_text(INIT)
        subprocess.run(['bash', 'gradlew', '--no-configuration-cache', '-I', str(script),
                        f'-Dmerge.android={ANDROID.resolve()}', f'-Dmerge.file={data}',
                        '-Ptarget-platform=android-arm64', ':app:exportFlutterPlugins'],
                       cwd=ANDROID, check=True)
        return json.loads(data.read_text())


def import_plugins(dest, data):
    deps = set()
    for dep in data['deps']:
        if not re.fullmatch(r'[\w.+-]+:[\w.+-]+:[\w.+-]+', dep):
            raise ValueError(dep)
        if not dep.startswith('io.flutter:') or dep.startswith('io.flutter:flutter_embedding_release:'):
            deps.add(dep)
    if not any(d.startswith('io.flutter:flutter_embedding_release:') for d in deps):
        raise RuntimeError('Missing Flutter release embedding in Gradle resolution')
    if not data['aars']:
        raise RuntimeError('No Flutter plugins exported')
    for name, path in data['aars'].items():
        if not re.fullmatch(r'[\w-]+', name):
            raise ValueError(name)
        folder = dest / 'repo/local/flplugin' / name / '1'
        folder.mkdir(parents=True)
        shutil.copyfile(path, folder / f'{name}-1.aar')
        (folder / f'{name}-1.pom').write_text(
            '<project><modelVersion>4.0.0</modelVersion><groupId>local.flplugin</groupId>'
            f'<artifactId>{name}</artifactId><version>1</version><packaging>aar</packaging></project>')
        deps.add(f'local.flplugin:{name}:1')
    print('Plugin AARs:', sorted(data['aars']))
    return ''.join(f'    api("{d}")\n' for d in sorted(deps))


def import_apk(main, apk):
    native = 'lib/arm64-v8a/'
    with zipfile.ZipFile(apk) as z:
        for lib in ('app', 'flutter', 'bridge', 'core_jni', 'concord'):
            z.getinfo(f'{native}lib{lib}.so')
        z.getinfo('assets/flutter_assets/AssetManifest.bin')
        extra_libs = []
        for info in z.infolist():
            name = info.filename
            if info.is_dir() or '..' in Path(name).parts or '\\' in name:
                continue
            if name.startswith('assets/flutter_assets/'):
                target = main / name
            elif name.startswith(native) and name.endswith('.so'):
                target = main / 'jniLibs/arm64-v8a' / Path(name).name
                if target.stem not in ('libapp', 'libflutter', 'libbridge', 'libcore_jni'):
                    if not re.fullmatch(r'lib[\w.+-]+\.so', target.name):
                        raise ValueError(name)
                    extra_libs.append(name)
            else:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, target.open('xb') as dst:
                shutil.copyfileobj(src, dst)
    if not (main / 'java/io/flutter/plugins/GeneratedPluginRegistrant.java').is_file():
        raise RuntimeError('Missing GeneratedPluginRegistrant.java; build Flutter APK first')
    return extra_libs


def module(dest, name, extra):
    src = FL / 'plugins/system/android' if name == 'system' else ANDROID / name
    out = dest / name
    shutil.copytree(src / 'src/main', out / 'src/main')
    text = (src / BUILD).read_text()
    if name == 'app':
        shutil.copy2(src / 'proguard-rules.pro', out / 'consumer-rules.pro')
        with (out / 'consumer-rules.pro').open('a') as rules:
            rules.write('''
-keep class io.flutter.** { *; }
-keep class com.follow.clash.** { *; }
# Monolithic APK: Flutter Play Store deferred components are not used.
-dontwarn com.google.android.play.core.splitcompat.SplitCompatApplication
-dontwarn com.google.android.play.core.splitinstall.**
-dontwarn com.google.android.play.core.tasks.**
''')
        text = '''import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins { id("com.android.library") }

android {
    namespace = "com.follow.clash"
    compileSdk = libs.versions.compileSdk.get().toInt()
    defaultConfig {
        minSdk = 26
        buildConfigField("boolean", "DEVELOPER", "false")
        consumerProguardFiles("consumer-rules.pro")
    }
    buildFeatures { buildConfig = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}
kotlin { compilerOptions { jvmTarget.set(JvmTarget.JVM_17) } }
dependencies {
    implementation(libs.androidx.core)
    implementation(libs.kotlinx.coroutines.android)
''' + extra + text.split('\ndependencies {\n', 1)[1].replace('implementation(project(', 'api(project(')
    if name == 'core':
        shutil.copy2(src / 'consumer-rules.pro', out / 'consumer-rules.pro')
        text = text[text.index('import org.jetbrains.kotlin.gradle.dsl.JvmTarget'):]
        text = text[:text.index('val isWindows')] + text[text.rindex('\ndependencies {'):]
        text = re.sub(r'^import (?!org.jetbrains.kotlin).*\n|^    ndkVersion = .*\n', '', text, flags=re.M)
    if name == 'system':
        embedding = ''.join(line for line in extra.splitlines(True) if 'io.flutter:flutter_embedding_release:' in line)
        text = replace(text, '\ndependencies {\n', '\ndependencies {\n    implementation(libs.kotlinx.coroutines.android)\n' + embedding)
    text = text.replace('libs.', 'flLibs.')
    text = text.replace('compileSdk = flLibs.versions.compileSdk.get().toInt()',
                        'compileSdk { version = release(37) { minorApiLevel = 1 } }')
    text = text.replace('project(":', 'project(":fl-')
    (out / BUILD).write_text(text)


def host_config():
    settings = (HOST / 'settings.gradle.kts').read_text()
    settings = replace(settings, 'dependencyResolutionManagement {', '''dependencyResolutionManagement {
    versionCatalogs {
        create("flLibs") { from(files("flclash/fl.versions.toml")) }
    }
    repositories {
        maven { url = uri(rootDir.resolve("flclash/repo")); content { includeGroup("local.flplugin") } }
        maven("https://storage.googleapis.com/download.flutter.io") { content { includeGroup("io.flutter") } }
    }''')
    modules = ''.join(f'\n    include(":fl-{n}")\n    project(":fl-{n}").projectDir = file("flclash/{n}")' for n in MODULES)
    settings = replace(settings, '    include(":app")', '    include(":app")' + modules)
    host = (HOST / 'app' / BUILD).read_text()
    host = replace(host, '\ndependencies {', '\ndependencies {\n    implementation(project(":fl-app"))')
    host = host.replace('"arm64-v8a", "armeabi-v7a", "x86_64"', '"arm64-v8a"')
    host = replace(host, '    packaging {', '''    androidResources { noCompress += listOf("bin", "blob", "json", "ttf", "otf") }
    packaging {''')
    host = replace(host, '            dynamicReceiverPermission,', '''            dynamicReceiverPermission,
            "$appId.permission.RECEIVE_BROADCASTS",
            "android.permission.ACCESS_WIFI_STATE",
            "android.permission.ACCESS_COARSE_LOCATION",
            "android.permission.ACCESS_FINE_LOCATION",
            "android.permission.ACCESS_BACKGROUND_LOCATION",
            "android.permission.CHANGE_NETWORK_STATE",
            "android.permission.QUERY_ALL_PACKAGES",
            "com.android.permission.GET_INSTALLED_APPS",
            "android.permission.FOREGROUND_SERVICE_SPECIAL_USE",
            "android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
            "android.permission.ACCESS_LOCAL_NETWORK",
            "android.permission.RECEIVE_BOOT_COMPLETED",''')
    host = replace(host, 'if (name != dynamicReceiverPermission)',
                   'if (name != dynamicReceiverPermission && name != "$appId.permission.RECEIVE_BROADCASTS")')
    host = replace(host, '        val usesPermissions = collectNames(doc, "uses-permission")', '''        // Flutter camera, file selection and ML Kit dependencies vary by pinned SDK.
        val optionalPluginPermissions = setOf(
            "android.permission.CAMERA",
            "android.permission.WAKE_LOCK",
            "android.permission.READ_EXTERNAL_STORAGE",
            "android.permission.WRITE_EXTERNAL_STORAGE",
            "com.google.android.c2dm.permission.RECEIVE",
            "com.google.android.providers.gsf.permission.READ_GSERVICES",
        )
        val usesPermissions = collectNames(doc, "uses-permission") - optionalPluginPermissions''')
    host = replace(host, 'if (dynamicReceiverPermission !in declaredCustom)',
                   'if (dynamicReceiverPermission !in declaredCustom || "$appId.permission.RECEIVE_BROADCASTS" !in declaredCustom)')
    return settings, host


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', nargs='?', type=Path, default=FL / 'build/app/outputs/flutter-apk/app-release.apk')
    parser.add_argument('--static', action='store_true', help='Generate only configuration for inspection, not a buildable tree')
    args = parser.parse_args()
    if OUT.exists():
        raise FileExistsError('Use a fresh Piko checkout')
    settings, host = host_config()
    with tempfile.TemporaryDirectory(dir=HOST) as scratch:
        dest = Path(scratch) / 'flclash'
        dest.mkdir()
        catalog = (ANDROID / 'gradle/libs.versions.toml').read_text()
        catalog += '\nkotlinx-coroutines-android = { module = "org.jetbrains.kotlinx:kotlinx-coroutines-android", version.ref = "kotlinxCoroutines" }\n'
        (dest / 'fl.versions.toml').write_text(catalog)
        extra = '' if args.static else import_plugins(dest, export_plugins())
        for name in MODULES:
            module(dest, name, extra)
        if not args.static:
            extra_libs = import_apk(dest / 'app/src/main', args.apk)
            if extra_libs:
                picks = ', '.join(json.dumps(name) for name in extra_libs)
                host = replace(host, '        jniLibs {', f'        jniLibs {{\n            pickFirsts += setOf({picks})')
        dest.rename(OUT)
    update(HOST / 'settings.gradle.kts', settings)
    update(HOST / 'app' / BUILD, host)
    print('Static only' if args.static else 'Merged arm64 release', OUT.resolve())


if __name__ == '__main__':
    main()
