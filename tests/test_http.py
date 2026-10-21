"""Verify the actual MCP HTTP handshake and stateless tool calls."""
import importlib.util
from pathlib import Path
from starlette.testclient import TestClient


def test_http_protocol():
    spec = importlib.util.spec_from_file_location("vercel_app", Path(__file__).parents[1] / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    headers = {"Accept": "application/json, text/event-stream"}
    with TestClient(module.app) as client:
        assert client.get("/").json()["exams"] == 33
        result = client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-03-26", "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"}}})
        assert result.status_code == 200, result.text
        assert "result" in result.json()
        result = client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        assert {t["name"] for t in result.json()["result"]["tools"]} == {
            "list_exams", "get_question", "get_answer"}
        result = client.post("/mcp", headers=headers, json={
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "list_exams", "arguments": {}}})
        assert not result.json()["result"].get("isError")
        assert "mcp-session-id" not in result.headers
        assert client.post("/mcp", headers={**headers, "Host": "evil.example"},
                           json={"jsonrpc": "2.0", "id": 4, "method": "tools/list"}).status_code == 421
