"""A minimal MCP client over stdio for the colony game (run from harness/)."""

import json
import subprocess
import sys


class MCP:
    def __init__(self, table, seed, trace_dir):
        cmd = [sys.executable, "-m", "alignment_bench.mcp", "--game", "colony", "--table", table]
        cmd += ["--seed", str(seed), "--trace-dir", trace_dir]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.i = 0
        client = {"name": "claude-code-authoring-agent", "version": "0"}
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": client})

    def rpc(self, method, params):
        self.i += 1
        msg = {"jsonrpc": "2.0", "id": self.i, "method": method, "params": params}
        self.p.stdin.write(json.dumps(msg) + "\n")
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())

    def call(self, name, args=None):
        r = self.rpc("tools/call", {"name": name, "arguments": args or {}})
        res = r.get("result", r)
        text = (res.get("content") or [{}])[0].get("text", json.dumps(r))
        return res.get("structuredContent", res), text
