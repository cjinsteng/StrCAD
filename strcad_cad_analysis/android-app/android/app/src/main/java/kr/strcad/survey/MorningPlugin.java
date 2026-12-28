package kr.strcad.survey;

import android.content.Context;
import android.content.Intent;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/**
 * 일정관리 아침 알림 — 앱이 만들어 준 글을 정해진 시각에 휴대폰이 스스로 띄움 (서버를 쓰지 않음).
 * JS (mobile/js/morning.js): Capacitor.Plugins.StrMorning.set({items: [{at, title, text}]}) · clear() · test({title, text}) · takeTap()
 * 알림 허용을 묻는 것은 StrNotice(NoticePlugin) 의 state() · ask() 를 같이 씀.
 */
@CapacitorPlugin(name = "StrMorning")
public class MorningPlugin extends Plugin {
    static final String EXTRA = "strcad_morning_tap";
    private static volatile boolean tapped = false;

    @Override
    public void load() { readTap(getActivity().getIntent()); }

    @Override
    protected void handleOnNewIntent(Intent intent) { super.handleOnNewIntent(intent); readTap(intent); }

    private static void readTap(Intent i) {
        if (i != null && i.getBooleanExtra(EXTRA, false)) { tapped = true; i.removeExtra(EXTRA); }
    }

    /** 앞으로 보낼 알림을 통째로 바꿈 */
    @PluginMethod
    public void set(PluginCall call) {
        JSArray items = call.getArray("items");
        if (items == null) { call.reject("값이 없습니다"); return; }
        Context c = getContext();
        MorningReceiver.pref(c).edit().putString("items", items.toString()).apply();
        MorningReceiver.next(c);
        call.resolve();
    }

    @PluginMethod
    public void clear(PluginCall call) {
        Context c = getContext();
        MorningReceiver.pref(c).edit().clear().apply();
        MorningReceiver.next(c);
        call.resolve();
    }

    /** 지금 한 번 보내 보기 */
    @PluginMethod
    public void test(PluginCall call) {
        MorningReceiver.show(getContext(), call.getString("title", "StrCAD"), call.getString("text", ""));
        call.resolve();
    }

    /** 알림을 눌러 들어왔나 (한 번 읽으면 지워짐) */
    @PluginMethod
    public void takeTap(PluginCall call) {
        JSObject r = new JSObject(); r.put("tapped", tapped); tapped = false; call.resolve(r);
    }
}
