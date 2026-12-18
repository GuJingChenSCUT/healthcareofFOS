"""Help-only target for a private loopback rollback rehearsal. No service management."""
from hashlib import sha256
from pathlib import Path

from backend.containment import HELP, PATHS


def render(port, folder):
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Invalid local port")
    target = Path(folder) / "error" / "stop.html"
    if target.is_symlink() or target.read_bytes() != HELP:
        raise ValueError("Unverified fallback")
    # Use the same immutable route set as the application containment gate.
    pages = []
    for path in sorted(PATHS):
        pages.append("        location = " + path + """ {
            if ($request_method !~ ^(GET|HEAD)$) { return 410; }
            rewrite ^ /stop.html last;
        }""")
    config = """daemon off;
worker_processes 1;
pid logs/review.pid;
error_log logs/error.log error;
events { worker_connections 160; }
http {
    access_log off;
    server_tokens off;
    server {
        listen 127.0.0.1:__PORT__;
        server_name 127.0.0.1;
        if ($http_host != "127.0.0.1:__PORT__") { return 403; }
        add_header Cache-Control "no-store" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "no-referrer" always;
        add_header X-Frame-Options "DENY" always;
        location = /stop.html {
            internal;
            default_type text/html;
            charset utf-8;
            root error;
        }
__PAGES__
        location / { return 410; }
    }
}
"""
    return config.replace("__PORT__", str(port)).replace("__PAGES__", "\n".join(pages))


def prepare(store, port, folder):
    """Stop writes before switching traffic, even when the static file is missing."""
    store.suspend()
    config = render(port, folder)
    return config, sha256(HELP).hexdigest()
