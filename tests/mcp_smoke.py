"""Sanity test for the MCP stdio bridge: inicialize, list, call (against a running server)."""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = dict(os.environ)
ENV.setdefault("BRIDGE_URL", "http://127.0.0.1:8099")
ENV.setdefault("BRIDGE_API_KEY", "local-test-key-abc123")

msgs = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    {"jsonrpc": "2.0", "method": "notifications/initialized"},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
     "params": {"name": "bridge_inbox", "arguments": {}}},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
     "params": {"name": "bridge_stats", "arguments": {}}},
]
payload = "\n".join(json.dumps(m) for m in msgs) + "\n"
proc = subprocess.run([sys.executable, os.path.join(HERE, "mcp_bridge.py")],
                      input=payload, capture_output=True, text=True, env=ENV, timeout=60)
for line in proc.stdout.splitlines():
    msg = json.loads(line)
    result = msg.get("result", {})
    if "tools" in result:
        print("tools/list ->", [t["name"] for t in result["tools"]])
    elif "content" in result:
        print(f"call#{msg['id']} isError={result['isError']} ->",
              result["content"][0]["text"].replace("\n", " ")[:160])
    else:
        print("initialize ->", result.get("serverInfo"), result.get("protocolVersion"))
print("stderr:", proc.stderr.strip()[:200])
