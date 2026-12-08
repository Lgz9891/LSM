import os
os.environ["PYTHONUTF8"] = "1"
import gzip
import copy
import re
import json
from io import BytesIO
import requests
from lxml import etree
from datetime import datetime, timezone, timedelta

def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u2011]')
    return illegal_re.sub('', raw_text)

def remove_icons(element):
    for icon in element.xpath(".//icon"):
        icon.getparent().remove(icon)

def parse_epg_time(s):
    m = re.match(r"(\d{14})", s)
    if not m:
        return None
    dt_str = m.group(1)
    return datetime.strptime(dt_str, "%Y%m%d%H%M%S").replace(tzinfo=timezone(timedelta(hours=8)))

def format_epg_dt(dt):
    """仅epg.pw使用，输出带 +0800 的xmltv时间字符串"""
    return dt.strftime("%Y%m%d%H%M%S") + " +0800"

REGIONS = ["CN", "HK", "TW", "JP", "MY", "VN", "US", "SG"]
EXTERN_JP_GZ_URL = "https://svenouu.github.io/jp-epg/epg-merged.xml.gz"
OUTPUT_GZ = "epg.xml.gz"

# ========== 加载频道映射 ==========
try:
    with open("channel_map.json", "r", encoding="utf-8") as f:
        ID_MAP = json.load(f)
    print(f"✅ 成功加载频道映射，一共 {len(ID_MAP)} 个频道")
except Exception as e:
    print(f"❌ channel_map.json 读取失败：{e}")
    exit(1)

# ========== 加载 ban_list.json ==========
try:
    with open("ban_list.json", "r", encoding="utf-8") as f:
        BAN_LIST = json.load(f)
    print("✅ 成功加载 ban_list.json")
except Exception as e:
    print(f"⚠️ ban_list.json 读取失败，不执行屏蔽：{e}")
    BAN_LIST = {}

tv_root = etree.Element("tv")

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36"
}

now_bj = datetime.now(timezone(timedelta(hours=8)))
yesterday_start_bj = (now_bj - timedelta(days=1)).replace(
    hour=0, minute=0, second=0, microsecond=0
)

channel_list = []
programme_list = []


def apply_ban(xml, source_tag):
    """按源标记屏蔽对应原始ID的节目，所有源统一生效"""
    ban_ids = BAN_LIST.get(source_tag, [])
    if not isinstance(ban_ids, list) or not ban_ids:
        return

    bad_progs = []
    for p in xml.xpath("./programme"):
        cid = p.get("channel")
        if cid in ban_ids:
            bad_progs.append(p)

    for bad_p in bad_progs:
        bad_p.getparent().remove(bad_p)

    print(f"ℹ️ {source_tag} 已屏蔽原始ID：{ban_ids}")


def process_xml_data(xml, source_tag, fix_tz=False):
    """
    fix_tz=True：仅epg.pw源，重写start/stop加上 +0800
    """
    apply_ban(xml, source_tag)

    # channel
    for ch in xml.xpath("./channel"):
        ch = copy.deepcopy(ch)
        remove_icons(ch)
        old_id = ch.get("id")
        compound_key = f"{source_tag}|{old_id}"

        if compound_key in ID_MAP:
            final_id = ID_MAP[compound_key]
        elif old_id in ID_MAP:
            final_id = ID_MAP[old_id]
        else:
            continue

        ch.set("id", final_id)
        channel_list.append(ch)

    # programme
    for prog in xml.xpath("./programme"):
        prog = copy.deepcopy(prog)
        remove_icons(prog)
        old_ch_id = prog.get("channel")
        compound_key = f"{source_tag}|{old_ch_id}"

        if compound_key in ID_MAP:
            final_id = ID_MAP[compound_key]
        elif old_ch_id in ID_MAP:
            final_id = ID_MAP[old_ch_id]
        else:
            continue

        prog.set("channel", final_id)

        start = prog.get("start")
        stop = prog.get("stop")
        st = parse_epg_time(start)
        et = parse_epg_time(stop)

        # 只有epg.pw源才补时区后缀
        if fix_tz:
            if st is not None:
                prog.set("start", format_epg_dt(st))
            if et is not None:
                prog.set("stop", format_epg_dt(et))

        keep = False
        if et is not None:
            if et > yesterday_start_bj:
                keep = True
        elif st is not None:
            if st > yesterday_start_bj:
                keep = True

        if keep:
            programme_list.append(prog)


# ========== epg.pw ==========
for region in REGIONS:
    url = f"https://epg.pw/xmltv/epg_{region}.xml.gz"
    try:
        print(f"拉取 epg.pw -> {region}")
        resp = requests.get(url, headers=headers, timeout=60)
        resp.raise_for_status()

        raw_gz = gzip.decompress(resp.content)
        raw_str = raw_gz.decode("utf-8", errors="replace")
        clean_str = clean_xml_illegal_chars(raw_str)
        xml = etree.fromstring(clean_str.encode("utf-8"))

        process_xml_data(xml, region, fix_tz=True)
        print(f"✅ epg.pw {region} 完成")
    except Exception as err:
        print(f"❌ epg.pw {region} 失败：{err}")


# ========== 外部日本源 JPE ==========
try:
    print(f"\n拉取外部源：{EXTERN_JP_GZ_URL}")
    resp = requests.get(EXTERN_JP_GZ_URL, headers=headers, timeout=90)
    resp.raise_for_status()

    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))

    process_xml_data(xml, "JPE")
    print("✅ 外部日本 EPG 完成")
except Exception as err:
    print(f"⚠️ 外部日本源拉取失败：{err}")


# ========== heiptv HB ==========
try:
    url_hei = "http://epg.mb6.top/heiptv.xml"
    print(f"\n拉取外部源：{url_hei}")
    resp = requests.get(url_hei, headers=headers, timeout=90)
    resp.raise_for_status()

    raw_str = resp.content.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))

    process_xml_data(xml, "HB")
    print("✅ heiptv 完成")
except Exception as err:
    print(f"⚠️ heiptv 源拉取失败：{err}")


# ========== kuke31 KK ==========
try:
    url_kuke = "https://raw.githubusercontent.com/kuke31/xmlgz/main/all.xml.gz"
    print(f"\n拉取外部源：{url_kuke}")
    resp = requests.get(url_kuke, headers=headers, timeout=90)
    resp.raise_for_status()

    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))

    process_xml_data(xml, "KK")
    print("✅ kuke31 完成")
except Exception as err:
    print(f"⚠️ kuke31 源拉取失败：{err}")


# ========== 天津 TJ ==========
try:
    url_tj = "http://www.tjblwhcm.com:8089/xmltv.xml"
    print(f"\n拉取外部源：{url_tj}")
    resp = requests.get(url_tj, headers=headers, timeout=90)
    resp.raise_for_status()

    raw_str = resp.content.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))

    process_xml_data(xml, "TJ")
    print("✅ 天津完成")
except Exception as err:
    print(f"⚠️ 天津源拉取失败：{err}")


# ========== 上海 SH ==========
try:
    url_sh = "https://epg.deny.vip/sh/tel-epg.xml"
    print(f"\n拉取外部源：{url_sh}")
    resp = requests.get(url_sh, headers=headers, timeout=90)
    resp.raise_for_status()

    raw_str = resp.content.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))

    process_xml_data(xml, "SH")
    print("✅ 上海完成")
except Exception as err:
    print(f"⚠️ 上海源拉取失败：{err}")


# ========== 北京 BJ ==========
try:
    url_bj = "https://github.com/zzzz0317/beijing-unicom-iptv-playlist/raw/main/epg.xml.gz"
    print(f"\n拉取外部源：{url_bj}")
    resp = requests.get(url_bj, headers=headers, timeout=90)
    resp.raise_for_status()

    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))

    process_xml_data(xml, "BJ")
    print("✅ 北京完成")
except Exception as err:
    print(f"⚠️ 北京源拉取失败：{err}")


for ch in channel_list:
    tv_root.append(ch)

for prog in programme_list:
    tv_root.append(prog)

tree = etree.ElementTree(tv_root)
buf = BytesIO()
tree.write(buf, encoding="utf-8", xml_declaration=True)
buf.seek(0)
xml_data = buf.read()

with open(OUTPUT_GZ, "wb") as f:
    f.write(gzip.compress(xml_data, mtime=0))

print(f"\n🎉全部完成 -> 生成 {OUTPUT_GZ}")
