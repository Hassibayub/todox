"""TickTick Open API client with an injectable transport.

Auth is a personal API token (TickTick web app: avatar > Settings > Account >
API Token) or an OAuth access token. Tokens live in
``~/.config/todox/ticktick.json`` with owner-only permissions; set
``TODOX_TICKTICK_TOKEN`` for ephemeral use.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit
import http.client
import json
import os
import ssl
import tempfile
import threading
import urllib.error
import urllib.request

API = "https://api.ticktick.com"
LIST_NAME = "TODO.md"
IN_PROGRESS_TAG = "inprogress"
IN_REVIEW_TAG = "inreview"
STATUS_TAGS = {"/": IN_PROGRESS_TAG, "?": IN_REVIEW_TAG}
Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


class TickTickError(ValueError):
    """An API/transport failure; rejected distinguishes definite rejection from uncertainty."""
    def __init__(self, message: str, *, rejected: bool = False):
        super().__init__(message)
        self.rejected = rejected


def token_path() -> Path:
    root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "todox"
    return Path(os.environ.get("TODOX_TICKTICK_CONFIG", root / "ticktick.json"))


@dataclass
class Auth:
    token: str = ""
    list_id: str = ""
    list_name: str = LIST_NAME

    @classmethod
    def load(cls, path: Path | None = None) -> "Auth":
        path = path or token_path()
        env = os.environ.get("TODOX_TICKTICK_TOKEN", "").strip()
        if not path.exists():
            return cls(token=env)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("token"), str):
            raise TickTickError(f"Invalid TickTick credentials: {path}")
        return cls(token=env or data["token"], list_id=str(data.get("listId", "")),
                   list_name=str(data.get("listName", LIST_NAME)))

    def save(self, path: Path | None = None) -> None:
        path = path or token_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".ticktick.", suffix=".tmp")
        try:
            os.fchmod(handle, 0o600)
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                json.dump({"token": self.token, "listId": self.list_id, "listName": self.list_name}, stream, indent=2)
                stream.write("\n")
            os.replace(temp, path)
            temp = ""
        finally:
            if temp:
                os.unlink(temp)

    def require_token(self) -> str:
        if not self.token:
            raise TickTickError("No TickTick token. Run `todo ticktick login` or set TODOX_TICKTICK_TOKEN.")
        return self.token


class HTTPSConnectionPool:
    """Thread-safe connection pool with persistent HTTPS keep-alive."""

    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout
        self.ctx = ssl.create_default_context()
        self._pool: dict[str, list[http.client.HTTPSConnection]] = {}
        self._lock = threading.Lock()

    def request(self, method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
        parts = urlsplit(url)
        host = parts.netloc
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query

        for attempt in range(2):
            conn: http.client.HTTPSConnection | None = None
            with self._lock:
                conns = self._pool.setdefault(host, [])
                if conns:
                    conn = conns.pop()
            if conn is None:
                conn = http.client.HTTPSConnection(host, timeout=self.timeout, context=self.ctx)

            try:
                conn.request(method, path, body=body, headers=headers)
                resp = conn.getresponse()
                status = resp.status
                data = resp.read()
                with self._lock:
                    self._pool.setdefault(host, []).append(conn)
                return status, data
            except (http.client.HTTPException, ConnectionError, OSError) as exc:
                try:
                    conn.close()
                except Exception:
                    pass
                if attempt == 0:
                    continue
                reason = getattr(exc, "reason", str(exc))
                raise TickTickError(f"Cannot reach TickTick: {reason}") from exc
        return 500, b""


_GLOBAL_POOL = HTTPSConnectionPool()


def persistent_transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    return _GLOBAL_POOL.request(method, url, headers, body)


def urllib_transport(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()
    except urllib.error.URLError as exc:
        raise TickTickError(f"Cannot reach TickTick: {exc.reason}") from exc


@dataclass
class TickTick:
    """Minimal, explicit wrapper around the documented endpoints."""

    token: str
    transport: Transport = persistent_transport
    tag_cache: dict[str, str] = field(default_factory=dict)

    def _call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        status, raw = self.transport(method, API + path, headers, body)
        text = raw.decode("utf-8", "replace")
        if status in {401, 403}:
            raise TickTickError("TickTick rejected the token. Create a new one in Settings > Account > API Token.", rejected=True)
        if status == 404:
            return None
        if status >= 400:
            rejected = 400 <= status < 500 or '"project_task_limit_exceeded"' in text
            raise TickTickError(f"TickTick {method} {path} failed ({status}): {text.strip()[:200]}", rejected=rejected)
        return json.loads(text) if text.strip() else None

    def projects(self) -> list[dict[str, Any]]:
        return self._call("GET", "/open/v1/project") or []

    def tags(self) -> list[dict[str, Any]]:
        return self._call("GET", "/open/v1/tag") or []

    def create_project(self, name: str) -> dict[str, Any]:
        return self._call("POST", "/open/v1/project", {"name": name}) or {}

    def create_tag(self, name: str, label: str) -> dict[str, Any]:
        return self._call("POST", "/open/v1/tag", {"name": name, "label": label}) or {}

    def completed_tasks(self, project_id: str) -> list[dict[str, Any]]:
        """Completed tasks leave the project-data endpoint, so ask for them explicitly."""
        found: dict[str, dict[str, Any]] = {}
        tomorrow = datetime.combine(date.today() + timedelta(days=1), time())
        windows = [(datetime(2000, 1, 1), tomorrow)]
        while windows:
            start, end = windows.pop()
            tasks = self._call("POST", "/open/v1/task/completed", {
                "projectIds": [project_id], "startDate": f"{start.isoformat()}+0000",
                "endDate": f"{end.isoformat()}+0000"}) or []
            if len(tasks) >= 200:
                # The endpoint caps a window at 200 tasks, so a full one may be
                # truncated: halve it. Halves share a boundary; ids deduplicate.
                half = timedelta(seconds=(end - start) // timedelta(seconds=2))
                if not half:
                    raise TickTickError("Too many tasks were completed at the same moment for TickTick to list; "
                                        "sync stopped to avoid incomplete data.")
                windows += [(start, start + half), (start + half, end)]
                continue
            for task in tasks:
                if isinstance(task, dict) and task.get("id"):
                    found[str(task["id"])] = task
        return list(found.values())

    def project_tasks(self, project_id: str) -> list[dict[str, Any]]:
        """Every task in a list: open ones plus the completed ones kept elsewhere."""
        data = self._call("GET", f"/open/v1/project/{project_id}/data")
        if not isinstance(data, dict):
            raise TickTickError(f"Cannot read linked TickTick list {project_id}; sync stopped without inferring deletions.")
        found = {str(t["id"]): t for t in (data.get("tasks") or []) if isinstance(t, dict) and t.get("id")}
        for task in self.completed_tasks(project_id):
            found.setdefault(str(task["id"]), task)
        return [dict(task, projectId=task.get("projectId") or project_id) for task in found.values()]

    def tagged_tasks(self, tags: list[str]) -> list[dict[str, Any]]:
        """Search each project tag account-wide, including Inbox and completed tasks.

        TickTick combines multiple tags with AND, so query them separately.
        The filter endpoint caps results at 200: fail closed rather than use
        an incomplete snapshot to reconcile or delete tasks.
        """
        found: dict[str, dict[str, Any]] = {}
        tags_list = sorted(set(tags))
        if not tags_list:
            return []

        def _fetch_tag(tag: str) -> tuple[str, Any]:
            return tag, self._call("POST", "/open/v1/task/filter", {"tag": [tag]})

        with ThreadPoolExecutor(max_workers=min(len(tags_list), 10)) as pool:
            for tag, tasks in pool.map(_fetch_tag, tags_list):
                if not isinstance(tasks, list):
                    raise TickTickError("TickTick tag discovery failed; sync stopped without applying changes.")
                if len(tasks) >= 200:
                    raise TickTickError(f"Tag {tag!r} reached TickTick's 200-task search limit; sync stopped to avoid incomplete data.")
                for task in tasks:
                    if not isinstance(task, dict) or not task.get("id"):
                        continue
                    if not task.get("projectId"):
                        raise TickTickError("TickTick returned a tagged task without its list id; sync stopped.")
                    found[str(task["id"])] = task
        return list(found.values())

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._call("POST", "/open/v1/task", payload) or {}

    def task(self, project_id: str, task_id: str) -> dict[str, Any] | None:
        return self._call("GET", f"/open/v1/project/{project_id}/task/{task_id}")

    def update_task(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._call("POST", f"/open/v1/task/{task_id}", payload) or {}

    def complete_task(self, project_id: str, task_id: str) -> None:
        self._call("POST", f"/open/v1/project/{project_id}/task/{task_id}/complete")

    def delete_task(self, project_id: str, task_id: str) -> None:
        self._call("DELETE", f"/open/v1/project/{project_id}/task/{task_id}")

    def find_list(self, list_id: str = "") -> tuple[str, str]:
        """Find the dedicated list without creating anything (safe for previews)."""
        projects = self.projects()
        match = next((p for p in projects if list_id and p.get("id") == list_id), None)
        match = match or next((p for p in projects if p.get("name") == LIST_NAME and p.get("kind") == "TASK"), None)
        return (str(match["id"]), str(match.get("name", LIST_NAME))) if match else ("", LIST_NAME)

    def ensure_list(self, list_id: str = "") -> tuple[str, str]:
        """Return (list id, list name), creating the dedicated list when absent."""
        found = self.find_list(list_id)
        if found[0]:
            return found
        created = self.create_project(LIST_NAME)
        if not created.get("id"):
            raise TickTickError("TickTick did not return an id for the new TODO.md list.")
        return str(created["id"]), str(created.get("name", LIST_NAME))

    def ensure_tag(self, label: str) -> str:
        name = label.strip().lower()[:64]
        if not name:
            raise TickTickError("Cannot sync an empty project name as a TickTick tag.")
        if name in self.tag_cache:
            return name
        existing = {str(t.get("name", "")).lower() for t in self.tags()}
        if name not in existing:
            self.create_tag(name, label.strip()[:64])
        self.tag_cache[name] = name
        return name
