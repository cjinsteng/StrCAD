package kr.strcad.survey;

import android.Manifest;
import android.net.Uri;
import android.os.Build;
import android.os.ParcelFileDescriptor;
import android.view.WindowManager;

import androidx.annotation.NonNull;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;
import com.google.android.gms.common.api.ApiException;
import com.google.android.gms.nearby.Nearby;
import com.google.android.gms.nearby.connection.AdvertisingOptions;
import com.google.android.gms.nearby.connection.ConnectionInfo;
import com.google.android.gms.nearby.connection.ConnectionLifecycleCallback;
import com.google.android.gms.nearby.connection.ConnectionResolution;
import com.google.android.gms.nearby.connection.ConnectionsClient;
import com.google.android.gms.nearby.connection.ConnectionsStatusCodes;
import com.google.android.gms.nearby.connection.DiscoveredEndpointInfo;
import com.google.android.gms.nearby.connection.DiscoveryOptions;
import com.google.android.gms.nearby.connection.EndpointDiscoveryCallback;
import com.google.android.gms.nearby.connection.Payload;
import com.google.android.gms.nearby.connection.PayloadCallback;
import com.google.android.gms.nearby.connection.PayloadTransferUpdate;
import com.google.android.gms.nearby.connection.Strategy;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * (v2.81) StrCAD 현장 실시간 협업 — 근처 기기끼리 직접 연결 (Google Nearby Connections, P2P_STAR).
 * 방장(탭) = 알림(advertise), 참가자 = 찾기(discover) → 연결 요청 → 방장이 허락.
 * 작은 메시지 = 글자(BYTES), 바뀐 것 묶음(.strsx) = 파일(FILE). 인터넷 · 공유기 없이 블루투스 · Wi-Fi Direct.
 * JS: Capacitor.Plugins.StrNearby (mobile/js/live.js)
 */
@CapacitorPlugin(
    name = "StrNearby",
    permissions = {
        @Permission(alias = "loc", strings = { Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION }),
        @Permission(alias = "bt", strings = { "android.permission.BLUETOOTH_ADVERTISE", "android.permission.BLUETOOTH_CONNECT", "android.permission.BLUETOOTH_SCAN" }),
        @Permission(alias = "wifi", strings = { "android.permission.NEARBY_WIFI_DEVICES" }),
        @Permission(alias = "notif", strings = { "android.permission.POST_NOTIFICATIONS" })
    }
)
public class NearbyPlugin extends Plugin {
    private static final String SERVICE_ID = "kr.strcad.survey.live";
    private ConnectionsClient client;
    private final Map<Long, Payload> incomingFiles = new HashMap<>();
    private final Set<Long> outgoing = new HashSet<>();

    private final Set<String> connected = new HashSet<>();     // (v2.92) 지금 연결된 상대

    @Override
    public void load() {
        client = Nearby.getConnectionsClient(getContext());
        // (v2.92) 오래 주고받은 것이 없으면(LiveService) → 상대에게 알리고 방 닫기 → 앱(JS)에 'idle'
        LiveService.onIdle = () -> {
            try {
                if (!connected.isEmpty()) {
                    String j = "{\"t\":\"bye\",\"end\":true,\"idle\":true,\"why\":\"" + (LiveService.idleMs / 60000) + "분 동안 주고받은 것이 없어 실시간 협업을 끝냈습니다\"}";
                    client.sendPayload(new ArrayList<>(connected), Payload.fromBytes(j.getBytes(StandardCharsets.UTF_8)));
                }
            } catch (Exception ignore) { /* ignore */ }
            new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {
                client.stopAdvertising(); client.stopDiscovery(); client.stopAllEndpoints(); connected.clear(); keep(false);
                JSObject o = new JSObject();
                o.put("min", LiveService.idleMs / 60000);
                notifyListeners("idle", o);
            }, 600);
        };
    }

    // (v2.92) 앞쪽 서비스 켜기/끄기 — on, text("방 1234 · 방장"), idleMin(15)
    @PluginMethod
    public void service(PluginCall call) {
        try {
            if (Boolean.TRUE.equals(call.getBoolean("on", true))) LiveService.start(getContext(), call.getString("text", "실시간 협업 중"), call.getInt("idleMin", 15));
            else LiveService.stop(getContext());
            call.resolve();
        } catch (Exception e) { call.reject(String.valueOf(e.getMessage())); }
    }

    // (v2.92) 알림 권한 (Android 13+, 알림줄 표시용 — 없어도 연결 유지는 됨)
    @PluginMethod
    public void ensureNotif(PluginCall call) {
        if (Build.VERSION.SDK_INT < 33 || getPermissionState("notif") == PermissionState.GRANTED) { JSObject r = new JSObject(); r.put("granted", true); call.resolve(r); return; }
        requestPermissionForAlias("notif", call, "notifCb");
    }
    @PermissionCallback
    private void notifCb(PluginCall call) { JSObject r = new JSObject(); r.put("granted", getPermissionState("notif") == PermissionState.GRANTED); call.resolve(r); }

    // 실패 이유: "code 8034 STATUS_MISSING_PERMISSION_…" 형태 (JS 가 쉬운 말로 바꿔 보여 줌)
    private static String msg(Exception e) {
        if (e instanceof ApiException) {
            int c = ((ApiException) e).getStatusCode();
            return "code " + c + " " + ConnectionsStatusCodes.getStatusCodeString(c);
        }
        return String.valueOf(e.getMessage());
    }
    private static int code(Exception e) { return e instanceof ApiException ? ((ApiException) e).getStatusCode() : -1; }

    // ------------------------------------------------------------ 권한 (안드로이드 버전마다 다름)
    private String[] neededAliases() {
        List<String> a = new ArrayList<>();
        if (Build.VERSION.SDK_INT >= 31) a.add("bt");
        if (Build.VERSION.SDK_INT >= 33) a.add("wifi");
        if (Build.VERSION.SDK_INT <= 32) a.add("loc");
        return a.toArray(new String[0]);
    }

    private boolean allGranted() {
        for (String a : neededAliases()) if (getPermissionState(a) != PermissionState.GRANTED) return false;
        return true;
    }

    @PluginMethod
    public void ensurePerms(PluginCall call) {
        if (allGranted()) {
            JSObject r = new JSObject();
            r.put("granted", true);
            call.resolve(r);
            return;
        }
        requestPermissionForAliases(neededAliases(), call, "permsCb");
    }

    @PermissionCallback
    private void permsCb(PluginCall call) {
        JSObject r = new JSObject();
        r.put("granted", allGranted());
        call.resolve(r);
    }

    // ------------------------------------------------------------ 방장: 알리기
    @PluginMethod
    public void startHost(PluginCall call) {
        String name = call.getString("name", "host");
        AdvertisingOptions opt = new AdvertisingOptions.Builder().setStrategy(Strategy.P2P_STAR).build();
        client.stopDiscovery();                                  // (v2.89) 전에 참가하기를 하던 중이면 끄고
        client.stopAdvertising();
        client.startAdvertising(name, SERVICE_ID, connCb, opt)
            .addOnSuccessListener(v -> call.resolve())
            .addOnFailureListener(e -> call.reject(msg(e)));
    }

    @PluginMethod
    public void stopAdvertising(PluginCall call) {
        client.stopAdvertising();
        call.resolve();
    }

    // ------------------------------------------------------------ 참가자: 찾기 · 연결 요청
    @PluginMethod
    public void startDiscovery(PluginCall call) {
        DiscoveryOptions opt = new DiscoveryOptions.Builder().setStrategy(Strategy.P2P_STAR).build();
        client.stopAdvertising();                                // (v2.89) 방장을 하던 기기면 끄고 (같은 기기에서 둘 다 못 함)
        client.stopDiscovery();                                  //        이미 찾는 중이면 끄고 다시 (ALREADY_DISCOVERING 방지)
        client.startDiscovery(SERVICE_ID, discCb, opt)
            .addOnSuccessListener(v -> call.resolve())
            .addOnFailureListener(e -> call.reject(msg(e)));
    }

    private final EndpointDiscoveryCallback discCb = new EndpointDiscoveryCallback() {
        @Override
        public void onEndpointFound(@NonNull String id, @NonNull DiscoveredEndpointInfo info) {
            JSObject o = new JSObject();
            o.put("id", id);
            o.put("name", info.getEndpointName());
            notifyListeners("found", o);
        }

        @Override
        public void onEndpointLost(@NonNull String id) {
            JSObject o = new JSObject();
            o.put("id", id);
            notifyListeners("lost", o);
        }
    };

    @PluginMethod
    public void stopDiscovery(PluginCall call) {
        client.stopDiscovery();
        call.resolve();
    }

    @PluginMethod
    public void connect(PluginCall call) {
        String id = call.getString("id", "");
        String name = call.getString("name", "guest");
        client.requestConnection(name, id, connCb)
            .addOnSuccessListener(v -> call.resolve())
            .addOnFailureListener(e -> {
                // (v2.89) 이미 연결돼 있음 = 성공으로 봄
                if (code(e) == ConnectionsStatusCodes.STATUS_ALREADY_CONNECTED_TO_ENDPOINT) call.resolve();
                else call.reject(msg(e));
            });
    }

    private final ConnectionLifecycleCallback connCb = new ConnectionLifecycleCallback() {
        @Override
        public void onConnectionInitiated(@NonNull String id, @NonNull ConnectionInfo info) {
            LiveService.touch();
            JSObject o = new JSObject();
            o.put("id", id);
            o.put("name", info.getEndpointName());
            o.put("digits", info.getAuthenticationDigits());
            o.put("incoming", info.isIncomingConnection());
            notifyListeners("connReq", o);
        }

        @Override
        public void onConnectionResult(@NonNull String id, @NonNull ConnectionResolution res) {
            int code = res.getStatus().getStatusCode();
            if (code == ConnectionsStatusCodes.STATUS_OK) connected.add(id);
            LiveService.touch();
            JSObject o = new JSObject();
            o.put("id", id);
            o.put("ok", code == ConnectionsStatusCodes.STATUS_OK);
            o.put("code", code);
            notifyListeners("connResult", o);
        }

        @Override
        public void onDisconnected(@NonNull String id) {
            connected.remove(id);
            JSObject o = new JSObject();
            o.put("id", id);
            notifyListeners("disconnected", o);
        }
    };

    @PluginMethod
    public void accept(PluginCall call) {
        client.acceptConnection(call.getString("id", ""), payloadCb)
            .addOnSuccessListener(v -> call.resolve())
            .addOnFailureListener(e -> call.reject(msg(e)));
    }

    @PluginMethod
    public void reject(PluginCall call) {
        client.rejectConnection(call.getString("id", ""));
        call.resolve();
    }

    @PluginMethod
    public void disconnect(PluginCall call) {
        connected.remove(call.getString("id", ""));
        client.disconnectFromEndpoint(call.getString("id", ""));
        call.resolve();
    }

    @PluginMethod
    public void stop(PluginCall call) {
        client.stopAdvertising();
        client.stopDiscovery();
        client.stopAllEndpoints();
        connected.clear();
        keep(false);
        try { LiveService.stop(getContext()); } catch (Exception ignore) { /* ignore */ }
        cleanDir(new File(getContext().getCacheDir(), "live_in"));
        cleanDir(new File(getContext().getCacheDir(), "live"));
        call.resolve();
    }

    // ------------------------------------------------------------ 보내기 · 받기
    private List<String> ids(PluginCall call) {
        List<String> out = new ArrayList<>();
        JSArray a = call.getArray("ids");
        if (a != null) for (int i = 0; i < a.length(); i++) {
            try { out.add(a.getString(i)); } catch (Exception ignore) { /* skip */ }
        }
        return out;
    }

    @PluginMethod
    public void sendText(PluginCall call) {
        List<String> ids = ids(call);
        String t = call.getString("text", "");
        if (ids.isEmpty()) { call.resolve(); return; }
        client.sendPayload(ids, Payload.fromBytes(t.getBytes(StandardCharsets.UTF_8)))
            .addOnSuccessListener(v -> call.resolve())
            .addOnFailureListener(e -> call.reject(msg(e)));
    }

    // (v2.92) 파일은 상대마다 따로 보냄 — 한 Payload 를 여러 명에게 보내면 파일 읽는 위치를 같이 써서
    //   한 사람만 제대로 받고 나머지는 빈/깨진 파일을 받음 (5명 시험에서 '한 사람만 양방향' 문제)
    @PluginMethod
    public void sendFile(PluginCall call) {
        List<String> ids = ids(call);
        String uri = call.getString("uri", "");
        if (ids.isEmpty()) { call.resolve(); return; }
        String path = uri.startsWith("file:") ? Uri.parse(uri).getPath() : uri;
        File f = new File(path);
        LiveService.touch();
        final JSArray pids = new JSArray();
        final int[] left = { ids.size() };
        final String[] err = { null };
        for (String id : ids) {
            final Payload p;
            try { p = Payload.fromFile(f); } catch (FileNotFoundException e) { call.reject("file not found: " + uri); return; }
            outgoing.add(p.getId());
            pids.put(p.getId());
            client.sendPayload(id, p)
                .addOnCompleteListener(t -> {
                    if (!t.isSuccessful() && t.getException() != null) err[0] = msg(t.getException());
                    synchronized (left) {
                        if (--left[0] == 0) {
                            if (err[0] != null && err[0].length() > 0 && ids.size() == 1) { call.reject(err[0]); return; }
                            JSObject r = new JSObject();
                            r.put("pid", pids.length() > 0 ? pids.opt(0) : null);
                            r.put("pids", pids);
                            if (err[0] != null) r.put("partial", err[0]);
                            call.resolve(r);
                        }
                    }
                });
        }
    }

    private final PayloadCallback payloadCb = new PayloadCallback() {
        @Override
        public void onPayloadReceived(@NonNull String id, @NonNull Payload p) {
            if (p.getType() == Payload.Type.FILE) LiveService.touch();          // (v2.92) 묶음을 받으면 '주고받음'
            if (p.getType() == Payload.Type.BYTES) {
                byte[] b = p.asBytes();
                JSObject o = new JSObject();
                o.put("id", id);
                o.put("text", new String(b == null ? new byte[0] : b, StandardCharsets.UTF_8));
                notifyListeners("msg", o);
            } else if (p.getType() == Payload.Type.FILE) {
                incomingFiles.put(p.getId(), p);
            }
        }

        @Override
        public void onPayloadTransferUpdate(@NonNull String id, @NonNull PayloadTransferUpdate u) {
            long pid = u.getPayloadId();
            int st = u.getStatus();
            Payload p = incomingFiles.get(pid);
            boolean out = outgoing.contains(pid);
            if (p == null && !out) return;                     // 글자 메시지 진행은 무시
            JSObject o = new JSObject();
            o.put("id", id);
            o.put("pid", pid);
            o.put("bytes", u.getBytesTransferred());
            o.put("total", u.getTotalBytes());
            o.put("status", st);
            o.put("out", out);
            if (st != PayloadTransferUpdate.Status.IN_PROGRESS) {
                if (p != null) {
                    incomingFiles.remove(pid);
                    if (st == PayloadTransferUpdate.Status.SUCCESS) {
                        String path = saveIncoming(p);
                        if (path != null) {
                            o.put("path", path);
                            o.put("size", new File(path).length());
                            notifyListeners("file", o);
                            return;
                        }
                        o.put("status", PayloadTransferUpdate.Status.FAILURE);   // (v2.90) 받았는데 꺼내지 못함 → JS 가 다시 보내 달라고 함
                        o.put("why", lastSaveErr);
                    }
                }
                if (out) outgoing.remove(pid);
            }
            notifyListeners("progress", o);
        }
    };

    // (v2.90) 받은 파일 꺼내기 — Google 안내대로 asUri() + ContentResolver 로 처음부터 읽음.
    //   (예전: asParcelFileDescriptor() 로 읽었는데, Nearby 가 쓰고 난 뒤 읽는 위치가 파일 끝에 있어 빈 파일 → '.strsx 가 아닙니다')
    private String lastSaveErr = "";
    private String saveIncoming(Payload p) {
        Payload.File f = p.asFile();
        if (f == null) { lastSaveErr = "no file"; return null; }
        File dir = new File(getContext().getCacheDir(), "live_in");
        //noinspection ResultOfMethodCallIgnored
        dir.mkdirs();
        File outF = new File(dir, p.getId() + ".strsx");
        Uri u = null;
        try { u = f.asUri(); } catch (Throwable ignore) { /* 옛 Play 서비스 */ }
        long n = 0;
        InputStream in = null;
        ParcelFileDescriptor pfd = null;
        try {
            if (u != null) in = getContext().getContentResolver().openInputStream(u);
            if (in == null) {
                pfd = f.asParcelFileDescriptor();
                if (pfd == null) { lastSaveErr = "no fd"; return null; }
                FileInputStream fis = new FileInputStream(pfd.getFileDescriptor());
                try { fis.getChannel().position(0); } catch (Exception ignore) { /* 처음으로 못 돌리면 그대로 */ }
                in = fis;
            }
            try (OutputStream os = new FileOutputStream(outF)) {
                byte[] buf = new byte[65536];
                int k;
                while ((k = in.read(buf)) > 0) { os.write(buf, 0, k); n += k; }
            }
        } catch (Exception e) {
            lastSaveErr = String.valueOf(e.getMessage());
            return null;
        } finally {
            try { if (in != null) in.close(); } catch (Exception ignore) { /* ignore */ }
            try { if (pfd != null) pfd.close(); } catch (Exception ignore) { /* ignore */ }
        }
        if (n <= 0) { lastSaveErr = "empty (0 bytes)"; return null; }
        long want = f.getSize();
        if (want > 0 && n != want) { lastSaveErr = "size " + n + " / " + want; return null; }
        // Nearby 가 다운로드 폴더에 만든 원래 파일은 지움
        try { if (u != null) getContext().getContentResolver().delete(u, null, null); } catch (Throwable ignore) { /* 지우지 못하면 그대로 */ }
        return outF.getAbsolutePath();
    }

    private static void cleanDir(File dir) {
        File[] fs = dir.listFiles();
        if (fs == null) return;
        for (File x : fs) {
            //noinspection ResultOfMethodCallIgnored
            x.delete();
        }
    }

    // ------------------------------------------------------------ 화면 꺼짐 막기 (방장 · 연결 중)
    @PluginMethod
    public void keepAwake(PluginCall call) {
        keep(Boolean.TRUE.equals(call.getBoolean("on", true)));
        call.resolve();
    }

    private void keep(boolean on) {
        if (getActivity() == null) return;
        getActivity().runOnUiThread(() -> {
            if (on) getActivity().getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            else getActivity().getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
    }
}
