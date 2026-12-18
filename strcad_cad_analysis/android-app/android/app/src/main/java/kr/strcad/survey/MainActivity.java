package kr.strcad.survey;

import android.os.Bundle;

import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    public void onCreate(Bundle savedInstanceState) {
        registerPlugin(NearbyPlugin.class);          // (v2.81) 현장 실시간 협업 — 근처 기기 연결 (Nearby Connections)
        super.onCreate(savedInstanceState);
    }
}
