package io.github.isxlan0.miappxspace;

import android.os.UserHandle;



final class ClientHook {
    static void install(PackageContext p)throws Throwable{
        Class<?> xspace=HookReflect.findClass("miui.securityspace.XSpaceUserHandle",p.classLoader);
        HookReflect.findAndHookMethod(xspace,"isXSpaceUserId",int.class,new HookCallback(){
            @Override protected void afterHookedMethod(Param m){if(ProfileRpc.extra((Integer)m.args[0]))m.setResult(true);}
        });
        // Clone numbers identify instances; return plain icons without changing users.
        Class<?> pm=HookReflect.findClass("android.app.ApplicationPackageManager",p.classLoader);
        Hooks.hookAllMethods(pm,"getUserBadgedIcon",new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                if(m.args.length>1&&m.args[1] instanceof UserHandle){
                    int id=(Integer)Reflect.call(m.args[1],"getIdentifier");
                    if(id==999||ProfileRpc.extra(id))m.setResult(m.args[0]);
                }
            }
        });
        Class<?> factory=HookReflect.findClass("android.util.IconDrawableFactory",p.classLoader);
        Hooks.hookAllMethods(factory,"getBadgedIcon",new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                if(m.args.length!=3||!(m.args[1] instanceof android.content.pm.ApplicationInfo)||!(m.args[2] instanceof Integer))return;
                int id=(Integer)m.args[2];if(id!=999&&!ProfileRpc.extra(id))return;
                Object packageManager=HookReflect.getObjectField(m.thisObject,"mPm");
                Object icon=Reflect.call(packageManager,"loadUnbadgedItemIcon",m.args[0],m.args[1]);
                m.setResult(icon);
            }
        });
        Hooks.hookAllMethods(pm,"getUserBadgedLabel",new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                if(m.args.length<2||!(m.args[1] instanceof android.os.UserHandle))return;
                int id=(Integer)Reflect.call(m.args[1],"getIdentifier");
                if(id==999||ProfileRpc.extra(id))m.setResult(m.args[0]);
            }
        });
        // Settings / app-management lists call loadLabel or getApplicationLabel on
        // a clone ApplicationInfo. Replace with the registry custom name so these
        // screens match the launcher and detail page. Results are cached briefly
        // to avoid a Binder round trip per row.
        Hooks.hookAllMethods(android.content.pm.ApplicationInfo.class,"loadLabel",new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                android.content.pm.ApplicationInfo info=(android.content.pm.ApplicationInfo)m.thisObject;
                if(info==null)return;
                int id=info.uid/100000;
                if(id==999||ProfileRpc.extra(id)){
                    CharSequence name=clientLabel(info.packageName,id);
                    if(name!=null){m.setResult(name);}
                    else Hooks.log(ProfileHook.TAG+": loadLabel no custom pkg="+info.packageName+" user="+id);
                }
            }
        });
        Class<?> apm=HookReflect.findClass("android.app.ApplicationPackageManager",p.classLoader);
        Hooks.hookAllMethods(apm,"getApplicationLabel",new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                if(m.args.length<1||!(m.args[0] instanceof android.content.pm.ApplicationInfo))return;
                android.content.pm.ApplicationInfo info=(android.content.pm.ApplicationInfo)m.args[0];
                int id=info.uid/100000;
                if(id==999||ProfileRpc.extra(id)){
                    CharSequence name=clientLabel(info.packageName,id);
                    if(name!=null)m.setResult(name);
                }
            }
        });
        Hooks.log(ProfileHook.TAG+": client hooks ready "+p.packageName+"/"+p.processName);
    }
    /** Cached custom-name lookup through the XSpace system RPC. */
    private static final java.util.Map<String,String> labelCache=new java.util.concurrent.ConcurrentHashMap<>();
    private static long labelStamp;
    private static CharSequence clientLabel(String pkg,int id){
        if(pkg==null)return null;
        String key=id+"/"+pkg;
        long now=android.os.SystemClock.elapsedRealtime();
        if(now-labelStamp>1500){labelCache.clear();labelStamp=now;}
        String cached=labelCache.get(key);
        if(cached!=null)return cached;
        try{
            android.os.Bundle r=ProfileRpc.call("query-name",pkg,id);
            String name=r.getString("name");
            if(name!=null&&!name.isEmpty()){labelCache.put(key,name);return name;}
        }catch(Throwable ignored){}
        return null;
    }
}
