"""SaklazKobi - başlatıcı. Çift tıklayın veya `python SaklazKobi.py` çalıştırın."""
import sys
import threading
import webbrowser

from erp import server


def main():
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        srv, url = server.run()
    except OSError as ex:
        print("Program başlatılamadı (port kullanımda olabilir, program zaten açık olabilir):", ex)
        webbrowser.open("http://127.0.0.1:8765/")
        input("Kapatmak için Enter'a basın...")
        return
    if "--tarayicisiz" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
