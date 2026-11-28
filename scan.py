#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate memorable six-digit .xyz names and check availability via Spaceship API.
Output: only a plain-text result file.
"""

import itertools
import json
import os
import sys
import time
from pathlib import Path

import requests

BASE_URL = "https://spaceship.dev/api/v1/domains/available"
OUT = Path("output")
BATCH_SIZE = 20
# 30 requests / 30 seconds maximum. 1.1 seconds per batch leaves a margin.
REQUEST_INTERVAL = 1.1
MAX_RETRIES = 5

# 数字谐音：属于常见记忆联想，不代表唯一读法
DIGIT_MEANINGS = {
    "0": "零/圆/灵", "1": "一/要", "2": "爱/二", "3": "生/升",
    "4": "世/是", "5": "我/吾", "6": "顺/溜", "7": "起/齐",
    "8": "发", "9": "久/就"
}

# 人工精选的六位数字种子。分数越高，越优先查询。
SEEDS = {
    # 财富、发财、顺利
    "178518": "一起发，我要发", "518178": "我要发，一起发",
    "168518": "一路发，我要发", "518168": "我要发，一路发",
    "598168": "我就发，一路发", "168598": "一路发，我就发",
    "518598": "我要发，我就发", "598518": "我就发，我要发",
    "588168": "我发发，一路发", "688518": "顺发发，我要发",
    "178168": "一起发，一路发", "168178": "一路发，一起发",
    "518888": "我要发，发发发", "168888": "一路发，发发发",
    "888168": "发发发，一路发", "888518": "发发发，我要发",
    "588888": "我发发，发发发", "688888": "顺发发，发发发",
    "668888": "顺顺发发发", "666888": "顺顺顺发发发",
    "888666": "发发发顺顺顺", "999168": "长久，一路发",
    "999888": "长长久久，发发发", "888999": "发发发，长长久久",
    "518518": "我要发，我要发", "168168": "一路发，一路发",
    "178178": "一起发，一起发", "598598": "我就发，我就发",
    "588588": "我发发，我发发", "688688": "顺发发，顺发发",

    # 爱情、人生寓意
    "520131": "我爱你，一生一", "5201314": "我爱你，一生一世（七位，不参与）",
    "131452": "一生一世，我爱", "521314": "我爱，一生一世",
    "520520": "我爱你，我爱你", "520888": "我爱你，发发发",
    "520666": "我爱你，顺顺顺", "520999": "我爱你，长长久久",
    "131688": "一生一路发", "168520": "一路发，我爱你",
    "131131": "一生一生", "131413": "一生一世，生",
    "131886": "一生，发发顺", "521888": "我爱，发发发",

    # 经典重复、吉祥号、顺子
    "666666": "六连顺", "888888": "六连发", "999999": "长长久久",
    "777777": "七连号", "555555": "五连号", "222222": "二连号",
    "111111": "一连号", "000000": "零连号",
    "123456": "六位顺子", "234567": "六位顺子",
    "345678": "六位顺子", "456789": "六位顺子",
    "654321": "六位倒顺子", "765432": "六位倒顺子",
    "876543": "六位倒顺子", "987654": "六位倒顺子",
    "112233": "AABBCC对子号", "223344": "AABBCC对子号",
    "556688": "我我顺顺发发（重复节奏）", "778899": "起起长长久久",
    "121212": "ABABAB交替号", "131313": "一生一生一生",
    "686868": "顺发顺发顺发", "898989": "久发久发久发",
    "886886": "发发顺，发发顺", "886688": "顺顺发发，节奏号",
    "668866": "顺顺发发，回环号",
}

# 常用三位/四位口语片段。自动拼接成六位候选。
CHUNKS = [
    ("520", "我爱你"), ("521", "我爱/我爱你"),
    ("131", "一生/一生一"), ("314", "一生世/一世"),
    ("1314", "一生一世"), ("168", "一路发"),
    ("178", "一起发"), ("518", "我要发"),
    ("598", "我就发"), ("588", "我发发"),
    ("688", "顺发发"), ("668", "顺顺发"),
    ("898", "久发久/就发久"), ("886", "拜拜/发发顺"),
    ("888", "发发发"), ("666", "顺顺顺"),
    ("999", "长长久久"), ("789", "起步久/顺序"),
    ("123", "顺序"), ("234", "顺序"),
    ("345", "顺序"), ("456", "顺序"),
    ("567", "顺序"), ("678", "顺序"),
    ("789", "顺序"), ("000", "零/圆"),
    ("111", "一"), ("222", "爱/二"),
    ("333", "生/升"), ("555", "我/吾"),
    ("777", "起/齐"), ("8888", "四连发"),
    ("6666", "四连顺"), ("9999", "四连久"),
    ("1688", "一路发发"), ("5188", "我要发发"),
    ("6688", "顺顺发发"), ("8889", "发发发久"),
]

# 两位片段用于构造更多 2+4、4+2 组合。
SHORT_CHUNKS = [
    ("11", "一一"), ("13", "一生"), ("14", "一世"),
    ("16", "一路"), ("17", "一起"), ("18", "要发"),
    ("21", "爱你/二一"), ("51", "我要"), ("52", "我爱"),
    ("56", "我顺"), ("58", "我发"), ("59", "我就"),
    ("66", "顺顺"), ("68", "顺发"), ("78", "起发"),
    ("88", "发发"), ("89", "发久"), ("98", "久发"),
    ("99", "久久"),
]

def add_candidate(pool, digits, reason, base_score):
    if len(digits) != 6 or not digits.isdigit():
        return
    old = pool.get(digits)
    if old is None or base_score > old["score"]:
        pool[digits] = {"digits": digits, "reason": reason, "score": base_score}


def score_pattern(s):
    """按视觉规律、读音节奏和常见数字偏好综合评分。"""
    score, tags = 30, []

    if len(set(s)) == 1:
        score += 75
        tags.append("六连号")
    if any(len(set(s[i:i+3])) == 1 for i in range(4)):
        score += 18
        tags.append("三连号")
    if s in ("123456", "234567", "345678", "456789",
             "654321", "765432", "876543", "987654"):
        score += 65
        tags.append("六位顺子")
    diffs = [int(s[i+1]) - int(s[i]) for i in range(5)]
    if len(set(diffs)) == 1 and abs(diffs[0]) == 1:
        score += 45
        tags.append("连续顺子")
    if s[:2] == s[2:4] == s[4:]:
        score += 38
        tags.append("两位循环")
    if s[0] == s[2] == s[4] and s[1] == s[3] == s[5]:
        score += 38
        tags.append("ABABAB")
    if s[0] == s[1] and s[2] == s[3] and s[4] == s[5]:
        score += 35
        tags.append("AABBCC")
    if s[:3] == s[3:]:
        score += 38
        tags.append("三位重复")
    if s == s[::-1]:
        score += 28
        tags.append("六位回文")

    # 8/6/9 有较强的常见吉祥数字联想；不让数字偏好压过口语含义。
    score += sum({"8": 3, "6": 2, "9": 2, "5": 1, "2": 1, "1": 1}.get(c, 0) for c in s)
    return min(100, score), "、".join(tags) if tags else "数字节奏号"


def generate_candidates(limit):
    pool = {}

    for digits, meaning in SEEDS.items():
        if len(digits) == 6:
            add_candidate(pool, digits, meaning, 98)

    # 3+3、4+2、2+4：优先形成可直接念出来的短句。
    for (a, ma), (b, mb) in itertools.product(CHUNKS, repeat=2):
        if len(a) + len(b) == 6:
            add_candidate(pool, a + b, f"{ma}，{mb}", 88)

    for (a, ma), (b, mb) in itertools.product(CHUNKS, SHORT_CHUNKS):
        if len(a) + len(b) == 6:
            add_candidate(pool, a + b, f"{ma}，{mb}", 76)
        if len(b) + len(a) == 6:
            add_candidate(pool, b + a, f"{mb}，{ma}", 76)

    # 规律号：AABBCC、ABCABC、AAABBB、ABABAB 等。
    for a, b, c in itertools.product("0123456789", repeat=3):
        add_candidate(pool, a*2 + b*2 + c*2, "AABBCC对子号", 68)
        add_candidate(pool, a+b+c+a+b+c, "ABCABC循环号", 70)
    for a, b in itertools.product("0123456789", repeat=2):
        add_candidate(pool, a*3+b*3, "AAABBB双组三连号", 70)
        add_candidate(pool, (a+b)*3, "ABABAB交替号", 72)
        add_candidate(pool, a*2+b*2+a*2, "AABBCC回环号", 66)

    # 连续递增/递减的六位号码。
    for n in range(10):
        for step in (1, -1):
            digits = "".join(str(n + i*step) for i in range(6))
            if all("0" <= x <= "9" for x in digits):
                add_candidate(pool, digits, "六位连续顺子", 90)

    ranked = []
    for digits, item in pool.items():
        pattern_score, pattern = score_pattern(digits)
        semantic_score = item["score"]
        # 语义组合优先，同时奖励清晰的数字规律。
        final_score = min(100, int(semantic_score * 0.72 + pattern_score * 0.28))
        meaning = item["reason"]
        if pattern not in meaning:
            meaning = f"{meaning}；{pattern}"
        ranked.append({
            "digits": digits,
            "domain": digits + ".xyz",
            "score": final_score,
            "meaning": meaning,
        })

    ranked.sort(key=lambda x: (-x["score"], x["digits"]))
    return ranked[:limit]


def api_check(session, batch):
    payload = {"domains": [x["domain"] for x in batch]}
    for attempt in range(MAX_RETRIES):
        try:
            resp = session.post(BASE_URL, json=payload, timeout=45)
            if resp.status_code == 429 or resp.status_code >= 500:
                wait = min(60, 2 ** attempt * 3)
                print(f"API {resp.status_code}，{wait}s 后重试（{attempt+1}/{MAX_RETRIES}）", flush=True)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            data = resp.json()
            entries = data.get("domains", [])
            return {e.get("domain", "").lower(): e for e in entries if e.get("domain")}
        except (requests.RequestException, ValueError) as exc:
            wait = min(60, 2 ** attempt * 3)
            print(f"请求异常：{exc}；{wait}s 后重试", flush=True)
            time.sleep(wait)
    return {}


def main():
    key = os.getenv("SPACESHIP_API_KEY", "").strip()
    secret = os.getenv("SPACESHIP_API_SECRET", "").strip()
    if not key or not secret:
        print("缺少 SPACESHIP_API_KEY 或 SPACESHIP_API_SECRET。请先在环境变量中配置。", file=sys.stderr)
        sys.exit(2)

    try:
        limit = max(100, min(50000, int(os.getenv("MAX_CANDIDATES", "12000"))))
    except ValueError:
        limit = 12000

    OUT.mkdir(exist_ok=True)
    candidates = generate_candidates(limit)

    session = requests.Session()
    session.headers.update({
        "X-API-Key": key,
        "X-API-Secret": secret,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "six-digit-xyz-domain-finder/2.0"
    })

    available = []
    total_batches = (len(candidates) + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"候选数：{len(candidates)}；批次数：{total_batches}", flush=True)

    for idx in range(0, len(candidates), BATCH_SIZE):
        batch = candidates[idx:idx + BATCH_SIZE]
        mapping = api_check(session, batch)
        for item in batch:
            entry = mapping.get(item["domain"].lower())
            if entry and entry.get("result") == "available":
                available.append(item)

        done = min(idx + BATCH_SIZE, len(candidates))
        print(f"进度：{done}/{len(candidates)}（{done / len(candidates):.1%}）", flush=True)
        if idx + BATCH_SIZE < len(candidates):
            time.sleep(REQUEST_INTERVAL)

    # Sort available results by score descending, then by digits
    available.sort(key=lambda x: (-x["score"], x["digits"]))

    # Write only a plain-text result file
    result_path = OUT / "available.txt"
    with result_path.open("w", encoding="utf-8") as f:
        for item in available:
            meaning = item["meaning"].strip()
            line = f"{item['domain']:<14}评分:{item['score']:<3}记忆:{meaning}\n"
            f.write(line)

    print(f"扫描结束：可注册 {len(available)} 个，结果已写入 {result_path}", flush=True)


if __name__ == "__main__":
    main()
