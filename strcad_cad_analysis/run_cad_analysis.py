"""StrCAD CAD Analysis — standalone launcher.

    python run_cad_analysis.py [plan.dxf]
    StrCAD.exe --selftest result.txt     (설치판 점검용: 모듈·리소스 확인 후 종료)

Launcher integration (launcher.py):
    from cad_analysis.app import open_window
    open_window(root)          # opens as Toplevel
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _selftest(out):
    lines = []
    try:
        from cad_analysis import __version__, theme  # noqa: F401
        from cad_analysis.ui import app
        from cad_analysis.building import check
        from cad_analysis.link import sync
        from cad_analysis.license import licensing, licensing_ui
        import ezdxf
        lines.append(f"version {__version__}")
        lines.append(f"ezdxf {ezdxf.__version__}")
        lines.append("license " + licensing.status().get("state", "?") + " · code " + licensing.machine_code())
        for rel in (("cad_analysis", "assets", "icon.ico"), ("mobile", "index.html"), ("mobile", "js", "app.js"),
                    ("mobile", "css", "theme.css"), ("mobile", "vendor", "sql-wasm.wasm"), ("mobile", "js", "sketch.js"), ("mobile", "vendor", "pdfjs", "pdf.min.js"),
                    ("samples",)):
            p = theme.resource(*rel)
            lines.append(f"{'OK' if os.path.exists(p) else 'MISSING'} {'/'.join(rel)}")
        try:
            import tkinterdnd2  # noqa: F401
            lines.append("OK tkinterdnd2")
        except Exception as e:  # noqa: BLE001
            lines.append(f"MISSING tkinterdnd2 {e}")
        try:
            import pypdfium2 as pdfium
            import pdfminer  # noqa: F401
            d = pdfium.PdfDocument.new()
            d.new_page(200, 100)
            im = d[0].render(scale=1).to_pil()
            lines.append(f"OK pdf {im.size}")
        except Exception as e:  # noqa: BLE001
            lines.append(f"MISSING pdf {e}")
        try:                                   # 협업 서버: 켜고 ping
            import tempfile
            import urllib.request
            from cad_analysis.link.collab import CollabServer
            srv = CollabServer(tempfile.mkdtemp(), 0, "127.0.0.1", log=lambda *a: None).start()
            port = srv.httpd.server_address[1]
            ok = b'"collab": true' in urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=5).read()
            srv.stop()
            lines.append("OK collab" if ok else "MISSING collab ping")
        except Exception as e:  # noqa: BLE001
            lines.append(f"MISSING collab {e}")
        r = check.rc_column_check(500, 500, 2000, 280, 60, "8-HD22", "HD10@300")
        lines.append("check " + str(check.summarize(r[0])))
    except Exception as e:  # noqa: BLE001
        import traceback
        lines.append("FAIL " + repr(e))
        lines.append(traceback.format_exc())
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        _selftest(sys.argv[2])
        sys.exit(0)
    from cad_analysis.ui.app import open_window  # noqa: E402
    open_window(path=sys.argv[1] if len(sys.argv) > 1 else None)
