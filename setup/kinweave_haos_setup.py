#!/usr/bin/env python3
"""Install and check the KinWeave HAOS bridge on an OpenWrt router.

The script is intentionally a *guided installer*:

1. checks the HAOS KinWeave add-on API and the supplied machine API token;
2. connects to OpenWrt over SSH, detects the router architecture;
3. installs/updates the bridge using the existing install-haos-bridge.sh;
4. waits for the router to complete KinWeave admission (BOOTSTRAP_COMPLETE);
5. waits for the administrator to register the /haos service in PFNet.

Step 4 and step 5 require an administrator action outside this script.  The
script never fakes admission and never registers a PFNet service itself.
"""

from __future__ import annotations

import argparse
import getpass
import ipaddress
import json
import re
import shlex
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

try:
    import paramiko
except ImportError:  # handled with a helpful message in main()
    paramiko = None  # type: ignore[assignment]


TOTAL_STEPS = 5


def emit(message: str = "") -> None:
    print(message, flush=True)


def step(number: int, title: str) -> None:
    emit()
    emit(f"[{number}/{TOTAL_STEPS}] {title}")


def ok(message: str) -> None:
    emit(f"  ✓ {message}")


def warn(message: str) -> None:
    emit(f"  ! {message}")


def error(message: str) -> None:
    emit(f"  ✗ {message}")


def prompt_value(label: str, default: Optional[str] = None, *, secret: bool = False) -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = getpass.getpass(f"{label}{suffix}: ") if secret else input(f"{label}{suffix}: ")
    except EOFError as exc:
        raise RuntimeError("没有收到输入") from exc
    value = value.strip()
    if not value and default is not None:
        return default
    return value


def parse_env_file(text: str) -> Dict[str, str]:
    """Parse the simple KEY='value' file used by /etc/kinweave/*.env."""
    result: Dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        result[key.strip()] = value
    return result


def normalize_url(url: str) -> str:
    return url.rstrip("/")


def http_get(url: str, token: Optional[str] = None, timeout: float = 8.0) -> Tuple[Optional[int], bytes, Optional[str]]:
    headers: Dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(), None
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), None
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return None, b"", str(exc)


def resolve_host(host: str) -> Optional[str]:
    try:
        return socket.gethostbyname(host)
    except OSError:
        return None


def parse_haos_target(raw: str) -> Tuple[str, str, str, int, str]:
    """Return (scheme, input_host, bridge_host, port, upstream_base).

    Prefer an IP for the bridge upstream.  OpenWrt often does not resolve the
    PC's mDNS name; the bridge health checks run from the router.
    """
    raw = raw.strip()
    if not raw:
        raise ValueError("HAOS 地址为空")
    if "://" not in raw:
        raw = "http://" + raw
    parts = urllib.parse.urlsplit(raw)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("HAOS 地址只支持 http:// 或 https://")
    host = parts.hostname
    if not host:
        raise ValueError("HAOS 地址缺少主机名")
    port = parts.port or 8098
    if not (1 <= port <= 65535):
        raise ValueError("HAOS 端口无效")

    try:
        ipaddress.ip_address(host)
        bridge_host = host
    except ValueError:
        resolved = resolve_host(host)
        bridge_host = resolved or host
    upstream = normalize_url(f"{scheme}://{bridge_host}:{port}")
    return scheme, host, bridge_host, port, upstream


class RouterSSH:
    def __init__(self, host: str, port: int, user: str, password: str) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.client = None  # type: ignore[assignment]

    def connect(self) -> None:
        if paramiko is None:
            raise RuntimeError(
                "缺少 Python 依赖 paramiko。请运行 python -m pip install paramiko，"
                "或使用 setup 目录下的 .cmd 启动器自动安装。"
            )
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            client.connect(
                self.host,
                self.port,
                self.user,
                self.password,
                timeout=12,
                banner_timeout=12,
                auth_timeout=12,
                look_for_keys=False,
                allow_agent=False,
            )
        except Exception as exc:
            raise RuntimeError(
                f"无法通过 SSH 连接 {self.user}@{self.host}:{self.port}: {exc}"
            ) from exc
        self.client = client

    def close(self) -> None:
        if self.client is not None:
            try:
                self.client.close()
            finally:
                self.client = None

    def run(self, command: str, timeout: float = 60.0) -> Tuple[int, str, str]:
        if self.client is None:
            raise RuntimeError("SSH 尚未连接")
        try:
            _, stdout, stderr = self.client.exec_command(command, timeout=timeout)
            out = stdout.read().decode("utf-8", "replace")
            err = stderr.read().decode("utf-8", "replace")
            rc = stdout.channel.recv_exit_status()
            return rc, out, err
        except Exception as exc:
            raise RuntimeError(f"SSH 命令执行失败: {exc}") from exc

    def upload_bytes(self, data: bytes, remote_path: str, timeout: float = 120.0) -> None:
        if self.client is None:
            raise RuntimeError("SSH 尚未连接")
        stdin, stdout, stderr = self.client.exec_command(
            f"cat > {shlex.quote(remote_path)}", timeout=timeout
        )
        stdin.write(data)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdout.read()
        err = stderr.read().decode("utf-8", "replace")
        rc = stdout.channel.recv_exit_status()
        if rc != 0:
            raise RuntimeError(f"上传 {remote_path} 失败 (rc={rc}): {err.strip()}")


def remote_is_root(router: RouterSSH) -> bool:
    rc, out, _ = router.run("id -u 2>/dev/null")
    return rc == 0 and out.strip() == "0"


def remote_arch(router: RouterSSH) -> str:
    rc, out, err = router.run("uname -m 2>/dev/null")
    if rc != 0:
        raise RuntimeError(f"无法读取 OpenWrt 架构: {err.strip()}")
    machine = out.strip()
    if machine in ("aarch64", "arm64"):
        return "arm64"
    if machine in ("x86_64", "amd64"):
        return "amd64"
    raise RuntimeError(f"不支持的 OpenWrt 架构: {machine}")


def read_router_metadata(router: RouterSSH) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Read /etc/kinweave/haos.env and /etc/kinweave/agent.env if present."""
    rc, out, _ = router.run("cat /etc/kinweave/haos.env 2>/dev/null || true")
    haos_env = parse_env_file(out) if rc == 0 else {}
    rc, out, _ = router.run("cat /etc/kinweave/agent.env 2>/dev/null || true")
    agent_env = parse_env_file(out) if rc == 0 else {}
    return haos_env, agent_env


def detect_haos_from_router(router: RouterSSH) -> Optional[str]:
    """Try existing bridge env, then DHCP leases, then PC mDNS."""
    haos_env, _ = read_router_metadata(router)
    existing = haos_env.get("KINWEAVE_HAOS_UPSTREAM", "").strip()
    if existing:
        emit(f"  已从路由器现有配置读取 HAOS 地址: {existing}")
        return existing

    rc, leases, _ = router.run("cat /tmp/dhcp.leases 2>/dev/null || true")
    candidates: list[str] = []
    if rc == 0:
        for line in leases.splitlines():
            fields = line.split()
            if len(fields) < 4:
                continue
            ip = fields[2]
            hostname = fields[3].strip().lower()
            if hostname in ("*", ""):
                continue
            if any(token in hostname for token in ("homeassistant", "home-assistant", "haos")):
                if ip not in candidates:
                    candidates.append(ip)
    if len(candidates) == 1:
        emit(f"  已从 OpenWrt DHCP 租约识别 HAOS 地址: {candidates[0]}")
        return candidates[0]
    if len(candidates) > 1:
        emit(f"  DHCP 中发现多个候选 HAOS 地址: {', '.join(candidates)}")

    for name in ("homeassistant.local", "haos.local"):
        resolved = resolve_host(name)
        if resolved:
            emit(f"  已通过 {name} 解析出 HAOS 地址: {resolved}")
            return resolved
    return None


def check_haos_api(upstream: str, token: str) -> None:
    health_url = upstream + "/health"
    status, body, net_error = http_get(health_url)
    if net_error or status is None:
        raise RuntimeError(
            f"无法从当前电脑访问 HAOS KinWeave API ({health_url}): {net_error or '连接失败'}"
        )
    if status != 200:
        raise RuntimeError(
            f"HAOS KinWeave /health 返回 HTTP {status}；请确认 HAOS 插件已安装并启动，"
            f"地址 {upstream} 正确。"
        )

    model_url = upstream + "/api/v1/model"
    status, body, net_error = http_get(model_url, token=token, timeout=15)
    if net_error or status is None:
        raise RuntimeError(f"无法访问 HAOS KinWeave /api/v1/model: {net_error}")
    if status in (401, 403):
        raise RuntimeError(
            "HAOS KinWeave /api/v1/model 返回 401/403：机器 API Token 不正确，"
            "或者 HAOS 地址指向了另一个实例。"
        )
    if status != 200:
        raise RuntimeError(
            f"HAOS KinWeave /api/v1/model 返回 HTTP {status}：{body[:300].decode('utf-8', 'replace')}"
        )
    try:
        parsed = json.loads(body.decode("utf-8"))
    except Exception:
        parsed = {}
    counts = parsed.get("counts") if isinstance(parsed, dict) else None
    if counts:
        ok(f"HAOS 插件在线，Token 有效（{counts.get('devices', '?')} devices / {counts.get('entities', '?')} entities）")
    else:
        ok("HAOS 插件在线，Token 有效")


def build_binary_paths(args: argparse.Namespace, arch: str) -> Tuple[Path, Path]:
    if args.bundle_dir:
        bundle = Path(args.bundle_dir)
    else:
        bundle = Path(__file__).resolve().parent.parent
    installer = Path(args.installer) if args.installer else bundle / "openwrt-bridge" / "install-haos-bridge.sh"
    binary = Path(args.binary) if args.binary else bundle / "openwrt-bridge" / "bin" / f"kinweave-haos-bridge-{arch}-stripped"
    if not installer.exists():
        raise RuntimeError(f"找不到安装脚本: {installer}")
    if not binary.exists():
        raise RuntimeError(
            f"找不到 {arch} 桥接器二进制: {binary}；请保留完整的 openwrt-bridge/bin/ 目录。"
        )
    return installer, binary


def bridge_state(router: RouterSSH, haos_env: Dict[str, str]) -> str:
    """Return a short description of the current bridge state."""
    rc_installed, out_installed, _ = router.run(
        "test -x /usr/bin/kinweave-haos-bridge && echo yes || echo no"
    )
    installed = out_installed.strip() == "yes"
    rc_running, out_running, _ = router.run(
        "/etc/init.d/kinweave-haos-bridge running >/dev/null 2>&1 && echo yes || echo no"
    )
    running = out_running.strip() == "yes"
    upstream = haos_env.get("KINWEAVE_HAOS_UPSTREAM", "")
    rc_model, out_model, _ = router.run(
        "if command -v curl >/dev/null 2>&1; then "
        "curl -sS -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:8097/api/v1/model 2>/dev/null || true; "
        "else wget -q -T 5 -O /dev/null http://127.0.0.1:8097/api/v1/model >/dev/null 2>&1 && echo 200 || echo 0; fi"
    )
    model_http = out_model.strip() if rc_model == 0 else ""
    return json.dumps(
        {
            "installed": installed,
            "running": running,
            "upstream": upstream,
            "model_http": model_http,
        },
        ensure_ascii=False,
    )


def install_bridge(
    router: RouterSSH,
    installer: Path,
    binary: Path,
    upstream: str,
    token: str,
    allow_control: bool,
) -> None:
    ok_run, out_tmp, err_tmp = router.run("mktemp -d /tmp/kinweave-haos-setup.XXXXXX")
    temp_dir = out_tmp.strip()
    if ok_run != 0 or not temp_dir:
        raise RuntimeError(f"无法在路由器创建临时目录: {err_tmp.strip()}")
    temp_token = f"{temp_dir}/haos.token"
    temp_binary = f"{temp_dir}/kinweave-haos-bridge"
    temp_installer = f"{temp_dir}/install-haos-bridge.sh"
    try:
        emit("  上传安装脚本...")
        router.upload_bytes(installer.read_bytes(), temp_installer)
        emit("  上传桥接器二进制...")
        router.upload_bytes(binary.read_bytes(), temp_binary)
        router.upload_bytes((token + "\n").encode("utf-8"), temp_token)
        chmod_cmd = (
            f"chmod 0755 {shlex.quote(temp_installer)} {shlex.quote(temp_binary)}; "
            f"chmod 0600 {shlex.quote(temp_token)}"
        )
        rc, out, err = router.run(chmod_cmd)
        if rc != 0:
            raise RuntimeError(f"设置临时文件权限失败: {err.strip()}")

        cmd = (
            f"sh {shlex.quote(temp_installer)} "
            f"--upstream {shlex.quote(upstream)} "
            f"--token-file {shlex.quote(temp_token)} "
            f"--binary {shlex.quote(temp_binary)}"
        )
        if allow_control:
            cmd += " --allow-control"
        emit("  在 OpenWrt 执行安装脚本...")
        rc, out, err = router.run(cmd, timeout=180)
        if out.strip():
            for line in out.splitlines():
                if line.strip():
                    emit(f"    {line}")
        if err.strip():
            for line in err.splitlines():
                if line.strip():
                    emit(f"    ! {line}")
        if rc != 0:
            raise RuntimeError(f"安装脚本退出码 {rc}")
    finally:
        router.run(f"rm -rf {shlex.quote(temp_dir)}", timeout=30)


def verify_bridge(router: RouterSSH) -> None:
    _, out, _ = router.run(
        "/etc/init.d/kinweave-haos-bridge running >/dev/null 2>&1 && echo yes || echo no"
    )
    if out.strip() != "yes":
        raise RuntimeError("桥接器服务没有运行")
    for path in ("healthz", "health", "api/v1/model"):
        rc, out, err = router.run(
            f"if command -v curl >/dev/null 2>&1; then "
            f"curl -sS -m 8 -o /dev/null -w '%{{http_code}}' http://127.0.0.1:8097/{path}; "
            f"else wget -q -T 8 -O /dev/null http://127.0.0.1:8097/{path} >/dev/null 2>&1 && echo 200 || echo 0; fi"
        )
        code = out.strip()
        if rc != 0 or code != "200":
            raise RuntimeError(f"桥接器 127.0.0.1:8097/{path} 检查失败 (HTTP {code or '?'}): {err.strip()}")
    ok("桥接器运行正常；/healthz、/health、/api/v1/model 均返回 200")


def read_admission_state(router: RouterSSH) -> str:
    rc, out, _ = router.run(
        "/usr/bin/kinweave-agent bootstrap-state inspect "
        "--state /var/lib/kinweave/bootstrap-state.json --field status 2>/dev/null"
    )
    if rc != 0:
        return ""
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    return lines[-1] if lines else ""


def listener_6443(router: RouterSSH) -> bool:
    rc, out, _ = router.run("netstat -lnt 2>/dev/null | grep -q ':6443'")
    if rc == 0:
        return True
    rc, out, _ = router.run("ss -lnt 2>/dev/null | grep -q ':6443'")
    return rc == 0


def tailscale_summary(router: RouterSSH) -> str:
    rc, out, _ = router.run("tailscale status 2>/dev/null | head -8")
    return out.strip() if rc == 0 else ""


def wait_for_admission(router: RouterSSH, args: argparse.Namespace) -> bool:
    step(4, "等待路由器 KinWeave admission")
    shown = False
    last_status = ""
    while True:
        status = read_admission_state(router)
        if status != last_status:
            emit(f"  当前 bootstrap 状态: {status or '未知'}")
            last_status = status
        serving = listener_6443(router)
        if serving and (status == "BOOTSTRAP_COMPLETE" or not status):
            ok("路由器 admission 已完成，kinweave-agent 的 :6443 已开始监听")
            return True

        if not shown:
            shown = True
            if status == "BOOTSTRAP_COMPLETE":
                warn("admission 状态已完成，但 :6443 尚未监听，继续等待 agent 进入 serve...")
            else:
                warn("路由器还没有完成 admission；桥接器已安装，但 PFNet 入口尚未启动。")
                emit("  请在管理端 KinWeave App 中让路由器上线并批准 admission。")
                emit("  脚本会继续等待；批准后会自动继续。按 Ctrl+C 可退出。")
                peers = tailscale_summary(router)
                if peers:
                    emit("  tailscale 状态（请确认管理端节点在线）:")
                    for line in peers.splitlines():
                        emit(f"    {line}")
        if args.no_wait:
            error("当前卡在第 4 步：路由器尚未完成 admission 或 :6443 未监听。")
            emit("  管理员批准后重新运行本脚本；不使用 --no-wait 时脚本会在这里轮询等待。")
            return False
        time.sleep(args.wait_interval)


def read_service_snapshot(router: RouterSSH) -> Tuple[bool, Dict[str, Any], str]:
    """Read the local fsrd service snapshot through the loopback mgmt API.

    The token is sourced from /etc/kinweave/agent.env on the router and passed
    to curl through a temporary header file; it is never printed by this
    script.
    """
    command = (
        ". /etc/kinweave/agent.env 2>/dev/null || exit 90; "
        "umask 077; "
        "H=$(mktemp /tmp/kinweave-haos-headers.XXXXXX) || exit 91; "
        "printf 'header = \"Authorization: Bearer %s\"\\n' \"$ROUTER_MGMT_TOKEN\" > \"$H\" || { rm -f \"$H\"; exit 92; }; "
        "curl -sS -m 8 -K \"$H\" http://127.0.0.1:8090/v1/fsr/services; "
        "rc=$?; rm -f \"$H\"; exit $rc"
    )
    rc, out, err = router.run(command, timeout=20)
    if rc != 0:
        return False, {}, (err.strip() or out.strip() or f"rc={rc}")
    try:
        data = json.loads(out)
    except Exception as exc:
        return False, {}, f"服务列表不是 JSON: {exc}; {out[:200]}"
    return True, data, ""


def extract_haos_service(snapshot: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], str]:
    services = snapshot.get("services") if isinstance(snapshot, dict) else None
    if not isinstance(services, list):
        return None, ""
    chosen = None
    for service in services:
        if not isinstance(service, dict):
            continue
        base_path = str(service.get("base_path", "")).rstrip("/").lower()
        name = str(service.get("name", "")).strip().lower()
        display = str(service.get("display_name", "")).strip().lower()
        if base_path == "/haos" or name == "haos" or display == "haos":
            chosen = service
            break
    state = ""
    if chosen:
        lifecycle = chosen.get("lifecycle")
        if isinstance(lifecycle, dict):
            state = str(lifecycle.get("state", ""))
    return chosen, state


def read_router_identity(router: RouterSSH) -> Tuple[str, str]:
    _, agent_env = read_router_metadata(router)
    router_name = agent_env.get("KINWEAVE_ROUTER_NAME", "")
    rc, out, _ = router.run("cat /var/lib/kinweave/keystore/router_id 2>/dev/null || true")
    router_id = out.strip() if rc == 0 else ""
    return router_name.strip(), router_id.strip()


def wait_for_service(router: RouterSSH, args: argparse.Namespace) -> bool:
    step(5, "检查 PFNet /haos service 注册")
    router_name, router_id = read_router_identity(router)
    shown = False
    last_state = ""
    while True:
        snapshot_ok, snapshot, snapshot_err = read_service_snapshot(router)
        if snapshot_ok:
            service, state = extract_haos_service(snapshot)
            if service and state == "active":
                ok(f"/haos service 已注册并处于 active 状态")
                if router_name:
                    emit(f"  Router: {router_name}  Router-ID: {router_id or '?'}")
                    emit(f"  URL: https://{router_name}:6443/haos/api/v1/model")
                return True
            if service:
                if state != last_state:
                    emit(f"  /haos service 已存在，当前 lifecycle.state={state or '?'}")
                    last_state = state
            elif not shown:
                warn("路由器和 admission 已完成，但 PFNet 中还没有 /haos service。")
        else:
            if not shown:
                warn(f"暂时无法读取 PFNet 服务列表: {snapshot_err}")
        if not shown:
            shown = True
            profile_hint = "<profile>"
            router_hint = router_id or "<router-id>"
            emit("  这一步需要管理员 profile 执行一次 service add：")
            emit("    kinweavectl phone service add \\")
            emit(f"      --profile {profile_hint} --router-id {router_hint} \\")
            emit("      --name \"HAOS\" --backend-host 127.0.0.1 --backend-port 8097 \\")
            emit("      --path-mode strip_prefix --access-profile admin-only --wait")
            emit("  脚本会继续等待；完成后会自动继续。按 Ctrl+C 可退出。")
        if args.no_wait:
            error("当前卡在第 5 步：/haos service 尚未 active。")
            emit("  完成管理员 service add 后重新运行本脚本；不使用 --no-wait 时脚本会在这里轮询等待。")
            return False
        time.sleep(args.wait_interval)


def print_summary(router: RouterSSH, args: argparse.Namespace, upstream: str) -> None:
    haos_env, agent_env = read_router_metadata(router)
    router_name = agent_env.get("KINWEAVE_ROUTER_NAME", "")
    if router_name:
        emit(f"  Router: {router_name}")
    emit(f"  HAOS upstream: {upstream}")
    emit("  桥接器监听: 127.0.0.1:8097（只接受路由器本机访问）")
    emit("  App 入口: https://<router-name>:6443/haos/api/v1/...")
    if haos_env.get("KINWEAVE_HAOS_READONLY") == "0":
        emit("  控制: 已启用（KINWEAVE_HAOS_READONLY=0）")
    else:
        emit("  控制: 只读（若需要控制，可带 --allow-control 重新运行，"
             "或修改 /etc/kinweave/haos.env 后重启桥服务）")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "检查 HAOS KinWeave Home API、安装 OpenWrt 桥接器，并在 admission / "
            "PFNet service 注册未完成时停在该步骤等待。"
        )
    )
    parser.add_argument("--router", help="OpenWrt 地址/IP（交互模式会提示）")
    parser.add_argument("--router-port", type=int, default=22, help="OpenWrt SSH 端口")
    parser.add_argument("--router-user", default="root", help="OpenWrt SSH 用户名")
    parser.add_argument("--router-password", help="OpenWrt SSH 密码（自动化使用；交互模式隐藏输入）")
    parser.add_argument("--haos", help="HAOS 地址，例如 homeassistant.local（未提供时自动检测）")
    parser.add_argument("--token", help="KinWeave Home 机器 API Token")
    parser.add_argument("--token-file", help="保存 KinWeave Home 机器 API Token 的文件")
    parser.add_argument("--allow-control", action="store_true", help="在桥接层启用控制（默认只读）")
    parser.add_argument("--no-wait", action="store_true", help="遇到未完成步骤立即退出，不轮询等待")
    parser.add_argument("--wait-interval", type=float, default=5.0, help="等待 admission/service 的轮询间隔（秒）")
    parser.add_argument("--force-reinstall", action="store_true", help="即使桥接器健康也重新安装")
    parser.add_argument("--binary", help="指定桥接器二进制路径（默认按架构选择）")
    parser.add_argument("--installer", help="指定 install-haos-bridge.sh 路径")
    parser.add_argument("--bundle-dir", help="包含 openwrt-bridge/ 的完整 KinWeaveHome 目录")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.wait_interval <= 0:
        parser.error("--wait-interval 必须大于 0")
    if args.token and args.token_file:
        parser.error("--token 和 --token-file 只能提供一个")

    if paramiko is None:
        error("缺少 Python 依赖 paramiko。")
        emit("  请运行：python -m pip install paramiko")
        emit("  或直接使用 setup 目录下的 kinweave_haos_setup.cmd 启动器。")
        return 1

    try:
        emit("KinWeave HAOS 桥接器引导安装器")
        emit("=" * 58)
        router_host = args.router or prompt_value("OpenWrt 地址")
        if not router_host:
            raise RuntimeError("OpenWrt 地址不能为空")

        token = args.token or ""
        if args.token_file:
            token = Path(args.token_file).read_text(encoding="utf-8").strip()
        if not token:
            token = prompt_value("KinWeave Home 机器 API Token", secret=True)
        if not token:
            raise RuntimeError("KinWeave Home 机器 API Token 不能为空")

        router_password = args.router_password
        if router_password is None:
            router_password = prompt_value("OpenWrt SSH 密码", secret=True)
        if router_password is None:
            raise RuntimeError("OpenWrt SSH 密码不能为空")

        emit()
        emit(f"OpenWrt: {router_host}:{args.router_port} (user={args.router_user})")

        step(1, "连接 OpenWrt 并读取路由器信息")
        router = RouterSSH(router_host, args.router_port, args.router_user, router_password)
        router.connect()
        ok("SSH 连接成功")
        if not remote_is_root(router):
            raise RuntimeError("当前 SSH 用户不是 root；安装桥接器需要 root 权限")
        ok("SSH 用户为 root")
        rc, out, _ = router.run("test -x /usr/bin/kinweave-agent && echo yes || echo no")
        if out.strip() != "yes":
            raise RuntimeError(
                "OpenWrt 上没有 /usr/bin/kinweave-agent；这看起来不是已加入 PFNet 的 KinWeave 路由器。"
            )
        ok("已找到 kinweave-agent")
        arch = remote_arch(router)
        ok(f"OpenWrt 架构: {arch}")
        installer, binary = build_binary_paths(args, arch)
        ok(f"安装脚本: {installer.name}")
        ok(f"桥接器二进制: {binary.name}")

        try:
            haos_env, _ = read_router_metadata(router)

            step(2, "检查 HAOS KinWeave Home API 与机器 API Token")
            haos_candidate = args.haos
            if not haos_candidate:
                haos_candidate = detect_haos_from_router(router)
            if not haos_candidate:
                haos_candidate = prompt_value("HAOS 地址（例如 homeassistant.local）")
            if not haos_candidate:
                raise RuntimeError("无法确定 HAOS 地址；请通过 --haos 提供")
            scheme, haos_host, bridge_host, haos_port, upstream = parse_haos_target(haos_candidate)
            emit(f"  HAOS 地址: {scheme}://{haos_host}:{haos_port}")
            if bridge_host != haos_host:
                emit(f"  路由器将使用 HAOS 主机解析结果: {bridge_host}")
            check_haos_api(upstream, token)

            step(3, "检查/安装 OpenWrt 桥接器")
            before = json.loads(bridge_state(router, haos_env))
            current_upstream = normalize_url(before.get("upstream", ""))
            bridge_is_ready = (
                before.get("installed")
                and before.get("running")
                and current_upstream == upstream
                and before.get("model_http") == "200"
            )
            if args.allow_control and haos_env.get("KINWEAVE_HAOS_READONLY") != "0":
                bridge_is_ready = False
            if args.force_reinstall:
                bridge_is_ready = False

            if bridge_is_ready:
                ok("桥接器已安装、正在运行，upstream 一致，且 /api/v1/model 可达，跳过安装")
            else:
                if before.get("installed"):
                    info_parts = []
                    if not before.get("running"):
                        info_parts.append("服务未运行")
                    if current_upstream != upstream:
                        info_parts.append(f"upstream 不一致（当前 {current_upstream or '空'}）")
                    if before.get("model_http") != "200":
                        info_parts.append(f"/api/v1/model HTTP {before.get('model_http') or '?'}")
                    if args.allow_control and haos_env.get("KINWEAVE_HAOS_READONLY") != "0":
                        info_parts.append("需要应用 --allow-control")
                    if info_parts:
                        emit("  现有桥接器需要更新: " + "，".join(info_parts))
                install_bridge(router, installer, binary, upstream, token, args.allow_control)
                verify_bridge(router)

            if not wait_for_admission(router, args):
                return 2

            if not wait_for_service(router, args):
                return 3

            emit()
            emit("=" * 58)
            emit("全部完成：HAOS API、桥接器、admission、/haos service 均已就绪。")
            print_summary(router, args, upstream)
            return 0
        finally:
            router.close()
    except KeyboardInterrupt:
        emit()
        error("已中断。")
        return 130
    except Exception as exc:
        emit()
        error(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
