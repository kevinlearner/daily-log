import requests
import os
from datetime import datetime, timezone, timedelta

HOT_SEARCH_URL = "https://weibo.com/ajax/side/hotSearch"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://weibo.com/",
}

BJ_TZ = timezone(timedelta(hours=8))

def now_bj():
    return datetime.now(BJ_TZ)

def get_today_file():
    return f"hotsearch_{now_bj().strftime('%Y-%m-%d')}.txt"

def load_seen(filepath):
    seen = set()
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split("] ", 2)
                if len(parts) == 3:
                    seen.add(parts[2].split("  (热度:")[0])
    return seen

def fetch_hot_search():
    try:
        r = requests.get(HOT_SEARCH_URL, headers=HEADERS, timeout=15)
        print(f"HTTP 状态码: {r.status_code}")
        print(f"响应长度: {len(r.text)} 字符")
        print(f"响应前 500 字符: {r.text[:500]}")
        r.raise_for_status()
        data = r.json()
        realtime = data.get("data", {}).get("realtime", [])
        print(f"解析到 {len(realtime)} 条热搜")
        if realtime:
            print(f"第一条样例: {realtime[0]}")
        return realtime
    except Exception as e:
        print(f"抓取失败: {e}")
        return []

def run_once():
    filepath = get_today_file()
    seen = load_seen(filepath)
    items = fetch_hot_search()
    ts = now_bj().strftime("%Y-%m-%d %H:%M:%S")
    new_count = 0

    with open(filepath, "a", encoding="utf-8") as f:
        for item in items:
            title = item.get("word", "").strip()
            if not title or title in seen:
                continue
            label = item.get("icon_desc") or item.get("label_name") or "-"
            heat = item.get("num", "")
            f.write(f"[{ts}] [{label}] {title}  (热度:{heat})\n")
            seen.add(title)
            new_count += 1

    print(f"[{ts}] 新增 {new_count} 条")

if __name__ == "__main__":
    run_once()
