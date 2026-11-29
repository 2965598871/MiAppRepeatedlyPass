"""Build two ordinary fixture packages for actual chooser/authorization callback tests."""
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import build


def main():
    work = ROOT / 'build/routing-probe'
    classes, dex = work / 'classes', work / 'dex'
    for directory in (classes, dex, build.DIST):
        directory.mkdir(parents=True, exist_ok=True)
    build.run('javac', '--release', '17', '-encoding', 'UTF-8', '-cp', build.ANDROID, '-d', classes,
              Path(__file__).with_name('RouteActivity.java'))
    jar = work / 'classes.jar'
    with zipfile.ZipFile(jar, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in classes.rglob('*.class'):
            archive.write(path, path.relative_to(classes).as_posix())
    build.run(build.TOOLS / 'd8.bat', '--min-api', '26', '--lib', build.ANDROID, '--output', dex, jar)
    key = build.signing_key()
    for name, label in (('routeclient', '登录回调测试'), ('routeprovider', '模拟授权服务')):
        manifest = work / (name + '-manifest.xml')
        manifest.write_text(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="io.github.isxlan0.{name}">
        <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="37"/>
        <queries><package android:name="io.github.isxlan0.routeclient"/><package android:name="io.github.isxlan0.routeprovider"/></queries>
        <application android:label="{label}" android:theme="@android:style/Theme.Material.Light.NoActionBar" android:debuggable="true" android:allowBackup="false">
        <activity android:name="io.github.isxlan0.routingprobe.RouteActivity" android:exported="true" android:launchMode="singleTop">
        <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
        </activity></application></manifest>''', encoding='utf-8')
        unsigned, aligned = work / (name + '-unsigned.apk'), work / (name + '-aligned.apk')
        build.run(build.TOOLS / 'aapt2.exe', 'link', '-I', build.ANDROID, '--manifest', manifest, '-o', unsigned)
        with zipfile.ZipFile(unsigned, 'a', zipfile.ZIP_DEFLATED) as archive:
            for path in dex.glob('*.dex'):
                archive.write(path, path.name)
        build.run(build.TOOLS / 'zipalign.exe', '-f', '4', unsigned, aligned)
        build.run(build.TOOLS / 'apksigner.bat', 'sign', '--ks', key, '--ks-key-alias', 'miapp',
                  '--ks-pass', 'env:MIAPP_SIGNING_PASSWORD', '--out', build.DIST / (name + '.apk'), aligned)


if __name__ == '__main__':
    main()
