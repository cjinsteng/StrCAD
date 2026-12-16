"""한글(한컴오피스) 자동화 열기 — 어느 PC 에서나 되도록.

새 PC 에서 한글 변환이 안 되던 이유와 처리:
1. win32com 의 gencache(형식 정보 캐시)가 설치판에서 만들어지지 않거나 깨짐 → 캐시가 필요 없는 dynamic 방식부터 씀
2. 한글 '보안 모듈'(파일 접근 허용)이 등록되지 않은 PC 는 파일을 열 때 확인 창이 뜨는데, 한글 창을 숨기면
   그 창도 안 보여 멈추거나 실패 → 등록 안 된 PC 는 한글 창을 보이게 하고 [모두 허용]을 누르도록 안내
   (레지스트리 HKCU\\SOFTWARE\\HNC\\HwpAutomation\\Modules 에 등록된 이름을 찾아 씀)
3. 작업 스레드에서 부를 때 COM 초기화(CoInitialize)
"""
from __future__ import annotations

import os
import sys

MOD_KEY = r"SOFTWARE\HNC\HwpAutomation\Modules"


def security_modules():
    """레지스트리에 등록된 한글 보안 모듈 이름 (DLL 이 실제로 있는 것만)"""
    out = []
    if not sys.platform.startswith("win"):
        return out
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, MOD_KEY) as k:
            i = 0
            while True:
                try:
                    name, val, _t = winreg.EnumValue(k, i)
                except OSError:
                    break
                i += 1
                if isinstance(val, str) and os.path.exists(val):
                    out.append(name)
    except OSError:
        pass
    return out


def open_hwp(visible=False, log=print):
    """→ (한글 객체, 보안모듈 등록 여부). 한글을 못 열면 RuntimeError (이유 포함)"""
    try:
        import pythoncom
        pythoncom.CoInitialize()
    except Exception:       # noqa: BLE001
        pass
    try:
        import win32com.client as win32
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"한글 자동화(pywin32)를 쓸 수 없습니다: {e}")
    h, errs = None, []
    for how in ("dynamic", "dispatch", "gencache"):
        try:
            if how == "dynamic":
                from win32com.client import dynamic
                h = dynamic.Dispatch("HWPFrame.HwpObject")
            elif how == "dispatch":
                h = win32.Dispatch("HWPFrame.HwpObject")
            else:
                h = win32.gencache.EnsureDispatch("HWPFrame.HwpObject")
            break
        except Exception as e:  # noqa: BLE001
            errs.append(f"{how}: {e}")
    if h is None:
        raise RuntimeError("한글(한컴오피스)을 실행할 수 없습니다 — 이 PC 에 한글이 설치되어 있는지 확인하세요.\n" + " / ".join(errs))
    sec = False
    for name in security_modules() + ["FilePathCheckerModule", "FilePathCheckerModuleExample", "SecurityModule"]:
        try:
            if h.RegisterModule("FilePathCheckDLL", name):
                sec = True
                break
        except Exception:   # noqa: BLE001
            continue
    try:
        h.XHwpWindows.Item(0).Visible = bool(visible or not sec)
    except Exception:       # noqa: BLE001
        pass
    if not sec:
        log("  한글 보안 모듈이 등록되지 않은 PC — 한글 창에 '접근 허용' 질문이 나오면 [모두 허용]을 누르세요.")
    return h, sec


def close_hwp(h):
    if h is None:
        return
    try:
        h.Clear(1)
    except Exception:       # noqa: BLE001
        pass
    try:
        h.Quit()
    except Exception:       # noqa: BLE001
        pass
