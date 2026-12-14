"""First installation only. Run on the Linux host, never in the web directory."""
import argparse
import getpass
import hashlib
import os
from pathlib import Path
import re
import stat
from urllib.parse import urlsplit


def prepare(origin, port, code, model_key, model):
    parsed = urlsplit(origin)
    host = parsed.hostname or ""
    if (not re.fullmatch(r"[a-z0-9][a-z0-9.-]*[a-z0-9]", host)
            or parsed.port == 0 or not 1 <= port <= 65535 or port == 18786
            or origin != "https://" + host + (f":{parsed.port}" if parsed.port not in (None, 443) else "")):
        raise ValueError("Use the exact HTTPS origin and the proxy's local listening port.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,80}", code):
        raise ValueError("Use a random 20–80 character access code with letters, digits, _ and -.")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{10,256}", model_key) or not re.fullmatch(r"[a-zA-Z0-9_.-]+", model):
        raise ValueError("Check the model or API key format.")
    digest = hashlib.sha256(code.encode()).hexdigest()
    config = (f"PARTNER_ORIGIN={origin}\nPARTNER_CODE_SHA256={digest}\n"
              f"DEEPSEEK_MODEL={model}\nDEEPSEEK_API_KEY={model_key}\n")
    template = Path(__file__).with_name("nginx.conf.template").read_text(encoding="utf-8")
    return config, template.replace("PUBLIC_HOST", host).replace("PUBLIC_LISTEN_PORT", str(port))


def first_install(target, config, nginx):
    target.mkdir(mode=0o700, exist_ok=True)
    meta = target.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.geteuid() or meta.st_mode & 0o077:
        raise ValueError("Configuration directory must be private and owned by the installer.")
    if any((target / name).exists() for name in ("partner.env", "nginx.conf.proposed")):
        raise FileExistsError("Configuration already present; review it before updating.")
    for name, content in (("partner.env", config), ("nginx.conf.proposed", nginx)):
        fd = os.open(target / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as out:
            out.write(content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True, help="External HTTPS origin, no trailing slash.")
    parser.add_argument("--listen", type=int, required=True, help="Confirmed local TLS proxy port.")
    parser.add_argument("--model", default="deepseek-flash")
    args = parser.parse_args()
    if os.name != "posix" or os.geteuid() != 0:
        parser.error("Run on the Linux server as root.")
    code = getpass.getpass("New random access code (20–80 URL-safe characters): ")
    if code != getpass.getpass("Confirm access code: "):
        parser.error("Access codes differ.")
    model_key = getpass.getpass("DeepSeek API key: ")
    first_install(Path("/etc/one-thing"), *prepare(args.origin, args.listen, code, model_key, args.model))
    print("Private environment and nginx.conf.proposed created. No listener or firewall changes.")
