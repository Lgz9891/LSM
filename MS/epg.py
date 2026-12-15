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


def convert_any_tz_to_bj(time_str):
    """JPE专用：解析带时区的xmltv时间，转为北京时间14位字符串，失败返回None"""
    if not time_str:
        return None
    m = re.match(r"(\d{14})\s*([+-]\d{4})", time_str)
    if not m:
        return None
    try:
        dt = datetime.strptime(m.group(1)+m.group(2), "%Y%m%d%H%M%S%z")
        bj_dt = dt.astimezone(timezone(timedelta(hours=8)))
        return bj_dt.strftime("%Y%m%d%H%M%S")
    except Exception:
        return None


def parse_epg_time(s):
    """仅用于过滤时间，不要拿返回的dt做输出！！只判断大于昨天"""
    if not s:
        return None
    m = re.match(r"(\d{14})", s)
    if not m:
        return None
    dt_str = m.group(1)
    return datetime.strptime(dt_str, "%Y%m%d%H%M%S").replace(tzinfo=timezone(timedelta(hours=8)))


REGIONS = ["CN", "HK", "TW", "JP", "MY", "VN", "US", "SG"]
EXTERN_JP_GZ_URL = "https://svenouu.github.io/jp-epg/epg-merged.xml.gz"
OUTPUT_GZ = "epg.xml.gz"

# ========== 加载频道映射 ==========
try:
    with open("channel_map.json", "r", encoding="utf-8") as f:
        ID_MAP = json.load(f)
    # 加在这里
    ID_MAP = {k: v for k, v in ID_MAP.items() if not k.startswith("===")}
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


def process_xml_data(xml, source_tag, fix_tz=False, real_convert_tz=False):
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

        start_raw = prog.get("start")
        stop_raw = prog.get("stop")

        st = parse_epg_time(start_raw)
        et = parse_epg_time(stop_raw)

        # 1. epg.pw模式：只截取14位拼接+0800（不做真实时区运算）
        if fix_tz:
            m_s = re.match(r"(\d{14})", start_raw)
            m_e = re.match(r"(\d{14})", stop_raw)
            if m_s:
                prog.set("start", f"{m_s.group(1)} +0800")
            if m_e:
                prog.set("stop", f"{m_e.group(1)} +0800")

        # 2. JPE模式：真实解析原始时区转北京时间+0800
        if real_convert_tz:
            bj_start = convert_any_tz_to_bj(start_raw)
            bj_stop = convert_any_tz_to_bj(stop_raw)
            if bj_start:
                prog.set("start", f"{bj_start} +0800")
            if bj_stop:
                prog.set("stop", f"{bj_stop} +0800")

        keep = False
        if et is not None:
            if et > yesterday_start_bj:
                keep = True
        elif st is not None:
            if st > yesterday_start_bj:
                keep = True
        if keep:
            programme_list.append(prog)


# ========== epg.pw 全部地区 fix_tz=True ==========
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

# ========== 外部日本源 JPE：开启真实时区转换 real_convert_tz=True ==========
try:
    print(f"\n拉取外部源：{EXTERN_JP_GZ_URL}")
    resp = requests.get(EXTERN_JP_GZ_URL, headers=headers, timeout=90)
    resp.raise_for_status()
    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))
    process_xml_data(xml, "JPE", real_convert_tz=True)
    print("✅ 外部日本 EPG 完成")
except Exception as err:
    print(f"⚠️ 外部日本源拉取失败：{err}")

# ========== HB / KK / TJ / SH / BJ 全部默认参数，不做任何时区修改 ==========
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

try:
    url_sde = "https://github.com/sggc/SD-EPG/raw/main/EPG/sggc-desc.xml.gz"
    print(f"\n拉取外部源：{url_sde}")
    resp = requests.get(url_sde, headers=headers, timeout=90)
    resp.raise_for_status()
    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))
    process_xml_data(xml, "SDE")
    print("✅ SDE 完成")
except Exception as err:
    print(f"⚠️ SDE 源拉取失败：{err}")

try:
    url_pl = "https://github.com/litiande03/epg/raw/refs/heads/master/pl.xml.gz"
    print(f"\n拉取外部源：{url_pl}")
    resp = requests.get(url_pl, headers=headers, timeout=90)
    resp.raise_for_status()
    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))
    process_xml_data(xml, "PL")
    print("✅ PL 完成")
except Exception as err:
    print(f"⚠️ PL 源拉取失败：{err}")

try:
    url_lz = "http://epg.51zmt.top:8000/e2.xml.gz"
    print(f"\n拉取外部源：{url_lz}")
    resp = requests.get(url_lz, headers=headers, timeout=90)
    resp.raise_for_status()
    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))
    process_xml_data(xml, "LZ")
    print("✅ LZ 完成")
except Exception as err:
    print(f"⚠️ LZ 源拉取失败：{err}")    
    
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