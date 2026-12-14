"""Synthetic fixtures only. No project data or networked model required."""
import asyncio
import base64
import io
import json
import os
import unittest
import zipfile
from dataclasses import FrozenInstanceError
from unittest.mock import patch

import httpx
import websockets

import taskbridge
from controls import Contract, Link, Register, Review, pack, unpack
from harness import Forge, Model, freeze, object_reply, strip_fence


TASK = "Use source.csv. Deliver /app/output/bundle.zip containing a.csv and b.csv. Match IDs."
PLAN = {"members": ["a.csv", "b.csv"], "requirements": ["Match IDs."],
        "handoffs": [{"from": "a.csv", "to": "b.csv", "key": "id", "foreign": "ref",
                      "value": "length_m", "other": "length_m"}]}
FILES = {"a.csv": b"id,length_m\nA,10\n", "b.csv": b"ref,length_m\nA,10\n"}
REVIEW = '{"verdict":"PASS","reason":"A matched A and both lengths were 10 m."}'
SOURCES = {"/app/source.csv": ["fingerprint", "id,length_m\nA,10\n"]}


def plan():
    return freeze(TASK, "/app", SOURCES, [], PLAN)


class Controls(unittest.TestCase):
    def setUp(self):
        self.reg = Register(plan(), "v1")

    def test_owner_target_is_locked(self):
        p = freeze(TASK, "/app", SOURCES, [], {**PLAN, "target": "/tmp/x", "members": []})
        self.assertEqual(p.target, "/app/output/bundle.zip")
        self.assertEqual(p.parts, ("a.csv", "b.csv"))
        with self.assertRaises(FrozenInstanceError):
            p.target = "other"

    def test_unanchored_target(self):
        with self.assertRaises(ValueError):
            freeze("Work", "/app", {}, [], {"target": "/app/guessed.zip"})

    def test_discover_output_dir(self):
        p = freeze("Submit bundle.zip with a.csv", "/app", {}, ["/app/x/output"], {})
        self.assertEqual(p.target, "/app/x/output/bundle.zip")

    def test_unverified_citation(self):
        p = freeze(TASK, "/app", SOURCES, [], {**PLAN, "requirements": ["not in task"]})
        self.assertEqual(Register(p, "v").inspect(pack(FILES), "v").status, "NOT EVALUATED")

    def test_missing_corrupt_empty(self):
        for data in (b"", b"broken", b"PK", pack({"a.csv": FILES["a.csv"]})):
            with self.subTest(data=len(data)):
                self.assertEqual(self.reg.inspect(data, "v1").status, "FAIL")

    def test_unsafe_archive(self):
        for name in ("../a", "/abs", "dir/../a", "a\\b"):
            with self.assertRaises(ValueError):
                pack({name: b"content"})
        with self.assertRaises(ValueError):
            pack({"a.txt": b" "})
        buff = io.BytesIO()
        with zipfile.ZipFile(buff, "w") as z:
            z.writestr("../bad", b"content")
        with self.assertRaises(ValueError):
            unpack(buff.getvalue())

    def test_key_and_units(self):
        for right in (b"ref,length_m\nB,10", b"ref,length_m\nA,10000", b"ref,length_mm\nA,10",
                      b"ref,length_m\nA,NaN", b"ref,length_m\nA", b"ref,length_m\n"):
            report = self.reg.inspect(pack({**FILES, "b.csv": right}), "v1")
            self.assertEqual(report.status, "FAIL")
            self.assertNotIn("b.csv", self.reg.accepted)

    def test_upstream_invalidates_only_dependents(self):
        p = Contract("demo", "/out.zip", ("a.csv", "b.csv", "c.md", "other.txt"),
                     ("demo",), (("b.csv", "c.md"),), plan().links)
        reg = Register(p, "v1")
        original = {**FILES, "c.md": b"total 10", "other.txt": b"unrelated"}
        self.assertEqual(reg.inspect(pack(original), "v1").status, "PASS")
        changed = {**original, "a.csv": b"id,length_m\nA,8\n"}
        report = reg.inspect(pack(changed), "v1")
        self.assertEqual(report.invalidated, ("a.csv", "b.csv", "c.md"))
        self.assertEqual(set(reg.accepted), {"a.csv", "other.txt"})
        self.assertEqual(report.status, "FAIL")
        self.assertEqual(set(p.order()), set(original))

    def test_cycle_terminates(self):
        p = Contract("demo", "x.zip", tuple(FILES), ("demo",),
                     (("b.csv", "a.csv"), ("a.csv", "b.csv")))
        reg = Register(p, "v")
        reg.inspect(pack(FILES), "v")
        self.assertEqual(p.order(), p.parts)
        self.assertEqual(reg.observe({"a.csv": b"new"}), ("a.csv", "b.csv"))

    def test_rollback_and_source_expiry(self):
        data = pack(FILES)
        report = self.reg.inspect(data, "v1")
        evidence = Review(report.revision, "PASS", "verified A")
        self.assertTrue(self.reg.checkpoint(data, "v1", evidence).reviewed)
        broken = pack({**FILES, "b.csv": b"wrong\n1"})
        self.reg.inspect(broken, "v1")
        self.assertFalse(self.reg.checkpoint(broken, "v1", evidence).reviewed)
        self.assertEqual(self.reg.restore("v1").data, data)
        self.assertIsNone(self.reg.restore("v2"))
        self.reg.inspect(data, "v2")
        self.assertIsNone(self.reg.restore("v1"))

    def test_changed_fact_requires_new_downstream_work(self):
        p = Contract("demo", "x.zip", ("a.txt", "b.txt", "other.txt"),
                     ("demo",), (("a.txt", "b.txt"),))
        reg = Register(p, "v")
        files = {"a.txt": b"20", "b.txt": b"uses 20", "other.txt": b"separate"}
        data = pack(files)
        reg.inspect(data, "v")
        reg.checkpoint(data, "v")
        changed = pack({**files, "a.txt": b"30"})
        self.assertEqual(reg.inspect(changed, "v").pending, ("b.txt",))
        self.assertEqual(reg.inspect(changed, "v").status, "NOT EVALUATED")
        self.assertEqual(set(reg.accepted), {"a.txt", "other.txt"})
        self.assertEqual(reg.inspect(data, "v").status, "PASS")
        repaired = pack({**files, "a.txt": b"30", "b.txt": b"uses 30"})
        self.assertEqual(reg.inspect(repaired, "v").status, "PASS")

    def test_duplicate_field_is_ambiguous(self):
        p = Contract("demo", "/app/out.json", ("out.json",), ("demo",))
        report = Register(p, "v").inspect(b'{"n":1,"n":2}', "v")
        self.assertEqual(report.status, "FAIL")

    def test_revision_binding(self):
        data = pack(FILES)
        self.reg.inspect(data, "v1")
        self.assertIsNone(self.reg.checkpoint(b"changed", "v1"))
        for review in (None, Review("other", "PASS", "signed")):
            self.assertFalse(self.reg.checkpoint(data, "v1", review).reviewed)

    def test_empty_replies(self):
        for text in ("", "PASS", "[]", "```json\n{}\n```"):
            self.assertEqual(object_reply(text), {})
        self.assertEqual(strip_fence("```csv\na,b\n```"), "a,b")

    def test_json_numeric_match(self):
        link = Link("a.json", "b.json", "id", "ref", "mm", "mm")
        link.check({"a.json": b'[{"id":1,"mm":12}]', "b.json": b'{"ref":"1","mm":12.0}'})
        with self.assertRaises(ValueError):
            link.check({"a.json": b'[{"id":1},{"id":1}]', "b.json": b'{"ref":"1"}'})


class Session:
    instruction = TASK
    workdir = "/app"
    mcp_servers = []
    final_message = ""

    def __init__(self):
        self.data = b""
        self.calls = []
        self.inventory = SOURCES
        self.usage_calls = []

    def time_left(self):
        return 600

    async def usage(self, *args):
        self.usage_calls.append(args)

    async def exec(self, command, timeout_sec=0):
        if "hashlib" in command:
            return dict(exit_code=0, output=json.dumps([self.inventory, [], False]))
        self.calls.append(command)
        if len(self.calls) == 1:
            return dict(exit_code=1, output="failed to run")
        return dict(exit_code=0, output="A measured at 10m")

    async def write_file(self, name, data):
        self.data = data

    async def read_file(self, name):
        return self.data


def simulated(reviewer=REVIEW):
    async def ask(role, message, limit):
        if role.startswith("Plan"):
            return json.dumps(PLAN)
        if role.startswith("Review"):
            return reviewer
        if role.startswith("You are the calculation"):
            return "print(10)"
        return FILES[message.split("Produce the content of ")[-1].split(" now.")[0]].decode()
    return ask


class Integration(unittest.IsolatedAsyncioTestCase):
    async def test_recover_and_reopen(self):
        session = Session()
        actor = Forge(session, simulated())
        self.assertIn("Reviewed candidate", await actor.run())
        self.assertEqual(unpack(session.data), FILES)
        self.assertEqual(actor.stats["action_errors"], 1)
        self.assertEqual(actor.stats["analyses"], 1)
        session.data = b"corrupt"
        self.assertIn("Reviewed candidate", await actor.close())
        self.assertEqual(actor.stats["rollbacks"], 1)
        session.inventory = {"/app/source.csv": ["new", "changed"]}
        self.assertIn("Incomplete", await actor.close())

    async def test_failed_calculation_cannot_be_signed_off(self):
        session = Session()
        old = session.exec

        async def broken(command, timeout_sec=0):
            if "hashlib" in command:
                return await old(command)
            return dict(exit_code=1, output="calculation failed")

        session.exec = broken
        actor = Forge(session, simulated())
        self.assertIn("Unconfirmed", await actor.run())
        self.assertEqual(actor.stats["action_errors"], 2)
        self.assertEqual(actor.stats["reviewed"], 0)

    async def test_empty_review(self):
        actor = Forge(Session(), simulated(""))
        self.assertIn("Unconfirmed", await actor.run())
        self.assertEqual(actor.stats["reviewed"], 0)

    async def test_false_done(self):
        async def ask(role, message, limit):
            return "done"
        session = Session()
        actor = Forge(session, ask)
        self.assertIn("Incomplete", await actor.run())
        self.assertFalse(session.data)
        self.assertGreater(actor.stats["rejections"], 0)

    async def test_no_time(self):
        session = Session()
        session.time_left = lambda: 0
        actor = Forge(session, simulated())
        self.assertIn("Incomplete", await actor.run())
        self.assertFalse(actor.stats["calls"])

    async def test_token_accounting(self):
        def respond(request):
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}],
                                             "usage": {"prompt_tokens": 30, "completion_tokens": 4}})
        session = Session()
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond),
                                     base_url="https://example.invalid/v1/") as client:
            with patch.dict(os.environ, MODEL_NAME="mock"):
                self.assertEqual(await Model(client, session)("reader", "example", 64), "ok")
        self.assertEqual(session.usage_calls, [("mock", 30, 4, 0)])

    async def test_websocket(self):
        async def handle(ws):
            async def solve(s):
                return await Forge(s, simulated()).run()
            await taskbridge._session(ws, solve)
        fake = Session()
        async with asyncio.timeout(6), websockets.serve(handle, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with websockets.connect(f"ws://127.0.0.1:{port}", proxy=None) as ws:
                await ws.send(json.dumps({"type": "task", "instruction": TASK, "workdir": "/app"}))
                while True:
                    req = json.loads(await ws.recv())
                    if req["type"] == "done":
                        self.assertIn("Reviewed candidate", req["final_message"])
                        self.assertEqual(unpack(fake.data), FILES)
                        break
                    result = dict(type="result", id=req["id"], ok=True)
                    if req["type"] == "exec":
                        result.update(await fake.exec(req["command"]))
                    elif req["type"] == "write_file":
                        fake.data = base64.b64decode(req["content_b64"])
                    elif req["type"] == "read_file":
                        result["content_b64"] = base64.b64encode(fake.data).decode()
                    else:
                        self.fail(req["type"])
                    await ws.send(json.dumps(result))


if __name__ == "__main__":
    unittest.main()
