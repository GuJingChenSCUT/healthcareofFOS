"""Retired entry: do not mount legacy data or signal routers."""
from backend.containment import app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8786, access_log=False)
