import base64
import json
import mimetypes
import secrets
import sys
import threading
import re
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from .store import Store
from .engine import Engine
from .harness import available
from .models import list_models
from . import artifacts, repository as repo

WEB=Path(__file__).resolve().parent.parent/'web'


def serve(root,port,open_ui=False,desktop_token=None):
    store=Store(root)
    engine=Engine(store)
    closing=threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def send_data(self,data,code=200,mime='application/json'):
            body=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
        def local(self):
            port=str(self.server.server_port)
            if self.headers.get('Host') not in ('127.0.0.1:'+port,'localhost:'+port):
                return False
            return desktop_token is None or secrets.compare_digest(
                self.headers.get('X-Wans-Desktop', ''), desktop_token
            )
        def do_GET(self):
            if not self.local(): return self.send_data({},403)
            u=urlsplit(self.path)
            try:
                if u.path=='/api/state':
                    with store.lock: return self.send_data(dict(**store.view(),jobs=list(engine.jobs),active=getattr(engine,'active',0),rev=store.rev,harnesses=available()))
                if u.path=='/api/avatar':
                    with store.lock:
                        agent=store.get('agents',parse_qs(u.query)['id'][0])
                        image=agent.get('avatar_image')
                    if not image: return self.send_data({},404)
                    return self.send_data(base64.b64decode(image),mime='image/png')
                if u.path=='/api/artifact':
                    query=parse_qs(u.query)
                    with store.lock:
                        issue=store.get('issues',query['id'][0])
                        value=artifacts.content(store.root,issue,query['name'][0])
                    return self.send_data(dict(text=value))
                if u.path=='/api/diff':
                    i=store.get('issues',parse_qs(u.query)['id'][0])
                    return self.send_data(repo.changes(i,store.get('projects',i['project'])['demo']))
                if u.path=='/api/workspaces':
                    rows=[]
                    for i in store.view()['issues']:
                        if i['workspace']!='active' or repo.is_direct_branch(i): continue
                        p=store.get('projects',i['project'])
                        dirty=None; size=None
                        if not p['demo'] and i['path'] and Path(i['path']).is_dir():
                            dirty=bool(repo.git(i['path'],'status','--porcelain').stdout)
                            size=sum(f.stat().st_size for f in Path(i['path']).rglob('*') if f.is_file() and not f.is_symlink())
                        rows.append(dict(id=i['id'],dirty=dirty,size=size,path=i['path'] or '示例工作区',branch=i['branch'],demo=p['demo']))
                    data=store.view()
                    for key,(p,w) in repo.orphaned(store.root,data['projects'],data['issues']).items():
                        folder=Path(w['path'])
                        size=sum(f.stat().st_size for f in folder.rglob('*') if f.is_file() and not f.is_symlink())
                        rows.append(dict(**w,dirty=bool(repo.git(folder,'status','--porcelain').stdout),size=size,demo=False))
                    return self.send_data(rows)
                if u.path=='/api/events':
                    self.send_response(200)
                    self.send_header('Content-Type','text/event-stream')
                    self.send_header('Cache-Control','no-cache')
                    self.end_headers()
                    last=int(parse_qs(u.query).get('rev',['-1'])[0])
                    while not closing.is_set():
                        with store.changed:
                            if last==store.rev: store.changed.wait(12)
                            rev=store.rev
                        msg=('data: '+str(rev)+'\n\n') if rev!=last else ': ping\n\n'
                        self.wfile.write(msg.encode()); self.wfile.flush()
                        last=rev
                    return
                name=u.path.lstrip('/') or 'index.html'
                if not re.fullmatch(r'[A-Za-z0-9_.-]+',name) or name.startswith('.') or not (WEB/name).is_file(): return self.send_data({},404)
                return self.send_data((WEB/name).read_bytes(),mime=mimetypes.guess_type(name)[0] or 'application/octet-stream')
            except (BrokenPipeError,ConnectionResetError): pass
            except Exception as err: self.send_data(dict(error=str(err)),400)
        def do_POST(self):
            origin=self.headers.get('Origin')
            if not self.local() or self.headers.get('X-Wans')!='local' or (origin and origin!='http://'+self.headers['Host']):
                return self.send_data({},403)
            try:
                n=int(self.headers.get('Content-Length',0))
                if n>2_000_000: raise ValueError('请求内容过大')
                if not self.path.startswith('/api/'): return self.send_data({},404)
                data=json.loads(self.rfile.read(n))
                if self.path=='/api/models':
                    return self.send_data(dict(models=list_models(data.get('harness'))))
                if self.path=='/api/artifact/open':
                    with store.lock:
                        issue=store.get('issues',data['id'])
                        path=artifacts.artifact_path(store.root,issue,data['name'])
                    artifacts.open_in_vscode(path)
                    return self.send_data(dict(result=True))
                with store.lock:
                    if closing.is_set(): return self.send_data(dict(error='桌面应用正在退出'),503)
                    result=engine.action(self.path[5:],data)
                self.send_data(dict(result=result))
            except Exception as err: self.send_data(dict(error=str(err)),400)
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    port=server.server_port
    if desktop_token:
        def watch_parent():
            # EOF also arrives if Electron crashes or is killed.
            sys.stdin.buffer.read()
            with store.changed:
                closing.set()
                for cancel in engine.jobs.values():
                    cancel.set()
                store.changed.notify_all()
            server.shutdown()
        threading.Thread(target=watch_parent,daemon=True).start()
    print(f'Wans  http://127.0.0.1:{port}',flush=True)
    if open_ui:
        import webbrowser
        webbrowser.open(f'http://127.0.0.1:{port}')
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if desktop_token:
            with store.changed:
                store.changed.wait_for(lambda: not engine.jobs)
            store.db.close()
