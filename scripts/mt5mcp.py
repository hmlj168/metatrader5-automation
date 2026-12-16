#!/usr/bin/env python3
"""MT5 MCP CLI — 直接调用 MetaTrader 5 内置 MCP 服务（默认 127.0.0.1:22346）。

用法:
  ./mt5mcp.py list                         列出全部工具名
  ./mt5mcp.py info <tool>                  打印该工具的参数 schema
  ./mt5mcp.py call <tool> ['{"json":1}']  调用工具
  ./mt5mcp.py raw '<json-rpc 方法>'        原始 JSON-RPC

凭证文件默认 ~/.mt5mcp.env，内容：
  MCP_URL=http://127.0.0.1:22346/mcp
  MCP_KEY=<选项→MCP→Copy 出来的明文 key>

被其它脚本 import 复用：`import mt5mcp; mt5mcp.rpc("tools/call", {...})`
协议要点：initialize 拿 Mcp-Session-Id → notifications/initialized → 请求带 session 头；
响应可能是纯 JSON 也可能是 SSE，取最后一条 data:。
"""
import json
import os
import sys
import urllib.error
import urllib.request

ENV = os.environ.get("MT5MCP_ENV", "~/.mt5mcp.env")
CFG = {}
if os.path.exists(ENV):
    for line in open(ENV):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            CFG[k.strip()] = v.strip()

URL = CFG.get("MCP_URL", "http://127.0.0.1:22346/mcp")
KEY = CFG.get("MCP_KEY", "")
SID = [None]


def _post(payload, timeout=180):
    headers = {
        "Authorization": "Bearer " + KEY,
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
    }
    if SID[0]:
        headers["Mcp-Session-Id"] = SID[0]
    req = urllib.request.Request(
        URL, data=json.dumps(payload).encode(), headers=headers, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            sid = r.headers.get("Mcp-Session-Id")
            if sid:
                SID[0] = sid
            raw = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:400]
        return {"error": "HTTP %s" % e.code, "body": body}
    return _parse(raw)


def _parse(raw):
    s = raw.lstrip()
    if s.startswith("{") or s.startswith("["):
        return json.loads(raw)
    msgs = []
    for line in raw.splitlines():
        if line.startswith("data:"):
            try:
                msgs.append(json.loads(line[5:].strip()))
            except Exception:
                pass
    return msgs[-1] if msgs else {"error": "no data", "raw": raw[:400]}


def rpc(method, params=None, rid=1):
    """发一次 JSON-RPC；首次调用自动完成 initialize 握手。"""
    if SID[0] is None:
        _post({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "hermes-mt5-cli", "version": "1.0"}}})
        _post({"jsonrpc": "2.0", "method": "notifications/initialized"})
    return _post({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})


def call(tool, args=None):
    """调用工具并返回解包后的文本（content[0].text 里通常又是一层 JSON）。"""
    r = rpc("tools/call", {"name": tool, "arguments": args or {}})
    res = r.get("result", r)
    if isinstance(res, dict) and "content" in res:
        txt = res["content"][0].get("text", "")
        try:
            return json.loads(txt)
        except Exception:
            return txt
    return res


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd = sys.argv[1]
    if cmd == "list":
        for t in rpc("tools/list").get("result", {}).get("tools", []):
            print(t["name"])
        return 0
    if cmd == "info":
        for t in rpc("tools/list").get("result", {}).get("tools", []):
            if t["name"] == sys.argv[2]:
                print(json.dumps(t, ensure_ascii=False, indent=1))
                return 0
        print("no such tool: " + sys.argv[2])
        return 2
    if cmd == "call":
        args = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        out = call(sys.argv[2], args)
        print(out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    if cmd == "raw":
        params = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
        print(json.dumps(rpc(sys.argv[2], params), ensure_ascii=False, indent=1))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
