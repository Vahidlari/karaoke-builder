import socket
import subprocess
import sys
import textwrap
import threading
import uuid

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from karaoke.server import app as server

LOCAL = "http://127.0.0.1:8765"
REMOTE = ("192.168.1.20", 50000)


def client(app, address=("127.0.0.1", 50000), base_url=LOCAL):
    return TestClient(app, base_url=base_url, client=address)


def make_package(tmp_path, monkeypatch, modules):
    name = f"pkg_{uuid.uuid4().hex}"
    folder = tmp_path / name
    folder.mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    for module, code in modules.items():
        (folder / f"{module}.py").write_text(textwrap.dedent(code), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    return name


ROUTES_A = """
    import contextlib
    from fastapi import APIRouter, WebSocket

    router = APIRouter()
    HOME = ("/a", 0)
    PUBLIC_PREFIXES = ("/pub", "/static/pub")
    events = []

    @contextlib.asynccontextmanager
    async def lifespan(app):
        events.append("in")
        yield
        events.append("out")

    @router.get("/a")
    def a():
        return "a"

    @router.get("/pub/hello")
    def hello():
        return "hello"

    @router.get("/public-not")
    def not_public():
        return "no"

    @router.websocket("/ws")
    async def ws(socket: WebSocket):
        await socket.accept()
        await socket.send_text("hi")
        await socket.close()
"""

ROUTES_B = """
    import contextlib
    from fastapi import APIRouter

    router = APIRouter()
    HOME = ("/b", 5)
    events = []

    @contextlib.asynccontextmanager
    async def lifespan(app):
        events.append("in")
        yield
        events.append("out")

    @router.get("/b")
    def b():
        return "b"
"""


@pytest.fixture
def package(tmp_path, monkeypatch):
    modules = {"routes_a": ROUTES_A, "routes_b": ROUTES_B, "helper": "raise AssertionError('loaded')\n"}
    return make_package(tmp_path, monkeypatch, modules)


def test_real_app_discovers_player_routes():
    assert "karaoke.server.routes_player" in server.create_app().state.route_modules


def test_discovery_home_public_and_lifespan(package):
    app = server.create_app(package)
    assert app.state.route_modules == [f"{package}.routes_a", f"{package}.routes_b"]
    assert app.state.public_prefixes == ("/pub", "/static/pub")
    a, b = (sys.modules[name] for name in app.state.route_modules)
    with client(app) as c:
        assert a.events == ["in"] and b.events == ["in"]
        r = c.get("/", follow_redirects=False)
        assert (r.status_code, r.headers["location"]) == (307, "/b")
        assert c.get("/a").json() == "a"
    assert a.events == ["in", "out"] and b.events == ["in", "out"]


def test_duplicate_route_raises(tmp_path, monkeypatch):
    name = make_package(tmp_path, monkeypatch, {"routes_a": ROUTES_B, "routes_b": ROUTES_B})
    with pytest.raises(server.RouteConflict):
        server.create_app(name)


def test_module_without_router_fails(tmp_path, monkeypatch):
    name = make_package(tmp_path, monkeypatch, {"routes_a": "HOME = ('/a', 0)\n"})
    with pytest.raises(Exception, match="router"):
        server.create_app(name)


def test_import_error_stops_start_up(tmp_path, monkeypatch):
    name = make_package(tmp_path, monkeypatch, {"routes_a": "import no_such_module_here\n"})
    with pytest.raises(ImportError):
        server.create_app(name)


def route_paths(app):
    for route in app.routes:
        path = route.path.replace("{song_id}", "nope").replace("{stem}", "vocals")
        yield "/static/common.css" if path == "/static" else path


def test_every_real_route_refuses_other_devices(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    app = server.create_app()
    paths = list(route_paths(app))
    assert {"/", "/player", "/api/player/songs", "/static/common.css"} <= set(paths)
    # The phone page is the one exception (A11): it is closed by a token, not by the address.
    assert app.state.public_prefixes == ("/phone",)
    public = {path for path in paths if path == "/phone" or path.startswith("/phone/")}
    assert public == {"/phone", "/phone/api/state", "/phone/static/{name}"}
    for path in public:
        assert client(app, REMOTE).get(path).status_code in (403, 404), path
    for path in [path for path in paths if path not in public]:
        assert client(app, REMOTE).get(path).status_code == 403, path
        forged = client(app, REMOTE).get(path, headers={"host": "127.0.0.1:8765"})
        assert forged.status_code == 403, path
        for host in ("127.0.0.1:8765", "localhost:8765"):
            r = client(app).get(path, headers={"host": host}, follow_redirects=False)
            assert r.status_code != 403, (path, host)
        rebound = client(app).get(path, headers={"host": "karaoke.example"})
        assert rebound.status_code == 403, path
        six = client(app, ("::1", 50000)).get(path, headers={"host": "[::1]:8765"}, follow_redirects=False)
        assert six.status_code != 403, path
    assert "only opens on the Mac" in client(app, REMOTE).get("/player").text


@pytest.mark.parametrize("address,allowed", [
    (("::ffff:127.0.0.1", 1), True),
    (("::ffff:192.168.1.20", 1), False),
    (("testclient", 1), False),
])
def test_client_address_forms(address, allowed):
    r = client(server.create_app(), address).get("/api/ping")
    assert (r.status_code == 200) is allowed


@pytest.mark.parametrize("host", ["127.0.0.1.example", "localhost:abc", "[::1]x", "", "127.0.0.1:1:2"])
def test_bad_host_headers(host):
    assert client(server.create_app()).get("/api/ping", headers={"host": host}).status_code == 403


def test_public_prefix_and_dot_segments(package):
    app = server.create_app(package)
    remote = client(app, REMOTE)
    assert remote.get("/pub/hello").json() == "hello"
    assert remote.get("/public-not").status_code == 403
    for c in (remote, client(app)):
        assert c.get("/pub/%2e%2e/player").status_code == 400
        assert c.get("/static/pub/%2e%2e/player.js").status_code == 400
        assert c.get("/pub/%2e/hello").status_code == 400


def test_websocket_guard(package):
    app = server.create_app(package)
    for url in ("/ws", "/pub/%2e%2e/ws"):
        with pytest.raises(WebSocketDisconnect) as refused:
            with client(app, REMOTE).websocket_connect(url, headers={"host": "127.0.0.1:8765"}):
                pass
        assert refused.value.code == 1008
    with client(app).websocket_connect("/ws", headers={"host": "127.0.0.1:8765"}) as ws:
        assert ws.receive_text() == "hi"


def test_security_headers_everywhere():
    app = server.create_app()
    local = client(app)
    responses = [
        local.get("/api/ping"),
        local.get("/api/%2e%2e/ping"),
        client(app, REMOTE).get("/api/ping"),
        local.get("/nothing"),
        local.get("/static/common.css"),
    ]
    assert [r.status_code for r in responses] == [200, 400, 403, 404, 200]
    for r in responses:
        csp = r.headers["content-security-policy"]
        assert "default-src 'self'" in csp and "frame-ancestors 'none'" in csp
        assert "unsafe-inline" not in csp and "http" not in csp
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["referrer-policy"] == "no-referrer"
        assert r.headers["cache-control"] == "no-cache"


def test_ping_and_no_docs_pages():
    c = client(server.create_app())
    assert c.get("/api/ping").json() == {"app": "karaoke-builder"}
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404, path


def test_server_imports_without_ml_packages():
    code = textwrap.dedent("""
        import sys

        class Block:
            def find_spec(self, name, path=None, target=None):
                if name.split(".")[0] in {"torch", "torchaudio", "demucs", "whisper", "librosa"}:
                    raise ImportError("blocked: " + name)

        sys.meta_path.insert(0, Block())
        from karaoke.server import app
        app.create_app()
    """)
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


class Run:
    """main() with the server, the probes and the browser replaced; nothing real is opened."""

    def __init__(self, monkeypatch, running=False, free=True):
        monkeypatch.delenv("KARAOKE_PORT", raising=False)
        monkeypatch.delenv("KARAOKE_NO_BROWSER", raising=False)
        self.served, self.opened = [], []
        self.was_opened = threading.Event()
        self.wait_for_browser = True
        answers = iter([running])
        monkeypatch.setattr(server, "is_running", lambda port: next(answers, True))
        monkeypatch.setattr(server, "port_free", lambda host, port: free)
        monkeypatch.setattr(server, "open_browser", self.open)
        monkeypatch.setattr(server.uvicorn, "run", self.serve)

    def open(self, url):
        self.opened.append(url)
        self.was_opened.set()

    def serve(self, app, **options):
        self.served.append(options)
        if self.wait_for_browser:
            assert self.was_opened.wait(5), "browser not opened"


def test_main_defaults(monkeypatch, capsys):
    run = Run(monkeypatch)
    assert server.main([]) == 0
    options = run.served[0]
    assert (options["host"], options["port"], options["proxy_headers"]) == ("0.0.0.0", 8765, False)
    assert options["server_header"] is False and options["access_log"] is False
    assert run.opened == ["http://127.0.0.1:8765/"]
    assert "Karaoke: http://127.0.0.1:8765/" in capsys.readouterr().out


def test_main_port_from_environment_and_argument(monkeypatch):
    run = Run(monkeypatch)
    run.wait_for_browser = False
    monkeypatch.setenv("KARAOKE_PORT", "9001")
    server.main(["--no-open"])
    second = Run(monkeypatch)
    second.wait_for_browser = False
    server.main(["--no-open", "--port", "9002", "--host", "127.0.0.1"])
    served = run.served + second.served
    assert [(o["host"], o["port"]) for o in served] == [("0.0.0.0", 9001), ("127.0.0.1", 9002)]
    assert run.opened + second.opened == []


def test_main_no_browser_environment(monkeypatch):
    run = Run(monkeypatch)
    run.wait_for_browser = False
    monkeypatch.setenv("KARAOKE_NO_BROWSER", "1")
    server.main([])
    assert run.served and run.opened == []


@pytest.mark.parametrize("args,opened", [([], ["http://127.0.0.1:8765/"]), (["--no-open"], [])])
def test_main_already_running(monkeypatch, capsys, args, opened):
    run = Run(monkeypatch, running=True)
    assert server.main(args) == 0
    assert run.served == [] and run.opened == opened
    assert "already running" in capsys.readouterr().out


def test_main_port_taken(monkeypatch, capsys):
    run = Run(monkeypatch, free=False)
    assert server.main([]) == 3
    assert run.served == [] and run.opened == []
    assert capsys.readouterr().out.startswith("BLOCKED: port 8765 is used by another program.")


def test_port_probes_on_a_taken_port():
    with socket.socket() as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        assert server.port_free("0.0.0.0", port) is False


class Opened:
    def __init__(self, monkeypatch, returncode=0, error=None):
        self.commands, self.fallback = [], []

        def run(command, **options):
            self.commands.append(command)
            if error:
                raise error
            return subprocess.CompletedProcess(command, returncode)

        monkeypatch.setattr(server.subprocess, "run", run)
        monkeypatch.setattr(server.webbrowser, "open", self.fallback.append)
        monkeypatch.setattr(server.sys, "platform", "darwin")


def test_browser_is_chrome(monkeypatch):
    opened = Opened(monkeypatch)
    server.open_browser(LOCAL)
    assert opened.commands == [["/usr/bin/open", "-a", "Google Chrome", LOCAL]]
    assert opened.fallback == []


@pytest.mark.parametrize("options", [{"returncode": 1}, {"error": OSError("no open")}])
def test_browser_falls_back_without_chrome(monkeypatch, options):
    opened = Opened(monkeypatch, **options)
    server.open_browser(LOCAL)
    assert opened.fallback == [LOCAL]
