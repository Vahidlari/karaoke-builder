"""The web app: route discovery, the local-only guard, and `python -m karaoke.server.app`.

A routes module provides `router` (required) and optionally `HOME = (path, priority)`,
`PUBLIC_PREFIXES` (paths other devices may reach) and `lifespan(app)` (an async context manager).
"""

import argparse
import contextlib
import importlib
import ipaddress
import os
import pkgutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse, RedirectResponse
from starlette.staticfiles import StaticFiles

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
PING = {"app": "karaoke-builder"}
DEFAULT_PORT = 8765
REFUSED = "Karaoke: this page only opens on the Mac that runs it."
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; "
                               "form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class RouteConflict(Exception):
    pass


def discover(package="karaoke.server"):
    """Import every routes_* module of the package, in name order."""
    root = importlib.import_module(package)
    names = sorted(m.name for m in pkgutil.iter_modules(root.__path__) if m.name.startswith("routes_"))
    modules = [importlib.import_module(f"{package}.{name}") for name in names]
    for module in modules:
        if not hasattr(module, "router"):
            raise TypeError(f"{module.__name__} has no `router`")
    return modules


def _check_conflicts(modules):
    seen = {("GET", "/"): "the app", ("GET", "/api/ping"): "the app"}
    for module in modules:
        for route in module.router.routes:
            path = getattr(route, "path", None)
            if path is None:
                raise TypeError(f"{module.__name__}: no include_router; declare on `router`")
            for method in getattr(route, "methods", None) or ("WEBSOCKET",):
                owner = seen.setdefault((method, path), module.__name__)
                if owner != module.__name__:
                    raise RouteConflict(f"{method} {path}: {owner} and {module.__name__}")


def _host_name(value):
    """The host of a Host header without its port; None if the header is malformed."""
    if value.startswith("["):
        name, bracket, rest = value[1:].partition("]")
        if not bracket or (rest and not (rest.startswith(":") and rest[1:].isdigit())):
            return None
        return name
    name, colon, port = value.partition(":")
    if colon and not port.isdigit():
        return None
    return name


def _is_loopback(client):
    if not client:
        return False
    try:
        address = ipaddress.ip_address(client[0])
    except ValueError:
        return False
    return (getattr(address, "ipv4_mapped", None) or address).is_loopback


class Guard:
    """Outermost app middleware: only this Mac may use a path, unless it is public. Adds the headers."""

    def __init__(self, app, public_prefixes=()):
        self.app = app
        self.public_prefixes = tuple(public_prefixes)

    def _is_public(self, path):
        return any(path == p or path.startswith(p.rstrip("/") + "/") for p in self.public_prefixes)

    def _is_local(self, scope):
        hosts = Headers(scope=scope).getlist("host")
        return _is_loopback(scope.get("client")) and len(hosts) == 1 and _host_name(hosts[0]) in LOCAL_HOSTS

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers[name] = value
                headers.setdefault("Cache-Control", "no-cache")
            await send(message)

        path = scope["path"]
        refusal = None
        if {".", ".."} & set(path.split("/")):
            refusal = PlainTextResponse("Bad path.", status_code=400)
        elif not (self._is_public(path) or self._is_local(scope)):
            refusal = PlainTextResponse(REFUSED, status_code=403)
        if refusal is None:
            await self.app(scope, receive, send_with_headers)
        elif scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            await refusal(scope, receive, send_with_headers)


def create_app(package="karaoke.server"):
    modules = discover(package)
    _check_conflicts(modules)

    @contextlib.asynccontextmanager
    async def lifespan(app):
        async with contextlib.AsyncExitStack() as stack:
            for module in modules:
                if hasattr(module, "lifespan"):
                    await stack.enter_async_context(module.lifespan(app))
            yield

    # The built-in documentation pages load scripts from the internet, so they are off.
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    homes = [module.HOME for module in modules if hasattr(module, "HOME")]
    home = max(homes, key=lambda item: item[1])[0] if homes else None
    app.state.route_modules = [module.__name__ for module in modules]
    app.state.public_prefixes = tuple(p for m in modules for p in getattr(m, "PUBLIC_PREFIXES", ()))
    app.state.home = home

    @app.get("/api/ping")
    def ping():
        return PING

    if home:
        @app.get("/")
        def root():
            return RedirectResponse(home, status_code=307)

    for module in modules:
        # Not include_router: it nests the module's routes, and app.routes should list every path.
        app.router.routes.extend(module.router.routes)
    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
    app.add_middleware(Guard, public_prefixes=app.state.public_prefixes)
    return app


def is_running(port):
    try:
        return httpx.get(f"http://127.0.0.1:{port}/api/ping", trust_env=False, timeout=2).json() == PING
    except (httpx.HTTPError, ValueError):
        return False


def port_free(host, port):
    # macOS lets 0.0.0.0 bind next to another program's 127.0.0.1 listener, so try to connect too.
    with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), timeout=1):
        return False
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((host, port))
    except (OSError, OverflowError):
        return False
    return True


def open_browser(url):
    """Google Chrome if it is installed, otherwise the default browser."""
    if sys.platform == "darwin":
        try:
            command = ["/usr/bin/open", "-a", "Google Chrome", url]
            if subprocess.run(command, capture_output=True, timeout=30).returncode == 0:
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
    webbrowser.open(url)


def _open_when_ready(url, port, stopped):
    deadline = time.monotonic() + 30
    while not stopped.is_set() and time.monotonic() < deadline:
        if is_running(port):
            open_browser(url)
            return
        stopped.wait(0.2)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m karaoke.server.app")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=os.environ.get("KARAOKE_PORT") or str(DEFAULT_PORT))
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)
    browse = not args.no_open and os.environ.get("KARAOKE_NO_BROWSER") != "1"
    url = f"http://127.0.0.1:{args.port}/"

    if is_running(args.port):
        print(f"Karaoke is already running at {url}", flush=True)
        if browse:
            open_browser(url)
        return 0
    if not port_free(args.host, args.port):
        print(f"BLOCKED: port {args.port} is used by another program. Close it, or start with "
              "KARAOKE_PORT=<other port> ./Karaoke.command", flush=True)
        return 3
    app = create_app()
    print(f"Karaoke: {url} (close this window to stop)", flush=True)
    stopped = threading.Event()
    opener = None
    if browse:
        opener = threading.Thread(target=_open_when_ready, args=(url, args.port, stopped), daemon=True)
        opener.start()
    try:
        # proxy_headers off: no header may change the client address the guard looks at.
        uvicorn.run(app, host=args.host, port=args.port, proxy_headers=False, server_header=False,
                    access_log=False, log_level="warning")
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
        if opener:
            opener.join(5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
