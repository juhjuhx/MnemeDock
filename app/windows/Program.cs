using System;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;
using System.Text.RegularExpressions;

class Client : Form {
    const string Root="http://127.0.0.1:19435/";
    readonly WebView2 web=new WebView2 { Dock=DockStyle.Fill };
    string paired;
    void Home() {
        paired=null;
        web.NavigateToString(File.ReadAllText(Path.Combine(AppContext.BaseDirectory,"connect.html")));
    }
    protected override async void OnLoad(EventArgs e) {
        base.OnLoad(e);
        Text="MnemeDock QA";
        Width=1100;
        Height=760;
        Controls.Add(web);
        web.CreationProperties=new CoreWebView2CreationProperties {
            UserDataFolder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                        "MnemeDock-InternalQA"), IsInPrivateModeEnabled=true
        };
        try { await web.EnsureCoreWebView2Async(); }
        catch(Exception) { MessageBox.Show("請檢查 WebView2 Runtime"); Close(); return; }
        var core=web.CoreWebView2;
        core.Settings.AreHostObjectsAllowed=false;
        core.Settings.IsWebMessageEnabled=false;
        core.NewWindowRequested+=(s,a)=>a.Handled=true;
        core.PermissionRequested+=(s,a)=>a.State=CoreWebView2PermissionState.Deny;
        core.NavigationStarting+=(s,a)=>{
            if (a.Uri=="about:blank" && paired==null) return;
            if (a.Uri.StartsWith(Root,StringComparison.Ordinal)
                && Regex.IsMatch(a.Uri.Substring(Root.Length),"^app/[a-f0-9]{32}$")
                && (paired==null || paired==a.Uri)) { paired=a.Uri; return; }
            a.Cancel=true;
            if (a.Uri==Root+"disconnect") BeginInvoke((Action)Home);
        };
        core.NavigationCompleted+=async (s,a)=>{
            if (!a.IsSuccess && paired!=null && a.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled) {
                Text="MnemeDock · 連線失敗，請檢查隧道";
                Home();
            } else if (a.IsSuccess && paired!=null) Text="MnemeDock QA";
            else if (a.IsSuccess && Environment.GetEnvironmentVariable("MNEMEDOCK_CI_SMOKE")=="1") {
                var ready = await core.ExecuteScriptAsync("Boolean(document.querySelector('#pair'))");
                if (ready=="true" && !IsDisposed) Text="MnemeDock QA Ready";
            }
        };
        Home();
    }
    [STAThread] static void Main() {
        Application.EnableVisualStyles();
        Application.Run(new Client());
    }
}
