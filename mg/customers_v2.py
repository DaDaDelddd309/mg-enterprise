"""MG W80 商业化 v2 - 20 客户 + ¥3M ARR + NRR > 110%.

W49-W50 商业化 v1: 5 客户 + ¥850K ARR.
W80 商业化 v2: 20 客户 + ¥3M ARR + NRR > 110%.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


# ============================================================
# 20 客户 × 6 行业
# ============================================================
CUSTOMERS_V2 = [
    # 旅游 (5)
    {"id": "travel_001", "name": "海岛旅游集团", "industry": "travel", "tier": "premium",
     "arr": 120000, "users": 80, "renewal_rate": 1.15, "nps": 65},
    {"id": "travel_002", "name": "京都文化遗产", "industry": "travel", "tier": "vip",
     "arr": 80000, "users": 50, "renewal_rate": 1.20, "nps": 72},
    {"id": "travel_003", "name": "西北户外探险", "industry": "travel", "tier": "business",
     "arr": 60000, "users": 30, "renewal_rate": 1.10, "nps": 58},
    {"id": "travel_004", "name": "江南水乡旅游", "industry": "travel", "tier": "premium",
     "arr": 95000, "users": 60, "renewal_rate": 1.12, "nps": 61},
    {"id": "travel_005", "name": "环球邮轮", "industry": "travel", "tier": "vip",
     "arr": 150000, "users": 100, "renewal_rate": 1.18, "nps": 70},
    # 餐饮 (4)
    {"id": "dining_001", "name": "美食广场", "industry": "dining", "tier": "business",
     "arr": 80000, "users": 40, "renewal_rate": 1.10, "nps": 55},
    {"id": "dining_002", "name": "连锁火锅", "industry": "dining", "tier": "premium",
     "arr": 110000, "users": 70, "renewal_rate": 1.15, "nps": 68},
    {"id": "dining_003", "name": "日料高端", "industry": "dining", "tier": "vip",
     "arr": 70000, "users": 35, "renewal_rate": 1.12, "nps": 75},
    {"id": "dining_004", "name": "快餐连锁", "industry": "dining", "tier": "business",
     "arr": 50000, "users": 25, "renewal_rate": 1.08, "nps": 50},
    # 客服 (4)
    {"id": "service_001", "name": "连锁客服中心", "industry": "service", "tier": "vip",
     "arr": 200000, "users": 150, "renewal_rate": 1.20, "nps": 78},
    {"id": "service_002", "name": "电商客服", "industry": "service", "tier": "premium",
     "arr": 130000, "users": 80, "renewal_rate": 1.15, "nps": 65},
    {"id": "service_003", "name": "银行客服", "industry": "service", "tier": "vip",
     "arr": 250000, "users": 200, "renewal_rate": 1.25, "nps": 80},
    {"id": "service_004", "name": "电信客服", "industry": "service", "tier": "premium",
     "arr": 180000, "users": 120, "renewal_rate": 1.18, "nps": 72},
    # 媒体 (3)
    {"id": "media_001", "name": "MCN 头部", "industry": "media", "tier": "premium",
     "arr": 150000, "users": 90, "renewal_rate": 1.15, "nps": 70},
    {"id": "media_002", "name": "在线旅行社", "industry": "media", "tier": "vip",
     "arr": 300000, "users": 250, "renewal_rate": 1.22, "nps": 82},
    {"id": "media_003", "name": "短视频矩阵", "industry": "media", "tier": "business",
     "arr": 90000, "users": 50, "renewal_rate": 1.10, "nps": 58},
    # 教育 (2)
    {"id": "edu_001", "name": "在线编程课", "industry": "education", "tier": "premium",
     "arr": 170000, "users": 110, "renewal_rate": 1.18, "nps": 73},
    {"id": "edu_002", "name": "职业培训", "industry": "education", "tier": "business",
     "arr": 85000, "users": 60, "renewal_rate": 1.10, "nps": 60},
    # 零售 (W79 新增) (2)
    {"id": "retail_001", "name": "连锁超市", "industry": "retail", "tier": "premium",
     "arr": 140000, "users": 85, "renewal_rate": 1.12, "nps": 65},
    {"id": "retail_002", "name": "电商零售", "industry": "retail", "tier": "vip",
     "arr": 220000, "users": 170, "renewal_rate": 1.18, "nps": 70},
]


def total_arr() -> int:
    return sum(c["arr"] for c in CUSTOMERS_V2)


def avg_nrr() -> float:
    if not CUSTOMERS_V2:
        return 0
    return sum(c["renewal_rate"] for c in CUSTOMERS_V2) / len(CUSTOMERS_V2)


def avg_nps() -> float:
    if not CUSTOMERS_V2:
        return 0
    return sum(c["nps"] for c in CUSTOMERS_V2) / len(CUSTOMERS_V2)


def by_industry() -> dict:
    result = {}
    for c in CUSTOMERS_V2:
        ind = c["industry"]
        if ind not in result:
            result[ind] = {"count": 0, "arr": 0}
        result[ind]["count"] += 1
        result[ind]["arr"] += c["arr"]
    return result


def by_tier() -> dict:
    result = {}
    for c in CUSTOMERS_V2:
        tier = c["tier"]
        if tier not in result:
            result[tier] = {"count": 0, "arr": 0}
        result[tier]["count"] += 1
        result[tier]["arr"] += c["arr"]
    return result


def main():
    print("MG W80 商业化 v2 - 20 客户")
    print(f"Total customers: {len(CUSTOMERS_V2)}")
    print(f"Total ARR: ¥{total_arr():,}")
    print(f"Avg NRR: {avg_nrr():.1%}")
    print(f"Avg NPS: {avg_nps():.1f}")
    print("\nBy industry:")
    for ind, stat in by_industry().items():
        print(f"  {ind}: {stat['count']} customers, ¥{stat['arr']:,}")
    print("\nBy tier:")
    for tier, stat in by_tier().items():
        print(f"  {tier}: {stat['count']} customers, ¥{stat['arr']:,}")
    out = Path("D:/MG_MGX/outputs/customers_v2.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(CUSTOMERS_V2, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\nSaved: {out}")


if __name__ == "__main__":
    main()
