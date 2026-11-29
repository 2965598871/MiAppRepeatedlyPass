"""Measure the probe APK in existing users; changes permissions only for the diagnostic package.

Installs/updates the diagnostic APK, grants each ROM runtime permission independently, checks
real app-context reports, and tests MANAGE_EXTERNAL_STORAGE on/off. No module reload or reboot.
The diagnostic app and reports remain available for manual Settings/permission-dialog checks.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'io.github.isxlan0.permissionprobe'
USERS = (0, 999, 998, 997)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'build/permission-probe/device')
    parser.add_argument('--reset-runtime', action='store_true', help='Only revoke the diagnostic app runtime grants in all four users for manual dialog testing')
    parser.add_argument('--users',type=int,nargs='+',choices=USERS,default=USERS)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    adb = ['adb', '-s', args.serial]

    def shell(command, *, root=False, check=True):
        result = subprocess.run(adb + ['shell', 'su -c ' + shlex.quote(command) if root else command],
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=45)
        if check and result.returncode:
            raise RuntimeError(result.stdout + result.stderr)
        return result.returncode, (result.stdout + result.stderr).strip()

    def launch(user):
        # Restart only the probe: AppOps/Environment caches otherwise hide a just-toggled mode.
        shell(f'am force-stop --user {user} {PACKAGE}', root=True)
        time.sleep(1)
        shell(f'rm -f /data/user/{user}/{PACKAGE}/files/report.json', root=True)
        code,message=shell(f'am start -W --user {user} -f 0x10008000 -a android.intent.action.MAIN '
                     f'-c android.intent.category.LAUNCHER -n {PACKAGE}/.ProbeActivity '
                     f'--ez android.intent.extra.xspace_userid_selected true --ei android.intent.extra.picked_user_id {user}')
        (args.output/f'launch-{user}.txt').write_text(message,encoding='utf-8')
        return code,message

    def report(user, previous=0):
        for _ in range(80):
            code, text = shell(f'cat /data/user/{user}/{PACKAGE}/files/report.json', root=True, check=False)
            if code == 0:
                try:
                    value = json.loads(text)
                    if value['user'] != user:
                        raise RuntimeError('Launch routed to the wrong user')
                    if value['time'] > previous:
                        return value
                except json.JSONDecodeError:
                    pass
            time.sleep(0.3)
        raise RuntimeError(f'No fresh app-context report for user {user}')

    if args.reset_runtime:
        names=set()
        for path in args.output.glob('granted-*.json'):
            value=json.loads(path.read_text(encoding='utf-8'))
            names.update(p['permission'] for p in value['permissions'] if p['type']=='runtime')
        if not names:
            raise RuntimeError('No prior measured runtime permission catalog to reset')
        results=[]
        # Revoke dependent background permissions before their foreground prerequisite.
        for user in args.users:
            for name in sorted(names,key=lambda name:('BACKGROUND' not in name,name)):
                code,message=shell(f'pm revoke --user {user} {PACKAGE} {shlex.quote(name)}',root=True,check=False)
                results.append({'user':user,'permission':name,'exit':code,'message':message})
                shell(f'pm clear-permission-flags --user {user} {PACKAGE} {shlex.quote(name)} user-set user-fixed',root=True,check=False)
            shell(f'cmd appops set --uid --user {user} {PACKAGE} MANAGE_EXTERNAL_STORAGE default',root=True)
            shell(f'cmd appops set --user {user} {PACKAGE} MANAGE_EXTERNAL_STORAGE default',root=True)
            print(f'User {user}: diagnostic runtime grant reset attempted',flush=True)
        (args.output/'runtime-reset.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
        remaining={}
        for user in args.users:
            launch(user);measured=report(user)
            remaining[str(user)]=[p['permission'] for p in measured['permissions'] if p['type']=='runtime' and p['granted']]
            (args.output/f'reset-{user}.json').write_text(json.dumps(measured,ensure_ascii=False,indent=2),encoding='utf-8')
        (args.output/'runtime-reset-remaining.json').write_text(json.dumps(remaining,indent=2),encoding='utf-8')
        print('Runtime permissions still granted after reset: '+json.dumps(remaining),flush=True)
        return

    users = shell('pm list users')[1]
    for user in USERS:
        if f'UserInfo{{{user}:' not in users:
            raise RuntimeError(f'Existing user {user} required; this test never creates users')
    subprocess.run(adb + ['install', '--user', '0', '-r', str(ROOT / 'dist/permission-probe.apk')], check=True)
    for user in USERS[1:]:
        shell(f'pm install-existing --user {user} {PACKAGE}', root=True)
    # One synthetic text file outside the probe's private storage tests all-files access.
    document = '/sdcard/Download/MiApp-permission-probe.txt'
    shell(f'test -e {document} || printf permission-probe > {document}', root=True)
    matrix = json.loads((args.output/'matrix.json').read_text(encoding='utf-8')) if (args.output/'matrix.json').exists() else {}
    for user in args.users:
        launch(user)
        baseline = report(user)
        (args.output / f'before-{user}.json').write_text(json.dumps(baseline, indent=2, ensure_ascii=False), encoding='utf-8')
        grants = []
        for item in baseline['permissions']:
            if item['type'] != 'runtime':
                continue
            name = item['permission']
            code, message = shell(f'pm grant --user {user} {PACKAGE} {shlex.quote(name)}', root=True, check=False)
            grants.append({'permission': name, 'exit': code, 'message': message})
        launch(user)
        granted = report(user, baseline['time'])
        missing = [p['permission'] for p in granted['permissions'] if p['type'] == 'runtime' and not p['granted']]
        (args.output / f'granted-{user}.json').write_text(json.dumps(granted, indent=2, ensure_ascii=False), encoding='utf-8')
        # Explicitly exercise this diagnostic UID only; default is restored after the check.
        states = {}
        try:
            shell(f'cmd appops set --uid --user {user} {PACKAGE} MANAGE_EXTERNAL_STORAGE default', root=True)
            previous = granted['time']
            for mode in ('allow', 'deny'):
                shell(f'cmd appops set --uid --user {user} {PACKAGE} MANAGE_EXTERNAL_STORAGE {mode}', root=True)
                launch(user)
                measured = report(user, previous); previous = measured['time']
                states[mode] = {'special': measured['special'], 'files': measured['files']}
                if measured['special']['allFiles'] != (mode == 'allow'):
                    raise RuntimeError(f'Unexpected all-files API result in user {user}: {mode}')
                if measured['files'].get('ownerDocumentRead', False) != (mode == 'allow'):
                    raise RuntimeError(f'Unexpected direct document read in user {user}: {mode}')
                (args.output / f'all-files-{mode}-{user}.json').write_text(json.dumps(measured, indent=2, ensure_ascii=False), encoding='utf-8')
        finally:
            shell(f'cmd appops set --user {user} {PACKAGE} MANAGE_EXTERNAL_STORAGE default', root=True)
            # A Settings toggle can set the UID-level mode; clear that for this diagnostic UID too.
            shell(f'cmd appops set --uid --user {user} {PACKAGE} MANAGE_EXTERNAL_STORAGE default', root=True)
        matrix[str(user)] = {'runtimeGrantCommands': grants, 'runtimeNotGranted': missing, 'allFiles': states,
                            'permissionStates': granted['permissions'], 'media': granted['media']}
        (args.output / 'matrix.json').write_text(json.dumps(matrix, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f'User {user}: {len(grants)} runtime permissions attempted; '
              f'{sum(g["exit"] == 0 for g in grants)} commands accepted, {len(grants)-len(missing)} granted in app; '
              f'allFiles allow={states["allow"]["special"]["allFiles"]}, deny={states["deny"]["special"]["allFiles"]}', flush=True)
    print(args.output / 'matrix.json')


if __name__ == '__main__':
    main()
