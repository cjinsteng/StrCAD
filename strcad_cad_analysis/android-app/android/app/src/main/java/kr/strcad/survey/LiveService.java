package kr.strcad.survey;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;

import androidx.core.app.NotificationCompat;

/**
 * (v2.92) 실시간 협업 유지 — 앱을 닫거나(홈 버튼) 전화가 와도 연결이 끊기지 않게 '앞쪽 서비스'로 붙잡아 둠.
 *  · 알림줄에 "StrCAD 실시간 협업 중 · 방 1234" 표시 (누르면 앱으로)
 *  · CPU 만 깨워 둠(화면은 꺼져도 됨)
 *  · 주고받은 것(묶음 파일 · 연결)이 idleMin 분 동안 없으면 스스로 끝냄 → NearbyPlugin 이 방을 닫고 앱에 알림
 */
public class LiveService extends Service {
    static final String CH = "strcad_live";
    static final int NID = 4711;
    static volatile long lastActive = System.currentTimeMillis();
    static volatile long idleMs = 15L * 60 * 1000;
    static volatile Runnable onIdle = null;
    static volatile boolean running = false;

    static void touch() { lastActive = System.currentTimeMillis(); }

    static void start(Context ctx, String text, int idleMin) {
        idleMs = Math.max(1, idleMin) * 60L * 1000;
        touch();
        Intent i = new Intent(ctx, LiveService.class).putExtra("text", text);
        if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i); else ctx.startService(i);
    }

    static void stop(Context ctx) { ctx.stopService(new Intent(ctx, LiveService.class)); }

    private PowerManager.WakeLock wl;
    private final Handler h = new Handler(Looper.getMainLooper());
    private final Runnable check = new Runnable() {
        @Override public void run() {
            if (System.currentTimeMillis() - lastActive > idleMs) {
                Runnable r = onIdle;
                if (r != null) { try { r.run(); } catch (Exception ignore) { /* ignore */ } }
                stopSelf();
                return;
            }
            h.postDelayed(this, 30_000);
        }
    };

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String text = intent != null ? intent.getStringExtra("text") : null;
        if (text == null) text = "실시간 협업 중";
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (Build.VERSION.SDK_INT >= 26 && nm != null && nm.getNotificationChannel(CH) == null) {
            NotificationChannel c = new NotificationChannel(CH, "실시간 협업", NotificationManager.IMPORTANCE_LOW);
            c.setDescription("근처 팀원과 연결된 동안 표시됩니다");
            nm.createNotificationChannel(c);
        }
        Intent open = getPackageManager().getLaunchIntentForPackage(getPackageName());
        PendingIntent pi = open == null ? null : PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification n = new NotificationCompat.Builder(this, CH)
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth)
            .setContentTitle("StrCAD 실시간 협업 중")
            .setContentText(text + " · " + (idleMs / 60000) + "분 동안 주고받은 것이 없으면 자동 종료")
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(pi)
            .build();
        if (Build.VERSION.SDK_INT >= 29) startForeground(NID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
        else startForeground(NID, n);
        if (wl == null) {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null) { wl = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "strcad:live"); wl.setReferenceCounted(false); wl.acquire(4L * 60 * 60 * 1000); }
        }
        running = true;
        h.removeCallbacks(check);
        h.postDelayed(check, 30_000);
        return START_NOT_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        h.removeCallbacks(check);
        if (wl != null && wl.isHeld()) wl.release();
        wl = null;
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
