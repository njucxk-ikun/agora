"""Small, read-only local excerpts. Recheck the grant and the opened file on every read."""

import ctypes
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import sys
import time
import hashlib

from .store import ROOT

EXTENSIONS = set(
    ".txt .md .markdown .csv .py .r .sql .js .jsx .ts .tsx .cpp .h .java .go .rs .css .html .pdf".split()
)
DENY = re.compile(
    r"(^|[\W_])(keys?|api[-_]?keys?|secrets?|credentials?|tokens?|passwords?|passwd|auth|oauth|cookies?|sessions?|login|private[-_]?key|id_rsa|id_ed25519|deepseek|kimi)([\W_]|$)|密钥|密码|凭据|令牌|私钥|登录|认证",
    re.I,
)
SECRET = re.compile(
    r"(?:\bsk-[a-zA-Z0-9_-]{12,}|\b(?:ghp_|github_pat_|AKIA)[A-Za-z0-9_]{12,}|-----BEGIN [\w ]*PRIVATE KEY|"
    r"\bbearer\s+[a-z0-9_~./+-]{8,}|(?:api[_-]?key|password|passwd|secret|access[_-]?token|authorization|cookie|密码|密钥)[\"']?\s*[:=]\s*[\"']?\S{4,})",
    re.I,
)
BLOCKED = {
    "node_modules",
    "microsoftedge",
    "user data",
    "profiles",
    "keychains",
    "__pycache__",
    "windows",
    "programdata",
    "program files",
    "program files (x86)",
}
DENIED = "目录或文件未获授权、不可读或已更改。"
LIMIT = 3200


def clean(text, providers):
    if SECRET.search(text) or any(
        (value := providers.key(k)) and value in text for k in ("kimi", "deepseek")
    ):
        raise ValueError("疑似包含密钥或认证信息，已拦截，请先脱敏。")
    return text


def allowed(name):
    w = PureWindowsPath(name)
    return (
        len(name) <= 255
        and not name.startswith(".")
        and name.casefold() not in BLOCKED
        and not DENY.search(name)
        and not SECRET.search(name)
        and not name.endswith((" ", "."))
        and ":" not in name
        and not w.is_reserved()
        and not any(ord(c) < 32 for c in name)
    )


def source_origin(raw):
    """Validate a relative evidence label without opening the referenced file."""
    if not isinstance(raw, str) or not raw or len(raw) > 500:
        raise ValueError("来源路径必须是受限长度的相对路径。")
    path = PureWindowsPath(raw)
    if path.is_absolute() or path.drive or path.root:
        raise ValueError("来源路径只作为项目内相对定位，不接受绝对路径。")
    parts = path.parts
    if (
        not parts
        or any(part in ("..", ".") or not allowed(part) for part in parts)
        or PureWindowsPath(parts[-1]).suffix.lower() not in EXTENSIONS
    ):
        raise ValueError("来源路径不在支持的文件类型和名称范围内。")
    return "/".join(parts)


def check_node(p, reject_flags=True):
    info = p.lstat()
    flags = stat.FILE_ATTRIBUTE_REPARSE_POINT | (
        stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM if reject_flags else 0
    )
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & flags:
        raise ValueError(DENIED)
    return info


def grant(raw):
    p = Path(raw)
    if (
        not p.is_absolute()
        or p.parent == p
        or raw.startswith(("\\\\", "//"))
        or (os.name == "nt" and not re.fullmatch("[a-zA-Z]:", p.drive))
    ):
        raise ValueError("请指定本机研究文件夹的完整路径，不支持网络路径和整个磁盘。")
    if os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) not in (
        2,
        3,
    ):
        raise ValueError(DENIED)
    try:
        for part in p.parts[1:]:
            if not allowed(part):
                raise ValueError(DENIED)
        for node in reversed(p.parents):
            if node != Path(p.anchor):
                check_node(node, reject_flags=False)
        check_node(p)
        p = p.resolve(strict=True)
        if (
            not p.is_dir()
            or p == Path.home()
            or (
                os.name == "nt"
                and "appdata" in {part.lower() for part in p.parts}
                and not p.is_relative_to(
                    Path(
                        os.environ.get(
                            "TEMP", str(Path.home() / "AppData" / "Local" / "Temp")
                        )
                    ).resolve()
                )
            )
            or p in ROOT.parents
            or p == ROOT
            or any(p.is_relative_to(ROOT / n) for n in ("data", "key", ".work"))
        ):
            raise ValueError(DENIED)
        info = p.stat()
        return str(p), f"{info.st_dev}:{info.st_ino}"
    except (OSError, RuntimeError):
        raise ValueError(DENIED) from None


def base(root):
    path, identity = grant(root["path"])
    if identity != root["identity"] or path != root["path"]:
        raise ValueError(DENIED)
    return Path(path)


def search(root, query, offset):
    folder = base(root)
    deadline = time.monotonic() + 2
    found = []
    directories = []
    visited = 0
    pending = [folder]
    truncated = False
    while pending:
        parent = pending.pop()
        try:
            if check_node(parent) and not parent.resolve(strict=True).is_relative_to(
                folder
            ):
                continue
            with os.scandir(parent) as entries:
                for entry in entries:
                    visited += 1
                    if visited > 5000 or time.monotonic() > deadline:
                        truncated = True
                        pending.clear()
                        break
                    if not allowed(entry.name):
                        continue
                    p = Path(entry.path)
                    rel = p.relative_to(folder).as_posix()
                    try:
                        info = check_node(p)
                    except (ValueError, OSError):
                        continue
                    if stat.S_ISDIR(info.st_mode):
                        if p != folder and len(rel) <= 500:
                            directories.append(rel)
                        if len(p.parts) - len(folder.parts) < 12:
                            pending.append(p)
                    elif (
                        stat.S_ISREG(info.st_mode)
                        and info.st_nlink == 1
                        and p.suffix.lower() in EXTENSIONS
                        and query.casefold() in rel.casefold()
                        and len(rel) <= 500
                    ):
                        found.append(rel)
        except (ValueError, OSError):
            continue
    found.sort(key=str.casefold)
    return dict(
        files=found[offset : offset + 20],
        directories=sorted(directories, key=str.casefold)[:100],
        next=offset + 20 if len(found) > offset + 20 else None,
        scan_limited=truncated,
    )


def verify_opened(file, path):
    opened = os.fstat(file.fileno())
    if (
        not stat.S_ISREG(opened.st_mode)
        or opened.st_nlink != 1
        or not os.path.samestat(opened, path.stat())
    ):
        raise ValueError(DENIED)
    if os.name == "nt":
        import msvcrt

        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetFinalPathNameByHandleW(
            ctypes.c_void_p(msvcrt.get_osfhandle(file.fileno())), buf, len(buf), 0
        )
        if not 0 < size < len(buf) or Path(buf.value.removeprefix("\\\\?\\")) != path:
            raise ValueError(DENIED)


def read(root, spec, providers):
    raw = spec.path
    parts = raw.replace("\\", "/").split("/")
    if (
        len(parts) > 12
        or not all(allowed(part) for part in parts)
        or PureWindowsPath(raw).anchor
    ):
        raise ValueError(DENIED)
    directory = base(root)
    p = directory.joinpath(*parts)
    if p.suffix.lower() not in EXTENSIONS:
        raise ValueError("不支持此文件类型。")
    pdf = p.suffix.lower() == ".pdf"
    limit = 12_000_000 if pdf else 2_000_000
    try:
        node = directory
        for part in parts:
            node = node / part
            info = check_node(node)
        resolved = p.resolve(strict=True)
        if (
            resolved != p
            or not resolved.is_relative_to(directory)
            or not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
        ):
            raise ValueError(DENIED)
        with p.open("rb") as f:
            verify_opened(f, p)
            data = f.read(limit + 1)
        if len(data) > limit:
            raise ValueError("超出单文件上限。文本 2 MB，PDF 12 MB。")
        if pdf:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(ROOT / "backend/pdf_page.py"),
                    str(spec.start),
                ],
                input=data,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=8,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            if result.returncode:
                raise ValueError("PDF 加密、页码超限或无法解析。")
            text = clean(result.stdout.decode("utf-8"), providers)
            where = f"第 {spec.start} 页"
        else:
            if b"\x00" in data:
                raise ValueError("只支持 UTF-8 纯文本。")
            lines = clean(data.decode("utf-8-sig"), providers).splitlines()
            chosen = lines[spec.start - 1 : spec.start - 1 + spec.count]
            text = "\n".join(chosen)
            where = f"L{spec.start}–L{spec.start + len(chosen) - 1}"
    except (OSError, UnicodeError, RuntimeError, subprocess.TimeoutExpired):
        raise ValueError(
            "读取失败，请检查授权、UTF-8 编码、文件大小和解析时间。"
        ) from None
    snippet = text[spec.offset : spec.offset + LIMIT]
    if not snippet.strip():
        raise ValueError("此范围没有可提取文字。扫描件需要先做 OCR。")
    if not pdf:
        first = spec.start + text[: spec.offset].count("\n")
        where = f"L{first}–L{first + snippet.rstrip(chr(10)).count(chr(10))}"
    return dict(
        kind="pdf" if pdf else "text",
        sha256=hashlib.sha256(data).hexdigest(),
        title="/".join(parts),
        locator=where,
        excerpt=snippet,
        offset=spec.offset,
        next=spec.offset + LIMIT if len(text) > spec.offset + LIMIT else None,
    )


def write(root, spec, providers):
    """Write only to an Agora-managed work root, never to a research root."""
    raw = spec.path.replace("\\", "/")
    parts = raw.split("/")
    if (
        len(parts) < 2
        or len(parts) > 12
        or parts[0].casefold() not in {"scratch", "projects", "outputs"}
        or not all(allowed(part) for part in parts)
        or PureWindowsPath(raw).anchor
        or PureWindowsPath(raw).suffix.lower() not in EXTENSIONS - {".pdf"}
    ):
        raise ValueError("只能在默认工作区的 scratch、projects 或 outputs 中写入支持的文本文件。")
    body = clean(spec.content, providers)
    if not body.strip() or "\0" in body:
        raise ValueError("写入内容为空或格式不合法。")
    folder = base(root)
    parent = folder.joinpath(*parts[:-1])
    target = folder.joinpath(*parts)
    try:
        node = folder
        for part in parts[:-1]:
            node = node / part
            check_node(node)
        if not parent.resolve(strict=True).is_relative_to(folder.resolve(strict=True)):
            raise ValueError(DENIED)
        if target.exists():
            check_node(target)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(target)
        check_node(target)
    except (OSError, UnicodeError, RuntimeError):
        raise ValueError("默认工作区写入失败。") from None
    data = body.encode("utf-8")
    return {
        "path": "/".join(parts),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "kind": "workspace_write",
    }
