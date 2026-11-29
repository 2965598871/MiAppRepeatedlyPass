"""Verify special-access UI grant/revoke with actual reports from every diagnostic UID."""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
PACKAGE='io.github.isxlan0.permissionprobe'
USERS=(0,999,998,997)
ENTRIES={
    'notificationPolicy':('android.settings.NOTIFICATION_POLICY_ACCESS_DETAIL_SETTINGS','模式访问权限'),
    'overlay':('android.settings.action.MANAGE_OVERLAY_PERMISSION','显示在其他应用的上层'),
    'fullScreenIntent':('android.settings.MANAGE_APP_USE_FULL_SCREEN_INTENT','全屏通知'),
    'writeSettings':('android.settings.action.MANAGE_WRITE_SETTINGS','可修改系统设置'),
    'unknownSources':('android.settings.MANAGE_UNKNOWN_APP_SOURCES','安装未知应用'),
    'usageAccessMode':('android.settings.USAGE_ACCESS_SETTINGS','有权访问应用使用情况数据的应用'),
}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial',required=True)
    parser.add_argument('--users',nargs='+',type=int,choices=USERS,default=(999,998,997))
    parser.add_argument('--entries',nargs='+',choices=ENTRIES,default=list(ENTRIES))
    args=parser.parse_args();adb=['adb','-s',args.serial]
    output=ROOT/'build/permission-probe/special-ui';output.mkdir(parents=True,exist_ok=True)
    def shell(command,root=False):
        result=subprocess.run(adb+['shell','su -c '+shlex.quote(command) if root else command],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=40)
        if result.returncode:raise RuntimeError(command+'\n'+result.stdout+result.stderr)
        return result.stdout
    def launch(user,extra=''):
        shell(f'am start -W --user {user} -f 0x10008000 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER '
              f'-n {PACKAGE}/.ProbeActivity --ez android.intent.extra.xspace_userid_selected true '
              f'--ei android.intent.extra.picked_user_id {user} '+extra)
    def nodes(label,ready):
        for _ in range(12):
            shell('rm -f /data/local/tmp/miapp-special-ui.xml')
            shell('uiautomator dump /data/local/tmp/miapp-special-ui.xml')
            try:xml=shell('cat /data/local/tmp/miapp-special-ui.xml')
            except RuntimeError:continue
            ns=list(ET.fromstring(xml).iter('node'));(output/(label+'.xml')).write_text(xml,encoding='utf-8')
            if ready(ns):return ns
            time.sleep(.3)
        raise AssertionError('UI not ready: '+label)
    def tap(n):
        x1,y1,x2,y2=map(int,re.findall(r'\d+',n.get('tap-bounds',n.get('bounds'))));shell(f'input tap {(x1+x2)//2} {(y1+y2)//2}')
    def states(name):
        result={}
        for user in USERS:
            shell(f'rm -f /data/user/{user}/{PACKAGE}/files/report.json',True);launch(user)
            for _ in range(40):
                try:
                    report=json.loads(shell(f'cat /data/user/{user}/{PACKAGE}/files/report.json',True))
                    if report['user']==user:
                        result[str(user)]=report['special'][name];break
                except (RuntimeError,json.JSONDecodeError):pass
                time.sleep(.2)
            else:raise AssertionError(f'No app-context report in user {user}')
        return result
    def page(user,name,label):
        action,title=ENTRIES[name];launch(user,'--es settings '+action)
        time.sleep(.7)
        ns=nodes(label,lambda ns:any(n.get('text')==title for n in ns) and any(n.get('checkable')=='true' for n in ns))
        # The owner overlay entry is a list on Android; cloned self-management
        # should open the correct details page without selecting an ambiguous row.
        switches=[n for n in ns if n.get('checkable')=='true' and n.get('enabled')=='true']
        if len(switches)!=1:raise AssertionError(f'Expected one permission switch: {user}/{name}')
        switch=switches[0];sx1,sy1,sx2,sy2=map(int,re.findall(r'\d+',switch.get('bounds')))
        parents=[]
        for n in ns:
            if n is switch or n.get('clickable')!='true':continue
            x1,y1,x2,y2=map(int,re.findall(r'\d+',n.get('bounds')))
            if x1<=sx1 and y1<=sy1 and x2>=sx2 and y2>=sy2:parents.append(((x2-x1)*(y2-y1),n))
        if parents:switch.set('tap-bounds',min(parents,key=lambda item:item[0])[1].get('bounds'))
        return switch
    def confirm(label,required=False):
        # Resolve the ROM confirmation, including the unknown-source countdown.
        time.sleep(.7)
        for _ in range(10):
            ns=nodes(label,lambda ns:any(n.get('text') in ('允许','拒绝','确定','取消','同意') for n in ns) if required
                     else any(n.get('checkable')=='true' or n.get('text') in ('允许','拒绝','确定','取消','同意') for n in ns))
            button=next((n for n in ns if n.get('text') in ('允许','确定','确定开启','同意') and n.get('clickable')=='true' and n.get('enabled')=='true'),None)
            if button is not None:tap(button);return
            checkbox=next((n for n in ns if n.get('class')=='android.widget.CheckBox' and n.get('checked')=='false'),None)
            if checkbox is not None:tap(checkbox);continue
            if any(n.get('text') in ('拒绝','取消') for n in ns):time.sleep(1);continue
            return
        raise AssertionError('Permission confirmation did not become available')
    path=output/'results.json';results=json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    for name in args.entries:
        for user in args.users:
            before=states(name);key=f'{user}-{name}'
            switch=page(user,name,key+'-before');was=switch.get('checked')=='true'
            tap(switch);confirm(key+'-confirm',name=='notificationPolicy')
            after=states(name)
            for other,value in after.items():
                if int(other)==user:
                    if name=='usageAccessMode':
                        if (value==0)==was:raise AssertionError(f'App API did not reflect switch: {key}: {after}')
                    elif value==was:raise AssertionError(f'App API did not reflect switch: {key}: {after}')
                elif value!=before[other]:raise AssertionError(f'Wrong user changed: {key}: {before} -> {after}')
            switch=page(user,name,key+'-restore')
            if (switch.get('checked')=='true')==was:raise AssertionError('Page lost the changed permission')
            tap(switch);confirm(key+'-restore-confirm',name=='notificationPolicy');restored=states(name)
            # AppOps default versus deny can differ; compare actual allowed state.
            if name=='usageAccessMode':
                if {u:v==0 for u,v in restored.items()}!={u:v==0 for u,v in before.items()}:raise AssertionError('Usage grant not restored')
            elif restored!=before:raise AssertionError(f'Permission not restored: {key}: {restored}')
            results[key]={'uiToggle':True,'actualApiChanged':True,'userIsolation':True,'restored':True,'before':before,'after':after}
            path.write_text(json.dumps(results,indent=2),encoding='utf-8')
            print('PASS '+key+': real UI, app API, all four users isolated, original grant restored',flush=True)


if __name__=='__main__':main()
