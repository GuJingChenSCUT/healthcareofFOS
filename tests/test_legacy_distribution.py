"""Verify the offline retirement distribution. Inspect templates without starting any services."""
import json
import sys
from pathlib import Path
import subprocess

ROOT = Path.cwd()


def audit():
    data = []

    def check(target, goal, actual):
        data.append(dict(target=target, goal=goal, actual=actual, ok=goal == actual))

    for name in ("deploy/one-thing.service", "deploy/trial/bedside-trial.service"):
        body=(ROOT/name).read_text("utf8")
        check(name+" startup disabled", True, "RefuseManualStart=yes" in body and
              "ExecStart=/usr/bin/false" in body and "Restart=no" in body)
        check(name+" no live settings", False, any(x in body for x in
              ("EnvironmentFile=", "Environment=", "uvicorn", "WantedBy=")))
    for name in ("deploy/nginx.conf.template", "deploy/trial/bedside-api.nginx"):
        body=(ROOT/name).read_text("utf8")
        check(name+" no proxy", False, "proxy_pass" in body or "listen " in body)
        check(name+" retired", True, "return 410;" in body and "no-store" in body)
    for name in ("deploy/release.sh", "deploy/trial/install.sh"):
        body=(ROOT/name).read_text("utf8")
        check(name+" short circuit", True, body.splitlines()[2]=="exit 78")
    for name in ("deploy/configure.py", "deploy/export_sites.py"):
        body=(ROOT/name).read_text("utf8")
        check(name+" disabled", True, "SystemExit(78)" in body)
        check(name+" no secrets or catalogs",False,any(k in body for k in
            ("getpass","public-cards.js","catalog.js","first_install(")))
    for name in ("docs/bedside.md","deploy/trial/README.md"):
        check(name+" historical banner", True, "NO-GO" in (ROOT/name).read_text("utf8")[:150])
    check("separate review artifact", True, (ROOT/"deploy/qa_retirement.py").is_file())
    return data


def test_no_legacy_release_or_forwarding():
    for row in audit():
        assert row["ok"], row


def test_legacy_commands_exit_before_input_or_output(tmp_path):
    for name in ("deploy/configure.py", "deploy/export_sites.py"):
        res=subprocess.run([sys.executable, "-I", "-B", str(ROOT/name)], cwd=tmp_path,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        assert res.returncode==78 and b"NO-GO" in res.stderr
        assert not list(tmp_path.iterdir())


if __name__ == "__main__":
    results=audit()
    Path(sys.argv[1]).write_text(json.dumps(results,indent=2),"utf8")
    print("retirement",sum(x["ok"] for x in results),len(results))
