import json
import subprocess
import sys

from common.client import VERSION
from common.settings import LOCAL_SERVER


def send(server, method, params, request_id=None):
    message = {"jsonrpc": "2.0", "method": method, "params": params}
    if request_id is not None:
        message["id"] = request_id
    wire = json.dumps(message)
    print("client →", wire)
    server.stdin.write(wire + "\n")
    server.stdin.flush()
    if request_id is None:
        return
    reply = server.stdout.readline()
    if not reply:
        raise RuntimeError("Server stopped before replying")
    response = json.loads(reply)
    if response.get("id") != request_id:
        raise RuntimeError("Reply does not match the request ID")
    print("server ←", reply.strip())


def main():
    command = [sys.executable, str(LOCAL_SERVER)]
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as server:
        try:
            hello = {
                "protocolVersion": VERSION,
                "capabilities": {},
                "clientInfo": {"name": "workshop-trace", "version": "1.0"},
            }
            send(server, "initialize", hello, 1)
            send(server, "notifications/initialized", {})
            send(server, "tools/list", {}, 2)
            call = {"name": "lookup_application", "arguments": {"app_id": "APP-100"}}
            send(server, "tools/call", call, 3)
        finally:
            server.stdin.close()
            server.wait(timeout=5)


if __name__ == "__main__":
    main()
