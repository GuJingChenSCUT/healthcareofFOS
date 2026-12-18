"""A local Nginx process, a disposable tenant and one browser. Never binds a public port."""
from pathlib import Path
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time

from bc_journey import Store, Verified, build, serve, httpx


def run(binary, out):
    out.mkdir(exist_ok=True,parents=True)
    flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        (root/'logs').mkdir()
        (root/'temp').mkdir()
        (root/'error').mkdir()
        html=Path('docs/index.html').read_bytes()
        (root/'error/stop.html').write_bytes(html)
        store=Store(root/'events.db')
        device=secrets.token_hex(16)
        token=store.bind(Verified('local','example',device,store.now()+900))
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        site='http://127.0.0.1:'+str(port)
        cmd=[str(binary),'-p',root.as_posix()+'/', '-c','lab.conf']
        def nginx(*args):
            check=subprocess.run(cmd+list(args),cwd=root,capture_output=True,creationflags=flags)
            if check.returncode:
                print(check.stderr.decode('utf8','replace'))
                if (root/'logs/error.log').exists():
                    print((root/'logs/error.log').read_text('utf8','replace')[-650:])
                check.check_returncode()
        process=None
        try:
            with serve(build(store,examples=True)) as backend:
                raw=Path('deploy/nginx-isolated.conf.in').read_text('utf8')
                conf=raw.replace('__PORT__',str(port)).replace('__UPSTREAM__',backend.split(':')[-1])
                (root/'lab.conf').write_text(conf.replace('__PUBLIC__',(root/'error').as_posix()),'utf8')
                nginx('-t')
                process=subprocess.Popen(cmd,cwd=root,creationflags=flags,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                with httpx.Client(base_url=site,trust_env=False,timeout=3) as c:
                    for i in range(100):
                        try:
                            if c.get('/live').status_code==200:break
                        except httpx.RequestError:
                            time.sleep(0.03)
                    else:raise RuntimeError('proxy did not become ready')
                    assert c.get('/ready').json()['production'] is False
                    assert c.get('/ledger').status_code==401
                    assert c.get('/progress',headers={'Origin':'https://different.invalid'}).status_code==403
                    assert c.get('/ledger',headers={'Authorization':'Bearer '+token,'X-Device':device}).text.startswith('event: ledger\n')
                settings={'url':site,'token':token,'device':device,'out':str(out.resolve())}
                if '--preview' in sys.argv:
                    settings['check']='--check' in sys.argv
                    subprocess.run(['node','tests/bc_preview.cjs'],input=json.dumps(settings).encode(),check=True)
                    return
                subprocess.run(['node','tests/bc-flow.cjs'],input=json.dumps(settings).encode(),check=True,timeout=150)
            with httpx.Client(base_url=site,trust_env=False) as c:
                for method,path in [('GET','/'),('POST','/finish')]:
                    result=c.request(method,path)
                    assert result.status_code==503 and result.content==html
                    assert result.headers['cache-control']=='no-store'
            with store.transaction() as db:
                events=db.execute("SELECT COUNT(*),COUNT(DISTINCT decision) FROM events").fetchone()
                valid=db.execute('pragma integrity_check').fetchone()[0]
                assert list(events)==[3,3] and valid=='ok' and not list(db.execute('PRAGMA foreign_key_check'))
            summary=dict(loopback=True,unauthorized=401,otherOrigin=403,upstreamLost=503,helpOnly=True,
                         sse=True,completions=events[0],decisions=events[1],integrity=valid)
            (out/'edge.json').write_text(json.dumps(summary,indent=2),'utf8')
            print(summary)
        finally:
            if process is not None and process.poll() is None:
                try:
                    nginx('-s','quit')
                    process.wait(8)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(6)


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
