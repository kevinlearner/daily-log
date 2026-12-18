import requests
import os
import json
import time
from urllib.parse import quote
from datetime import datetime, timezone, timedelta

# 优先用 hot_band（字段更全，通常带分类和上榜时间），失败再退回原来的 hotSearch
HOT_BAND_URL = "https://weibo.com/ajax/statuses/hot_band"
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


def to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def norm_category(v):
    """分类可能是字符串、列表或空值，统一成 '社会新闻,民生新闻' 这样的字符串"""
    if not v:
        return ""
    if isinstance(v, list):
        v = ",".join(str(x).strip() for x in v if str(x).strip())
    return str(v).strip().strip(",")


def load_state(filepath):
    if not os.path.exists(filepath):
        return {}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            state = json.load(f)
    except Exception as e:
        print(f"[错误] 读取状态文件失败: {e}")
        return {}
    # 兼容旧格式：补上新增的字段
    for entry in state.values():
        entry["category"] = norm_category(entry.get("category"))
        entry.setdefault("peak_heat", to_int(entry.get("heat")))
        entry.setdefault("best_rank", None)
        entry.setdefault("last_seen", entry.get("last_update") or entry.get("first_seen", ""))
        entry.setdefault("seen_count", 1)
    return state


def save_state(filepath, state):
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def get_json(url, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            d = r.json()
            if d.get("ok") == 1:
                return d
            print(f"[警告] {url} 返回 ok={d.get('ok')}")
        except Exception as e:
            print(f"[错误] 第 {i + 1} 次请求 {url} 失败: {e}")
        if i < tries - 1:
            time.sleep(3)
    return None


def fetch_items():
    d = get_json(HOT_BAND_URL, tries=1)
    items = ((d or {}).get("data") or {}).get("band_list") or []
    if items:
        return items, "hot_band"
    d = get_json(HOT_SEARCH_URL, tries=3)
    items = ((d or {}).get("data") or {}).get("realtime") or []
    return items, "hotSearch"


def is_ad(item):
    label = item.get("icon_desc") or item.get("label_name") or ""
    return bool(item.get("is_ad")) or label == "商"


def get_rank(item, index):
    """realpos 是页面上实际显示的位置；没有就退回列表顺序"""
    pos = to_int(item.get("realpos"))
    if pos > 0:
        return pos
    return index + 1


def build_search_url(word):
    clean = word.strip("#")
    return SEARCH_URL_TEMPLATE.format(quote(clean))


def hm(ts):
    """'2026-12-18 13:40:05' -> '13:40'"""
    return ts[11:16] if len(ts) >= 16 else (ts or "-")


def write_txt_report(txt_path, state, ts):
    """按当天最高热度降序；热度相同时按最高排名"""
    sorted_items = sorted(
        state.items(),
        key=lambda x: (-(x[1].get("peak_heat") or 0), x[1].get("best_rank") or 999),
    )
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(f"# 微博热搜 {today_str()}\n")
        f.write(f"# 共 {len(sorted_items)} 条  最后更新: {ts}\n")
        f.write("# 按当天最高热度从高到低排序（不是微博实时榜位）\n")
        f.write("=" * 70 + "\n\n")
        for rank, (title, info) in enumerate(sorted_items, 1):
            label = info.get("label") or "-"
            peak = info.get("peak_heat") or 0
            best = info.get("best_rank")
            best_str = f"第{best}" if best else "-"
            category = info.get("category") or "-"
            f.write(f"{rank:>4}. [{label}] {title}\n")
            f.write(f"      最高热度: {peak}   最高排名: {best_str}   分类: {category}\n")
            f.write(f"      在榜: {hm(info.get('first_seen', ''))} - {hm(info.get('last_seen', ''))}"
                    f"（抓到 {info.get('seen_count', 1)} 次）\n")
            f.write(f"      {info.get('url', '')}\n\n")


def run_once():
    json_path = get_json_file()
    txt_path = get_txt_file()
    state = load_state(json_path)
    items, source = fetch_items()

    if not items:
        print("[警告] 本次未抓取到任何数据,跳过")
        return

    # 调试信息：在 Actions 日志里能看到微博实际返回了哪些字段
    print(f"[调试] 数据来源: {source}，共 {len(items)} 条")
    print(f"[调试] 第一条的字段: {sorted(items[0].keys())}")

    ts = now_bj().strftime("%Y-%m-%d %H:%M:%S")
    new_count = updated_count = ad_count = with_cat = 0

    for index, item in enumerate(items):
        title = (item.get("word") or "").strip()
        if not title:
            continue
        if is_ad(item):
            ad_count += 1
            continue

        label = item.get("icon_desc") or item.get("label_name") or "-"
        heat = to_int(item.get("num"))
        category = norm_category(
            item.get("category") or item.get("subject_label") or item.get("flag_desc")
        )
        if category:
            with_cat += 1
        rank = get_rank(item, index)

        if title in state:
            entry = state[title]
            changed = False
            if entry.get("label") != label and label != "-":
                entry["label"] = label
                changed = True
            if entry.get("heat") != heat:
                entry["heat"] = heat
                changed = True
            if heat > (entry.get("peak_heat") or 0):
                entry["peak_heat"] = heat
                changed = True
            if entry.get("best_rank") is None or rank < entry["best_rank"]:
                entry["best_rank"] = rank
                changed = True
            if category and entry.get("category") != category:
                entry["category"] = category
                changed = True
            entry["last_seen"] = ts
            entry["seen_count"] = entry.get("seen_count", 1) + 1
            if changed:
                entry["last_update"] = ts
                updated_count += 1
        else:
            state[title] = {
                "first_seen": ts,
                "last_seen": ts,
                "last_update": ts,
                "label": label,
                "heat": heat,
                "peak_heat": heat,
                "best_rank": rank,
                "category": category,
                "seen_count": 1,
                "url": build_search_url(title),
            }
            new_count += 1

    save_state(json_path, state)
    write_txt_report(txt_path, state, ts)

    print(f"[{ts}] 新增 {new_count} 条,更新 {updated_count} 条,累计 {len(state)} 条"
          f"（跳过广告 {ad_count} 条，本次带分类的 {with_cat} 条）")


if __name__ == "__main__":
    run_once()
