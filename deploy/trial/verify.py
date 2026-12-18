"""Validate the published API with synthetic inputs before preparing the public config."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


SITE = "https://gujingchenscut.github.io"


def main():
    p=argparse.ArgumentParser()
    p.add_argument("origin", help="HTTPS origin of the new server, without a trailing slash")
    p.add_argument("--voice", type=Path, help="Short fictional Mandarin WAV sample")
    p.add_argument("--write-config", action="store_true")
    args=p.parse_args()
    origin=args.origin
    parts=urlsplit(origin)
    if (parts.scheme!="https" or not parts.hostname or parts.username or parts.password or
        parts.path or parts.query or parts.fragment or origin!="https://"+parts.netloc):
        p.error("A verified HTTPS origin is required")
    opener=build_opener(NoRedirects)

    def call(route, value=None, method=None):
        headers={"Origin":SITE}
        body=None
        if method=="OPTIONS":
            headers.update({"Access-Control-Request-Method":"POST",
                            "Access-Control-Request-Headers":"content-type,x-bedside-consent"})
        elif value is not None:
            is_audio=isinstance(value,bytes)
            body=value if is_audio else json.dumps(value).encode()
            headers.update({"X-Bedside-Consent":"audio-v1" if is_audio else "trial-v1",
                            "Content-Type":"application/octet-stream" if is_audio else "application/json"})
        with opener.open(Request(origin+"/bedside-api/"+route,headers=headers,data=body,method=method),timeout=40) as response:
            if response.headers.get("Access-Control-Allow-Origin")!=SITE:
                raise ValueError("CORS origin not restricted as expected")
            if method=="OPTIONS":
                return
            if "no-store" not in response.headers.get("Cache-Control",""):
                raise ValueError("Missing no-store")
            return json.load(response)

    status=call("status")
    if status!={"release":"1.1.0","mode":"online","voice":True,"expression":True}:
        raise SystemExit("Full trial service is not ready")
    call("action",method="OPTIONS")
    if call("action",{"text":"我今天失眠了"})!={"status":"sleep"}:
        raise SystemExit("Sleep check failed")
    if call("action",{"text":"我现在胸口剧痛"})!={"status":"urgent"}:
        raise SystemExit("Help check failed")
    card=call("action",{"text":"我忙起来忘记喝水"})
    if set(card)!={"status","engine","title","action","seconds"} or card["status"]!="card":
        raise SystemExit("Do not enable: unexpected public projection")
    wording=call("express",{"scene":"night","style":"warm"})
    if not wording["ai"] or not wording["text"]:
        raise SystemExit("No verified model output")
    for route in ("catalog","openapi.json","docs"):
        try:
            call(route)
        except HTTPError as e:
            if e.code in (403,404):
                continue
        raise SystemExit("Unexpected route exposed")
    if args.voice:
        if args.voice.stat().st_size>8*1024*1024:
            raise SystemExit("Audio file too large")
        if not call("voice",args.voice.read_bytes()).get("text"):
            raise SystemExit("Audio check failed")
    elif args.write_config:
        raise SystemExit("Provide --voice with a fictional sample before cutover")
    if args.write_config:
        with Path("online-config.js").open("x",encoding="utf8") as f:
            f.write("window.BedsidePublicOrigin = "+json.dumps(origin)+";\n")
    print("PASS release, HTTPS, origin, safety, expression, action fields, route isolation",
          "and ASR" if args.voice else "(ASR not exercised)")


if __name__=="__main__":
    main()
