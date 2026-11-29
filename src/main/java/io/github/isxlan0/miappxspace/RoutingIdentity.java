package io.github.isxlan0.miappxspace;

/** startActivityAsCaller retains the app UID separately from the system dialog's UID. */
final class RoutingIdentity {
    private static final ThreadLocal<Integer> user=new ThreadLocal<>();
    static int user(int fallback){Integer current=user.get();return current==null?fallback:current;}
    static final HookCallback scope=new HookCallback(){
        @Override protected void beforeHookedMethod(Param m)throws Throwable{
            m.setObjectExtra("previous",user.get());
            Object request=m.args[0];
            int uid=HookReflect.getIntField(request,"callingUid");
            if(uid<0)uid=HookReflect.getIntField(request,"realCallingUid");
            if(uid>=0)user.set(uid/100000);else user.remove();
        }
        @Override protected void afterHookedMethod(Param m){
            Integer previous=(Integer)m.getObjectExtra("previous");if(previous==null)user.remove();else user.set(previous);
        }
    };
    static void install(ClassLoader loader)throws Exception{
        HookReflect.findAndHookMethod("com.android.server.wm.ActivityStarterImpl",loader,"resolveXSpaceIntent",
            HookReflect.findClass("com.android.server.wm.ActivityStarter$Request",loader),
            HookReflect.findClass("com.android.server.wm.ActivityTaskSupervisor",loader),scope);
    }
}
