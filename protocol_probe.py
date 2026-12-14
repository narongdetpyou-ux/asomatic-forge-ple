"""Run the real serve.py with a synthetic model and task, validated by Google's kit.

From the pinned kit: PYTHONPATH="$PWD" python /path/to/entry/protocol_probe.py
No shell or model-generated code is executed. Only the fixed inventory script
and the canned analysis statement below are permitted in the synthetic task.
"""
import asyncio
import base64
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import websockets
from kit import protocol

from controls import unpack
from harness import INVENTORY
from test_forge import FILES, PLAN, REVIEW, TASK


class MockEndpoint(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            self.send_error(404)
            return
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        role = request["messages"][0]["content"]
        if role.startswith("Plan"):
            text = json.dumps(PLAN)
        elif role.startswith("Review"):
            text = REVIEW
        elif role.startswith("You are the calculation"):
            text = "print(10)"
        else:
            part = request["messages"][-1]["content"].split("Produce the content of ")[-1].split(" now.")[0]
            text = FILES[part].decode()
        data = json.dumps({"choices": [{"message": {"content": text}}],
                           "usage": {"prompt_tokens": 17, "completion_tokens": 4}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


async def exercise(ws, wd):
    task = TASK.replace("/app/", str(wd) + "/")
    message = protocol.task_message(session="synthetic", instruction=task, workdir=str(wd),
                                    agent_timeout_sec=60, mcp_servers=[])
    await ws.send(json.dumps(message))
    target = wd / "output" / "bundle.zip"
    counts = Counter()
    while True:
        msg = protocol.parse_frame(await ws.recv())
        kind = msg["type"]
        counts[kind] += 1
        if kind == "usage":
            assert protocol.check_usage(msg)["input_tokens"] == 17
            continue
        if kind == "done":
            assert "Reviewed candidate" in msg["final_message"], msg["final_message"]
            assert unpack(target.read_bytes()) == FILES
            assert counts["usage"] == 5
            print("Synthetic protocol PASS", dict(counts))
            return
        assert kind in ("exec", "read_file", "write_file")
        req = protocol.check_request(msg)
        result = dict(type="result", id=req["id"], ok=True)
        if kind == "exec":
            argv = shlex.split(req["command"])
            assert argv in (["python3", "-I", "-c", INVENTORY, str(wd)],
                            ["python3", "-I", "-c", "print(10)"])
            output = subprocess.check_output([sys.executable, *argv[1:]], cwd=wd, timeout=5)
            result.update(exit_code=0, truncated=False, timed_out=False, output=output.decode())
        else:
            assert req["path"] == str(target)
            if kind == "write_file":
                target.write_bytes(req["content"])
            else:
                result.update(content_b64=base64.b64encode(target.read_bytes()).decode(), truncated=False)
            result["size"] = target.stat().st_size
        await ws.send(json.dumps(result))


async def main():
    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), MockEndpoint) as api:
        wd = Path(tmp)
        (wd / "source.csv").write_bytes(FILES["a.csv"])
        (wd / "output").mkdir()
        threading.Thread(target=api.serve_forever, daemon=True).start()
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = dict(PATH=os.environ["PATH"], NO_PROXY="127.0.0.1", PORT=str(port),
                   MODEL_NAME="fixture", OPENAI_API_KEY="synthetic-only",
                   OPENAI_BASE_URL=f"http://127.0.0.1:{api.server_port}/v1")
        proc = await asyncio.create_subprocess_exec(sys.executable, str(Path(__file__).with_name("serve.py")),
                                                    env=env, cwd=tmp)
        try:
            async with asyncio.timeout(25):
                for _ in range(100):
                    try:
                        ws = await websockets.connect(f"ws://127.0.0.1:{port}", proxy=None)
                        break
                    except OSError:
                        await asyncio.sleep(.05)
                else:
                    raise RuntimeError("listener unavailable")
                async with ws:
                    await exercise(ws, wd)
        finally:
            if proc.returncode is None:
                proc.terminate()
            await proc.wait()
            api.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
