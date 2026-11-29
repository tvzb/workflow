
Gemini
发起新对话
库
已安排
学生

更多
新建笔记本
优化版6位数xyz域名筛选脚本
171234.xyz 站点重构与会员整合规划
乔安摄像头去广告与二次开发探讨
域名的省钱购买攻略
便宜VPS能否替代搬瓦工搭建梯子
IPTV 变现网站运营方案
CHC电影频道设置情况
OpenClash解决Gemini地区限制
以上github工作流请按以下要求进行优化： 1、分类顺序：更新日期，央视频道，卫视频道。更新日期名称为：年-月-日，链接放CCTV-1 首个链接； 2、加强台标识别能力，比如，CCTV-4K，会识别
TVBox点播源真实播放测速工作流
电脑断电后黑屏解决方法
中国象棋盘棋子样式调整
TVBox点播源分类BUG优化代码
分支 • TVBox收费网站运营与改进方案
中国象棋人机对战网页应用
支付宝纳指场外定投指南
指导小学生修改作文
TVBox收费网站运营与改进方案
SOL 交易数据统计与汇总
SOL质押BNSOL安全性与持有对比分析
TCL电视安装第三方应用教程
TVBox国内订阅GitHub配置方法
直播源综合工作台单页重构
手机电费抄表收据系统优化代码
IPTV工作流优化与台标识别升级
分支 • IPTV工作流优化与台标识别升级
GitHub 高级搜索完全指南
与 Gemini 对话
请优化以上脚本代码：

查找6位数.xyz域名：查找尾号18，58，68，78，88，98，谐音好记，未注册的域名，并给出优化后的下载链接。

优化后的 Python 脚本已生成，可直接下载使用：

PY 图标
xyz_6digit_finder_v2
 PY 
核心优化点
严格锁定目标尾号：在生成阶段直接硬性过滤，仅保留以 18 / 58 / 68 / 78 / 88 / 98 结尾的 6 位数字域名（原脚本会生成大量非目标尾号，浪费 API 配额与时间）。

谐音词库去重与多维组合：

清理了原脚本 PHRASE_CHUNKS 中重复定义的条目（如 168、668、888、789）。

新增 2+2+2 三段式吉祥谐音组合（如 51+66+88、16+18+88）以及定向视觉规律号（AAAA+尾号、AABB+尾号、ABAB+尾号、ABCABC 等），本地自检共生成 4,764 个高记忆度候选，6 个尾号分布均匀（各 707～914 个）。

智能避讳数字 4：默认排除含 4 的普通组合，同时自动放行 1314（一生一世，如 131418、131488）；如需包含 4，可设置环境变量 EXCLUDE_FOUR=0。

精准限流提速：将固定 time.sleep 升级为 RateLimiter 动态节流，扣除网络请求本身耗时后再补齐间隔，在严格遵守 Spaceship 30 次/30 秒限制的前提下加快扫描速度。

实时落盘防丢失：每双重确认一个可注册域名，立即追加写入 output/available_live.txt，避免在 GitHub Actions 运行超时或中途中断时丢失已查到的结果；全部扫描完成后再按评分降序输出 output/available.txt 并附带各尾号命中统计。   
$R3EU6OZ.py

环境变量配置
变量名	是否必填	默认值	说明
SPACESHIP_API_KEY	必填	-	Spaceship API Key
SPACESHIP_API_SECRET	必填	-	Spaceship API Secret
MAX_CANDIDATES	可选	10000	最大候选数（上限 100000）
TARGET_SUFFIXES	可选	18,58,68,78,88,98	自定义目标尾号，英文逗号分隔
EXCLUDE_FOUR	可选	1	1 排除普通含 4 号码，0 不排除




Gemini 是一款 AI 工具，其回答未必正确无误。

正在分析
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
六位数字 .xyz 域名筛选器（尾号 18/58/68/78/88/98 谐音精选 · Spaceship 双重核验优化版）

核心优化：
1. 严格锁定目标尾号：仅生成以 18 / 58 / 68 / 78 / 88 / 98 结尾的 6 位数字，不浪费 API 额度。
2. 谐音词库去重与扩容：针对中文吉利谐音（一路发/我要发/一起发/我就发/路路发/顺发/久发等）
   采用 3+3、4+2、2+4、2+2+2 及视觉规律号（AABBCC / ABCABC / AAABBB / ABABAB）多维生成。
3. 智能避讳：默认排除含“4”的普通组合（保留“1314一生一世”等公认吉祥谐音），可通过环境变量开关。
4. 精准限流：基于单次请求实际耗时动态补齐间隔，在遵守 Spaceship 30次/30秒限制的前提下提速。
5. 实时落盘防丢失：每双重确认一个可注册域名立即追加写入 output/available_live.txt，
   防止 GitHub Actions 超时或中途中断导致结果丢失；结束后输出按评分排序的 output/available.txt。

环境变量：
- SPACESHIP_API_KEY      （必填）
- SPACESHIP_API_SECRET   （必填）
- MAX_CANDIDATES         （可选，默认 10000，最多 100000）
- TARGET_SUFFIXES        （可选，默认 "18,58,68,78,88,98"）
- EXCLUDE_FOUR           （可选，默认 "1"，设为 "0" 则不排除数字 4）
"""

import itertools
import os
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import quote

import requests

BASE_URL = "https://spaceship.dev/api/v1/domains/available"
SINGLE_URL = "https://spaceship.dev/api/v1/domains/{domain}/available"
OUT = Path("output")
BATCH_SIZE = 20                 # Spaceship 批量接口每次最多 20 个域名
MIN_REQUEST_INTERVAL = 1.05     # 官方限制 30 次/30 秒，精确节流留出安全余量
MAX_RETRIES = 5
RETRY_BASE_SECONDS = 3

DEFAULT_SUFFIXES = ("18", "58", "68", "78", "88", "98")

# 三位高频吉利/好记短语（已去重）
PHRASE_CHUNKS = [
    ("518", "我要发", 100),
    ("598", "我就发", 100),
    ("178", "一起发", 100),
    ("668", "路路发", 100),
    ("168", "一路发", 100),
    ("888", "发发发", 100),
    ("520", "我爱你", 98),
    ("666", "顺顺顺", 96),
    ("999", "长长久久", 96),
    ("588", "我发发", 95),
    ("688", "顺发发", 94),
    ("988", "久发发", 93),
    ("788", "起发发", 92),
    ("188", "要发发", 92),
    ("521", "我爱你", 92),
    ("131", "一生一", 90),
    ("678", "顺起发", 92),
    ("123", "顺子", 88),
    ("234", "顺子", 84),
    ("345", "顺子", 84),
    ("567", "顺子", 88),
    ("789", "起步久", 86),
    ("898", "发久发", 88),
    ("868", "发顺发", 88),
    ("858", "发我发", 86),
    ("818", "发要发", 86),
    ("918", "就要发", 90),
    ("958", "就我发", 88),
    ("968", "就路发", 90),
    ("978", "就起发", 86),
    ("318", "生要发", 84),
    ("368", "生路发", 86),
    ("388", "生发发", 88),
    ("218", "爱要发", 82),
    ("268", "爱路发", 84),
    ("288", "爱发发", 88),
    ("018", "零要发", 78),
    ("068", "零路发", 78),
    ("088", "零发发", 80),
    ("333", "生生生", 82),
    ("111", "一一一", 78),
    ("222", "二二二", 78),
    ("555", "我我我", 76),
    ("777", "起起起", 78),
    ("000", "零零零", 76),
]

# 四位经典短语，用于 4+2 / 2+4 组合
FOUR_CHUNKS = [
    ("1314", "一生一世", 100),
    ("1688", "一路发发", 98),
    ("5188", "我要发发", 98),
    ("5988", "我就发发", 98),
    ("1788", "一起发发", 98),
    ("6688", "路路发发", 98),
    ("8888", "四连发", 100),
    ("6666", "四连顺", 96),
    ("9999", "四连久", 96),
    ("6888", "顺发发发", 94),
    ("9888", "久发发发", 94),
    ("5888", "我发发发", 94),
    ("1888", "要发发发", 94),
    ("7888", "起发发发", 92),
    ("1318", "一生要发", 90),
    ("5200", "我爱你", 84),
    ("1618", "一路要发", 88),
    ("1718", "一起要发", 88),
    ("5158", "我要我发", 88),
    ("6658", "顺顺我发", 86),
    ("6868", "顺发顺发", 92),
    ("8868", "发发顺发", 92),
    ("8898", "发发久发", 90),
    ("8818", "发发要发", 90),
    ("8858", "发发我发", 90),
    ("8878", "发发起发", 88),
    ("9968", "久久顺发", 90),
    ("9988", "久久发发", 94),
]

# 两位高频口语/吉祥词
TWO_CHUNKS = [
    ("18", "要发", 90),
    ("58", "我发", 90),
    ("68", "路发/顺发", 92),
    ("78", "起发", 86),
    ("88", "发发", 96),
    ("98", "久发", 90),
    ("16", "一路", 84),
    ("17", "一起", 84),
    ("51", "我要", 88),
    ("52", "我爱", 86),
    ("59", "我就", 88),
    ("66", "顺顺/路路", 88),
    ("99", "久久", 90),
    ("13", "一生", 80),
    ("20", "爱你", 76),
    ("21", "爱你", 78),
    ("89", "发久", 80),
    ("86", "发顺", 82),
    ("11", "一一", 72),
    ("22", "二二", 70),
    ("33", "生生", 74),
    ("55", "我我", 72),
    ("77", "起起", 74),
]

# 精选种子（均符合目标尾号或高谐音记忆度，最终会再经尾号过滤）
SEEDS = {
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
    "131458": "一生一世 + 我发",
    "131468": "一生一世 + 路发",
    "131478": "一生一世 + 起发",
    "131488": "一生一世 + 发发",
    "131498": "一生一世 + 久发",
    "520168": "我爱你 + 一路发",
    "520178": "我爱你 + 一起发",
    "520518": "我爱你 + 我要发",
    "520598": "我爱你 + 我就发",
    "520668": "我爱你 + 路路发",
    "520888": "我爱你 + 发发发",
    "520988": "我爱你 + 久发发",
    "521168": "我爱 + 一路发",
    "521518": "我爱 + 我要发",
    "131688": "一生 + 路发发",
    "666888": "顺顺顺 + 发发发",
    "999888": "长长久久 + 发发发",
    "686868": "顺发顺发顺发",
    "585858": "我发我发我发",
    "181818": "要发要发要发",
    "787878": "起发起发起发",
    "989898": "久发久发久发",
    "888888": "六连发",
}


class RateLimiter:
    """精确节流器：扣除请求本身耗时，只在必要时补齐休眠时间。"""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._last_ts = 0.0

    def wait(self):
        now = time.monotonic()
        elapsed = now - self._last_ts
        if self._last_ts > 0 and elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last_ts = time.monotonic()


def parse_suffixes(raw: str) -> tuple:
    parts = [p.strip() for p in raw.split(",") if p.strip().isdigit() and len(p.strip()) == 2]
    return tuple(dict.fromkeys(parts)) if parts else DEFAULT_SUFFIXES


def has_unlucky_four(digits: str) -> bool:
    """排除含 4 的号码，但放行 '1314'（一生一世）这类公认吉祥谐音。"""
    if "4" not in digits:
        return False
    return "1314" not in digits


def add_candidate(pool, digits, reason, score, suffixes, exclude_four):
    if len(digits) != 6 or not digits.isdigit():
        return
    if not digits.endswith(suffixes):
        return
    if exclude_four and has_unlucky_four(digits):
        return
    old = pool.get(digits)
    if old is None or score > old["score"]:
        pool[digits] = {"digits": digits, "reason": reason, "score": score}


def pattern_bonus(s: str):
    bonus = 0
    tags = []
    if len(set(s)) == 1:
        bonus += 22
        tags.append("六连号")
    elif any(s[i] == s[i + 1] == s[i + 2] == s[i + 3] for i in range(3)):
        bonus += 14
        tags.append("四连号")
    elif any(s[i] == s[i + 1] == s[i + 2] for i in range(4)):
        bonus += 8
        tags.append("三连号")

    if s[:2] == s[2:4] == s[4:]:
        bonus += 18
        tags.append("ABABAB循环")
    elif s[:3] == s[3:]:
        bonus += 18
        tags.append("ABCABC重复")

    if s[0] == s[1] and s[2] == s[3] and s[4] == s[5]:
        bonus += 16
        tags.append("AABBCC对子")

    if s == s[::-1]:
        bonus += 10
        tags.append("回文号")

    # 纯由吉利数字 {1,2,3,5,6,7,8,9} 组成且不含 0/4，读起来更顺口
    if "0" not in s and "4" not in s:
        bonus += 3

    return min(25, bonus), "、".join(tags)


def generate_candidates(limit: int, suffixes: tuple, exclude_four: bool):
    pool = {}

    # 1. 人工精选种子
    for digits, reason in SEEDS.items():
        add_candidate(pool, digits, reason, 96, suffixes, exclude_four)

    # 2. 3+3 谐音拼接（仅保留目标尾号）
    for (a, ma, sa), (b, mb, sb) in itertools.product(PHRASE_CHUNKS, repeat=2):
        digits = a + b
        if digits.endswith(suffixes):
            base = int((sa + sb) / 2)
            add_candidate(pool, digits, f"{ma} + {mb}", base, suffixes, exclude_four)

    # 3. 4+2 和 2+4 拼接
    for (a, ma, sa), (b, mb, sb) in itertools.product(FOUR_CHUNKS, TWO_CHUNKS):
        d1 = a + b
        if d1.endswith(suffixes):
            add_candidate(pool, d1, f"{ma} + {mb}", int(sa * 0.72 + sb * 0.28), suffixes, exclude_four)
        d2 = b + a
        if d2.endswith(suffixes):
            add_candidate(pool, d2, f"{mb} + {ma}", int(sa * 0.72 + sb * 0.28), suffixes, exclude_four)

    # 4. 2+2+2 组合（强谐音三段式，例如 51+66+88、16+18+88）
    two_tail = [item for item in TWO_CHUNKS if item[0] in suffixes]
    for (a, ma, sa), (b, mb, sb), (c, mc, sc) in itertools.product(TWO_CHUNKS, TWO_CHUNKS, two_tail):
        digits = a + b + c
        base = int(sa * 0.3 + sb * 0.3 + sc * 0.4) - 4
        add_candidate(pool, digits, f"{ma}+{mb}+{mc}", base, suffixes, exclude_four)

    # 5. 经典视觉规律号（直接按目标尾号生成，效率极高）
    digit_chars = "012356789" if exclude_four else "0123456789"
    for suf in suffixes:
        # ABABAB：例如 181818, 585858, 686868
        add_candidate(pool, suf * 3, f"{suf}三连循环", 92, suffixes, exclude_four)
        # X + suf + X + suf 无法 6 位，改用 AAA + X + suf / AAAA + suf
        for a in digit_chars:
            add_candidate(pool, a * 4 + suf, f"四连{a}+尾号{suf}", 86, suffixes, exclude_four)
            # ABCABC：如 168168（以 suf 结尾的 3 位重复）
            add_candidate(pool, (a + suf) * 2, f"{a}{suf}双重复", 88, suffixes, exclude_four)
            for b in digit_chars:
                # AABB + suf
                add_candidate(pool, a * 2 + b * 2 + suf, f"AABB+尾号{suf}", 78, suffixes, exclude_four)
                # ABAB + suf
                add_candidate(pool, (a + b) * 2 + suf, f"ABAB+尾号{suf}", 76, suffixes, exclude_four)
                # AAA + B + suf
                if a != b:
                    add_candidate(pool, a * 3 + b + suf, f"三连{a}+{b}{suf}", 75, suffixes, exclude_four)

    ranked = []
    for digits, item in pool.items():
        bonus, tags = pattern_bonus(digits)
        score = min(100, item["score"] + bonus)
        reason = item["reason"]
        if tags and tags not in reason:
            reason += f"；{tags}"
        ranked.append({
            "digits": digits,
            "suffix": digits[-2:],
            "domain": digits + ".xyz",
            "score": score,
            "meaning": reason,
        })

    ranked.sort(key=lambda x: (-x["score"], x["digits"]))
    return ranked[:limit]


def request_json(session, limiter, method, url, **kwargs):
    """带精准限流与指数退避重试的请求；失败返回 None，绝不误判为 available。"""
    for attempt in range(MAX_RETRIES):
        limiter.wait()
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


def batch_check(session, limiter, batch):
    payload = {"domains": [item["domain"] for item in batch]}
    data = request_json(session, limiter, "POST", BASE_URL, json=payload)
    return parse_domain_results(data)


def single_check(session, limiter, domain):
    url = SINGLE_URL.format(domain=quote(domain, safe="."))
    data = request_json(session, limiter, "GET", url)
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
        limit = max(100, min(100000, int(os.getenv("MAX_CANDIDATES", "10000"))))
    except ValueError:
        limit = 10000

    suffixes = parse_suffixes(os.getenv("TARGET_SUFFIXES", ",".join(DEFAULT_SUFFIXES)))
    exclude_four = os.getenv("EXCLUDE_FOUR", "1").strip() != "0"

    OUT.mkdir(exist_ok=True)
    live_path = OUT / "available_live.txt"
    result_path = OUT / "available.txt"

    candidates = generate_candidates(limit, suffixes, exclude_four)
    suffix_dist = Counter(c["suffix"] for c in candidates)

    session = requests.Session()
    session.headers.update({
        "X-API-Key": key,
        "X-API-Secret": secret,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "six-digit-xyz-domain-finder/4.0",
    })
    limiter = RateLimiter(MIN_REQUEST_INTERVAL)

    available = []
    unknown_count = 0
    taken_count = 0
    total_batches = (len(candidates) + BATCH_SIZE - 1) // BATCH_SIZE

    print(f"目标尾号：{', '.join(suffixes)} | 排除普通含4：{'是' if exclude_four else '否'}", flush=True)
    print(f"候选号码：{len(candidates)}（分布：{dict(sorted(suffix_dist.items()))}）", flush=True)
    print(f"批量查询批次：{total_batches} | 规则：批量 + 单域名双重 available 才确认", flush=True)

    # 初始化实时结果文件，防止中途超时丢失数据
    with live_path.open("w", encoding="utf-8") as lf:
        lf.write(f"实时双重核验结果（尾号：{', '.join(suffixes)}）\n")
        lf.write("=" * 68 + "\n")

    for offset in range(0, len(candidates), BATCH_SIZE):
        batch = candidates[offset:offset + BATCH_SIZE]
        statuses = batch_check(session, limiter, batch)

        first_pass = []
        for item in batch:
            status = statuses.get(item["domain"].lower(), "missing")
            if status == "available":
                first_pass.append(item)
            elif status in ("taken", "reserved"):
                taken_count += 1
            else:
                unknown_count += 1

        for item in first_pass:
            status = single_check(session, limiter, item["domain"])
            if status == "available":
                available.append(item)
                line = (
                    f"{item['domain']:<14} 尾号:{item['suffix']}  "
                    f"评分:{item['score']:<3} 记忆:{item['meaning']}"
                )
                print(f"[确认可注册] {line}", flush=True)
                with live_path.open("a", encoding="utf-8") as lf:
                    lf.write(line + "\n")
            elif status in ("taken", "reserved"):
                taken_count += 1
                print(f"[二次核验已占用] {item['domain']}", flush=True)
            else:
                unknown_count += 1
                print(f"[状态不明，排除] {item['domain']}（{status}）", flush=True)

        done = min(offset + len(batch), len(candidates))
        print(
            f"进度：{done}/{len(candidates)} | "
            f"确认可注册：{len(available)} | "
            f"已占用/保留：{taken_count} | "
            f"未知/漏返回：{unknown_count}",
            flush=True,
        )

    available.sort(key=lambda x: (-x["score"], x["digits"]))
    hit_dist = Counter(c["suffix"] for c in available)

    with result_path.open("w", encoding="utf-8") as f:
        f.write("六位数字 .xyz 域名｜尾号精选 & Spaceship 双重核验结果\n")
        f.write(f"目标尾号：{', '.join(suffixes)} | 确认可注册：{len(available)} 个\n")
        f.write(f"尾号分布：{dict(sorted(hit_dist.items()))}\n")
        f.write("说明：批量查询与单域名复核均明确返回 available，购买前请在注册商结算页再次确认。\n")
        f.write("=" * 72 + "\n")
        for item in available:
            f.write(
                f"{item['domain']:<14} 尾号:{item['suffix']}  "
                f"评分:{item['score']:<3} 记忆:{item['meaning']}\n"
            )

    print(f"\n扫描完成：最终双重确认 {len(available)} 个（分布：{dict(sorted(hit_dist.items()))}）。", flush=True)
    print(f"最终排序结果：{result_path}", flush=True)
    print(f"实时备份结果：{live_path}", flush=True)


if __name__ == "__main__":
    main()
xyz_6digit_finder_v2.py
目前显示的是“xyz_6digit_finder_v2.py”。
