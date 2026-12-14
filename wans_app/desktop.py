"""Private sidecar entry point used by the Electron main process."""
import sys

from wans_app.routing import jump_cli

from wans_app.server import serve


def main():
    if sys.argv[1:3] == ['artifact', 'write']:
        from wans_app.artifact_writer import cli
        cli(sys.argv[3:])
        return
    if sys.argv[1:2] == ["jump"]:
        jump_cli(sys.argv[2:])
        return
    token = sys.stdin.readline().strip()
    if len(token) != 64:
        raise SystemExit("Desktop session could not be initialized")
    serve(sys.argv[1], 0, desktop_token=token)


if __name__ == "__main__":
    main()
