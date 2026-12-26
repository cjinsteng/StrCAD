package kr.strcad.survey;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import androidx.annotation.NonNull;
import androidx.core.app.NotificationCompat;
import androidx.core.app.NotificationManagerCompat;
import androidx.work.WorkManager;
import androidx.work.Worker;
import androidx.work.WorkerParameters;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/**
 * (v2.124) 앱이 꺼져 있을 때 대기 중인 수정요청 확인 (서버 poll_notice) → 새 요청이면 알림 한 번.
 * 휴대폰이 절전 중이면 안드로이드가 확인을 늦출 수 있음 (즉시 알림이 아님).
 */
public class NoticeWorker extends Worker {
    static final String PREF = "strcad_notice";
    static final String CH = "strcad_notice";
    static final int NID = 4712;

    public NoticeWorker(@NonNull Context c, @NonNull WorkerParameters p) { super(c, p); }

    @NonNull
    @Override
    public Result doWork() {
        Context c = getApplicationContext();
        SharedPreferences sp = c.getSharedPreferences(PREF, Context.MODE_PRIVATE);
        String url = sp.getString("url", ""), key = sp.getString("key", ""), token = sp.getString("token", "");
        if (url.isEmpty() || token.isEmpty()) return Result.success();
        try {
            JSONObject r = post(url + "/rest/v1/rpc/poll_notice", key, new JSONObject().put("p_token", token));
            if (!token.equals(sp.getString("token", ""))) return Result.success();      // 묻는 사이 로그아웃 · 계정 바뀜
            if (!r.optBoolean("ok", false)) {                                            // 없는 번호 (탈퇴 · 다른 계정) → 그만 확인
                sp.edit().clear().apply(); clear(c);
                WorkManager.getInstance(c).cancelUniqueWork(NoticePlugin.WORK);
                return Result.success();
            }
            long id = r.isNull("id") ? 0 : r.optLong("id", 0);
            if (id == 0) { clear(c); return Result.success(); }
            if (id == sp.getLong("last", 0) || MainActivity.visible) return Result.success();   // 이미 알림 · 앱을 보는 중(앱 안 창이 뜸)
            if (show(c, r.optJSONArray("fields"))) sp.edit().putLong("last", id).apply();
        } catch (Exception e) { /* 인터넷 · 서버 문제 → 다음 차례에 다시 */ }
        return Result.success();
    }

    private static JSONObject post(String url, String key, JSONObject body) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        try {
            h.setConnectTimeout(15000); h.setReadTimeout(15000);
            h.setRequestMethod("POST"); h.setDoOutput(true);
            h.setRequestProperty("apikey", key); h.setRequestProperty("Content-Type", "application/json");
            h.getOutputStream().write(body.toString().getBytes(StandardCharsets.UTF_8));
            if (h.getResponseCode() != 200) throw new Exception("HTTP " + h.getResponseCode());
            ByteArrayOutputStream o = new ByteArrayOutputStream(); byte[] b = new byte[4096]; int n;
            try (InputStream in = h.getInputStream()) { while ((n = in.read(b)) > 0) o.write(b, 0, n); }
            return new JSONObject(o.toString("UTF-8"));
        } finally { h.disconnect(); }
    }

    private static String fieldTxt(JSONArray a) {
        StringBuilder s = new StringBuilder();
        for (int i = 0; a != null && i < a.length(); i++) {
            String k = a.optString(i), t = "org".equals(k) ? "소속" : "name".equals(k) ? "성함" : "birth".equals(k) ? "생년월일" : "phone".equals(k) ? "휴대폰" : null;
            if (t != null) s.append(s.length() > 0 ? " · " : "").append(t);
        }
        return s.length() > 0 ? s.toString() : "회원 정보";
    }

    private static boolean show(Context c, JSONArray fields) {
        NotificationManagerCompat nm = NotificationManagerCompat.from(c);
        if (!nm.areNotificationsEnabled()) return false;
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CH, "관리자 요청", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("관리자가 회원 정보 확인을 요청하면 알려 줍니다");
            nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(c, MainActivity.class).setAction(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP).putExtra(NoticePlugin.EXTRA, true);
        PendingIntent pi = PendingIntent.getActivity(c, NID, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        try {
            nm.notify(NID, new NotificationCompat.Builder(c, CH)
                .setSmallIcon(android.R.drawable.ic_menu_edit)
                .setContentTitle("StrCAD 회원 정보 수정요청")
                .setContentText("관리자가 " + fieldTxt(fields) + " 확인을 요청했습니다. 눌러서 확인하세요.")
                .setPriority(NotificationCompat.PRIORITY_HIGH).setAutoCancel(true).setContentIntent(pi).build());
            return true;
        } catch (SecurityException e) { return false; }
    }

    static void clear(Context c) { NotificationManagerCompat.from(c).cancel(NID); }
}
