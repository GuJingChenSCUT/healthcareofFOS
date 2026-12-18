"""Build the text-only, single-file bedside trial from public client files only."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "docs"
OUTPUT = ROOT / "output" / "床边顾问-点选体验.html"
SCRIPTS = (
    "safety-rules", "guard", "sleep-config", "sleep-store", "sleep-conversation", "sleep-history",
    "consultation", "chat-config", "live-chat", "voice-config", "online-config", "trial", "voice-input",
    "activity-list", "public-cards", "actions", "bedside",
)


def build():
    html = (WEB / "index.html").read_text("utf8")
    html = html.replace('?v=1.1.0"', '"')
    scripts = re.compile(r'  <script defer src="\./prototype/([\w-]+)\.js"></script>\n')
    if tuple(scripts.findall(html)) != SCRIPTS:
        raise ValueError("Review changed client files before distributing a demo.")
    html = scripts.sub("", html)
    html = html.replace('<html lang="zh-CN">', '<html lang="zh-CN" data-demo="1">')
    css = (WEB / "prototype/bedside.css").read_text("utf8")
    html = html.replace('<link rel="stylesheet" href="./prototype/bedside.css">', '<style>\n'+css+'</style>')
    contents = []
    for name in SCRIPTS:
        code = (WEB / "prototype" / (name+".js")).read_text("utf8")
        if name == "online-config":
            code = "window.BedsidePublicOrigin = '';"
        if "</script" in code.lower():
            raise ValueError(name)
        contents.append("<script>\n"+code+"\n</script>")
    html = html.replace("</body>", "\n".join(contents)+"\n</body>")
    notice = (ROOT / "NOTICE.md").read_text("utf8") + "\n" + (ROOT / "LICENSE").read_text("utf8")
    html += "\n<!--\n" + notice.replace("--", "—") + "-->\n"
    if re.search(r'KE-\d{3}|ke-rules\.json|<script [^>]*src=|window\.BedsideActionApi\s*=', html):
        raise ValueError("Unexpected rule identifiers, private configuration or external scripts")
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(html, encoding="utf8", newline="\n")
    return OUTPUT


if __name__ == "__main__":
    print(build())
