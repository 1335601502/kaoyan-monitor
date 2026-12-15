#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PushPlus（推送加）微信消息客户端，仅使用 Python 标准库。

说明：部分 Windows 上的 Python OpenSSL 会被 PushPlus 的 TLS 网关提前断开，
因此优先调用系统自带的 curl 发送请求；没有 curl 时再回退到 urllib。
Token 和消息正文通过 stdin 传给 curl，不会出现在命令行参数和进程列表里。
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
import urllib.request

API_URL = "https://www.pushplus.plus/send"
RETRIES = 3
TIMEOUT_SECONDS = 30
# PushPlus 对正文长度有限制；超长时由调用方截断。
MAX_CONTENT_LENGTH = 18000
MAX_TITLE_LENGTH = 100
USER_AGENT = "kaoyan-monitor/1.0 (+https://github.com)"


def _post_json(body: bytes) -> str:
    """发送 JSON 请求并返回响应文本。"""
    curl = shutil.which("curl")
    if curl:
        command = [
            curl,
            "--silent",
            "--show-error",
            "--max-time",
            str(TIMEOUT_SECONDS),
            "--request",
            "POST",
            "--header",
            "Content-Type: application/json; charset=utf-8",
            "--header",
            f"User-Agent: {USER_AGENT}",
            "--data-binary",
            "@-",
            API_URL,
        ]
        try:
            completed = subprocess.run(
                command,
                input=body,
                capture_output=True,
                timeout=TIMEOUT_SECONDS + 10,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("请求 PushPlus 超时") from exc

        stdout = completed.stdout.decode("utf-8", errors="replace")
        if completed.returncode != 0:
            stderr = completed.stderr.decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"curl 请求失败（{completed.returncode}）: {stderr[:300]}")
        return stdout

    # 备用通道：在 GitHub Actions 的 Ubuntu 环境中通常也正常。
    request = urllib.request.Request(
        API_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": USER_AGENT,
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read().decode("utf-8", errors="replace")


def send_pushplus(
    token: str,
    title: str,
    content: str,
    template: str = "markdown",
) -> dict:
    """发送一条 PushPlus 消息，成功返回接口响应，失败抛出 RuntimeError。"""
    if not token:
        raise RuntimeError("未设置 PUSHPLUS_TOKEN，无法发送微信通知")
    if not content:
        raise RuntimeError("推送正文为空")

    payload = {
        "token": token.strip(),
        "title": title[:MAX_TITLE_LENGTH],
        "content": content[:MAX_CONTENT_LENGTH],
        "template": template,
        "channel": "wechat",
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    last_error = ""
    for attempt in range(1, RETRIES + 1):
        try:
            raw = _post_json(body)
            result = json.loads(raw)
            if int(result.get("code", -1)) == 200:
                return result
            last_error = f"code={result.get('code')} msg={result.get('msg', '')}"
        except Exception as exc:  # noqa: BLE001 - 网络错误统一重试
            last_error = str(exc)

        print(f"[warn] PushPlus 发送失败（{attempt}/{RETRIES}）: {last_error}")

        # 接口明确返回业务错误时不反复重试，避免无意义请求。
        if last_error.startswith("code="):
            break
        if attempt < RETRIES:
            time.sleep(2 * attempt)

    raise RuntimeError(f"PushPlus 发送失败: {last_error}")
