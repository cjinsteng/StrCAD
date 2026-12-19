// StrCAD 이용권 서명 함수 (Supabase Edge Function 이름: license) — v2.82 · v2.83 무료 체험(trial) · v2.84 기기 수 제한
// 앱 → POST /functions/v1/license  (Authorization: Bearer <로그인 토큰>, apikey: <공개 키>)
//   body {name?, org?, dev, dev_label}  →  {status, license}   (기기 수 초과면 409 {status, device:{code:'device_limit', devices…}})
// license = base64url(내용 JSON) + "." + base64url(Ed25519 서명) — 앱에 든 공개 키로 확인 (현장 오프라인에서도 등급 유지)
// 비밀값: LICENSE_PRIVATE_KEY (PKCS8 DER 를 base64 한 한 줄) — Edge Functions › Secrets 에 넣기
// 외부 패키지 없음 (fetch + WebCrypto)

const CORS: Record<string, string> = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const json = (o: unknown, status = 200) =>
  new Response(JSON.stringify(o), { status, headers: { ...CORS, "Content-Type": "application/json; charset=utf-8" } });

const b64dec = (s: string) => Uint8Array.from(atob(s.trim()), (c) => c.charCodeAt(0));
const b64url = (u: Uint8Array) => btoa(String.fromCharCode(...u)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const enc = new TextEncoder();

let keyP: Promise<CryptoKey> | null = null;
function privKey(): Promise<CryptoKey> {
  if (!keyP) {
    const raw = Deno.env.get("LICENSE_PRIVATE_KEY");
    if (!raw) throw new Error("LICENSE_PRIVATE_KEY 비밀값이 없습니다 (Edge Functions › Secrets)");
    keyP = crypto.subtle.importKey("pkcs8", b64dec(raw), { name: "Ed25519" }, false, ["sign"]);
  }
  return keyP;
}
async function sign(payload: Record<string, unknown>): Promise<string> {
  const body = b64url(enc.encode(JSON.stringify(payload)));
  const sig = new Uint8Array(await crypto.subtle.sign({ name: "Ed25519" }, await privKey(), enc.encode(body)));
  return `${body}.${b64url(sig)}`;
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: CORS });
  try {
    const url = Deno.env.get("SUPABASE_URL") ?? "";
    const auth = req.headers.get("Authorization") ?? "";
    const apikey = req.headers.get("apikey") ?? Deno.env.get("SUPABASE_ANON_KEY") ?? "";
    if (!auth.startsWith("Bearer ")) return json({ error: "로그인이 필요합니다" }, 401);
    const H = { Authorization: auth, apikey, "Content-Type": "application/json" };

    // 로그인 토큰 확인 (Supabase Auth 에 물어봄)
    const ur = await fetch(`${url}/auth/v1/user`, { headers: H });
    if (!ur.ok) return json({ error: "로그인이 만료되었습니다 — 다시 로그인하세요" }, 401);
    const user = await ur.json();

    const body = await req.json().catch(() => ({}));
    const rr = await fetch(`${url}/rest/v1/rpc/my_status`, {
      method: "POST", headers: H, body: JSON.stringify({ p_name: body?.name ?? null, p_org: body?.org ?? null }),
    });
    const st = await rr.json();
    if (!rr.ok) return json({ error: st?.message ?? "상태 확인 실패" }, 400);

    // (v2.84) 이 기기로 써도 되나 — 기기 수 넘으면 이용권 안 줌
    const dev = String(body?.dev ?? "").slice(0, 80);
    const cr = await fetch(`${url}/rest/v1/rpc/claim_device`, {
      method: "POST", headers: H, body: JSON.stringify({ p_dev: dev, p_label: body?.dev_label ?? null }),
    });
    const cl = await cr.json();
    if (!cr.ok) return json({ error: cl?.message ?? "기기 확인 실패" }, 400);
    if (!cl.ok) return json({ status: st, device: cl, error: cl.error ?? "기기 수 초과" }, 409);

    const now = Math.floor(Date.now() / 1000);
    const days = Math.min(30, Math.max(1, Number(st.offline_days) || 3));
    let exp = now + days * 86400;
    if (st.plan === "pro" && st.source === "coupon" && st.pro_until) exp = Math.min(exp, Math.floor(Date.parse(st.pro_until) / 1000));
    if (st.plan === "trial" && st.trial_until) exp = Math.min(exp, Math.floor(Date.parse(st.trial_until) / 1000));   // (v2.83) 무료 체험은 끝나는 날까지
    const lic = await sign({
      v: 1, sub: user.id, email: st.email, name: st.name ?? "", plan: st.plan, src: st.source,
      adm: !!st.is_admin, enf: String(st.enforce ?? "0"), pu: st.pro_until ?? null, tu: st.trial_until ?? null,
      dev: dev || null, pf: !!st.profile_ok, iat: now, exp,
    });
    return json({ status: st, license: lic });
  } catch (e) {
    return json({ error: String((e as Error)?.message ?? e) }, 400);
  }
});
