"""
Dubai Water Treatment Plant (WTP) - Web Dashboard Launcher
Launches the FastAPI Dashboard with Live HiveMQ Telemetry, Interactive Controls, and CORS.
"""
import os
import sys
import socket

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WEBAPP_DIR = os.path.join(BASE_DIR, "docker-wtp-webapp")
sys.path.insert(0, WEBAPP_DIR)

def get_lan_ips():
    ips = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        primary = s.getsockname()[0]
        s.close()
        ips.append(primary)
    except Exception:
        pass
    try:
        hostname = socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass
    return ips if ips else ["127.0.0.1"]

if __name__ == "__main__":
    import uvicorn
    os.chdir(WEBAPP_DIR)
    port = int(os.getenv("PORT", 5000))
    host = os.getenv("HOST", "0.0.0.0")
    lan_ips = get_lan_ips()

    print("==================================================================")
    print("  🚀 Dubai WTP Real-Time Dashboard & Pump Controller Starting...  ")
    print(f"  🌐 Local Access:    http://localhost:{port}")
    for ip in lan_ips:
        print(f"  📡 Network Access:  http://{ip}:{port}")
    print("  🔓 CORS Enabled:    Allow all origins (*)")
    print("==================================================================")
    uvicorn.run("web_app:app", host=host, port=port, reload=False)
