#include <webkit2/webkit2.h>

static const char root[] = "http://127.0.0.1:19435/";
static char *page, *paired;

static void home(WebKitWebView *web) {
    g_clear_pointer(&paired,g_free);
    webkit_web_view_load_html(web,page,NULL);
}
static gboolean policy(WebKitWebView *web, WebKitPolicyDecision *decision,
                       WebKitPolicyDecisionType type, gpointer data) {
    if (type == WEBKIT_POLICY_DECISION_TYPE_RESPONSE) return FALSE;
    WebKitNavigationAction *action = webkit_navigation_policy_decision_get_navigation_action(
        WEBKIT_NAVIGATION_POLICY_DECISION(decision));
    const char *uri = webkit_uri_request_get_uri(webkit_navigation_action_get_request(action));
    if (type == WEBKIT_POLICY_DECISION_TYPE_NAVIGATION_ACTION) {
        if (!strcmp(uri,"about:blank") && !paired) return FALSE;
        if (g_str_has_prefix(uri,root) &&
            g_regex_match_simple("^app/[0-9a-f]{32}$",uri+strlen(root),0,0) &&
            (!paired || !strcmp(paired,uri))) {
            if (!paired) paired=g_strdup(uri);
            return FALSE;
        }
    }
    gboolean back = !strcmp(uri,"http://127.0.0.1:19435/disconnect");
    webkit_policy_decision_ignore(decision);
    if (back) home(web);
    return TRUE;
}
static gboolean failed(WebKitWebView *web, WebKitLoadEvent event, gchar *uri, GError *err, gpointer win) {
    if (err->code != WEBKIT_NETWORK_ERROR_CANCELLED && paired) {
        gtk_window_set_title(win,"MnemeDock · 連線失敗，請核對私人隧道");
        home(web);
    }
    return TRUE;
}
static void checked(GObject *object, GAsyncResult *result, gpointer win) {
    JSCValue *value=webkit_web_view_evaluate_javascript_finish(WEBKIT_WEB_VIEW(object),result,NULL);
    if (value && jsc_value_to_boolean(value)) g_print("MnemeDock QA Ready\n");
    g_clear_object(&value);
    gtk_widget_destroy(GTK_WIDGET(win));
}
static void ready(WebKitWebView *web, WebKitLoadEvent event, gpointer win) {
    if (event==WEBKIT_LOAD_FINISHED)
        webkit_web_view_evaluate_javascript(web,"Boolean(document.querySelector('#pair'))",
                                            -1,NULL,NULL,NULL,checked,win);
}
int main(int argc, char **argv) {
    gtk_init(&argc,&argv);
    if (!g_file_get_contents("/usr/share/mnemedock-qa/connect.html",&page,NULL,NULL)) return 1;
    GtkWidget *win=gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_title(GTK_WINDOW(win),"MnemeDock QA");
    gtk_window_set_default_size(GTK_WINDOW(win),1100,760);
    WebKitWebContext *ctx=webkit_web_context_new_ephemeral();
    GtkWidget *web=webkit_web_view_new_with_context(ctx);
    gtk_container_add(GTK_CONTAINER(win),web);
    g_signal_connect(web,"decide-policy",G_CALLBACK(policy),NULL);
    g_signal_connect(web,"load-failed",G_CALLBACK(failed),win);
    g_signal_connect(win,"destroy",G_CALLBACK(gtk_main_quit),NULL);
    if (!g_strcmp0(g_getenv("MNEMEDOCK_CI_SMOKE"),"1"))
        g_signal_connect(web,"load-changed",G_CALLBACK(ready),win);
    home(WEBKIT_WEB_VIEW(web));
    gtk_widget_show_all(win);
    gtk_main();
    return 0;
}
