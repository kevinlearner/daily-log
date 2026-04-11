import requests
import os
import json
from urllib.parse import quote
from datetime import datetime, timezone, timedelta

HOT_SEARCH_URL = "https://weibo.com/ajax/side/hotSearch"
SEARCH_URL_TEMPLATE = "https://s.weibo.com/weibo?q={}"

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


def today_str():
    return now_bj().strftime('%Y-%m-%d')


def get_json_file():
    return f"hotsearch_{today_str()}.json"


def get_txt_file():
    return f"hotsearch_{today_str()}.txt"


def load_state(filepath):
    if not os.path.exists(filepath):
        return {}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[错误] 读取状态文件失败: {e}")
        return {}


def save_state(filepath, state):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def fetch_hot_search():
    try:
        r = requests.get(HOT_SEARCH_URL, headers=HEADERS, timeout=15)
        r.raise_for_status()
        data = r.json()
        return data.get("data", {}).get("realtime", [])
    except Exception as e:
        print(f"[错误] 抓取失败: {e}")
        return []


def build_search_url(word):
    clean = word.strip("#")
    return SEARCH_URL_TEMPLATE.format(quote(clean))


def write_txt_report(txt_path, state, ts):
    """根据 state 全量重写 txt 文件,按热度降序"""
    sorted_items = sorted(
        state.items(),
        key=lambda x: x[1].get("heat", 0) or 0,
        reverse=True
    )
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(f"# 微博热搜 {today_str()}\n")
        f.write(f"# 共 {len(sorted_items)} 条  最后更新: {ts}\n")
        f.write(f"# 按热度从高到低排序\n")
        f.write("=" * 70 + "\n\n")
        for rank, (title, info) in enumerate(sorted_items, 1):
            label = info.get("label", "-")
            heat = info.get("heat", 0)
            category = info.get("category") or "-"
            first_seen = info.get("first_seen", "-")
            url = info.get("url", "")
            f.write(f"{rank:>4}. [{label}] {title}\n")
            f.write(f"      热度: {heat}   分类: {category}   首次抓到: {first_seen}\n")
            f.write(f"      {url}\n\n")


def run_once():
    json_path = get_json_file()
    txt_path = get_txt_file()
    state = load_state(json_path)
    items = fetch_hot_search()

    if not items:
        print("[警告] 本次未抓取到任何数据,跳过")
        return

    ts = now_bj().strftime("%Y-%m-%d %H:%M:%S")
    new_count = 0
    updated_count = 0

    for item in items:
        title = item.get("word", "").strip()
        if not title:
            continue

        label = item.get("icon_desc") or item.get("label_name") or "-"
        heat = item.get("num", 0) or 0
        category = item.get("category", "") or ""
        url = build_search_url(title)

        if title in state:
            entry = state[title]
            changed = False
            if entry.get("label") != label:
                entry["label"] = label
                changed = True
            if entry.get("heat") != heat:
                entry["heat"] = heat
                changed = True
            if category and not entry.get("category"):
                entry["category"] = category
                changed = True
            if changed:
                entry["last_update"] = ts
                updated_count += 1
        else:
            state[title] = {
                "first_seen": ts,
                "last_update": ts,
                "label": label,
                "heat": heat,
                "category": category,
                "url": url,
            }
            new_count += 1

    save_state(json_path, state)
    write_txt_report(txt_path, state, ts)

    print(f"[{ts}] 新增 {new_count} 条,更新 {updated_count} 条,累计 {len(state)} 条")


if __name__ == "__main__":
    run_once()
