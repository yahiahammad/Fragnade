"""Start Fragnade: python run.py [--lan [IP]] [--port 8000] [--no-browser] [--data DIR] [--no-fragrantica-fetch]

Uses the project's .venv, builds the web app when its sources changed, then serves
everything on http://127.0.0.1:<port> by default, or the selected private interface with --lan.
"""
import argparse
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
WEB = ROOT / "web"


def in_venv():
    return Path(sys.prefix).resolve() == (ROOT / ".venv").resolve()


def setup_venv():
    """First run on a new machine: create .venv, install packages and the fetch browser."""
    print("First run: installing what Fragnade needs. This takes a few minutes…")
    venv = ROOT / ".venv"
    scrapling = VENV_PY.parent / ("scrapling.exe" if os.name == "nt" else "scrapling")
    try:
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
        subprocess.run([str(VENV_PY), "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")], check=True)
        subprocess.run([str(scrapling), "install"], check=True)
    except (subprocess.CalledProcessError, OSError) as error:
        shutil.rmtree(venv, ignore_errors=True)  # a half-made .venv would be skipped next time
        sys.exit(f"Setup failed ({error}). Check your internet connection and Python 3.13, then run this again.")


def build_web():
    dist = WEB / "dist" / "index.html"
    sources = [p for p in (WEB / "src").rglob("*") if p.is_file()] + [WEB / "index.html", WEB / "package.json"]
    if dist.exists() and dist.stat().st_mtime >= max(p.stat().st_mtime for p in sources):
        return
    npm = shutil.which("npm")
    if not npm:
        sys.exit("The web app needs building and npm wasn't found. Install Node.js (https://nodejs.org), then run this again.")
    if not (WEB / "node_modules").exists():
        print("Installing web dependencies (first run only)…")
        subprocess.run([npm, "install", "--no-audit", "--no-fund"], cwd=WEB, check=True)
    print("Building the web app…")
    subprocess.run([npm, "run", "build"], cwd=WEB, check=True)


def main():
    ap = argparse.ArgumentParser(description="Run Fragnade")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--lan", nargs="?", const="auto", metavar="IP", help="allow phones on your Wi-Fi; optionally specify this computer's private IPv4 address")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--data", help="folder for the database and page cache (default: ./data)")
    ap.add_argument("--no-fragrantica-fetch", action="store_true", help="start with Fragrantica fetching paused (can be enabled in the app)")
    args = ap.parse_args()
    if args.data:
        os.environ["FRAGNADE_DATA"] = str(Path(args.data).resolve())
    if args.no_fragrantica_fetch:
        os.environ["FRAGNADE_NO_FRAGRANTICA_FETCH"] = "1"

    if not in_venv():
        if not VENV_PY.exists():
            setup_venv()
        sys.exit(subprocess.call([str(VENV_PY), __file__, *sys.argv[1:]]))

    from fragnade.db import data_dir
    # Fragrantica's permission was given to the owner, so other copies start paused unless this file exists.
    if not (data_dir() / "fragrantica-allowed").exists():
        os.environ["FRAGNADE_NO_FRAGRANTICA_FETCH"] = "1"
    build_web()
    from fragnade.network import lan_address, private_address
    host = "127.0.0.1"
    if args.lan:
        try:
            host = lan_address() if args.lan == "auto" else private_address(args.lan)
        except ValueError as error:
            ap.error(str(error))
        os.environ["FRAGNADE_LAN_HOST"] = host
    else:
        os.environ.pop("FRAGNADE_LAN_HOST", None)
    url = f"http://{host}:{args.port}"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    print(f"Fragnade is running at {url}  (Ctrl+C to stop)")
    if args.lan:
        print("Open that address on your phone while connected to the same Wi-Fi. Keep this computer awake.")
        print("Devices on this network can use your collection. Use LAN mode on a trusted network.")
    import uvicorn

    uvicorn.run("fragnade.api:app", host=host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
