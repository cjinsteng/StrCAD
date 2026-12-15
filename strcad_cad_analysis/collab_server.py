"""StrCAD 서버 실행 — 로그인(계정·권한) · 관리자 페이지 · 현장조사 협업을 한 서버에서

  python collab_server.py                     # 포트 8780, 데이터 ~/.strcad/collab
  python collab_server.py --port 8780 --data D:\\StrCAD서버

· 처음 가입한 사람이 최고관리자가 됩니다 (PC 런처 › 로그인 › 회원가입, 서버 주소에 이 PC 주소).
· 관리자 페이지: 브라우저에서 http://이PC주소:8780/admin
· 다른 사람은 팀 코드로 가입하면 바로 사용, 팀 코드 없이 가입하면 관리자 승인 후 사용.
· 밖(현장)에서: 서버 PC와 직원 PC·휴대폰에 Tailscale 을 켜고, 아래 'Tailscale' 주소를 씁니다 (포트 개방 없음).
· 데이터(계정·기록·사진)는 --data 폴더의 strcad_collab.db 한 파일 → 사내 서버로 옮길 때 이 폴더만 복사.
"""
import argparse
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cad_analysis.collab import CollabServer  # noqa: E402


def tailscale_addr():
    """Tailscale 이 켜져 있으면 이 PC의 Tailscale 이름·IP (100.x.y.z)"""
    exe = shutil.which("tailscale") or next((p for p in (r"C:\Program Files\Tailscale\tailscale.exe",) if os.path.exists(p)), None)
    if not exe:
        return []
    out = []
    try:
        ip = subprocess.run([exe, "ip", "-4"], capture_output=True, text=True, timeout=5).stdout.strip().splitlines()
        out += [i.strip() for i in ip if i.strip()]
        import json
        st = json.loads(subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=5).stdout or "{}")
        dns = ((st.get("Self") or {}).get("DNSName") or "").rstrip(".")
        if dns:
            out.insert(0, dns.split(".")[0])          # MagicDNS 짧은 이름 (예: jin-pc)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return out


def main():
    ap = argparse.ArgumentParser(description="StrCAD 서버 (로그인 · 관리자 페이지 · 협업)")
    ap.add_argument("--port", type=int, default=8780)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--data", default=None, help="데이터 폴더 (기본: ~/.strcad/collab)")
    a = ap.parse_args()
    srv = CollabServer(a.data, a.port, a.host)
    info = srv.store.server_info()
    print("StrCAD 서버 — 로그인 · 관리자 페이지 · 현장조사 협업")
    print("  데이터  :", srv.store.path)
    for u in srv.urls():
        print("  사내 주소:", u)
    for t in tailscale_addr():
        print(f"  Tailscale: http://{t}:{a.port}/   ← 밖(현장)에서는 이 주소")
    print(f"  관리자   : {srv.urls()[-1]}admin   (브라우저)")
    print("  팀 코드  :", srv.team_code, "(가입할 때 넣으면 바로 사용 · 없으면 관리자 승인)")
    if info["first"]:
        print("\n  ★ 아직 계정이 없습니다. PC 런처 › 로그인 › 회원가입 으로 먼저 가입하면 최고관리자가 됩니다.")
    print("  종료: Ctrl+C")
    try:
        srv.start(background=False)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
