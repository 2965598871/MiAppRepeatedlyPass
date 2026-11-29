package io.github.isxlan0.miappxspace;

import java.io.*;
import java.util.*;
import java.util.zip.*;
import static io.github.isxlan0.miappxspace.DexModel.*;

/** Static dependencies added by the 1.0.8 permission and callback hooks. */
final class OtaHookContracts {
    static void instance(Map<String,Integer> required,String id){required.put("M:"+id,0);}
    static void statik(Map<String,Integer> required,String id){required.put("M:"+id,8);}
    static void field(Map<String,Integer> required,String id){required.put("F:"+id,0);}

    static Map<String,Integer> expected(String mode){
        Map<String,Integer> r=new LinkedHashMap<>();
        if(mode.equals("permissions-settings")){
            instance(r,"Lcom/android/settings/SettingsActivity;->getStartingFragmentClass(Landroid/content/Intent;)Ljava/lang/String;");
            instance(r,"Lcom/android/settings/spa/SpaAppBridgeActivity;->onCreate(Landroid/os/Bundle;)V");
            instance(r,"Lcom/android/settings/spa/SpaAppBridgeActivity$Companion;->getDestinationForApp(Ljava/lang/String;Landroid/content/Intent;)Ljava/lang/String;");
            instance(r,"Lcom/android/settings/applications/AppInfoBase;->retrieveAppEntry()Ljava/lang/String;");
            instance(r,"Lcom/android/settings/applications/AppInfoBase;->hasInteractAcrossUsersFullPermission()Z");
            String zen="Lcom/android/settings/applications/specialaccess/zenaccess/ZenAccessController;->";
            statik(r,zen+"hasAccess(Landroid/content/Context;Ljava/lang/String;)Z");
            statik(r,zen+"setAccess(Landroid/content/Context;Ljava/lang/String;Z)V");
            statik(r,zen+"deleteRules(Landroid/content/Context;Ljava/lang/String;)V");
            statik(r,zen+"getAutoApprovedPackages(Landroid/content/Context;)Ljava/util/Set;");
            r.put("C:Lcom/android/settings/applications/appinfo/DrawOverlayDetails;",0);
        }else if(mode.equals("routing-system")){
            instance(r,"Lcom/android/server/wm/ActivityStarterImpl;->resolveXSpaceIntent(Lcom/android/server/wm/ActivityStarter$Request;Lcom/android/server/wm/ActivityTaskSupervisor;)V");
            instance(r,"Lcom/android/server/wm/ActivityStarter$Request;->resolveActivity(Lcom/android/server/wm/ActivityTaskSupervisor;)I");
            instance(r,"Lcom/miui/server/xspace/XSpaceManagerServiceImpl;->resolveActivity(Landroid/content/Intent;Lcom/android/server/wm/ActivityTaskSupervisor;Ljava/lang/String;ILandroid/app/ProfilerInfo;III)Landroid/content/pm/ActivityInfo;");
            String request="Lcom/android/server/wm/ActivityStarter$Request;->";
            for(String name:new String[]{"callingUid","realCallingUid","userId"})field(r,request+name+":I");
            field(r,request+"intent:Landroid/content/Intent;");
            field(r,request+"callingPackage:Ljava/lang/String;");
        }else if(mode.equals("permissions-framework")){
            instance(r,"Landroid/app/Activity;->getActivityToken()Landroid/os/IBinder;");
            instance(r,"Landroid/app/IActivityManager;->getLaunchedFromUid(Landroid/os/IBinder;)I");
            instance(r,"Landroid/content/Intent;->removeLaunchSecurityProtection()V");
            instance(r,"Landroid/app/INotificationManager;->setNotificationPolicyAccessGrantedForUser(Ljava/lang/String;IZ)V");
            instance(r,"Landroid/app/INotificationManager;->getEnabledNotificationListeners(I)Ljava/util/List;");
            String service="Lcom/android/server/notification/NotificationManagerService;";
            field(r,"Lcom/android/server/notification/NotificationManagerService$Stub;->this$0:"+service);
            field(r,service+"->mConditionProviders:Lcom/android/server/notification/ConditionProviders;");
            field(r,service+"->mDpm:Landroid/app/admin/DevicePolicyManagerInternal;");
            field(r,service+"->mZenModeHelper:Lcom/android/server/notification/ZenModeHelper;");
            instance(r,"Lcom/android/server/notification/ManagedServices;->isPackageOrComponentAllowed(Ljava/lang/String;I)Z");
            instance(r,"Landroid/app/admin/DevicePolicyManagerInternal;->isActiveProfileOwner(I)Z");
            instance(r,"Landroid/app/admin/DevicePolicyManagerInternal;->isActiveDeviceOwner(I)Z");
            instance(r,"Lcom/android/server/notification/ZenModeHelper;->removeAutomaticZenRules(Landroid/os/UserHandle;Ljava/lang/String;ILjava/lang/String;I)Z");
        }else throw new IllegalArgumentException("Unknown hook contract group: "+mode);
        return r;
    }

    static void found(Map<String,Integer> required,Set<String> seen,String id,int flags,String detail,Properties report){
        Integer kind=required.get(id);if(kind==null)return;
        need(seen.add(id),"Duplicate hook dependency: "+id);
        if(!id.startsWith("C:"))need((flags&8)==kind,"Hook dependency static/instance mismatch: "+id);
        report.setProperty(id,"flags="+flags+detail);
        System.out.println("FOUND: "+id);
    }

    static void scan(String mode,List<File> files,Properties report)throws Exception{
        Map<String,Integer> required=expected(mode);Set<String> seen=new HashSet<>();
        Archive normalizer=new Archive();
        for(File file:files){
            report.setProperty("source."+file.getName()+".sha256",shaFile(file));
            Set<String> entriesSeen=new HashSet<>();int count=0;
            try(ZipFile zip=new ZipFile(file)){
                Enumeration<? extends ZipEntry> entries=zip.entries();
                while(entries.hasMoreElements()){
                    ZipEntry entry=entries.nextElement();if(!entry.getName().matches(DEX_NAME))continue;
                    need(entriesSeen.add(entry.getName()),"Duplicate DEX entry");count++;
                    byte[] data;try(InputStream in=zip.getInputStream(entry)){data=bytes(in,64*1024*1024);}
                    for(Cls cls:new Dex(data).classes){
                        found(required,seen,"C:"+cls.name,cls.flags,";parent="+cls.parent,report);
                        for(Field field:cls.fields)found(required,seen,"F:"+field.id(),field.flags,"",report);
                        for(Method method:cls.methods)if(required.containsKey("M:"+method.id())){
                            found(required,seen,"M:"+method.id(),method.flags,
                                ";canonical-shape="+normalizer.canonicalShape(method,false).hash,report);
                        }
                    }
                }
            }
            need(count>0,"No standard DEX in "+file);
        }
        Set<String> missing=new TreeSet<>(required.keySet());missing.removeAll(seen);
        need(missing.isEmpty(),"Missing 1.0.8 hook dependencies: "+missing);
        report.setProperty("dependency.count",Integer.toString(required.size()));
        report.setProperty("scope","Exact declared signatures, return/field types and static/instance checks; shapes are evidence, not behavior assertions");
        System.out.println("PASS: "+mode+" "+required.size()+" dependencies");
    }
}
