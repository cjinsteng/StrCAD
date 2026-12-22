"""화면이 멈추지 않게 서버 일을 뒤에서 하기 (launcher.py · admin_window.py 가 같이 씀)."""
import threading
import tkinter as tk


def bg(widget, fn, done):
    """fn() 을 뒤에서 실행하고 끝나면 화면 쪽에서 done(결과, 오류). 기다리는 동안 widget 이 닫히면 done 은 부르지 않음."""
    box = []

    def run():
        try:
            box.append((fn(), None))
        except Exception as e:  # noqa: BLE001
            box.append((None, e))
    threading.Thread(target=run, daemon=True).start()

    def poll():
        try:
            if not widget.winfo_exists():
                return
            if box:
                done(*box[0])
            else:
                widget.after(80, poll)
        except tk.TclError:                          # 기다리는 동안 창이 닫힘
            pass
    widget.after(80, poll)
