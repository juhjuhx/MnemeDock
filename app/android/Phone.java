package io.github.juhjuhx.mnemedock.internalqa;

import android.app.Activity;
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
    private boolean scanning;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        prefs=getSharedPreferences("phone",MODE_PRIVATE);
        ScrollView page=new ScrollView(this);
        page.setFitsSystemWindows(true);
        box=new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(20*getResources().getDisplayMetrics().density);
        box.setPadding(pad,pad,pad,pad);
        page.addView(box);
        setContentView(page);
    }

    @Override protected void onResume() {
        super.onResume();
        if(!scanning) load(null);
    }

    private void text(String message,int size) {
        TextView t=new TextView(this);
        t.setText(message);
        t.setTextSize(size);
        t.setPadding(0,16,0,16);
        box.addView(t);
    }
    private void button(String title,Runnable action) {
        Button b=new Button(this);
        b.setAllCaps(false);
        b.setText(title);
        b.setOnClickListener(v->action.run());
        box.addView(b);
    }
    private void screen(String title) {
        box.removeAllViews();
        text("MnemeDock  ·  "+title,23);
        ((View)box.getParent()).scrollTo(0,0);
    }
    private void options() {
        button("掃描 Mac 配對碼",()->{
            scanning=true;
            startActivityForResult(new Intent(this,Scan.class),7);
        });
        if(prefs.contains("device")) button("忘記這部 Mac",()->{
            prefs.edit().clear().commit();
            topic=null; jobs=false;
            load(null);
        });
        button("進入隔離測試版",()->startActivity(new Intent(this,Client.class)));
    }
    @Override protected void onActivityResult(int code,int result,Intent data) {
        super.onActivityResult(code,result,data);
        if(code==7 && result==RESULT_OK && data!=null) {
            topic=null; jobs=false;
            load(data.getStringExtra("qr"));
        } else scanning=false;
    }
    @Override protected void onDestroy() {
        generation++;
        io.shutdownNow();
        super.onDestroy();
    }
    @Override public void onBackPressed() {
        if(topic!=null || jobs) { topic=null; jobs=false; load(null); }
        else finish();
    }

    private void load(String qr) {
        int run=++generation;
        if(qr==null && !prefs.contains("device")) {
            screen("連回你的 Mac");
            text("先連上私人通道，在 Mac 登入後按「配對手機」。掃一次，之後開啟就會接回。",17);
            options();
            return;
        }
        screen(qr==null?"正在接回…":"配對中…");
        final String selected=topic;
        final boolean showJobs=jobs;
        io.execute(()->{
            try {
                String[] device;
                if(qr!=null) {
                    if(!qr.matches("MD1:[a-f0-9]{64}:[a-f0-9]{48}")) throw new IOException();
                    String[] parts=qr.split(":");
                    String token=new JSONObject(post(parts[1],"/pair",parts[2],new JSONObject())).getString("device");
                    if(!token.matches("[a-f0-9]{64}")) throw new IOException();
                    seal(parts[1]+":"+token);
                }
                device=unseal().split(":");
                JSONObject body=new JSONObject().put("op",showJobs?"jobs":selected==null?"topics":"history");
                if(selected!=null) body.put("topic",selected);
                JSONArray rows=new JSONArray(post(device[0],"/read",device[1],body));
                runOnUiThread(()->{
                    if(run!=generation)return;
                    scanning=false;
                    screen(showJobs?"工單與回執":selected==null?"最近對話":selected);
                    text("已連線 · 唯讀",15);
                    button("重新整理",()->load(null));
                    button(showJobs || selected!=null?"回到對話清單":"工單與回執",()->{
                        jobs=!showJobs && selected==null; topic=null; load(null);
                    });
                    if(rows.length()==0)text("目前沒有紀錄",17);
                    for(int i=0;i<rows.length();i++) {
                        JSONObject row=rows.optJSONObject(i);
                        if(showJobs && row!=null) {
                            text(row.optString("state")+" · "+row.optString("id"),16);
                            text(row.optString("goal")+"\n"+row.optString("receipt"),16);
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
                    screen(e instanceof SecurityException?"請重新掃碼":"無法連線");
                    text("請確認 Mac 已登入、私人通道在線及配對碼有效。",17);
                    if(prefs.contains("device"))button("重新連線",()->load(null));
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
    private void seal(String s) throws Exception {
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE,key());
        String v=Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+":"+
                Base64.encodeToString(c.doFinal(s.getBytes("UTF-8")),Base64.NO_WRAP);
        if(!prefs.edit().putString("device",v).commit()) throw new IOException();
    }
    private String unseal() throws Exception {
        String[] parts=prefs.getString("device","").split(":");
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(parts[0],0)));
        return new String(c.doFinal(Base64.decode(parts[1],0)),"UTF-8");
    }

    private static String post(String pin,String path,String secret,JSONObject obj) throws Exception {
        SSLContext tls=SSLContext.getInstance("TLS");
        tls.init(null,new TrustManager[]{new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                throw new CertificateException();
            }
            public void checkServerTrusted(X509Certificate[] chain,String auth) throws CertificateException {
                if(chain==null || chain.length!=1)throw new CertificateException();
                chain[0].checkValidity();
                try {
                    StringBuilder hex=new StringBuilder();
                    for(byte b:MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded()))
                        hex.append(String.format(java.util.Locale.US,"%02x",b&255));
                    if(!hex.toString().equals(pin))throw new CertificateException();
                } catch(GeneralSecurityException ex){throw new CertificateException(ex);}
            }
        }},null);
        HttpsURLConnection c=(HttpsURLConnection)new URL("https://127.0.0.1:19436"+path).openConnection(Proxy.NO_PROXY);
        c.setSSLSocketFactory(tls.getSocketFactory());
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
