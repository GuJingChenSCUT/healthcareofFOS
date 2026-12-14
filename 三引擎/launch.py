"""Open the local application from the double-click launcher, or start it first."""
import json
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

URL="http://127.0.0.1:8786/"
def running():
    try:
        with build_opener(ProxyHandler({})).open(URL+"api/catalog",timeout=1) as r:
            return "SIT_LONG" in json.load(r).get("rules",{})
    except (ValueError, OSError, AttributeError):
        return False

def show():
    for _ in range(24):
        if running():
            webbrowser.open(URL)
            return
        time.sleep(0.5)

if __name__=="__main__":
    if running():
        show()
    else:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from 三引擎.app import app
        import uvicorn
        threading.Thread(target=show,daemon=True).start()
        uvicorn.run(app,host="127.0.0.1",port=8786,access_log=False)
