"""Start the loopback service before a global MCP bridge needs it."""

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SERVICE_START_TIMEOUT = 20
MCP_HEALTH_TIMEOUT = 2
MCP_REQUEST_TIMEOUT = 30
MCP_STARTUP_TIMEOUT = SERVICE_START_TIMEOUT + 15
MCP_TOOL_TIMEOUT = SERVICE_START_TIMEOUT + MCP_HEALTH_TIMEOUT + MCP_REQUEST_TIMEOUT + 8

_INHERITED_ENV = {
    "all_proxy",
    "appdata",
    "comspec",
    "deepseek_api_key",
    "homedrive",
    "homepath",
    "http_proxy",
    "https_proxy",
    "localappdata",
    "moonshot_api_key",
    "no_proxy",
    "pathext",
    "path",
    "pythonhome",
    "pythonioencoding",
    "pythonutf8",
    "requests_ca_bundle",
    "ssl_cert_file",
    "systemdrive",
    "systemroot",
    "temp",
    "tmp",
    "userprofile",
    "windir",
}


def service_environment():
    return tuple(
        f"{key}={value}"
        for key, value in os.environ.items()
        if key.casefold() in _INHERITED_ENV
    )


def probe(port):
    """No credentials, redirects, proxies or mutations in the readiness probe."""
    try:
        response = httpx.get(
            f"http://127.0.0.1:{port}/api/diagnostics",
            timeout=httpx.Timeout(2, connect=0.5),
            trust_env=False,
            follow_redirects=False,
        )
        response.raise_for_status()
        data = response.json()
    except (httpx.ConnectError, httpx.ConnectTimeout):
        # Windows can take over two seconds to report a refused loopback
        # connection. The launcher's OS lock and pre-bind arbitrate startup.
        return "offline"
    except httpx.TimeoutException:
        raise RuntimeError("Agora 本机诊断超时，未启动第二个服务。") from None
    except (ValueError, httpx.HTTPError):
        raise RuntimeError(
            "本机端口未返回有效的 Agora 诊断，未发送工具请求。"
        ) from None
    if (
        not isinstance(data, dict)
        or data.get("service") != "loopback"
        or not isinstance(data.get("tools"), list)
        or "project_list" not in data["tools"]
    ):
        raise RuntimeError("无法识别本机 Agora 服务，请检查端口。")
    return data.get("bridge_status", "legacy")


def launch(port):
    command = [sys.executable, "-X", "utf8", "run.py", "--port", str(port)]
    if os.name == "nt":
        launch_windows_detached(command)
        return
    try:
        subprocess.Popen(
            command,
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        raise RuntimeError("无法启动本机 Agora 服务。") from None


def launch_windows_detached(command):
    """Start the fixed service command outside the MCP client's Job Object."""
    try:
        import win32com.client

        service = win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        process_class = service.Get("Win32_Process")
        params = process_class.Methods_("Create").InParameters.SpawnInstance_()
        params.CommandLine = subprocess.list2cmdline(command)
        params.CurrentDirectory = str(ROOT)

        startup = win32com.client.GetObject(
            r"winmgmts:Win32_ProcessStartup"
        ).SpawnInstance_()
        startup.ShowWindow = 0
        startup.EnvironmentVariables = service_environment()
        params.ProcessStartupInformation = startup
        result = service.ExecMethod(process_class.Path_.Path, "Create", params)
    except Exception:
        raise RuntimeError(
            "Windows 系统进程服务无法启动 Agora，未启动第二个后台。"
        ) from None
    if result.ReturnValue != 0:
        raise RuntimeError(
            f"Windows 系统进程服务拒绝启动 Agora，错误码 {result.ReturnValue}。"
        )


def ensure_service(port=8756, *, autostart=True):
    state = probe(port)
    if state == "offline" and autostart:
        launch(port)
    # Poll only readiness. A live server owns file repair. Never start a
    # competing server to replace a missing credential or replay a POST.
    deadline = time.monotonic() + (SERVICE_START_TIMEOUT if state == "offline" else 4)
    while True:
        if state == "ready":
            return
        if state == "legacy":
            raise RuntimeError("Agora 服务版本过旧，请在任务空闲时重启后台。")
        if time.monotonic() >= deadline:
            break
        time.sleep(0.15)
        state = probe(port)
    if state == "offline":
        raise RuntimeError("Agora 本机服务未启动，请检查端口、实例锁和前端构建。")
    reason = {"missing": "缺失", "mismatch": "不一致", "unreadable": "不可读"}.get(
        state, "状态异常"
    )
    raise RuntimeError(f"Agora 运行中，但 MCP 桥接文件{reason}，请检查本机目录权限。")
