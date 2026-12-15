#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
考研政策监测脚本（仅使用 Python 标准库）。

流程：
1. 读取 config/targets.json 中配置的列表页；
2. 抓取页面，按 link_regex 提取“标题 + 链接”；
3. 与 state/state.json 中上一次的结果比较，找出新增链接；
4. 把新增内容写入 Issue 正文文件，并更新状态文件。

第一次运行某个来源时只建立基线，不会产生“新增”告警。

本地运行：
    python scripts/ky_monitor.py
"""

from __future__ import annotations

import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "config" / "targets.json"
STATE_FILE = ROOT / "state" / "state.json"

MAX_ITEMS_PER_TARGET = 80
TIMEOUT_SECONDS = 30
RETRIES = 3
SHANGHAI = timezone(timedelta(hours=8))

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


class LinkCollector(HTMLParser):
    """收集页面中的所有 <a> 链接及其标题。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str, str]] = []
        self._href: str | None = None
        self._title: str = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attr = {key.lower(): (value or "") for key, value in attrs}
        href = attr.get("href", "").strip()
        if not href:
            return
        self._href = href
        self._title = attr.get("title", "").strip()
        self._buf = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            text = clean_text("".join(self._buf))
            title = clean_text(self._title) or text
            self.links.append((self._href, title, text))
            self._href = None
            self._title = ""
            self._buf = []


def clean_text(value: str) -> str:
    """去掉标签、压缩空白，避免标题里的 <br> 等干扰。"""
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = value.replace("\xa0", " ").replace("\u3000", " ")
    return " ".join(value.split())


def now_shanghai() -> str:
    return datetime.now(SHANGHAI).strftime("%Y-%m-%d %H:%M")


def fetch(url: str) -> str:
    """抓取页面，带 UA、重试和超时。"""
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.6",
                "Accept-Encoding": "identity",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                raw = response.read()
                if "gzip" in (response.headers.get("Content-Encoding") or "").lower():
                    raw = gzip.decompress(raw)
                charset = response.headers.get_content_charset() or "utf-8"
                try:
                    return raw.decode(charset, errors="replace")
                except LookupError:
                    return raw.decode("utf-8", errors="replace")
        except Exception as exc:  # noqa: BLE001 - 网络错误统一重试
            last_error = exc
            print(f"[warn] 抓取失败（{attempt}/{RETRIES}）{url}: {exc}", file=sys.stderr)
            if attempt < RETRIES:
                time.sleep(2 * attempt)
    raise RuntimeError(str(last_error))


def extract_items(html: str, base_url: str, target: dict) -> tuple[list[dict], int]:
    """按配置的正则从页面中提取条目。

    返回 (匹配标题过滤后的条目, 链接正则命中的候选数)。
    候选数为 0 通常意味着页面改版；候选数大于 0 但结果为空，
    则说明当前页面没有符合 title_filter 的文章，是正常的空状态。
    """
    parser = LinkCollector()
    parser.feed(html)

    href_pattern = re.compile(target["link_regex"])
    title_pattern = (
        re.compile(target["title_filter"]) if target.get("title_filter") else None
    )

    items: list[dict] = []
    seen: set[str] = set()
    candidate_count = 0

    for href, title, _text in parser.links:
        absolute_url = urllib.parse.urljoin(base_url, href)
        if not href_pattern.search(absolute_url):
            continue
        if not title:
            continue
        candidate_count += 1
        if title_pattern is not None and not title_pattern.search(title):
            continue
        if absolute_url in seen:
            continue

        seen.add(absolute_url)
        items.append({"title": title[:300], "url": absolute_url})
        if len(items) >= MAX_ITEMS_PER_TARGET:
            break

    return items, candidate_count


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {"version": 1, "targets": {}}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("targets"), dict):
            return data
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 状态文件读取失败，将重新建立基线: {exc}", file=sys.stderr)
    return {"version": 1, "targets": {}}


def emit_output(key: str, value: str) -> None:
    output_file = os.environ.get("GITHUB_OUTPUT")
    if not output_file:
        return
    with open(output_file, "a", encoding="utf-8") as handle:
        handle.write(f"{key}={value}\n")


def markdown_escape(title: str) -> str:
    return title.replace("[", "\\[").replace("]", "\\]")


def main() -> int:
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    targets = [item for item in config.get("targets", []) if item.get("enabled", True)]
    if not targets:
        print("[error] config/targets.json 中没有启用的监测源", file=sys.stderr)
        return 1

    state = load_state()
    state_targets = state.setdefault("targets", {})

    new_sections: list[tuple[str, list[dict]]] = []
    errors: list[tuple[str, str]] = []
    ok_count = 0

    for target in targets:
        name = target["name"]
        label = target.get("label", name)
        url = target["url"]

        try:
            html = fetch(url)
        except Exception as exc:  # noqa: BLE001
            errors.append((label, f"抓取失败：{exc}"))
            print(f"[error] {label}: {exc}", file=sys.stderr)
            continue

        try:
            items, candidate_count = extract_items(html, url, target)
        except Exception as exc:  # noqa: BLE001
            errors.append((label, f"解析失败：{exc}"))
            print(f"[error] {label} 解析失败: {exc}", file=sys.stderr)
            continue

        if not items and candidate_count == 0:
            errors.append((label, "解析到 0 条，可能页面结构变化"))
            print(f"[warn] {label} 解析到 0 条，保留旧状态", file=sys.stderr)
            continue

        if not items:
            print(f"[info] {label} 暂无可匹配 title_filter 的文章，记为有效的空状态")

        ok_count += 1
        previous = state_targets.get(name, {}).get("items", [])
        previous_urls = {item["url"] for item in previous}

        # 已有状态才开始比较；第一次见到该来源时只建立基线。
        # 注意 previous 可能为空（上次没有符合过滤条件的文章），此时仍应比较，
        # 否则该来源出现第一条匹配文章时会被误当成基线而漏报。
        if name in state_targets:
            new_items = [item for item in items if item["url"] not in previous_urls]
            if new_items:
                new_sections.append((label, new_items))

        state_targets[name] = {"items": items, "url": url}

    # 跨来源去重（同一篇文章可能同时出现在两个栏目）。
    seen_urls: set[str] = set()
    unique_sections: list[tuple[str, list[dict]]] = []
    for label, items in new_sections:
        kept: list[dict] = []
        for item in items:
            if item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            kept.append(item)
        if kept:
            unique_sections.append((label, kept))

    total_new = sum(len(items) for _label, items in unique_sections)

    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    body_file = ""
    issue_title = ""

    if total_new > 0:
        detected_at = now_shanghai()
        lines = [
            f"## 考研监测：发现 {total_new} 条新公告",
            "",
            f"- 检测时间：{detected_at}（北京时间）",
            "- 数据来源：中国研究生招生信息网 / 教育部教育考试院 / 教育部",
            "",
        ]
        for label, items in unique_sections:
            lines.append(f"### {label}（{len(items)} 条）")
            lines.append("")
            for item in items:
                lines.append(f"- [{markdown_escape(item['title'])}]({item['url']})")
            lines.append("")

        if errors:
            lines.append("### 抓取异常")
            lines.append("")
            for label, message in errors:
                lines.append(f"- {label}：{message}")
            lines.append("")

        lines.append("> 本 Issue 由 GitHub Actions 自动创建。")
        lines.append("")

        temp_dir = Path(os.environ.get("RUNNER_TEMP") or "/tmp")
        body_path = temp_dir / "ky-changes.md"
        body_path.write_text("\n".join(lines), encoding="utf-8")
        body_file = str(body_path)
        issue_title = f"【考研监测】{total_new} 条新公告（{detected_at} 北京时间）"

    emit_output("changed", "true" if total_new > 0 else "false")
    emit_output("new_count", str(total_new))
    emit_output("issue_title", issue_title.replace("\n", " "))
    emit_output("body_file", body_file)
    emit_output("error_count", str(len(errors)))

    print(
        f"完成：成功 {ok_count}/{len(targets)} 个来源，"
        f"新增 {total_new} 条，异常 {len(errors)} 个。"
    )
    for label, message in errors:
        print(f"  - {label}: {message}")

    if ok_count == 0:
        print("[error] 所有来源均抓取/解析失败", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
