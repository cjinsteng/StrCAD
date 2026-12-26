package kr.strcad.survey;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.provider.Settings;

import androidx.core.app.NotificationManagerCompat;
import androidx.work.Constraints;
import androidx.work.ExistingPeriodicWorkPolicy;
import androidx.work.NetworkType;
import androidx.work.PeriodicWorkRequest;
import androidx.work.WorkManager;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;

import java.util.concurrent.TimeUnit;

/**
 * (v2.124) 관리자 수정요청 휴대폰 알림 — 앱이 꺼져 있어도 NoticeWorker 가 15분쯤마다 서버에 물어보고 알림줄에 띄움.
 * JS (mobile/js/account.js › setupNotice): Capacitor.Plugins.StrNotice.start({url, key, token}) · stop() · state() · ask() · openSettings() · takeTap()
 */
@CapacitorPlugin(name = "StrNotice", permissions = {
    @Permission(alias = "notif", strings = { Manifest.permission.POST_NOTIFICATIONS })
})
public class NoticePlugin extends Plugin {
    static final String WORK = "strcad_notice";
    static final String EXTRA = "strcad_notice_tap";
    private static volatile boolean tapped = false;

    @Override
    public void load() { readTap(getActivity().getIntent()); }

    @Override
    protected void handleOnNewIntent(Intent intent) { super.handleOnNewIntent(intent); readTap(intent); }

    private static void readTap(Intent i) {
        if (i != null && i.getBooleanExtra(EXTRA, false)) { tapped = true; i.removeExtra(EXTRA); }
    }

    @PluginMethod
    public void start(PluginCall call) {
        String url = call.getString("url", ""), key = call.getString("key", ""), token = call.getString("token", "");
        if (url == null || !url.startsWith("https://") || token == null || token.isEmpty()) { call.reject("값이 없습니다"); return; }
        Context c = getContext();
        c.getSharedPreferences(NoticeWorker.PREF, Context.MODE_PRIVATE).edit()
            .putString("url", url).putString("key", key).putString("token", token).apply();
        PeriodicWorkRequest w = new PeriodicWorkRequest.Builder(NoticeWorker.class, 15, TimeUnit.MINUTES)
            .setConstraints(new Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build();
        WorkManager.getInstance(c).enqueueUniquePeriodicWork(WORK, ExistingPeriodicWorkPolicy.KEEP, w);
        call.resolve(stateObj());
    }

    @PluginMethod
    public void stop(PluginCall call) {
        Context c = getContext();
        WorkManager.getInstance(c).cancelUniqueWork(WORK);
        c.getSharedPreferences(NoticeWorker.PREF, Context.MODE_PRIVATE).edit().clear().apply();
        NoticeWorker.clear(c);
        call.resolve();
    }

    /** 답했거나 앱에서 확인 창을 봤을 때 알림줄에서 지움 */
    @PluginMethod
    public void clear(PluginCall call) { NoticeWorker.clear(getContext()); call.resolve(); }

    private JSObject stateObj() {
        JSObject r = new JSObject();
        r.put("enabled", NotificationManagerCompat.from(getContext()).areNotificationsEnabled());
        return r;
    }

    @PluginMethod
    public void state(PluginCall call) { call.resolve(stateObj()); }

    @PluginMethod
    public void ask(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33) { call.resolve(stateObj()); return; }
        requestPermissionForAlias("notif", call, "askCb");
    }

    @PermissionCallback
    private void askCb(PluginCall call) { call.resolve(stateObj()); }

    @PluginMethod
    public void openSettings(PluginCall call) {
        Intent i;
        if (Build.VERSION.SDK_INT >= 26) i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getContext().getPackageName());
        else i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.fromParts("package", getContext().getPackageName(), null));
        try { getActivity().startActivity(i); call.resolve(); } catch (Exception e) { call.reject("설정을 열 수 없습니다: " + e.getMessage()); }
    }

    /** 알림을 눌러 들어왔나 (한 번 읽으면 지워짐) */
    @PluginMethod
    public void takeTap(PluginCall call) {
        JSObject r = new JSObject(); r.put("tapped", tapped); tapped = false; call.resolve(r);
    }
}
