"""Real MCP clients for a subprocess, localhost HTTP and external openFDA."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from typing import Any

import httpx2
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client


ROOT = Path(__file__).resolve().parents[1]
LOCAL_URL = "http://127.0.0.1:8000/mcp"
EXTERNAL_URL = "https://openfda.caseyjhand.com/mcp"
SOURCES = {"stdio": "Локальный процесс · stdio", "network": "Локальный сервис · HTTP :8000", "external": "Внешний openFDA · Glama"}
DEFAULTS: dict[str, Any] = {
    "weight_kg": 70.0, "height_cm": 170.0, "age_years": 40,
    "creatinine_mg_dl": 1.0, "calcium_mg_dl": 9.0, "albumin_g_dl": 4.0,
    "eye": 4, "verbal": 5, "motor": 6, "limit": 3,
}


def _port_open() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 8000), timeout=0.25):
            return True
    except OSError:
        return False


def ensure_network_server() -> None:
    """Start a separate daemon process if the local MCP port is not listening."""
    if _port_open():
        return
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    subprocess.Popen([sys.executable, "-m", "mcp_lab.http_server"], cwd=ROOT,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=flags)
    for _ in range(30):
        if _port_open():
            return
        time.sleep(0.1)
    raise ConnectionError("Локальный MCP-сервис не запустился на порту 8000")


class _TraceRead:
    def __init__(self, stream: Any, trace: list[dict]):
        self.stream, self.trace = stream, trace

    async def receive(self) -> Any:
        item = await self.stream.receive()
        _record(self.trace, "response", item)
        return item

    def __aiter__(self):
        async def messages():
            async for item in self.stream:
                _record(self.trace, "response", item)
                yield item
        return messages()

    async def aclose(self) -> None:
        await self.stream.aclose()

    async def __aenter__(self) -> "_TraceRead":
        await self.stream.__aenter__()
        return self

    async def __aexit__(self, *args: Any) -> Any:
        return await self.stream.__aexit__(*args)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.stream, name)


class _TraceWrite:
    def __init__(self, stream: Any, trace: list[dict]):
        self.stream, self.trace = stream, trace

    async def send(self, item: Any) -> None:
        _record(self.trace, "request", item)
        await self.stream.send(item)

    async def aclose(self) -> None:
        await self.stream.aclose()

    async def __aenter__(self) -> "_TraceWrite":
        await self.stream.__aenter__()
        return self

    async def __aexit__(self, *args: Any) -> Any:
        return await self.stream.__aexit__(*args)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.stream, name)


def _record(trace: list[dict], direction: str, item: Any) -> None:
    message = getattr(item, "message", None)
    if message is not None and hasattr(message, "model_dump"):
        trace.append({"direction": direction, "packet": message.model_dump(by_alias=True, exclude_none=True, mode="json")})


@asynccontextmanager
async def _transport(source: str, trace: list[dict]):
    if source == "stdio":
        params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_lab.stdio_server"], cwd=ROOT)
        transport = stdio_client(params)
    else:
        if source == "network":
            ensure_network_server()
        url = LOCAL_URL if source == "network" else EXTERNAL_URL
        async with httpx2.AsyncClient(timeout=12.0) as http_client:
            async with streamable_http_client(url, http_client=http_client) as streams:
                yield _TraceRead(streams[0], trace), _TraceWrite(streams[1], trace)
        return
    async with transport as streams:
        yield _TraceRead(streams[0], trace), _TraceWrite(streams[1], trace)


async def _invoke(source: str, tool_name: str | None = None, arguments: dict | None = None) -> dict:
    trace: list[dict] = []
    async with Client(_transport(source, trace), mode="legacy", read_timeout_seconds=12) as client:
        listed = await client.list_tools()
        tools = [{"name": t.name, "title": t.title or t.name, "description": t.description or "",
                  "input_schema": t.input_schema} for t in listed.tools]
        answer = None
        if tool_name:
            if tool_name not in {t["name"] for t in tools}:
                raise ValueError("Инструмент отсутствует в tools/list выбранного сервера")
            result = await client.call_tool(tool_name, arguments or {})
            answer = result.model_dump(by_alias=True, exclude_none=True, mode="json")
        return {"tools": tools, "answer": answer, "trace": trace,
                "protocol_version": client.protocol_version, "source": source}


def invoke(source: str, tool_name: str | None = None, arguments: dict | None = None) -> dict:
    if source not in SOURCES:
        raise ValueError("Неизвестный MCP-источник")
    attempts = 2 if source in {"network", "external"} else 1
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            per_attempt = 7.0 if attempts == 2 else 15.0
            return asyncio.run(asyncio.wait_for(_invoke(source, tool_name, arguments), timeout=per_attempt))
        except (TimeoutError, OSError, ConnectionError, httpx2.HTTPError) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(0.5)
    raise ConnectionError(f"MCP-сервер {SOURCES[source]} недоступен: {last_error}")


def sanitize_arguments(schema: dict, raw: dict) -> tuple[dict, list[str]]:
    """Coerce simple JSON Schema values; report out-of-bound values instead of hiding them."""
    clean: dict = {}
    warnings: list[str] = []
    properties = schema.get("properties", {})
    for key, spec in properties.items():
        value = raw.get(key)
        if value is None or value == "":
            if key in DEFAULTS:
                value = DEFAULTS[key]
            elif "default" in spec:
                value = spec["default"]
            elif key in schema.get("required", []):
                warnings.append(f"Заполните поле {key}")
                continue
            else:
                continue
        kind = spec.get("type")
        try:
            if kind == "integer":
                value = int(value)
            elif kind == "number":
                value = float(str(value).replace(",", "."))
            elif kind == "boolean":
                value = value if isinstance(value, bool) else str(value).lower() in {"true", "1", "да"}
            elif kind == "string":
                value = str(value).strip()
        except (ValueError, TypeError):
            warnings.append(f"Некорректный формат поля {key}")
            continue
        low = spec.get("minimum", spec.get("exclusiveMinimum"))
        high = spec.get("maximum", spec.get("exclusiveMaximum"))
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if low is not None and (value <= low if "exclusiveMinimum" in spec else value < low):
                warnings.append(f"{key}: значение ниже допустимого ({low})")
            if high is not None and (value >= high if "exclusiveMaximum" in spec else value > high):
                warnings.append(f"{key}: значение выше допустимого ({high})")
        if "enum" in spec and value not in spec["enum"]:
            warnings.append(f"{key}: значение должно быть одним из {spec['enum']}")
        clean[key] = value
    return clean, warnings


def parsed_result(answer: dict | None) -> dict:
    if not answer:
        return {}
    structured = answer.get("structuredContent") or answer.get("structured_content")
    if isinstance(structured, dict):
        return structured
    for block in answer.get("content", []):
        if block.get("type") == "text":
            try:
                return json.loads(block["text"])
            except (ValueError, KeyError):
                return {"text": block.get("text", "")}
    return {}
