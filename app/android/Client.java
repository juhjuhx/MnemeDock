package io.github.juhjuhx.mnemedock.internalqa;

import android.app.Activity;
import android.os.Bundle;
import android.webkit.*;
import android.widget.Toast;
import java.io.*;

public final class Client extends Activity {
    private WebView web;
    private String page;
    private static final String ROOT = "http://127.0.0.1:19435/";
    private String paired;

    private void home() {
        paired = null;
        web.loadDataWithBaseURL(null, page, "text/html", "utf-8", null);
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        try (InputStream input = getAssets().open("connect.html");
             ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
            byte[] buf = new byte[4096];
            for (int n; (n=input.read(buf))>0;) bytes.write(buf,0,n);
            page = bytes.toString("UTF-8");
        } catch (IOException ex) { finish(); return; }
        web = new WebView(this);
        web.setOnApplyWindowInsetsListener((v,i)->{
            v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),
                         i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());
            return i;
        });
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        CookieManager.getInstance().setAcceptCookie(false);
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest req) {
                String url=req.getUrl().toString();
                if (!req.isForMainFrame()) return true;
                if (url.equals(ROOT+"disconnect")) { home(); return true; }
                if (url.startsWith(ROOT) && url.substring(ROOT.length()).matches("app/[a-f0-9]{32}")
                     && (paired==null || paired.equals(url))) {
                    paired=url;
                    return false;
                }
                return !url.equals("about:blank");
            }
            @Override public void onReceivedError(WebView v,WebResourceRequest req,WebResourceError error) {
                if (req.isForMainFrame() && paired!=null) {
                    home();
                    Toast.makeText(Client.this,"連線失敗，請核對私人隧道",Toast.LENGTH_LONG).show();
                }
            }
            @Override public void onPageFinished(WebView v,String url) { v.clearHistory(); }
        });
        setContentView(web);
        home();
    }

    @Override public void onBackPressed() {
        if (paired!=null) home(); else finish();
    }
    @Override protected void onDestroy() {
        if (web!=null) web.destroy();
        super.onDestroy();
    }
}
