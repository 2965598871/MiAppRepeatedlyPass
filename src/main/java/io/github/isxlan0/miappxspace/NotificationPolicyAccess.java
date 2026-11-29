package io.github.isxlan0.miappxspace;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.UserHandle;

/** DND's public Settings helpers otherwise read and revoke user 0's policy. */
final class NotificationPolicyAccess {
    static final String READ="notification-policy-read", REVOKE_RULES="notification-policy-revoke-rules";
    static boolean operation(String op){return READ.equals(op)||REVOKE_RULES.equals(op);}
    static void execute(String op,String pkg,int user,Bundle result)throws Exception{
        // Called inside system_server only after the Settings caller and clone
        // registry have been checked by ProfileBackend.
        Object binder=ProfileBackend.service("notification","android.app.INotificationManager");
        Object service=HookReflect.getObjectField(binder,"this$0");
        Object providers=HookReflect.getObjectField(service,"mConditionProviders");
        if(READ.equals(op)){
            android.content.pm.ApplicationInfo app=(android.content.pm.ApplicationInfo)Reflect.call(ProfileBackend.pm,"getApplicationInfo",pkg,0L,user);
            Context context=(Context)Reflect.call(service,"getContext");
            boolean granted=context.checkPermission("android.permission.MANAGE_NOTIFICATIONS",-1,app.uid)==0
                ||Boolean.TRUE.equals(Reflect.call(providers,"isPackageOrComponentAllowed",pkg,user));
            Object dpm=HookReflect.getObjectField(service,"mDpm");
            if(!granted&&dpm!=null)granted=Boolean.TRUE.equals(Reflect.call(dpm,"isActiveProfileOwner",app.uid))
                ||Boolean.TRUE.equals(Reflect.call(dpm,"isActiveDeviceOwner",app.uid));
            result.putBoolean("granted",granted);
        }else{
            Object zen=HookReflect.getObjectField(service,"mZenModeHelper");
            Reflect.call(zen,"removeAutomaticZenRules",UserHandle.getUserHandleForUid(user*100000),pkg,3,
                pkg+"|removeAutomaticZenRules",android.os.Process.SYSTEM_UID);
        }
    }
    private static int user(Context context,String pkg)throws Exception{
        Activity activity=NotificationHooks.activity(context);if(activity==null)return -1;
        Intent intent=activity.getIntent();if(intent==null||!ManagementIntent.supported(intent))return -1;
        if(pkg!=null&&!pkg.equals(ManagementIntent.packageName(intent)))return -1;
        int user=ManagementIntent.user(intent,0);if(!ManagementHooks.cloneUser(user))return -1;
        NotificationHooks.uid(context,ManagementIntent.packageName(intent),user);
        return user;
    }
    static void install(ClassLoader loader)throws Exception{
        Class<?> controller=HookReflect.findClass("com.android.settings.applications.specialaccess.zenaccess.ZenAccessController",loader);
        HookReflect.findAndHookMethod(controller,"hasAccess",Context.class,String.class,new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                int user=user((Context)m.args[0],(String)m.args[1]);if(user<0)return;
                m.setResult(ProfileRpc.call(READ,(String)m.args[1],user).getBoolean("granted"));
            }
        });
        HookReflect.findAndHookMethod(controller,"setAccess",Context.class,String.class,boolean.class,new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                int user=user((Context)m.args[0],(String)m.args[1]);if(user<0)return;
                Object service=ProfileBackend.service("notification","android.app.INotificationManager");
                Reflect.call(service,"setNotificationPolicyAccessGrantedForUser",m.args[1],user,m.args[2]);m.setResult(null);
            }
        });
        HookReflect.findAndHookMethod(controller,"deleteRules",Context.class,String.class,new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                int user=user((Context)m.args[0],(String)m.args[1]);if(user<0)return;
                ProfileRpc.call(REVOKE_RULES,(String)m.args[1],user);m.setResult(null);
            }
        });
        HookReflect.findAndHookMethod(controller,"getAutoApprovedPackages",Context.class,new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                int user=user((Context)m.args[0],null);if(user<0)return;
                Object service=ProfileBackend.service("notification","android.app.INotificationManager");
                java.util.Set<String> packages=new java.util.HashSet<>();
                for(Object listener:(java.util.List<?>)Reflect.call(service,"getEnabledNotificationListeners",user))
                    packages.add(((android.content.ComponentName)listener).getPackageName());
                m.setResult(packages);
            }
        });
    }
}
