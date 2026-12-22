"""
A program that speaks JSON-RPC over stdio, one JSON per line: Codex's app-server and
ACP agents. Its output is read on a thread, so it works on any event loop (on
Windows, the one `uvicorn --reload` picks cannot start asyncio subprocesses).
"""

import asyncio
import json
import subprocess
import threading
from pathlib import Path
from typing import Any, Awaitable, Callable


class RpcError(Exception):
    pass


class RpcProcess:
    def __init__(self, name: str, command: list[str], env: dict[str, str], log: Path,
                 on_notification: Callable[[str, dict], None], on_request: Callable[[str, dict], Awaitable[Any]],
                 on_exit: Callable[[], None], envelope: dict | None = None):
        self._name, self._envelope = name, envelope or {}
        self._on_notification, self._on_request, self._on_exit = on_notification, on_request, on_exit
        self._loop = asyncio.get_running_loop()
        self._waiting: dict[int, asyncio.Future] = {}
        self._tasks: set[asyncio.Task] = set()
        self._last_id = 0
        self._lock = threading.Lock()

        with open(log, "wb") as stderr:
            self._process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
                                             env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        threading.Thread(target=self._read, daemon=True, name=f"{name}-reader").start()

    @property
    def alive(self) -> bool:
        return self._process.poll() is None

    def kill(self) -> None:
        if self.alive:
            self._process.kill()

    async def request(self, method: str, params: dict, timeout: float | None = 60) -> dict:
        self._last_id += 1
        request_id = self._last_id
        future = self._waiting[request_id] = self._loop.create_future()

        try:
            self._write({"id": request_id, "method": method, "params": params})
            return await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError as error:
            raise RpcError(f"{self._name} did not answer in time ({method}).") from error
        finally:
            self._waiting.pop(request_id, None)

    def notify(self, method: str, params: dict) -> None:
        self._write({"method": method, "params": params})

    def _write(self, message: dict) -> None:
        # UTF-8 in bytes: a text pipe would use the Windows code page and break accents.
        line = (json.dumps({**self._envelope, **message}, ensure_ascii=False) + "\n").encode("utf-8")

        try:
            with self._lock:
                self._process.stdin.write(line)
                self._process.stdin.flush()
        except OSError as error:
            raise RpcError(f"{self._name} is not running.") from error

    def _read(self) -> None:
        for line in self._process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue

            if isinstance(message, dict):
                self._post(self._handle, message)

        self._post(self._ended)

    def _post(self, function: Callable, *args) -> None:
        try:
            self._loop.call_soon_threadsafe(function, *args)
        except RuntimeError:
            pass  # the app is closing: nobody is listening

    def _handle(self, message: dict) -> None:
        if "method" in message and "id" in message:
            task = asyncio.ensure_future(self._reply(message))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        elif "method" in message:
            self._on_notification(message["method"], message.get("params") or {})
        else:
            future = self._waiting.get(message.get("id"))

            if future is not None and not future.done():
                if message.get("error"):
                    future.set_exception(RpcError(str(message["error"].get("message") or "It refused the request.")))
                else:
                    future.set_result(message.get("result") or {})

    async def _reply(self, message: dict) -> None:
        try:
            reply = {"result": await self._on_request(message["method"], message.get("params") or {})}
        except Exception as error:  # it must get an answer, or its turn hangs for ever
            reply = {"error": {"code": -32603, "message": str(error)[:500]}}

        try:
            self._write({"id": message["id"], **reply})
        except RpcError:
            pass

    def _ended(self) -> None:
        for future in self._waiting.values():
            if not future.done():
                future.set_exception(RpcError(f"{self._name} closed unexpectedly."))

        self._on_exit()
