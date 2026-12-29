import json
import subprocess
import sys
from pathlib import Path

from ecc import board
from ecc.mcp import VERSION, Server


def request(method, **params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


def init():
    return [
        request(
            "initialize",
            protocolVersion=VERSION,
            capabilities={},
            clientInfo={"name": "test", "version": "1"},
        ),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ]


def test_stdio(project):
    Path("calc.py").write_text("def multiply(): pass")
    messages = [
        *init(),
        request("tools/list"),
        request("tools/call", name="ecc_search", arguments={"query": "multiply"}),
        request("tools/call", name="ecc_claim", arguments={"id": 1}),
    ]
    output = subprocess.run(
        [sys.executable, "-m", "ecc", "mcp"],
        input="bad\n" + "\n".join(map(json.dumps, messages)) + "\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    error, start, tools, search, denied = map(json.loads, output.stdout.splitlines())
    assert error["error"]["code"] == -32700
    assert start["result"]["protocolVersion"] == VERSION
    assert len(tools["result"]["tools"]) == 4
    assert "calc.py" in str(search)
    assert denied["error"]["code"] == -32602


def test_claim_scope(project):
    first = Server(project, "reviewer")
    second = Server(project, "reviewer")
    for server in (first, second):
        assert "error" in server.handle(request("tools/list"))
        for message in init():
            server.handle(message)
    board.enqueue(project, "review")
    claim = request("tools/call", name="ecc_claim", arguments={"id": 1})
    assert not first.handle(claim)["result"]["isError"]
    update = request(
        "tools/call",
        name="ecc_update",
        arguments={"id": 1, "attempt": 1, "operation": "finish", "detail": "checked"},
    )
    assert second.handle(update)["result"]["isError"]
    assert not first.handle(update)["result"]["isError"]
    assert board.get(project, 1)["state"] == "done"


def test_arguments(project):
    server = Server(project, "alice")
    for message in init():
        server.handle(message)
    for args in ({"id": True}, {"id": 1, "extra": 1}, {"id": -1}):
        assert "error" in server.handle(
            request("tools/call", name="ecc_claim", arguments=args)
        )
