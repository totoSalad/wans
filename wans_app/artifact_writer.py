"""A turn-scoped write endpoint. Acknowledgement follows storage and notification."""
import argparse
import json
import socket
import socketserver
import sys
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from .artifacts import file_names, read_text


@contextmanager
def endpoint(write, outputs):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(10)
            try:
                request = json.loads(self.rfile.readline())
                message = write(request['name'], request['text'])
                response = {'message': message}
            except (ValueError, KeyError, TypeError, OSError) as exc:
                response = {'error': str(exc)}
            self.wfile.write(json.dumps(response, ensure_ascii=False).encode() + b'\n')

    # Keep the AF_UNIX address short even when the user's macOS TMPDIR is long.
    with TemporaryDirectory(prefix='wans-out-', dir='/tmp') as folder:
        drafts = Path(folder)/'drafts'
        for name in file_names(outputs):
            (drafts / name).parent.mkdir(parents=True, exist_ok=True)
        path = str(Path(folder)/'write.sock')
        with socketserver.UnixStreamServer(path, Handler) as server:
            thread = Thread(target=server.serve_forever, kwargs={'poll_interval': .05}, daemon=True)
            thread.start()
            try:
                yield path
            finally:
                server.shutdown()
                thread.join()


def cli(argv):
    parser = argparse.ArgumentParser(prog='wans artifact write', description='从标准输入提交完整的 UTF-8 产物正文')
    parser.add_argument('endpoint', help='本轮 Wans 提供的写入端点')
    parser.add_argument('name', help='节点声明的交付文件名')
    parser.add_argument('--draft', action='store_true', help='提交本轮 drafts/ 中的同名文件')
    args = parser.parse_args(argv)
    try:
        name, = file_names([args.name])
        if args.draft:
            base = Path(args.endpoint).parent/'drafts'
            if base.is_symlink():
                raise ValueError('草稿目录无效')
            text = read_text(base, name)
        else:
            text = sys.stdin.buffer.read().decode('utf-8')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(15)
            client.connect(args.endpoint)
            client.sendall(json.dumps({'name': args.name, 'text': text}, ensure_ascii=False).encode()+b'\n')
            with client.makefile('rb') as stream:
                result = json.loads(stream.readline())
        if 'error' in result:
            parser.exit(1, result['error']+'\n')
        print(result['message'])
    except (OSError, ValueError) as exc:
        parser.exit(1, f'产物写入失败：{exc}\n')
