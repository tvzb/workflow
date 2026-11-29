#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
六位数字 .xyz 域名筛选器（Spaceship 双重核验版）

功能：
1. 只使用精选三位数中文谐音词库，任意两组拼接成六位数（3+3）。
2. 不再生成四位组合、对子号、循环号、顺子号或随机号码。
3. 先用 Spaceship 批量 API 初筛。
4. 对批量 API 返回 available 的域名，再用 Spaceship 单域名 API 逐个复核。
5. 只有两次都明确返回 available 才写入 available.txt。
6. API 异常、漏返回、状态不明一律不当作可注册。
7. 只生成 TXT 结果文件，不生成 CSV/JSON/Excel。

环境变量：
SPACESHIP_API_KEY
SPACESHIP_API_SECRET
不需要 MAX_CANDIDATES；候选数量由三位数词库自动决定。
"""

import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

BASE_URL = "https://spaceship.dev/api/v1/domains/available"
SINGLE_URL = "https://spaceship.dev/api/v1/domains/{domain}/available"
OUT = Path("output")
BATCH_SIZE = 20
REQUEST_INTERVAL = 1.10
SINGLE_INTERVAL = 1.10
MAX_RETRIES = 5
RETRY_BASE_SECONDS = 3

# 精选三位数谐音词库。
# 只保留读法相对自然、含义容易理解的组合；需要增删时只改这里。
# 注意：谐音属于记忆联想，不代表所有人都采用完全相同的解释。
PHRASE_CHUNKS = [
    ("518", "我要发"),
    ("178", "一起发"),
    ("168", "一路发"),
    ("198", "要久发"),
    ("598", "我就发"),
    ("668", "路路发"),
    ("898", "发就发"),
    ("886", "发发顺"),
    ("888", "发发发"),
]

def generate_candidates():
    """仅做 3+3 拼接；前后顺序均生成，去重后返回。"""
    pool = []
    seen = set()

    for a, meaning_a in PHRASE_CHUNKS:
        for b, meaning_b in PHRASE_CHUNKS:
            digits = a + b
            if digits in seen:
                continue
            seen.add(digits)
            pool.append({
                "digits": digits,
                "domain": digits + ".xyz",
                "meaning": f"{meaning_a} + {meaning_b}",
            })

    return pool


def request_json(session, method, url, **kwargs):
    """带重试的请求；失败返回 None，绝不把失败当作 available。"""
    for attempt in range(MAX_RETRIES):
        try:
            response = session.request(method, url, timeout=40, **kwargs)
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after else min(60, RETRY_BASE_SECONDS * (2 ** attempt))
                except ValueError:
                    wait = min(60, RETRY_BASE_SECONDS * (2 ** attempt))
                print(f"API {response.status_code}，等待 {wait:.1f}s 后重试", flush=True)
                time.sleep(wait)
                continue
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError) as exc:
            wait = min(60, RETRY_BASE_SECONDS * (2 ** attempt))
            print(f"请求异常：{exc}；等待 {wait}s 后重试", flush=True)
            time.sleep(wait)
    return None


def parse_domain_results(data):
    """兼容 Spaceship 官方 domains 数组；任何缺失项都保持未知。"""
    if not isinstance(data, dict):
        return {}
    entries = data.get("domains")
    if not isinstance(entries, list):
        return {}
    result = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        domain = str(entry.get("domain", "")).strip().lower()
        status = str(entry.get("result", "")).strip().lower()
        if domain and status:
            result[domain] = status
    return result


def batch_check(session, batch):
    payload = {"domains": [item["domain"] for item in batch]}
    data = request_json(session, "POST", BASE_URL, json=payload)
    return parse_domain_results(data)


def single_check(session, domain):
    url = SINGLE_URL.format(domain=quote(domain, safe="."))
    data = request_json(session, "GET", url)
    if not isinstance(data, dict):
        return "unknown"
    returned_domain = str(data.get("domain", "")).strip().lower()
    status = str(data.get("result", "")).strip().lower()
    if returned_domain != domain.lower():
        return "unknown"
    return status if status else "unknown"


def main():
    key = os.getenv("SPACESHIP_API_KEY", "").strip()
    secret = os.getenv("SPACESHIP_API_SECRET", "").strip()
    if not key or not secret:
        print("缺少 SPACESHIP_API_KEY 或 SPACESHIP_API_SECRET。请先配置环境变量。", file=sys.stderr)
        sys.exit(2)

    OUT.mkdir(exist_ok=True)
    candidates = generate_candidates()

    session = requests.Session()
    session.headers.update({
        "X-API-Key": key,
        "X-API-Secret": secret,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "six-digit-xyz-domain-finder/4.0",
    })

    available = []
    unknown_count = 0
    taken_count = 0
    total_batches = (len(candidates) + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"候选号码：{len(candidates)}；批量查询批次：{total_batches}", flush=True)
    print("规则：批量接口 available + 单域名接口再次 available，才写入结果。", flush=True)

    for batch_index, offset in enumerate(range(0, len(candidates), BATCH_SIZE), start=1):
        batch = candidates[offset:offset + BATCH_SIZE]
        statuses = batch_check(session, batch)

        first_pass = []
        for item in batch:
            status = statuses.get(item["domain"].lower(), "missing")
            if status == "available":
                first_pass.append(item)
            elif status in ("taken", "reserved"):
                taken_count += 1
            else:
                unknown_count += 1

        # 二次逐域名核验：只有明确 available 才纳入最终 TXT。
        for item in first_pass:
            time.sleep(SINGLE_INTERVAL)
            status = single_check(session, item["domain"])
            if status == "available":
                available.append(item)
                print(f"[确认可注册] {item['domain']} | {item['meaning']}", flush=True)
            elif status in ("taken", "reserved"):
                taken_count += 1
                print(f"[二次核验已占用] {item['domain']}", flush=True)
            else:
                unknown_count += 1
                print(f"[状态不明，排除] {item['domain']}（{status}）", flush=True)

        done = min(offset + len(batch), len(candidates))
        print(
            f"进度：{done}/{len(candidates)}；"
            f"最终确认可注册：{len(available)}；"
            f"已占用/保留：{taken_count}；"
            f"未知/漏返回：{unknown_count}",
            flush=True,
        )

        if offset + BATCH_SIZE < len(candidates):
            time.sleep(REQUEST_INTERVAL)

    available.sort(key=lambda x: x["digits"])
    result_path = OUT / "available.txt"
    with result_path.open("w", encoding="utf-8") as f:
        f.write("六位数字 .xyz 域名｜Spaceship 双重核验结果\n")
        f.write("说明：批量查询与单域名复核均明确返回 available。\n")
        f.write("注意：域名状态可能随时变化，购买前请在注册商结算页再次确认。\n")
        f.write("=" * 68 + "\n")
        for item in available:
            f.write(f"{item['domain']:<14} 记忆:{item['meaning']}\n")

    print(f"\n扫描完成：最终双重确认 {len(available)} 个。", flush=True)
    print(f"TXT 结果：{result_path}", flush=True)
    print("提示：available 只代表查询时点可注册，不等于已为你保留域名。", flush=True)


if __name__ == "__main__":
    main()
