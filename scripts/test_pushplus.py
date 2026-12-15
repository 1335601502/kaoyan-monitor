#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发送一条微信测试消息，用于验证 PUSHPLUS_TOKEN 是否配置正确。"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

from pushplus import send_pushplus

SHANGHAI = timezone(timedelta(hours=8))


def main() -> int:
    token = os.environ.get("PUSHPLUS_TOKEN", "")
    if not token:
        print(
            "[error] 未设置 PUSHPLUS_TOKEN。请先添加 GitHub Secret。",
            file=sys.stderr,
        )
        return 1

    detected_at = datetime.now(SHANGHAI).strftime("%Y-%m-%d %H:%M")
    title = "【考研监测】微信推送测试"
    content = (
        "## 微信推送测试成功\n\n"
        "GitHub Actions 已经可以调用 PushPlus。\n\n"
        "以后发现新的考研公告，会把标题和原文链接推送到这里。\n\n"
        f"- 测试时间：{detected_at}（北京时间）\n"
    )

    try:
        send_pushplus(token, title, content)
    except Exception as exc:  # noqa: BLE001
        print(f"[error] 测试推送失败: {exc}", file=sys.stderr)
        return 1

    print("测试消息已提交到 PushPlus，请检查微信。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
