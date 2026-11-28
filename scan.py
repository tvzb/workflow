#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
六位数字 .xyz 域名筛选器（Spaceship 双重核验版）

功能：
1. 生成适合中文用户记忆的六位数字候选：谐音短句、吉祥号、连号、同号、循环号。
2. 先用 Spaceship 批量 API 初筛。
3. 对批量 API 返回 available 的域名，再用 Spaceship 单域名 API 逐个复核。
4. 只有两次都明确返回 available 才写入 available.txt。
5. API 异常、漏返回、状态不明一律不当作可注册。
6. 只生成 TXT 结果文件，不生成 CSV/JSON/Excel。

环境变量：
SPACESHIP_API_KEY
SPACESHIP_API_SECRET
MAX_CANDIDATES（默认 50000，最多 100000）
"""

import itertools
import os
import sys
import time
from pathlib import Path
from urllib.parse import quote

import requests

BASE_URL = "https://spaceship.dev/api/v1/domains/available"
SINGLE_URL = "https://spaceship.dev/api/v1/domains/{domain}/available"
OUT = Path("output")
BATCH_SIZE = 20                 # Spaceship 批量接口每次最多 20 个域名
REQUEST_INTERVAL = 1.10         # 官方限制 30 次/30 秒，留出余量
SINGLE_INTERVAL = 1.10          # 单域名接口同样遵守 30 次/30 秒
MAX_RETRIES = 5
RETRY_BASE_SECONDS = 3

# 用户明确认可的中文数字读法优先采用。
# 这里是记忆联想，不代表每个数字只有这一种读法。
PHRASE_CHUNKS = [
    # 三位口语短句（优先级越高，越自然）
    ("518", "我要发", 100),
    ("598", "我就发", 100),
    ("178", "一起发", 100),
    ("668", "路路发", 100),
    ("168", "一路发", 100),
    ("588", "我发发", 94),
    ("688", "顺发发", 90),
    ("898", "久发久/就发久", 78),
    ("888", "发发发", 100),
    ("666", "顺顺顺", 96),
    ("999", "长长久久", 96),
    ("520", "我爱你", 100),
    ("521", "我爱/我爱你", 92),
    ("131", "一生/一生一", 90),
    ("314", "一生一世（拆分记忆）", 82),
    ("886", "拜拜/发发顺", 75),
    ("789", "起步久/顺序号", 70),
    ("123", "顺子", 88),
    ("234", "顺子", 88),
    ("345", "顺子", 88),
    ("456", "顺子", 88),
    ("567", "顺子", 88),
    ("678", "顺子", 92),
    ("789", "顺子", 88),
    ("000", "零零零", 75),
    ("111", "一一一", 76),
    ("222", "二二二", 76),
    ("333", "生生生", 82),
    ("555", "我我我", 72),
    ("777", "起起起", 76),
    ("168", "一路发", 100),
    ("818", "发要发/发一发", 72),
    ("888", "发发发", 100),
    ("668", "路路发", 100),
]

# 四位短语，用于 4+2 / 2+4 组合。
FOUR_CHUNKS = [
    ("1314", "一生一世", 100),
    ("1688", "一路发发", 96),
    ("5188", "我要发发", 96),
    ("5988", "我就发发", 96),
    ("1788", "一起发发", 96),
    ("6688", "路路发发", 96),
    ("6888", "顺发发发", 90),
    ("8888", "四连发", 100),
    ("6666", "四连顺", 96),
    ("9999", "四连久", 96),
    ("5200", "我爱你，双零收尾", 82),
    ("1318", "一生要发/一生发", 86),
    ("5186", "我要发顺", 82),
    ("5986", "我就发顺", 82),
    ("1786", "一起发顺", 82),
    ("6686", "路路发顺", 82),
]

# 两位结尾/开头短语，组合时只给较低的基础分，避免牵强谐音压过好号码。
TWO_CHUNKS = [
    ("11", "一一", 55), ("13", "一生", 72), ("14", "一世", 72),
    ("16", "一路", 75), ("17", "一起", 75), ("18", "要发", 82),
    ("20", "爱你/二零", 62), ("21", "爱你", 72),
    ("51", "我要", 85), ("52", "我爱", 85), ("58", "我发", 80),
    ("59", "我就", 85), ("66", "路路/顺顺", 82), ("68", "路发/顺发", 82),
    ("78", "起发", 70), ("88", "发发", 92), ("89", "发久", 72),
    ("98", "久发", 78), ("99", "久久", 88),
]

SEEDS = {
    # 以用户认可的谐音为核心，组合成完整六位短句
    "178518": "一起发 + 我要发",
    "518178": "我要发 + 一起发",
    "168518": "一路发 + 我要发",
    "518168": "我要发 + 一路发",
    "598168": "我就发 + 一路发",
    "168598": "一路发 + 我就发",
    "518598": "我要发 + 我就发",
    "598518": "我就发 + 我要发",
    "668518": "路路发 + 我要发",
    "518668": "我要发 + 路路发",
    "668598": "路路发 + 我就发",
    "598668": "我就发 + 路路发",
    "178668": "一起发 + 路路发",
    "668178": "路路发 + 一起发",
    "668168": "路路发 + 一路发",
    "168668": "一路发 + 路路发",
    "178168": "一起发 + 一路发",
    "168178": "一路发 + 一起发",
    "518888": "我要发 + 发发发",
    "598888": "我就发 + 发发发",
    "178888": "一起发 + 发发发",
    "668888": "路路发 + 发发发",
    "888168": "发发发 + 一路发",
    "888178": "发发发 + 一起发",
    "888518": "发发发 + 我要发",
    "888598": "发发发 + 我就发",
    "888668": "发发发 + 路路发",
    "168168": "一路发，一路发",
    "178178": "一起发，一起发",
    "518518": "我要发，我要发",
    "598598": "我就发，我就发",
    "668668": "路路发，路路发",
    "168888": "一路发 + 发发发",
    "131418": "一生一世 + 要发",
    "131468": "一生一世 + 路发",
    "131488": "一生一世 + 发发",
    "520168": "我爱你 + 一路发",
    "520178": "我爱你 + 一起发",
    "520518": "我爱你 + 我要发",
    "520598": "我爱你 + 我就发",
    "520668": "我爱你 + 路路发",
    "520888": "我爱你 + 发发发",
    "521168": "我爱 + 一路发",
    "521518": "我爱 + 我要发",
    "131688": "一生 + 路发发",
    "168520": "一路发 + 我爱你",
    "888999": "发发发 + 长长久久",
    "999888": "长长久久 + 发发发",
    "666888": "顺顺顺 + 发发发",
    "888666": "发发发 + 顺顺顺",
    "886886": "重复节奏号",
    "686868": "顺发顺发顺发",
    "898989": "久发久发久发",
    "112233": "AABBCC对子号",
    "223344": "AABBCC对子号",
    "121212": "ABABAB交替号",
    "131313": "一生一生一生",
    "123456": "六位递增顺子",
    "234567": "六位递增顺子",
    "345678": "六位递增顺子",
    "456789": "六位递增顺子",
    "654321": "六位递减顺子",
    "765432": "六位递减顺子",
    "876543": "六位递减顺子",
    "987654": "六位递减顺子",
    "666666": "六连顺",
    "888888": "六连发",
    "999999": "长长久久",
    "777777": "六连七",
    "555555": "六连五",
    "111111": "六连一",
    "222222": "六连二",
    "333333": "六连生",
    "000000": "六连零",
}


def add_candidate(pool, digits, reason, score):
    if len(digits) != 6 or not digits.isdigit():
        return
    old = pool.get(digits)
    if old is None or score > old["score"]:
        pool[digits] = {"digits": digits, "reason": reason, "score": score}


def pattern_bonus(s):
    bonus = 0
    tags = []
    if len(set(s)) == 1:
        bonus += 22
        tags.append("六连号")
    if any(s[i] == s[i + 1] == s[i + 2] for i in range(4)):
        bonus += 8
        tags.append("三连号")
    if s[:2] == s[2:4] == s[4:]:
        bonus += 16
        tags.append("两位循环")
    if s[:3] == s[3:]:
        bonus += 18
        tags.append("三位重复")
    if s[0] == s[2] == s[4] and s[1] == s[3] == s[5]:
        bonus += 16
        tags.append("ABABAB")
    if s[0] == s[1] and s[2] == s[3] and s[4] == s[5]:
        bonus += 16
        tags.append("AABBCC")
    if s == s[::-1]:
        bonus += 12
        tags.append("回文号")
    d = [int(s[i + 1]) - int(s[i]) for i in range(5)]
    if len(set(d)) == 1 and abs(d[0]) == 1:
        bonus += 20
        tags.append("连续顺子")
    return min(25, bonus), "、".join(tags)


def generate_candidates(limit):
    pool = {}

    for digits, reason in SEEDS.items():
        add_candidate(pool, digits, reason, 95)

    # 3+3：两个能独立读懂的三位短语拼接。
    for (a, ma, sa), (b, mb, sb) in itertools.product(PHRASE_CHUNKS, repeat=2):
        if len(a) + len(b) == 6:
            # 两段都有明确语义时才进入主候选池。
            base = int((sa + sb) / 2)
            add_candidate(pool, a + b, f"{ma} + {mb}", base)

    # 4+2 和 2+4：四位完整短语搭配两位常见口语。
    for (a, ma, sa), (b, mb, sb) in itertools.product(FOUR_CHUNKS, TWO_CHUNKS):
        if len(a) + len(b) == 6:
            add_candidate(pool, a + b, f"{ma} + {mb}", int(sa * 0.78 + sb * 0.22))
            add_candidate(pool, b + a, f"{mb} + {ma}", int(sa * 0.78 + sb * 0.22))

    # 经典视觉规律号。
    for a, b, c in itertools.product("0123456789", repeat=3):
        add_candidate(pool, a * 2 + b * 2 + c * 2, "AABBCC对子号", 72)
        add_candidate(pool, a + b + c + a + b + c, "ABCABC循环号", 74)
    for a, b in itertools.product("0123456789", repeat=2):
        add_candidate(pool, a * 3 + b * 3, "AAABBB双组三连号", 74)
        add_candidate(pool, (a + b) * 3, "ABABAB交替号", 76)
        add_candidate(pool, a * 2 + b * 2 + a * 2, "AABBCC回环号", 70)

    # 六位连续递增/递减号码。
    for n in range(10):
        for step in (1, -1):
            digits = "".join(str(n + i * step) for i in range(6))
            if all(ch in "0123456789" for ch in digits):
                add_candidate(pool, digits, "六位连续顺子", 94)

    ranked = []
    for digits, item in pool.items():
        bonus, tags = pattern_bonus(digits)
        score = min(100, item["score"] + bonus)
        reason = item["reason"]
        if tags and tags not in reason:
            reason += f"；{tags}"
        ranked.append({
            "digits": digits,
            "domain": digits + ".xyz",
            "score": score,
            "meaning": reason,
        })

    ranked.sort(key=lambda x: (-x["score"], x["digits"]))
    return ranked[:limit]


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

    try:
        limit = max(100, min(100000, int(os.getenv("MAX_CANDIDATES", "50000"))))
    except ValueError:
        limit = 50000

    OUT.mkdir(exist_ok=True)
    candidates = generate_candidates(limit)

    session = requests.Session()
    session.headers.update({
        "X-API-Key": key,
        "X-API-Secret": secret,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "six-digit-xyz-domain-finder/3.0",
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

    available.sort(key=lambda x: (-x["score"], x["digits"]))
    result_path = OUT / "available.txt"
    with result_path.open("w", encoding="utf-8") as f:
        f.write("六位数字 .xyz 域名｜Spaceship 双重核验结果\n")
        f.write("说明：批量查询与单域名复核均明确返回 available。\n")
        f.write("注意：域名状态可能随时变化，购买前请在注册商结算页再次确认。\n")
        f.write("=" * 68 + "\n")
        for item in available:
            f.write(
                f"{item['domain']:<14} 评分:{item['score']:<3} "
                f"记忆:{item['meaning']}\n"
            )

    print(f"\n扫描完成：最终双重确认 {len(available)} 个。", flush=True)
    print(f"TXT 结果：{result_path}", flush=True)
    print("提示：available 只代表查询时点可注册，不等于已为你保留域名。", flush=True)


if __name__ == "__main__":
    main()
