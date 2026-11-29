"""Build an ordinary, unprivileged APK declaring every public SDK platform permission."""
from pathlib import Path
import argparse
import os
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import build as project  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', help='Also declare hidden android.permission.* permissions supplied by this ROM')
    args = parser.parse_args()
    work = ROOT / 'build/permission-probe'
    classes, dex = work / 'classes', work / 'dex'
    for directory in (classes, dex, project.DIST):
        directory.mkdir(parents=True, exist_ok=True)
    constants = subprocess.check_output(['javap', '-constants', '-classpath', str(project.ANDROID),
                                         'android.Manifest$permission'], text=True)
    permissions = sorted(set(re.findall(r'= "(android\.permission\.[^"]+)";', constants)))
    if len(permissions) < 100:
        raise RuntimeError('SDK permission catalog is incomplete')
    if args.serial:
        catalog = subprocess.check_output(['adb', '-s', args.serial, 'shell', 'pm list permissions -f'],
                                          text=True, encoding='utf-8', errors='replace')
        permissions = sorted(set(permissions) | set(re.findall(r'permission:(android\.permission\.[\w.]+)', catalog)))
    manifest = work / 'AndroidManifest.xml'
    manifest.write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
        package="io.github.isxlan0.permissionprobe" android:versionCode="1" android:versionName="1.0">
        <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="37"/>
    ''' + '\n'.join(f'<uses-permission android:name="{name}"/>' for name in permissions) + '''
        <application android:label="分身权限诊断" android:theme="@android:style/Theme.Material.Light.NoActionBar"
            android:debuggable="true" android:allowBackup="false">
            <activity android:name=".ProbeActivity" android:exported="true">
                <intent-filter><action android:name="android.intent.action.MAIN"/>
                    <category android:name="android.intent.category.LAUNCHER"/></intent-filter>
            </activity>
        </application></manifest>''', encoding='utf-8')
    source = Path(__file__).parent / 'ProbeActivity.java'
    project.run('javac', '--release', '17', '-encoding', 'UTF-8', '-cp', project.ANDROID,
                '-d', classes, source)
    jar = work / 'classes.jar'
    with zipfile.ZipFile(jar, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in classes.rglob('*.class'):
            archive.write(path, path.relative_to(classes).as_posix())
    project.run(project.TOOLS / 'd8.bat', '--min-api', '26', '--lib', project.ANDROID,
                '--output', dex, jar)
    unsigned, aligned = work / 'unsigned.apk', work / 'aligned.apk'
    project.run(project.TOOLS / 'aapt2.exe', 'link', '-I', project.ANDROID,
                '--manifest', manifest, '-o', unsigned)
    with zipfile.ZipFile(unsigned, 'a', zipfile.ZIP_DEFLATED) as archive:
        for path in dex.glob('*.dex'):
            archive.write(path, path.name)
    project.run(project.TOOLS / 'zipalign.exe', '-f', '4', unsigned, aligned)
    key = project.signing_key()
    result = project.DIST / 'permission-probe.apk'
    project.run(project.TOOLS / 'apksigner.bat', 'sign', '--ks', key, '--ks-key-alias', 'miapp',
                '--ks-pass', 'env:MIAPP_SIGNING_PASSWORD', '--out', result, aligned)
    project.run(project.TOOLS / 'apksigner.bat', 'verify', result)
    print(f'{result}: {len(permissions)} platform permissions declared')


if __name__ == '__main__':
    main()
