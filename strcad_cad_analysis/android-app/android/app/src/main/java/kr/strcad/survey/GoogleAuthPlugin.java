package kr.strcad.survey;

import android.os.Build;
import android.os.CancellationSignal;
import android.provider.Settings;

import androidx.annotation.NonNull;
import androidx.credentials.ClearCredentialStateRequest;
import androidx.credentials.Credential;
import androidx.credentials.CredentialManager;
import androidx.credentials.CredentialManagerCallback;
import androidx.credentials.CustomCredential;
import androidx.credentials.GetCredentialRequest;
import androidx.credentials.GetCredentialResponse;
import androidx.credentials.exceptions.ClearCredentialException;
import androidx.credentials.exceptions.GetCredentialCancellationException;
import androidx.credentials.exceptions.GetCredentialException;
import androidx.credentials.exceptions.NoCredentialException;

import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption;
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential;

import java.util.concurrent.Executor;
import java.util.concurrent.Executors;

/**
 * (v2.82) 구글 로그인 — Android Credential Manager 'Sign in with Google'.
 * JS: Capacitor.Plugins.StrGoogleAuth.signIn({clientId: 웹 클라이언트 ID, nonce: sha256(원래 nonce) hex}) → {idToken, email, name}
 * idToken 은 Supabase Auth(grant_type=id_token)로 보내 로그인 세션을 받음 (mobile/js/account.js).
 */
@CapacitorPlugin(name = "StrGoogleAuth")
public class GoogleAuthPlugin extends Plugin {
    private final Executor exec = Executors.newSingleThreadExecutor();

    @PluginMethod
    public void signIn(PluginCall call) {
        String clientId = call.getString("clientId", "");
        String nonce = call.getString("nonce", null);
        if (clientId == null || clientId.isEmpty()) { call.reject("clientId 없음"); return; }
        GetSignInWithGoogleOption.Builder ob = new GetSignInWithGoogleOption.Builder(clientId);
        if (nonce != null && !nonce.isEmpty()) ob.setNonce(nonce);
        GetCredentialRequest req = new GetCredentialRequest.Builder().addCredentialOption(ob.build()).build();
        CredentialManager cm = CredentialManager.create(getContext());
        cm.getCredentialAsync(getActivity(), req, new CancellationSignal(), exec,
            new CredentialManagerCallback<GetCredentialResponse, GetCredentialException>() {
                @Override
                public void onResult(GetCredentialResponse res) {
                    Credential c = res.getCredential();
                    if (c instanceof CustomCredential && GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL.equals(c.getType())) {
                        try {
                            GoogleIdTokenCredential g = GoogleIdTokenCredential.createFrom(((CustomCredential) c).getData());
                            JSObject o = new JSObject();
                            o.put("idToken", g.getIdToken());
                            o.put("email", g.getId());
                            o.put("name", g.getDisplayName());
                            call.resolve(o);
                        } catch (Exception e) {
                            call.reject("구글 토큰 읽기 실패: " + e.getMessage());
                        }
                    } else {
                        call.reject("구글 계정이 아닌 로그인 정보");
                    }
                }

                @Override
                public void onError(@NonNull GetCredentialException e) {
                    String code = e instanceof GetCredentialCancellationException ? "CANCELED"
                        : e instanceof NoCredentialException ? "NO_CREDENTIAL" : "ERROR";
                    call.reject(e.getClass().getSimpleName() + ": " + e.getMessage(), code);
                }
            });
    }

    // (v2.84) 기기 수 제한용 기기 번호 — ANDROID_ID (앱 서명 키 + 기기마다 다르고, 앱을 지웠다 깔아도 같음)
    //   앱에서 한 번 더 SHA-256 으로 감춰서 서버에 보냄. model = 기기 이름 표시용 (예: samsung SM-X710)
    @PluginMethod
    public void deviceInfo(PluginCall call) {
        JSObject r = new JSObject();
        String id = null;
        try { id = Settings.Secure.getString(getContext().getContentResolver(), Settings.Secure.ANDROID_ID); } catch (Exception ignored) { }
        r.put("id", id == null ? "" : id);
        r.put("model", ((Build.MANUFACTURER == null ? "" : Build.MANUFACTURER) + " " + (Build.MODEL == null ? "" : Build.MODEL)).trim());
        call.resolve(r);
    }

    @PluginMethod
    public void signOut(PluginCall call) {
        CredentialManager.create(getContext()).clearCredentialStateAsync(new ClearCredentialStateRequest(), new CancellationSignal(), exec,
            new CredentialManagerCallback<Void, ClearCredentialException>() {
                @Override
                public void onResult(Void v) { call.resolve(); }

                @Override
                public void onError(@NonNull ClearCredentialException e) { call.resolve(); }
            });
    }
}
