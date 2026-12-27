/* SPDX-License-Identifier: MIT */
/*
 * lorawan-kiosk-browser - fullscreen WebKitGTK (6.0/GTK4) kiosk browser
 * for the LoRaWAN portal.
 *
 * Displays the portal HTTPS UI (default https://127.0.0.1/) on the
 * HDMI output under Weston. TLS errors are ignored because the portal
 * uses a self-signed certificate (its CA is downloadable from /ca.crt).
 * Failed loads (portal not up yet) are retried automatically.
 *
 * The URL can be overridden with the PORTAL_URL environment variable.
 * Input comes from the Wayland seat (USB keyboard/mouse via libinput).
 */
#include <gtk/gtk.h>
#include <webkit/webkit.h>

static const char *portal_url(void)
{
    const char *url = g_getenv("PORTAL_URL");
    return (url && *url) ? url : "https://127.0.0.1/";
}

static gboolean reload_cb(gpointer data)
{
    webkit_web_view_reload(WEBKIT_WEB_VIEW(data));
    return FALSE;
}

static gboolean on_load_failed(WebKitWebView *view, WebKitLoadEvent load_event,
                               const char *uri, GError *error, gpointer data)
{
    (void)load_event;
    (void)uri;
    (void)error;
    g_timeout_add_seconds(3, reload_cb, view);
    return TRUE; /* error handled */
}

static gboolean on_web_process_terminated(WebKitWebView *view,
                                          WebKitWebProcessTerminationReason reason,
                                          gpointer data)
{
    (void)reason;
    g_timeout_add_seconds(2, reload_cb, view);
    return TRUE;
}

static void activate(GtkApplication *app, gpointer user_data)
{
    GtkWidget *window;
    GtkWidget *view;
    WebKitNetworkSession *session;
    WebKitSettings *settings;

    window = gtk_application_window_new(app);
    gtk_window_set_decorated(GTK_WINDOW(window), FALSE);
    gtk_window_fullscreen(GTK_WINDOW(window));

    view = webkit_web_view_new();
    /* Portal uses a self-signed certificate served on localhost. */
    session = webkit_web_view_get_network_session(WEBKIT_WEB_VIEW(view));
    webkit_network_session_set_tls_errors_policy(session, WEBKIT_TLS_ERRORS_POLICY_IGNORE);

    settings = webkit_web_view_get_settings(WEBKIT_WEB_VIEW(view));
    /* Software rendering: reliable 2D canvas/charts without GPU accel. */
    g_object_set(settings,
                 "hardware-acceleration-policy", WEBKIT_HARDWARE_ACCELERATION_POLICY_NEVER,
                 "enable-developer-extras", FALSE,
                 NULL);

    g_signal_connect(view, "load-failed", G_CALLBACK(on_load_failed), NULL);
    g_signal_connect(view, "web-process-terminated",
                     G_CALLBACK(on_web_process_terminated), NULL);

    gtk_window_set_child(GTK_WINDOW(window), view);
    gtk_window_present(GTK_WINDOW(window));

    webkit_web_view_load_uri(WEBKIT_WEB_VIEW(view), portal_url());
}

int main(int argc, char *argv[])
{
    GtkApplication *app;
    int status;

    app = gtk_application_new("org.lorawan.kiosk", G_APPLICATION_DEFAULT_FLAGS);
    g_signal_connect(app, "activate", G_CALLBACK(activate), NULL);
    status = g_application_run(G_APPLICATION(app), argc, argv);
    g_object_unref(app);
    return status;
}
