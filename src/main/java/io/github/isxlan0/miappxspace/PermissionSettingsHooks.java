package io.github.isxlan0.miappxspace;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/** Preserve the application's real UID throughout the ROM's special-access pages. */
final class PermissionSettingsHooks {
    private static final ThreadLocal<Activity> spaCaller=new ThreadLocal<>();
    private static int selfManagedUser(Activity activity,Intent intent)throws Exception{
        if(intent==null||!ManagementIntent.supported(intent))return -1;
        int user=ManagementIntent.user(intent,0);if(!ManagementHooks.cloneUser(user))return -1;
        String pkg=ManagementIntent.packageName(intent);if(pkg==null)return -1;
        int uid=NotificationHooks.uid(activity,pkg,user);
        Object am=ProfileBackend.service("activity","android.app.IActivityManager");
        int caller=(Integer)Reflect.call(am,"getLaunchedFromUid",Reflect.call(activity,"getActivityToken"));
        return caller==uid||caller==android.os.Process.SYSTEM_UID?user:-1;
    }
    static void install(ClassLoader loader)throws Exception{
        NotificationPolicyAccess.install(loader);
        // Overlay's public entry opens a list and ignores package:. Use the
        // existing details fragment inside that public activity; the separate
        // details activity requires INTERNAL_SYSTEM_WINDOW from the caller.
        HookReflect.findAndHookMethod("com.android.settings.SettingsActivity",loader,"getStartingFragmentClass",Intent.class,new HookCallback(){
            @Override protected void afterHookedMethod(Param m)throws Throwable{
                Intent intent=(Intent)m.args[0];
                if(!m.hasThrowable()&&"android.settings.action.MANAGE_OVERLAY_PERMISSION".equals(intent.getAction())
                    &&selfManagedUser((Activity)m.thisObject,intent)>=0)
                    m.setResult("com.android.settings.applications.appinfo.DrawOverlayDetails");
            }
        });
        HookReflect.findAndHookMethod("com.android.settings.spa.SpaAppBridgeActivity",loader,"onCreate",Bundle.class,new HookCallback(){
            @Override protected void beforeHookedMethod(Param m){m.setObjectExtra("previous",spaCaller.get());spaCaller.set((Activity)m.thisObject);}
            @Override protected void afterHookedMethod(Param m){Activity previous=(Activity)m.getObjectExtra("previous");if(previous==null)spaCaller.remove();else spaCaller.set(previous);}
        });
        HookReflect.findAndHookMethod("com.android.settings.spa.SpaAppBridgeActivity$Companion",loader,"getDestinationForApp",String.class,Intent.class,new HookCallback(){
            @Override protected void afterHookedMethod(Param m)throws Throwable{
                Activity activity=spaCaller.get();if(activity==null||m.hasThrowable()||m.getResult()==null)return;
                Intent intent=(Intent)m.args[1];int user=selfManagedUser(activity,intent);if(user<0)return;
                // Compose permission pages otherwise append UserHandle.myUserId().
                m.setResult(m.args[0]+"/"+ManagementIntent.packageName(intent)+"/"+user);
            }
        });
        Class<?> page=HookReflect.findClass("com.android.settings.applications.AppInfoBase",loader);
        Hooks.hookMethod(HookReflect.findMethodExact(page,"retrieveAppEntry"),new HookCallback(){
            @Override protected void beforeHookedMethod(Param m)throws Throwable{
                Activity activity=(Activity)Reflect.call(m.thisObject,"getActivity");
                if(activity==null||activity.getIntent()==null)return;
                Intent intent=new Intent(activity.getIntent());
                Bundle args=(Bundle)Reflect.call(m.thisObject,"getArguments");
                if(args!=null)intent.putExtra(ManagementIntent.ARGS,new Bundle(args));
                int user=ManagementIntent.user(intent,0);if(!ManagementHooks.cloneUser(user))return;
                String pkg=ManagementIntent.packageName(intent);if(pkg==null)return;
                if(args!=null&&args.getString("package")!=null&&!pkg.equals(args.getString("package")))return;
                int uid=NotificationHooks.uid(activity,pkg,user);
                Intent corrected=ManagementIntent.withIdentity(intent,user,uid);activity.setIntent(corrected);
                // Some Settings versions read an Intent nested inside fragment arguments.
                if(args!=null&&args.getParcelable("intent") instanceof Intent){
                    Intent nested=(Intent)args.getParcelable("intent");
                    args.putParcelable("intent",ManagementIntent.withIdentity(nested,user,uid));
                }
            }
        });
        Hooks.hookMethod(HookReflect.findMethodExact(page,"hasInteractAcrossUsersFullPermission"),new HookCallback(){
            @Override protected void afterHookedMethod(Param m)throws Throwable{
                if(m.hasThrowable()||Boolean.TRUE.equals(m.getResult()))return;
                Activity activity=(Activity)Reflect.call(m.thisObject,"getActivity");if(activity==null)return;
                Intent intent=activity.getIntent();if(!ManagementIntent.supported(intent))return;
                int user=ManagementIntent.user(intent,0);if(!ManagementHooks.cloneUser(user))return;
                String pkg=ManagementIntent.packageName(intent);if(pkg==null)return;
                int uid=NotificationHooks.uid(activity,pkg,user);
                Object token=Reflect.call(activity,"getActivityToken");
                Object am=ProfileBackend.service("activity","android.app.IActivityManager");
                // Self-management is valid even though Settings itself runs in user 0.
                // Read the launch identity from system_server, never from caller extras.
                if(Integer.valueOf(uid).equals(Reflect.call(am,"getLaunchedFromUid",token)))m.setResult(true);
            }
        });
    }
}
