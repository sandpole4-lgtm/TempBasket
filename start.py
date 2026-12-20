"""Локальный запуск без активации окружения. Python 3.10+."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import webbrowser

BASE = Path(__file__).resolve().parent
os.chdir(BASE)
python = BASE / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
os.environ["PYTHONUTF8"] = "1"


def run(*args):
    subprocess.run([str(python), *args], check=True)


def open_page(port):
    for _ in range(40):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                webbrowser.open(f"http://127.0.0.1:{port}/")
                return
        except OSError:
            time.sleep(0.25)


def main():
    if sys.version_info < (3, 10):
        sys.exit("Установите Python 3.10 или новее. Проверено на Python 3.13.")
    if not python.exists():
        print("Создаю окружение в папке проекта…", flush=True)
        subprocess.run([sys.executable, "-m", "venv", ".venv"], check=True)
    run("-m", "pip", "install", "--no-index", "--find-links=packages", "-r", "requirements.txt")
    run("manage.py", "migrate", "--noinput")
    run("manage.py", "seed_demo")
    run("manage.py", "check")
    if "--check" in sys.argv:
        return
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 8000))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    print(f"Откройте http://127.0.0.1:{port}/   Остановка: Ctrl+C", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_page, args=(port,), daemon=True).start()
    run("manage.py", "runserver", f"127.0.0.1:{port}", "--noreload")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Сервер остановлен.")
