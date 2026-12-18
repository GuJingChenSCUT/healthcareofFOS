"""Open only the verified local page. Do not attach to an unknown old listener."""
from pathlib import Path
import webbrowser

if __name__ == "__main__":
    webbrowser.open((Path(__file__).resolve().parents[1] / "docs/index.html").as_uri())
