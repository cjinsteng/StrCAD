package kr.strcad.survey;

import android.app.AlarmManager;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * 아침 알림: 시각이 되면 알림을 띄우고 다음 것을 맞춤. 휴대폰을 껐다 켜거나 앱을 업데이트하면 다시 맞춤.
 * 정확한 알람 권한을 쓰지 않으므로 정한 시각보다 조금(절전 중에는 더) 늦을 수 있음.
 */
public class MorningReceiver extends BroadcastReceiver {
    static final String PREF = "strcad_morning";
    static final String CH = "strcad_morning";
    static final String FIRE = "kr.strcad.survey.MORNING";
    static final int NID = 4713;
    static final long LATE = 5 * 3600 * 1000L;        // 휴대폰이 꺼져 있었으면 이만큼 늦은 것까지는 켰을 때 알림

    static SharedPreferences pref(Context c) { return c.getSharedPreferences(PREF, Context.MODE_PRIVATE); }

    @Override
    public void onReceive(Context c, Intent i) { due(c); next(c); }

    private static JSONArray items(Context c) {
        try { return new JSONArray(pref(c).getString("items", "[]")); } catch (JSONException e) { return new JSONArray(); }
    }

    /** 시각이 지났고 아직 안 띄운 것 가운데 마지막 하나 */
    private static void due(Context c) {
        long now = System.currentTimeMillis(), last = pref(c).getLong("last", 0);
        JSONArray a = items(c);
        JSONObject hit = null;
        for (int k = 0; k < a.length(); k++) {
            JSONObject o = a.optJSONObject(k);
            if (o == null) continue;
            long at = o.optLong("at");
            if (at <= now && at > last && now - at < LATE) hit = o;
        }
        if (hit == null) return;
        pref(c).edit().putLong("last", hit.optLong("at")).apply();
        show(c, hit.optString("title"), hit.optString("text"));
    }

    /** 다음 알림 시각을 맞춤 (없으면 맞춰 둔 것을 지움) */
    static void next(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        PendingIntent pi = PendingIntent.getBroadcast(c, NID, new Intent(c, MorningReceiver.class).setAction(FIRE),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        long now = System.currentTimeMillis(), at = 0;
        JSONArray a = items(c);
        for (int k = 0; k < a.length(); k++) {
            JSONObject o = a.optJSONObject(k);
            long t = o == null ? 0 : o.optLong("at");
            if (t > now && (at == 0 || t < at)) at = t;
        }
        if (at == 0) { am.cancel(pi); return; }
        if (Build.VERSION.SDK_INT >= 23) am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
        else am.set(AlarmManager.RTC_WAKEUP, at, pi);
    }

    static void show(Context c, String title, String text) {
        NotificationManagerCompat nm = NotificationManagerCompat.from(c);
        if (!nm.areNotificationsEnabled()) return;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CH, "아침 일정", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("오늘 갈 현장과 납품 기한을 아침에 알려 줍니다");
            nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(c, MainActivity.class).setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP).putExtra(MorningPlugin.EXTRA, true);
        PendingIntent pi = PendingIntent.getActivity(c, NID, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        try {
            nm.notify(NID, new NotificationCompat.Builder(c, CH)
                .setSmallIcon(android.R.drawable.ic_menu_my_calendar)
                .setContentTitle(title).setContentText(text.split("\n")[0])
                .setStyle(new NotificationCompat.BigTextStyle().bigText(text))
                .setPriority(NotificationCompat.PRIORITY_HIGH).setAutoCancel(true).setContentIntent(pi).build());
        } catch (SecurityException e) { /* 알림이 꺼져 있음 */ }
    }
}
