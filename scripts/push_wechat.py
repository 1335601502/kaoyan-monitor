#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 GitHub Actions 输出读取新公告正文，并通过 PushPlus 推送到微信。"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from pushplus import MAX_CONTENT_LENGTH, send_pushplus


def main() -> int:
    token = os.environ.get("PUSHPLUS_TOKEN", "")
    title = os.environ.get("ISSUE_TITLE", "考研监测：发现新公告")
    body_file = os.environ.get("BODY_FILE", "")

    if not token:
        print(
            "[error] 未设置 PUSHPLUS_TOKEN。请到仓库 Settings → Secrets and variables → "
            "Actions 添加名为 PUSHPLUS_TOKEN 的 Secret。",
            file=sys.stderr,
        )
        return 1
    if not body_file or not Path(body_file).is_file():
        print(f"[error] 找不到新公告正文文件: {body_file}", file=sys.stderr)
        return 1

    content = Path(body_file).read_text(encoding="utf-8")
    if len(content) > MAX_CONTENT_LENGTH:
        content = (
            content[: MAX_CONTENT_LENGTH - 100]
            + "\n\n> 内容过长，完整列表请在 GitHub Issue 中查看。\n"
        )

    try:
        send_pushplus(token, title, content)
    except Exception as exc:  # noqa: BLE001
        print(f"[error] {exc}", file=sys.stderr)
        return 1

    print(f"微信推送已提交：{title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
