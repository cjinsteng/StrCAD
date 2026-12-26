package kr.strcad.survey;

import android.graphics.Color;
import android.os.Bundle;
import android.view.View;

import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    static volatile boolean visible = false;         // (v2.124) 앱을 보는 중이면 알림줄 대신 앱 안 창 (NoticeWorker)

    @Override public void onStart() { super.onStart(); visible = true; }
    @Override public void onStop() { visible = false; super.onStop(); }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(NearbyPlugin.class);          // (v2.81) 현장 실시간 협업 — 근처 기기 연결 (Nearby Connections)
        registerPlugin(GoogleAuthPlugin.class);      // (v2.82) 구글 로그인 (Credential Manager)
        registerPlugin(NoticePlugin.class);          // (v2.124) 관리자 수정요청 휴대폰 알림
        registerPlugin(MorningPlugin.class);         // (다음 버전) 일정관리 아침 알림
        super.onCreate(savedInstanceState);
        fitSystemBars();
    }

    // (v2.93) 가끔 시스템바 여백이 안 들어가 윗줄(메뉴 단추)이 상태바 밑으로 들어가는 경우 대비:
    //  앱으로 돌아올 때마다 · 화면이 붙은 뒤 한 번 더 여백을 다시 계산
    @Override
    public void onResume() {
        super.onResume();
        reapplyInsets();
    }

    private void reapplyInsets() {
        try {
            View host = (View) getBridge().getWebView().getParent();
            host.post(() -> ViewCompat.requestApplyInsets(host));
        } catch (Exception ignored) { /* 무시 */ }
    }

    // (v2.83) Android 15+ (target API 35/36) 는 화면이 상태바 · 내비게이션바 밑까지 그려짐(edge-to-edge 강제)
    //  → 웹뷰를 감싼 뷰에 시스템바 · 노치 · 키보드 높이만큼 여백을 줘서 예전처럼 가려지지 않게 함.
    //    여백 부분 색 = 앱 윗줄 색(#14213D), 상태바 글자는 흰색.
    private void fitSystemBars() {
        try {
            View web = getBridge().getWebView();
            View host = (View) web.getParent();
            host.setBackgroundColor(Color.parseColor("#14213D"));
            WindowCompat.getInsetsController(getWindow(), host).setAppearanceLightStatusBars(false);
            WindowCompat.getInsetsController(getWindow(), host).setAppearanceLightNavigationBars(false);
            ViewCompat.setOnApplyWindowInsetsListener(host, (v, wi) -> {
                Insets bars = wi.getInsets(WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
                Insets ime = wi.getInsets(WindowInsetsCompat.Type.ime());
                v.setPadding(bars.left, bars.top, bars.right, Math.max(bars.bottom, ime.bottom));
                return WindowInsetsCompat.CONSUMED;
            });
            ViewCompat.requestApplyInsets(host);
            host.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                @Override public void onViewAttachedToWindow(View v) { ViewCompat.requestApplyInsets(v); }
                @Override public void onViewDetachedFromWindow(View v) { }
            });
            web.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
                if (t != ot || b != ob) ViewCompat.requestApplyInsets(host);
            });
        } catch (Exception ignored) { /* 화면 여백 처리 실패해도 앱은 계속 */ }
    }
}
