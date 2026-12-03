import os
os.environ["PYTHONUTF8"] = "1"

import requests
import gzip
from io import BytesIO
from lxml import etree
import re
from datetime import timedelta, timezone, datetime
from dateutil.parser import parse

def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u2011]')
    return illegal_re.sub('', raw_text)

def has_timezone_suffix(s):
    return re.search(r'[+-]\d{4}$', s.strip()) is not None

# svenouu 源：自带时区标记，转 +0800
def to_cst_time(time_str):
    dt = parse(time_str)
    cst_tz = timezone(timedelta(hours=8))
    cst = dt.astimezone(cst_tz)
    return cst.strftime("%Y%m%d%H%M%S +0800")

# epg.pw JP 裸时间 YYYYMMDDHHMMSS，UTC+9
def jp_naive_epgpw_to_cst(time_str):
    jp_tz = timezone(timedelta(hours=9))
    dt = datetime.strptime(time_str, "%Y%m%d%H%M%S").replace(tzinfo=jp_tz)
    cst = dt.astimezone(timezone(timedelta(hours=8)))
    return cst.strftime("%Y%m%d%H%M%S +0800")

# =========配置=========
REGIONS = ["HK","TW","JP"]
EXTERN_JP_GZ_URL = "https://svenouu.github.io/jp-epg/epg-merged.xml.gz"
OUTPUT_XML = "epg.xml"
OUTPUT_GZ = "epg.xml.gz"
# ======================

tv_root = etree.Element("tv", attrib={
    "generator-info-name": "ku9epg merge",
    "source-info-name": "epg.pw HK/TW/JP + svenouu jp-epg"
})
headers = {"User-Agent":"Mozilla/5.0"}

channel_list = []
programme_list = []

# ① epg.pw
for r in REGIONS:
    url = f"https://epg.pw/xmltv/epg_{r}.xml.gz"
    try:
        print(f"拉取 epg.pw -> {r}")
        rq = requests.get(url, headers=headers, timeout=60)
        rq.raise_for_status()
        raw_gz = gzip.decompress(rq.content)
        raw_str = raw_gz.decode("utf-8", errors="replace")
        clean_str = clean_xml_illegal_chars(raw_str)
        clean_bytes = clean_str.encode("utf-8")
        xml = etree.fromstring(clean_bytes)

        for ch in xml.xpath("./channel"):
            channel_list.append(ch)

        for prog in xml.xpath("./programme"):
            s = prog.get("start")
            e = prog.get("stop")
            if r in ["HK","TW"]:
                if s:
                    if not has_timezone_suffix(s):
                        s = s + " +0800"
                    prog.set("start", s)
                if e:
                    if not has_timezone_suffix(e):
                        e = e + " +0800"
                    prog.set("stop", e)
            else:
                if s:
                    prog.set("start", jp_naive_epgpw_to_cst(s))
                if e:
                    prog.set("stop", jp_naive_epgpw_to_cst(e))
            programme_list.append(prog)
        print(f"✅ epg.pw {r} 完成")
    except Exception as e:
        print(f"❌ epg.pw {r} 失败：{e}")

# ② 外部日本源，全部收下
try:
    print(f"\n拉取外部源：{EXTERN_JP_GZ_URL}")
    rq_ext = requests.get(EXTERN_JP_GZ_URL, headers=headers, timeout=90)
    rq_ext.raise_for_status()
    ext_decmp = gzip.decompress(rq_ext.content)
    ext_str = ext_decmp.decode("utf-8", errors="replace")
    ext_clean = clean_xml_illegal_chars(ext_str)
    ext_xml = etree.fromstring(ext_clean.encode("utf-8"))

    for ch in ext_xml.xpath("./channel"):
        channel_list.append(ch)

    for prog in ext_xml.xpath("./programme"):
        s = prog.get("start")
        e = prog.get("stop")
        if s:
            prog.set("start", to_cst_time(s))
        if e:
            prog.set("stop", to_cst_time(e))
        programme_list.append(prog)
    print("✅ 外部日本EPG合并完成")
except Exception as e:
    print(f"⚠️外部日本源拉取失败，继续运行：{e}")

# 标准顺序：全部 channel 在前，programme 在后
for ch in channel_list:
    tv_root.append(ch)
for p in programme_list:
    tv_root.append(p)

tree = etree.ElementTree(tv_root)
buf = BytesIO()
tree.write(buf, encoding="utf-8", xml_declaration=True)
buf.seek(0)
xml_data = buf.read()

with open(OUTPUT_XML, "wb") as f:
    f.write(xml_data)

with gzip.open(OUTPUT_GZ, "wb") as f:
    f.write(xml_data)

print(f"\n🎉全部完成 -> {OUTPUT_XML} / {OUTPUT_GZ}")