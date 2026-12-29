package io.github.juhjuhx.mnemedock.internalqa;

import android.app.Activity;
import android.app.AlertDialog;
import android.net.ConnectivityManager;
import android.net.Network;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import android.security.keystore.*;
import android.util.Base64;
import java.io.*;
import java.net.*;
import java.security.*;
import java.security.cert.*;
import java.util.concurrent.*;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import javax.net.ssl.*;
import org.json.*;

public final class Phone extends Activity {
    private static final String ALIAS="MnemeDock.phone.1";
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private SharedPreferences prefs;
    private LinearLayout box;
    private String topic;
    private boolean jobs;
    private int generation;
    private static final int PAGE_SIZE=20;
    private int inboxOffset;
    private boolean inboxDetail;
    private boolean scanning, writing, inbox, qr2, offline, resumed;
    private String shared;
    private Network lastNetwork;
    private int reconnects;
    private float density;
    Capture editor;
    private final ConnectivityManager.NetworkCallback networks=new ConnectivityManager.NetworkCallback() {
        @Override public void onAvailable(Network network) {
            runOnUiThread(()->{
                boolean changed=lastNetwork!=null && !lastNetwork.equals(network);
                lastNetwork=network;
                if(resumed && (offline || changed) && !writing && editor==null && !scanning) {
                    reconnects=0;
                    load(null);
                }
            });
        }
    };

    private void receive(Intent intent) {
        if(!Intent.ACTION_SEND.equals(intent.getAction()) || !"text/plain".equals(intent.getType()))return;
        CharSequence content=intent.getCharSequenceExtra(Intent.EXTRA_TEXT);
        if(content==null || content.length()>12000 || editor!=null || writing || shared!=null) {
            Toast.makeText(this,"分享內容未加入。請先完成現有編輯，再分享 12,000 字以內的純文字。",Toast.LENGTH_LONG).show();
            return;
        }
        shared=content.toString();
        intent.removeExtra(Intent.EXTRA_TEXT);
    }
    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        receive(intent);
    }
    void execute(Runnable task) { io.execute(task); }


    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        prefs=getSharedPreferences("phone",MODE_PRIVATE);
        density=getResources().getDisplayMetrics().density;
        ScrollView page=new ScrollView(this);
        page.setFitsSystemWindows(true);
        box=new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(20*density);
        box.setPadding(pad,pad,pad,pad);
        page.addView(box);
        setContentView(page);
        Object retained=getLastNonConfigurationInstance();
        if(retained instanceof Capture.Draft && !prefs.contains("pending")) {
            screen("快速記錄");
            editor=new Capture(this,box,null,(Capture.Draft)retained);
        } else if(state==null) receive(getIntent());
        getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(networks);
    }

    // Keep unsent text in this process only. A pending write is never replayed.
    @Override public Object onRetainNonConfigurationInstance() {
        return editor!=null && !writing ? editor.snapshot() : null;
    }

    @Override protected void onResume() {
        super.onResume();
        resumed=true;
        reconnects=0;
        if(!scanning && !writing && editor==null) load(null);
    }
    @Override protected void onPause() {
        resumed=false;
        super.onPause();
    }

    TextView text(String message,int size) {
        TextView t=new TextView(this);
        t.setText(message);
        t.setTextSize(size);
        t.setPadding(0,16,0,16);
        box.addView(t);
        return t;
    }
    void button(String title,Runnable action) {
        Button b=new Button(this);
        b.setAllCaps(false);
        b.setText(title);
        int touch=(int)(48*density);
        b.setMinHeight(touch);
        b.setMinWidth(touch);
        b.setPadding((int)(12*density),(int)(8*density),(int)(12*density),(int)(8*density));
        b.setOnClickListener(v->action.run());
        box.addView(b);
    }
    private void screen(String title) {
        box.removeAllViews();
        text("MnemeDock  ·  "+title,23);
        ((View)box.getParent()).scrollTo(0,0);
    }
    private void scanMac() {
        if(prefs.contains("pending")) {
            Toast.makeText(this,"請先核對上次未確認的內容，再更換配對",Toast.LENGTH_LONG).show();
            return;
        }
        scanning=true;
        startActivityForResult(new Intent(this,Scan.class),7);
    }

    private void options() {
        boolean paired=prefs.contains("device");
        if(!paired)button("掃描 Mac 配對碼",this::scanMac);
        String qa="進入隔離測試版";
        String[] options=paired?new String[]{"掃描 Mac 配對碼","忘記這部 Mac",qa}:new String[]{qa};
        button("設定",()->new AlertDialog.Builder(this)
                .setTitle("設定")
                .setItems(options,(d,i)->{
                    if(!paired || i==2) {
                        startActivity(new Intent(this,Client.class));
                    } else if(i==0) {
                        scanMac();
                    } else {
                        new AlertDialog.Builder(this).setMessage("清除此手機的授權和未確認內容？已儲存的項目仍留在 Mac。")
                                .setNegativeButton("取消",null).setPositiveButton("忘記",(d2,w)->forget()).show();
                    }
                })
                .setNegativeButton("取消",null)
                .show());
    }
    @Override protected void onActivityResult(int code,int result,Intent data) {
        super.onActivityResult(code,result,data);
        if(code==Capture.PICK) {
            if(editor!=null)editor.selected(result,data);
            return;
        }
        if(code==7 && result==RESULT_OK && data!=null) {
            inbox=false; inboxOffset=0;
            topic=null; jobs=false;
            load(data.getStringExtra("qr"));
        } else scanning=false;
    }
    @Override protected void onDestroy() {
        getSystemService(ConnectivityManager.class).unregisterNetworkCallback(networks);
        generation++;
        io.shutdownNow();
        super.onDestroy();
    }
    @Override public void onBackPressed() {
        if(writing)return;
        if(editor!=null) { cancelEdit();return; }
        if(inbox && inboxDetail) { load(null);return; }
        if(topic!=null || jobs || inbox) { topic=null; jobs=false; inbox=false; load(null); }
        else finish();
    }

    private void forget() {
        ++generation;
        writing=true;
        screen("正在移除授權…");
        io.execute(()->{
            boolean cleared=prefs.edit().clear().commit();
            try {
                KeyStore store=KeyStore.getInstance("AndroidKeyStore");
                store.load(null);
                store.deleteEntry(ALIAS);
            } catch(Exception e) { cleared=false; }
            boolean ok=cleared;
            runOnUiThread(()->{
                writing=false;
                shared=null;
                topic=null; jobs=inbox=qr2=false; inboxOffset=0;
                if(!ok)Toast.makeText(this,"未能確認清除，請在 Mac 撤銷手機",Toast.LENGTH_LONG).show();
                load(null);
            });
        });
    }

    private void compose() {
        if(prefs.contains("pending")) { inbox=true; load(null); return; }
        screen("快速記錄");
        editor=new Capture(this,box,shared);
        shared=null;
    }

    void cancelEdit() {
        new AlertDialog.Builder(this).setMessage("捨棄尚未送出的內容？")
                .setNegativeButton("繼續編輯",null).setPositiveButton("捨棄",(d,w)->{
                    editor=null; load(null);
                }).show();
    }

    private void pending(JSONObject item) {
        text("尚未確認 · "+item.optString("title"),17);
        text("請先核對下方清單。重送沿用原編號，不另開任務。",15);
        button("以原編號重送",()->capture(item));
        button("清除本機待確認項目",()->new AlertDialog.Builder(this)
            .setMessage("清除此手機的待確認內容及重送編號？此操作無法取消主機已收到的工作。")
            .setNegativeButton("取消",null).setPositiveButton("清除",(d,w)->{
                prefs.edit().remove("pending").commit(); load(null);
            }).show());
    }

    private void showInbox(JSONArray rows,JSONObject pendingItem) {
        screen("收件匣");
        button("重新整理",()->load(null));
        button("回到對話清單",()->{inbox=false;load(null);});
        if(pendingItem!=null)pending(pendingItem);
        else button("快速記錄",this::compose);
        text("第 "+(inboxOffset/PAGE_SIZE+1)+" 頁",15);
        if(inboxOffset>0)button("較新記錄",()->{inboxOffset-=PAGE_SIZE;load(null);});
        if(rows.length()==PAGE_SIZE)button("較早記錄",()->{inboxOffset+=PAGE_SIZE;load(null);});
        if(rows.length()==0)text(inboxOffset==0?"目前沒有紀錄":"沒有更早的記錄",17);
        for(int i=0;i<rows.length();i++) {
            JSONObject item=rows.optJSONObject(i);
            if(item==null)continue;
            button(item.optString("status")+" · "+item.optString("title"),()->{
                if(item.has("body")) showItem(item,pendingItem);
                else load(null,item.optString("id"));
            });
        }
    }

    private void jobSummary(JSONObject row) {
        String state=row.optString("state");
        text(stateText(state)+" · "+state,17);
        text("工單 ID　"+row.optString("id"),16).setTextIsSelectable(true);
        text(row.optString("goal"),16);
        JSONObject receipt=row.optJSONObject("receipt");
        if(receipt==null)return;
        StringBuilder details=new StringBuilder();
        String[][] fields={{"exit_code","退出碼"},{"duration_s","執行秒數"},{"tracked_diff","檔案變更"},
                           {"status","回報狀態"},{"summary","摘要"},{"result","結果"}};
        for(String[] field:fields) {
            Object value=receipt.opt(field[0]);
            if(!(value instanceof String || value instanceof Number))continue;
            if(details.length()>0)details.append('\n');
            details.append(field[1]).append("　").append(value);
        }
        if(details.length()>0)text(details.toString(),16);
    }

    private String stateText(String state) {
        switch(state) {
            case "DRAFT": return "未批准";
            case "REQUESTED": return "待批准";
            case "LAUNCH_REPORTED": return "已交付執行器，請核對進度";
            case "WORKING":
            case "RUNNING": return "執行中";
            case "CANCELLED": return "已取消";
            case "REVIEW_PENDING": return "待回審";
            case "UNKNOWN_EXTERNAL_STATE": return "未知狀態，請勿重試";
            case "TURN_ENDED": return "回合已結束，請核對差異";
            case "DONE":
            case "COMPLETED": return "已完成";
            case "FAILED": return "已失敗";
            default: return "請到 Mac 核對狀態";
        }
    }

    private void showItem(JSONObject item,JSONObject pendingItem) {
        inboxDetail=true;
        screen(item.optString("title"));
        text(item.optString("status")+" · v"+item.optInt("version")+" · "+item.optString("kind"),16);
        button("回到收件匣",()->load(null));
        if("DRAFT".equals(item.optString("status")) && pendingItem==null)
            button("送交主機批准",()->{
                try {
                    JSONObject request=new JSONObject();
                    for(String key:new String[]{"id","title","kind","body"})
                        request.put(key,item.getString(key));
                    capture(request.put("submit",true));
                } catch(JSONException e) { text("草稿格式不符，請重新整理",16); }
            });
        text(item.optString("body"),17);
        if(!item.isNull("result"))text(item.optString("result"),17);
        text(item.optString("id"),14);
    }

    void capture(JSONObject item) {
        if(writing)return;
        if(item.optBoolean("submit")) {
            new AlertDialog.Builder(this).setTitle("送交主機批准")
                .setMessage(item.optString("title")+"\n"+item.optString("kind")+"\n\n只提交待批准內容，不自動執行或外送。")
                .setNegativeButton("取消",null).setPositiveButton("確認送交",(d,w)->save(item)).show();
        } else save(item);
    }

    private void save(JSONObject item) {
        if(writing)return;
        int run=++generation;
        writing=true;
        io.execute(()->{
            try {
                String[] device=unseal("device").split(":");
                if(!Endpoint.writable(device))throw new SecurityException();
                String payload=item.toString();
                if(prefs.contains("pending") && !unseal("pending").equals(payload))
                    throw new IOException();
                if(!prefs.edit().putString("pending",seal("pending",payload)).commit())throw new IOException();
                JSONObject response=new JSONObject(post(Endpoint.host(device),device[0],"/capture",device[1],item));
                if(!item.getString("id").equals(response.getString("id")))throw new IOException();
                prefs.edit().remove("pending").commit();
                runOnUiThread(()->{
                    if(run!=generation)return;
                    if(editor!=null)inboxOffset=0;
                    editor=null; inbox=true; writing=false;
                    load(null);
                });
            } catch(Exception e) {
                runOnUiThread(()->{
                    if(run!=generation)return;
                    writing=false;
                    if(prefs.contains("pending")) {
                        editor=null; inbox=true;
                        load(null);
                    } else Toast.makeText(this,"未儲存，請確認加密儲存空間",Toast.LENGTH_LONG).show();
                });
            }
        });
        screen("正在儲存…");
    }

    private void load(String qr) { load(qr,null); }

    private void load(String qr,String detail) {
        if(writing || editor!=null)return;
        int run=++generation;
        offline=false;
        if(qr==null && !prefs.contains("device")) {
            screen("連回你的 Mac");
            text("第一次連線",17);
            text("1. 讓手機與 Mac 連上同一個可互通的私人 Wi-Fi。",17);
            text("2. 在 Mac 開啟 MnemeDock，選「設定 → 配對手機」。",17);
            text("3. 允許相機，在 60 秒內掃碼。以後保持 Mac 工作台開啟，手機直接點 App。",17);
            options();
            return;
        }
        screen(qr==null?"正在接回…":"配對中…");
        inboxDetail=false;
        final int offset=inboxOffset;
        final String selected=topic;
        final boolean showJobs=jobs, showBox=inbox || prefs.contains("pending");
        io.execute(()->{
            try {
                if(qr!=null) {
                    if(!Endpoint.accepts(qr))throw new IOException();
                    String[] parts=qr.split(":");
                    boolean direct=parts[0].equals("MD3");
                    String address=direct?parts[1]:"127.0.0.1";
                    String pin=parts[parts.length-2];
                    String token=new JSONObject(post(address,pin,"/pair",parts[parts.length-1],new JSONObject())).getString("device");
                    if(!token.matches("[a-f0-9]{64}")) throw new IOException();
                    String encrypted=seal("device",pin+":"+token+":"+parts[0]+(direct?":"+address:""));
                    if(!prefs.edit().putString("device",encrypted).commit())throw new IOException();
                }
                String[] device=unseal("device").split(":");
                boolean canWrite=Endpoint.writable(device);
                JSONObject body=new JSONObject().put("op",showBox?"inbox":showJobs?"jobs":selected==null?"topics":"history");
                if(detail!=null)body.put("op","inbox_item").put("id",detail);
                else if(showBox)body.put("before",offset).put("summary",true);
                if(selected!=null && !showBox) body.put("topic",selected);
                JSONArray rows=readDevice(device,body);
                JSONObject pendingItem=prefs.contains("pending")?new JSONObject(unseal("pending")):null;
                runOnUiThread(()->{
                    if(run!=generation)return;
                    scanning=false;
                    reconnects=0;
                    qr2=canWrite;
                    if(shared!=null && qr2 && pendingItem==null) { compose(); return; }
                    if(detail!=null) {
                        JSONObject item=rows.optJSONObject(0);
                        if(rows.length()==1 && item!=null && detail.equals(item.optString("id")))
                            showItem(item,pendingItem);
                        else {
                            screen("找不到這筆記錄");
                            button("回到收件匣",()->load(null));
                        }
                        return;
                    }
                    if(showBox) { inbox=true; showInbox(rows,pendingItem);return; }
                    screen(showJobs?"工單與回執":selected==null?"最近對話":selected);
                    text(qr2?"已連線 · 任務由主機批准":"已連線 · 唯讀，重掃新版 Mac 配對碼可啟用收件匣",15);
                    button("重新整理",()->load(null));
                    button(showJobs || selected!=null?"回到對話清單":"工單與回執",()->{
                        jobs=!showJobs && selected==null; topic=null; load(null);
                    });
                    if(qr2 && selected==null && !showJobs) {
                        button("快速記錄",this::compose);
                        button("收件匣",()->{inboxOffset=0; inbox=true;load(null);});
                    }
                    if(rows.length()==0)text("目前沒有紀錄",17);
                    for(int i=0;i<rows.length();i++) {
                        JSONObject row=rows.optJSONObject(i);
                        if(showJobs && row!=null) {
                            jobSummary(row);
                        } else if(selected!=null && row!=null) {
                            text(row.optString("question"),18);
                            text(row.optString("answer"),16);
                        } else {
                            String name=rows.optString(i);
                            button(name,()->{ topic=name; load(null); });
                        }
                    }
                    options();
                });
            } catch(Exception e) {
                runOnUiThread(()->{
                    if(run!=generation)return;
                    scanning=false;
                    offline=qr==null && e instanceof IOException && !(e instanceof SSLException);
                    if(offline && reconnects<2) {
                        box.postDelayed(()->{
                            if(run==generation && resumed && offline && !writing && editor==null && !scanning)load(null);
                        },++reconnects*2500L);
                    }
                    screen(e instanceof SecurityException?"請重新掃碼":"無法連線");
                    if(e instanceof SSLException)text("無法核對這台 Mac 的憑證，已停止連線。請確認 Mac 身分，換證後再掃碼。",17);
                    else if(e instanceof SecurityException)text(qr!=null?"配對碼已使用或超過 60 秒，請在 Mac 取得新碼。":"手機授權已撤銷或失效。",17);
                    else text("請保持 Mac 工作台開啟，確認兩端連到同一個可互通的私人 Wi-Fi，並允許區域網路存取。",17);
                    if(prefs.contains("pending"))text("已保留待確認項目，不會自動重送。",15);
                    if(prefs.contains("device")) {
                        text("重新連線只讀取資料，不會重送任務。",14);
                        button("重新連線",()->load(null));
                    }
                    options();
                });
            }
        });
    }

    private SecretKey key() throws Exception {
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if(ks.containsAlias(ALIAS)) return (SecretKey)ks.getKey(ALIAS,null);
        KeyGenerator g=KeyGenerator.getInstance("AES","AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return g.generateKey();
    }
    private String seal(String slot,String s) throws Exception {
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE,key());
        if(!slot.equals("device"))c.updateAAD(slot.getBytes("UTF-8"));
        return Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+":"+
                Base64.encodeToString(c.doFinal(s.getBytes("UTF-8")),Base64.NO_WRAP);
    }
    private String unseal(String slot) throws Exception {
        String[] parts=prefs.getString(slot,"").split(":");
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(parts[0],0)));
        if(!slot.equals("device"))c.updateAAD(slot.getBytes("UTF-8"));
        return new String(c.doFinal(Base64.decode(parts[1],0)),"UTF-8");
    }

    private JSONArray readDevice(String[] device,JSONObject body) throws Exception {
        String address=Endpoint.host(device);
        try {
            return new JSONArray(post(address,device[0],"/read",device[1],body));
        } catch(IOException failure) {
            // Only rediscover for reads. Never repeat a pairing, draft or approval.
            if(device.length!=4)throw failure;
            String found=MacDiscovery.find(this,device[0]);
            if(found==null || address.equals(found))throw failure;
            JSONArray rows=new JSONArray(post(found,device[0],"/read",device[1],body));
            device[3]=found;
            prefs.edit().putString("device",seal("device",String.join(":",device))).commit();
            return rows;
        }
    }

    private static void verifyPin(X509Certificate cert,String pin) throws CertificateException {
        cert.checkValidity();
        try {
            StringBuilder hex=new StringBuilder();
            for(byte b:MessageDigest.getInstance("SHA-256").digest(cert.getEncoded()))
                hex.append(String.format(java.util.Locale.US,"%02x",b&255));
            if(!hex.toString().equals(pin))throw new CertificateException();
        } catch(GeneralSecurityException ex){throw new CertificateException(ex);}
    }

    private static String post(String address,String pin,String path,String secret,JSONObject obj) throws Exception {
        SSLContext tls=SSLContext.getInstance("TLS");
        tls.init(null,new TrustManager[]{new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                throw new CertificateException();
            }
            public void checkServerTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                if(chain==null || chain.length!=1)throw new CertificateException();
                verifyPin(chain[0],pin);
            }
        }},null);
        HttpsURLConnection c=(HttpsURLConnection)new URL("https://"+address+":19436"+path).openConnection(Proxy.NO_PROXY);
        c.setSSLSocketFactory(tls.getSocketFactory());
        // A LAN address is a locator. The QR-pinned leaf is the peer identity.
        c.setHostnameVerifier((host,session)->{
            if(!address.equals(host))return false;
            try {
                verifyPin((X509Certificate)session.getPeerCertificates()[0],pin);
                return true;
            } catch(Exception invalid){return false;}
        });
        c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(5000);
        c.setReadTimeout(15000);
        c.setUseCaches(false);
        c.setDoOutput(true);
        c.setRequestMethod("POST");
        c.setRequestProperty("Authorization","Bearer "+secret);
        c.setRequestProperty("Content-Type","application/json");
        byte[] data=obj.toString().getBytes("UTF-8");
        c.setFixedLengthStreamingMode(data.length);
        try {
            try(OutputStream out=c.getOutputStream()){out.write(data);}
            if(c.getResponseCode()==403)throw new SecurityException();
            if(c.getResponseCode()!=200)throw new IOException();
            try(InputStream in=c.getInputStream(); ByteArrayOutputStream bytes=new ByteArrayOutputStream()){
                byte[] buf=new byte[8192];
                for(int n;(n=in.read(buf))>0;){
                    if(bytes.size()+n>8000000)throw new IOException();
                    bytes.write(buf,0,n);
                }
                return bytes.toString("UTF-8");
            }
        } finally { c.disconnect(); }
    }
}
