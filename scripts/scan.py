#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate memorable six-digit .xyz names and check availability via Spaceship API."""

import csv
import itertools
import json
import os
import random
import re
import sys
import time
from pathlib import Path

import requests
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

BASE_URL = "https://spaceship.dev/api/v1/domains/available"
OUT = Path("output")
BATCH_SIZE = 20
# 30 requests / 30 seconds maximum. 1.1 seconds per batch leaves a margin.
REQUEST_INTERVAL = 1.1
MAX_RETRIES = 5

# Semantic labels are deliberately human-readable rather than claiming every
# digit has one universal pronunciation.
DIGIT_MEANINGS = {
    "0": "你/零/圆/灵", "1": "一/要/依/衣", "2": "爱/二/易",
    "3": "生/升/想", "4": "世/是/事", "5": "我/吾/福",
    "6": "顺/溜/禄", "7": "起/齐/妻", "8": "发/财", "9": "久/就"
}

# Six-digit idioms / popular number chunks and their intended mnemonic.
SEEDS = {
    "520131": "我爱你，一生一世（简化表达）",
    "131452": "一生一世，我爱",
    "521314": "我爱一生一世（数字组合）",
    "520520": "我爱你我爱你",
    "131313": "一生一生一生",
    "168168": "一路发，一路发",
    "168888": "一路发发发",
    "888168": "发发发，一路发",
    "518888": "我要发发发",
    "668888": "顺顺发发发",
    "666888": "顺顺顺发发发",
    "888666": "发发发顺顺顺",
    "999168": "长久，一路发",
    "999888": "长久发",
    "888999": "发发发，长长久久",
    "886886": "拜拜顺顺，重复节奏",
    "666666": "六连顺",
    "888888": "六连发",
    "999999": "长长久久",
    "777777": "七连号",
    "555555": "五连号",
    "222222": "二连号",
    "111111": "一连号",
    "000000": "零连号",
    "123456": "六位顺子",
    "234567": "六位顺子",
    "345678": "六位顺子",
    "456789": "六位顺子",
    "654321": "六位倒顺子",
    "765432": "六位倒顺子",
    "876543": "六位倒顺子",
    "987654": "六位倒顺子",
    "112233": "AABBCC",
    "223344": "AABBCC",
    "556688": "AABBCC",
    "778899": "AABBCC",
    "121212": "ABABAB",
    "131313": "ABABAB",
    "686868": "ABABAB",
    "898989": "ABABAB",
    "520888": "我爱你，发发发",
    "520666": "我爱你，顺顺顺",
    "520999": "我爱你，长长久久",
    "131688": "一生一路发",
    "168520": "一路发，我爱你",
    "886688": "顺顺发发，节奏号",
    "668866": "顺顺发发，回环号",
}

# Short number chunks used to form more natural combinations.
CHUNKS = [
    ("520", "我爱你"), ("521", "我爱你/我爱"), ("1314", "一生一世"),
    ("131", "一生/依依"), ("168", "一路发"), ("518", "我要发"),
    ("666", "顺顺顺"), ("888", "发发发"), ("999", "长长久久"),
    ("886", "拜拜顺顺"), ("668", "顺顺发"), ("688", "顺发"),
    ("898", "久发"), ("789", "起步久/顺序节奏"), ("123", "顺序"),
    ("234", "顺序"), ("345", "顺序"), ("456", "顺序"),
    ("567", "顺序"), ("678", "顺序"), ("789", "顺序"),
    ("000", "圆满/零"), ("111", "一"), ("222", "爱/二"),
    ("333", "生/升"), ("555", "我/吾"), ("777", "起/齐"),
    ("8888", "四连发"), ("6666", "四连顺"), ("9999", "四连久"),
]

def add_candidate(pool, digits, reason, base_score):
    if len(digits) != 6 or not digits.isdigit():
        return
    old = pool.get(digits)
    if old is None or base_score > old["score"]:
        pool[digits] = {"digits": digits, "reason": reason, "score": base_score}

def score_pattern(s):
    score, tags = 35, []
    if len(set(s)) == 1:
        score += 70; tags.append("六连号")
    if any(s[i] == s[i+1] == s[i+2] == s[i+3] == s[i+4] for i in range(2)):
        score += 42; tags.append("五连号")
    if any(s[i] == s[i+1] == s[i+2] for i in range(4)):
        score += 22; tags.append("三连号")
    if s in ("123456", "234567", "345678", "456789", "654321", "765432", "876543", "987654"):
        score += 65; tags.append("六位顺子")
    diffs = [int(s[i+1])-int(s[i]) for i in range(5)]
    if len(set(diffs)) == 1 and abs(diffs[0]) == 1:
        score += 55; tags.append("连续顺子")
    if s[0:2] == s[2:4] == s[4:6]:
        score += 38; tags.append("ABCABC/重复节奏")
    if s[0] == s[2] == s[4] and s[1] == s[3] == s[5]:
        score += 38; tags.append("ABABAB")
    if s[0] == s[1] and s[2] == s[3] and s[4] == s[5]:
        score += 34; tags.append("AABBCC")
    if s[:3] == s[3:]:
        score += 36; tags.append("三位重复")
    if s[:2] == s[2:4] == s[4:]:
        score += 30; tags.append("两位重复")
    if s == s[::-1]:
        score += 25; tags.append("六位回文")
    # A small preference for 6/8/9 and familiar 5/2/1 combinations.
    score += sum({"8": 3, "6": 2, "9": 2, "5": 1, "2": 1, "1": 1}.get(c, 0) for c in s)
    return score, "、".join(tags) if tags else "谐音/组合号"

def generate_candidates(limit):
    pool = {}
    for s, meaning in SEEDS.items():
        add_candidate(pool, s, meaning, 95)

    # Chunk concatenation: all 2-chunk pairs whose lengths total six.
    for (a, ma), (b, mb) in itertools.product(CHUNKS, repeat=2):
        if len(a) + len(b) == 6:
            add_candidate(pool, a+b, f"{ma} + {mb}", 70)

    # Build patterned strings from digit pairs/triples, retaining leading zero.
    for a, b in itertools.product("0123456789", repeat=2):
        add_candidate(pool, a*3 + b*3, "AAABBB双组三连号", 68)
        add_candidate(pool, (a+b)*3, "ABABAB交替号", 72)
        add_candidate(pool, a*2 + b*2 + a*2, "AABBCC/回环节奏", 65)
        add_candidate(pool, a*3 + b*2 + a, "三连+对子+收尾", 62)

    # Three repeated pairs and repeated triples.
    for a, b, c in itertools.product("0123456789", repeat=3):
        add_candidate(pool, a*2+b*2+c*2, "AABBCC对子号", 65)
        add_candidate(pool, a+b+c+a+b+c, "ABCABC循环号", 68)
        add_candidate(pool, a*3+b*3, "AAABBB双组三连号", 68)

    # More combinations around the most recognisable Chinese number chunks.
    for (a, ma), (b, mb) in itertools.product(CHUNKS, repeat=2):
        if len(a) + len(b) == 6:
            add_candidate(pool, a+b, f"{ma} + {mb}", 72)

    ranked = []
    for s, item in pool.items():
        pattern_score, pattern = score_pattern(s)
        # Preserve the semantic reason for curated/chunk combinations.
        reason = item["reason"]
        if pattern not in reason:
            reason = f"{reason}；{pattern}"
        ranked.append({
            "digits": s, "domain": s + ".xyz",
            "score": min(100, max(item["score"], pattern_score)),
            "meaning": reason,
            "digit_hint": " ".join(f"{d}:{DIGIT_MEANINGS[d]}" for d in s)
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
        print("缺少 SPACESHIP_API_KEY 或 SPACESHIP_API_SECRET。请先在 GitHub Actions Secrets 中配置。", file=sys.stderr)
        sys.exit(2)

    try:
        limit = max(100, min(50000, int(os.getenv("MAX_CANDIDATES", "12000"))))
    except ValueError:
        limit = 12000

    OUT.mkdir(exist_ok=True)
    candidates = generate_candidates(limit)
    with (OUT / "candidates.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(candidates[0].keys()))
        w.writeheader(); w.writerows(candidates)

    session = requests.Session()
    session.headers.update({
        "X-API-Key": key,
        "X-API-Secret": secret,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "six-digit-xyz-domain-finder/1.0"
    })

    results = []
    total_batches = (len(candidates) + BATCH_SIZE - 1) // BATCH_SIZE
    print(f"候选数：{len(candidates)}；批次数：{total_batches}", flush=True)

    for idx in range(0, len(candidates), BATCH_SIZE):
        batch = candidates[idx:idx+BATCH_SIZE]
        mapping = api_check(session, batch)
        for item in batch:
            entry = mapping.get(item["domain"].lower())
            if entry:
                status = entry.get("result", "unknown")
                premium = entry.get("premiumPricing") or []
                price_text = ""
                if premium:
                    parts = []
                    for p in premium:
                        if p.get("operation") == "register":
                            parts.append(f'{p.get("price", "")} {p.get("currency", "")}'.strip())
                    price_text = "; ".join(parts)
                row = {**item, "status": status, "price_hint": price_text}
            else:
                row = {**item, "status": "待复查", "price_hint": ""}
            results.append(row)

        done = min(idx + BATCH_SIZE, len(candidates))
        print(f"进度：{done}/{len(candidates)}（{done/len(candidates):.1%}）", flush=True)
        if idx + BATCH_SIZE < len(candidates):
            time.sleep(REQUEST_INTERVAL)

    fields = ["domain", "digits", "score", "meaning", "digit_hint", "status", "price_hint"]
    for filename, rows in [
        ("all_results.csv", results),
        ("available.csv", [r for r in results if r["status"] == "available"]),
    ]:
        with (OUT / filename).open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows([{k: r.get(k, "") for k in fields} for r in rows])

    # Excel workbook with all results and a separate available-only sheet.
    wb = Workbook()
    ws = wb.active
    ws.title = "可注册候选"
    all_ws = wb.create_sheet("全部查询结果")
    headers = ["域名", "六位数字", "评分", "寓意及规律", "数字谐音提示", "查询状态", "Premium注册价提示"]
    for sheet, rows in [(ws, [r for r in results if r["status"] == "available"]),
                        (all_ws, results)]:
        sheet.append(headers)
        for r in rows:
            sheet.append([r.get(k, "") for k in fields])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="24476B")
            cell.alignment = Alignment(horizontal="center")
        widths = [22, 14, 10, 42, 55, 16, 24]
        for col, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(col)].width = width
        for row in sheet.iter_rows(min_row=2):
            row[2].alignment = Alignment(horizontal="center")
            row[5].alignment = Alignment(horizontal="center")
    wb.save(OUT / "available.xlsx")

    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    summary = {
        "candidate_count": len(candidates),
        "checked_count": len(results),
        "status_counts": counts,
        "available_count": counts.get("available", 0),
        "note": "可注册状态是查询时点结果，购买前请在 Spaceship 页面重新确认。"
    }
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("扫描结束：" + json.dumps(summary, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()
