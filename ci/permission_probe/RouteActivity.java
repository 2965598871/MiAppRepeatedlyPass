package io.github.isxlan0.routingprobe;

import android.app.Activity;
import android.content.*;
import android.os.Bundle;
import android.widget.*;
import org.json.JSONObject;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** Two ordinary test packages exercise the real chooser and cross-user round trip. */
public final class RouteActivity extends Activity {
    private static final String CLIENT="io.github.isxlan0.routeclient", PROVIDER="io.github.isxlan0.routeprovider";
    private static final String CLASS="io.github.isxlan0.routingprobe.RouteActivity";
    private TextView text;
    private Intent pending;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);LinearLayout layout=new LinearLayout(this);layout.setOrientation(1);layout.setPadding(32,48,32,32);setContentView(layout);
        text=new TextView(this);text.setTextSize(22);layout.addView(text);
        Button request=new Button(this);request.setText("发起模拟登录");layout.addView(request);request.setOnClickListener(v->request());
        Button response=new Button(this);response.setText("完成模拟授权并回调");layout.addView(response);response.setOnClickListener(v->respond());
        handle(getIntent());
    }
    @Override protected void onNewIntent(Intent intent){super.onNewIntent(intent);setIntent(intent);handle(intent);}
    private void handle(Intent intent){
        int user=android.os.Process.myUid()/100000;
        text.setText((getPackageName().equals(CLIENT)?"登录发起端":"授权服务端")+" 用户="+user);
        if("probe.REQUEST".equals(intent.getAction())){pending=intent;record("request_received",intent.getStringExtra("nonce"),true);}
        if("probe.RESPONSE".equals(intent.getAction())){
            String nonce=intent.getStringExtra("nonce");
            boolean match=nonce!=null&&nonce.equals(getPreferences(0).getString("nonce",null));
            record("response_received",nonce,match);
        }
        if(intent.getBooleanExtra("request",false))request();
        if(intent.getBooleanExtra("respond",false))respond();
    }
    private void request(){
        String nonce=UUID.randomUUID().toString();getPreferences(0).edit().putString("nonce",nonce).commit();
        record("request_sent",nonce,true);
        try{startActivity(new Intent("probe.REQUEST").setComponent(new ComponentName(PROVIDER,CLASS)).putExtra("nonce",nonce));}
        catch(Exception e){record("error:"+e,nonce,false);}
    }
    private void respond(){
        if(pending==null){text.append("\n没有待处理的授权请求");return;}
        String nonce=pending.getStringExtra("nonce");record("response_sent",nonce,true);
        try{startActivity(new Intent("probe.RESPONSE").setComponent(new ComponentName(CLIENT,CLASS)).putExtra("nonce",nonce));}
        catch(Exception e){record("error:"+e,nonce,false);}
    }
    private void record(String event,String nonce,boolean match){
        text.append("\n"+event+" tokenMatch="+match);
        try{
            JSONObject report=new JSONObject().put("user",android.os.Process.myUid()/100000).put("uid",android.os.Process.myUid())
                .put("event",event).put("nonce",nonce).put("tokenMatch",match).put("time",System.currentTimeMillis());
            try(FileOutputStream out=openFileOutput("route.json",MODE_PRIVATE)){out.write(report.toString(2).getBytes(StandardCharsets.UTF_8));}
        }catch(Exception e){throw new IllegalStateException(e);}
    }
}
