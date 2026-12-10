import hashlib
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
from threading import Thread
from time import sleep
import webbrowser

import uvicorn


HOST = "127.0.0.1"
ROOT = Path(__file__).resolve().parents[1]
PORTS = range(8000, 8010)


def identifies_workspace(port, workspace):
    connection = HTTPConnection(HOST, port, timeout=0.5)
    try:
        connection.request("GET", "/api/health")
        response = connection.getresponse()
        return response.status == 200 and json.loads(response.read(2048)).get("workspace") == workspace
    except (OSError, ValueError, AttributeError):
        return False
    finally:
        connection.close()


def show_workspace(port):
    url = f"http://{HOST}:{port}/"
    print(f"SRDS Studio is ready at {url}", flush=True)
    if os.environ.get("SRDS_OPEN_BROWSER") != "0":
        webbrowser.open(url)


def main():
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Frontend files are missing. Extract the full portable ZIP or build the frontend.")
    os.chdir(ROOT)
    workspace = hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]
    os.environ["SRDS_LAUNCH_ID"] = workspace
    for port in PORTS:
        if identifies_workspace(port, workspace):
            show_workspace(port)
            return
    for port in PORTS:
        with socket.socket() as listener:
            try:
                listener.bind((HOST, port))
            except OSError:
                continue

            def open_when_ready():
                for _ in range(150):
                    if identifies_workspace(port, workspace):
                        show_workspace(port)
                        return
                    sleep(0.2)

            Thread(target=open_when_ready, daemon=True).start()
            app = uvicorn.Server(uvicorn.Config("backend.srds.server:app", host=HOST, port=port))
            app.run(sockets=[listener])
            if not app.started:
                raise SystemExit(1)
            return
    raise SystemExit("No free localhost port available between 8000 and 8009.")


if __name__ == "__main__":
    main()
