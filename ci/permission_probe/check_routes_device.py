"""Install two fixtures and exercise real chooser selections and callback UID/nonce matching."""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
CLIENT='io.github.isxlan0.routeclient'
PROVIDER='io.github.isxlan0.routeprovider'
ACTIVITY='io.github.isxlan0.routingprobe.RouteActivity'


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--serial',required=True)
    parser.add_argument('--skip-install',action='store_true')
    parser.add_argument('--pairs',nargs='+',help='Source:provider user pairs, e.g. 998:0')
    parser.add_argument('--defaults-only',action='store_true',help='Check remembered selection and reset to Ask using the real UI')
    args=parser.parse_args()
    adb=['adb','-s',args.serial];output=ROOT/'build/routing-probe/live';output.mkdir(parents=True,exist_ok=True)
    def shell(command,root=False):
        result=subprocess.run(adb+['shell','su -c '+shlex.quote(command) if root else command],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=35)
        if result.returncode:raise RuntimeError(command+'\n'+result.stdout+result.stderr)
        return result.stdout
    def nodes(label,ready=lambda ns:any(n.get('text') for n in ns)):
        result=[]
        for _ in range(10):
            shell('rm -f /data/local/tmp/miapp-routing-ui.xml')
            shell('uiautomator dump /data/local/tmp/miapp-routing-ui.xml')
            try:xml=shell('cat /data/local/tmp/miapp-routing-ui.xml')
            except RuntimeError:continue
            (output/(label+'.xml')).write_text(xml,encoding='utf-8');result=list(ET.fromstring(xml).iter('node'))
            if ready(result):return result
            time.sleep(.5)
        return result
    def tap(node):
        x1,y1,x2,y2=map(int,re.findall(r'\d+',node.get('bounds')));shell(f'input tap {(x1+x2)//2} {(y1+y2)//2}')
    def read(user,package):return json.loads(shell(f'cat /data/user/{user}/{package}/files/route.json',True))
    def request(source):
        shell(f'am start -W --user {source} -f 0x10008000 -a android.intent.action.MAIN -c android.intent.category.LAUNCHER '
              f'-n {CLIENT}/{ACTIVITY} --ez android.intent.extra.xspace_userid_selected true '
              f'--ei android.intent.extra.picked_user_id {source} --ez request true')
    def find(label,text):
        found=nodes(label,lambda ns:any(n.get('text')==text for n in ns))
        return next(n for n in found if n.get('text')==text)
    def finish(source,target,label):
        provider=nodes(label,lambda ns:any(n.get('package')==PROVIDER and n.get('text','').startswith(f'授权服务端 用户={target}\nrequest_received') for n in ns))
        received=read(target,PROVIDER);sent=read(source,CLIENT)
        if received['event']!='request_received' or received['nonce']!=sent['nonce']:raise AssertionError('Stale default selection')
        tap(next(n for n in provider if n.get('text')=='完成模拟授权并回调'))
        response=nodes(label+'-response',lambda ns:any(
            n.get('package')=='com.miui.securitycenter' and n.get('text')=='本次允许' or
            n.get('package')==CLIENT and f'用户={source}\nresponse_received tokenMatch=true' in n.get('text','') for n in ns))
        allow=next((n for n in response if n.get('text')=='本次允许'),None)
        if allow is not None:tap(allow)
        for _ in range(50):
            callback=read(source,CLIENT)
            if callback['event']=='response_received' and callback['nonce']==received['nonce'] and callback['tokenMatch']:return
            time.sleep(.2)
        raise AssertionError('Default selection callback failed')
    def default(value,label):
        shell(f'am start -W --user 0 -n com.miui.securitycore/com.miui.xspace.ui.activity.XSpaceDefaultAppActivity --es package_name {PROVIDER}')
        tap(find(label+'-page','默认打开应用'))
        tap(find(label+'-options',value))
    if not args.skip_install:
        for name in ('routeclient','routeprovider'):
            subprocess.run(adb+['install','--user','0','-r',str(ROOT/'dist'/(name+'.apk'))],check=True)
            for user in (999,998,997):shell(f'pm install-existing --user {user} io.github.isxlan0.{name}',True)
    if args.defaults_only:
        # Force a value change before Ask, so the preference listener runs even if
        # the initial package-wide value was already Ask.
        default('模拟授权服务','default-initial-owner')
        default('每次询问','default-initial-ask')
        request(997)
        tap(find('default-remember','下次默认选择此项，不再提示'))
        tap(find('default-choose','模拟授权服务'))
        finish(997,0,'default-first-provider')
        request(997)
        finish(997,0,'default-auto-provider')
        # Reset directly even when the global row already displays Ask while a
        # remembered activity-level choice is still active.
        default('每次询问','default-reset-ask')
        request(997)
        find('default-ask-restored','模拟授权服务4')
        tap(find('default-cancel','取消'))
        result={'rememberedChoice':True,'automaticSelection':True,'globalResetClearsComponent':True,'askRestoresChooser':True}
        (output/'defaults-results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print('PASS: remembered choice launches automatically; directly resetting to Ask restores the chooser',flush=True)
        return
    results=[]
    pairs=[tuple(map(int,p.split(':'))) for p in args.pairs] if args.pairs else ((999,0),(998,0),(997,0),(0,998),(998,997),(997,999))
    if any(len(p)!=2 or any(u not in (0,999,998,997) for u in p) for p in pairs):raise ValueError('Only existing test users are supported')
    for source,target in pairs:
        request(source)
        label='模拟授权服务'+('' if target==0 else str(1001-target))
        chooser=nodes(f'chooser-{source}-{target}',lambda ns:any(n.get('text')==label for n in ns))
        choice=next((n for n in chooser if n.get('text')==label),None)
        if choice is None:raise AssertionError(f'Expected generic chooser option {label}: '+str([n.get('text') for n in chooser if n.get('text')]))
        tap(choice)
        provider=nodes(f'provider-{source}-{target}',lambda ns:any(n.get('package')==PROVIDER and n.get('text','').startswith(f'授权服务端 用户={target}\nrequest_received') for n in ns))
        received=read(target,PROVIDER)
        sent=read(source,CLIENT)
        if received['user']!=target or received['event']!='request_received' or received['nonce']!=sent['nonce']:raise AssertionError('Wrong authorization instance or stale request')
        button=next((n for n in provider if n.get('text')=='完成模拟授权并回调'),None)
        if button is None:raise AssertionError('Provider did not open')
        tap(button)
        # Honor the ROM's separate app-to-app launch consent for these two fixtures.
        consent=nodes(f'callback-{source}-{target}',lambda ns:any(
            n.get('package')=='com.miui.securitycenter' and n.get('text')=='启动应用' or
            n.get('package')==CLIENT and f'用户={source}\nresponse_received tokenMatch=true' in n.get('text','')
            for n in ns))
        if any(n.get('package')=='com.miui.securitycenter' and n.get('text')=='启动应用' for n in consent):
            allow=next((n for n in consent if n.get('text')=='本次允许'),None)
            if allow is None:raise AssertionError('Fixture cross-app consent has no allow button')
            tap(allow)
        response=None
        for _ in range(50):
            try:
                response=read(source,CLIENT)
                if response['event']=='response_received':break
            except (RuntimeError,json.JSONDecodeError):pass
            time.sleep(.2)
        if not response or response['event']!='response_received' or not response['tokenMatch'] or response['nonce']!=received['nonce']:
            raise AssertionError(f'Callback did not return to {source}: {response}')
        results.append({'source':source,'provider':target,'chooser':True,'callbackUser':response['user'],'tokenMatch':response['tokenMatch']})
        (output/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
        print(f'PASS: user {source} -> choose provider {target} -> callback user {source}, original nonce matched',flush=True)


if __name__=='__main__':main()
