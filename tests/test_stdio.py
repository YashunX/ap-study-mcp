import asyncio
import json
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def test_stdio_discovery_and_input_errors():
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "ap_study_mcp.server"])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                assert {t.name for t in tools.tools} == {"list_exams", "get_question", "get_answer"}
                result = await session.call_tool("list_exams", {})
                assert not result.isError
                assert "2024-autumn-am" in str(result)
                invalid = await session.call_tool("get_question", {"year": "2024", "season": "秋期", "question": 81})
                assert invalid.isError
    asyncio.run(run())


@pytest.mark.integration
@pytest.mark.parametrize("year,season,expected", [
    ("平成21年", "秋期", "ウ"), ("平成23年", "特別", "イ"),
    ("令和4年", "春期", "ウ"), ("令和6年", "秋期", "ウ"), ("令和7年", "秋期", "エ"),
])
def test_stdio_real_question_and_answer(year, season, expected):
    async def run():
        env = {k: v for k, v in os.environ.items() if k in ("AP_STUDY_CACHE_DIR", "XDG_CACHE_HOME")}
        params = StdioServerParameters(command=sys.executable, args=["-m", "ap_study_mcp.server"], env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                args = {"year": year, "season": season, "question": 23}
                result = await session.call_tool("get_question", args)
                assert not result.isError
                assert result.content[0].type == "text"
                assert len(result.content) >= 2
                assert all(c.type == "image" for c in result.content[1:])
                assert result.content[1].mimeType == "image/png"
                metadata = json.loads(result.content[0].text)
                assert metadata["question"] == 23
                assert "official_answer" not in metadata
                answer = await session.call_tool("get_answer", args)
                assert not answer.isError
                assert json.loads(answer.content[0].text)["official_answer"] == expected
    asyncio.run(run())
