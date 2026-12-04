import os
os.environ["PYTHONUTF8"] = "1"

import gzip
import copy
import re
from io import BytesIO

import requests
from lxml import etree


def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u2011]')
    return illegal_re.sub('', raw_text)


def remove_icons(element):
    for icon in element.xpath(".//icon"):
        icon.getparent().remove(icon)


re_time14 = re.compile(r"\d{14}")

REGIONS = ["HK", "TW", "JP"]
EXTERN_JP_GZ_URL = "https://svenouu.github.io/jp-epg/epg-merged.xml.gz"
OUTPUT_GZ = "epg.xml.gz"

tv_root = etree.Element("tv", attrib={
    "generator-info-name": "ku9epg merge",
    "source-info-name": "epg.pw HK/TW/JP + svenouu jp-epg"
})
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36"
}

channel_list = []
programme_list = []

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

        for ch in xml.xpath("./channel"):
            ch = copy.deepcopy(ch)
            remove_icons(ch)
            channel_list.append(ch)

        for prog in xml.xpath("./programme"):
            prog = copy.deepcopy(prog)
            remove_icons(prog)
            start = prog.get("start")
            stop = prog.get("stop")
            match_start = re_time14.search(start) if start else None
            match_stop = re_time14.search(stop) if stop else None
            if match_start:
                prog.set("start", match_start.group() + " +0800")
            if match_stop:
                prog.set("stop", match_stop.group() + " +0800")
            programme_list.append(prog)

        print(f"✅ epg.pw {region} 完成")
    except Exception as err:
        print(f"❌ epg.pw {region} 失败：{err}")

try:
    print(f"\n拉取外部源：{EXTERN_JP_GZ_URL}")
    resp = requests.get(EXTERN_JP_GZ_URL, headers=headers, timeout=90)
    resp.raise_for_status()
    raw_gz = gzip.decompress(resp.content)
    raw_str = raw_gz.decode("utf-8", errors="replace")
    clean_str = clean_xml_illegal_chars(raw_str)
    xml = etree.fromstring(clean_str.encode("utf-8"))

    for ch in xml.xpath("./channel"):
        ch = copy.deepcopy(ch)
        remove_icons(ch)
        channel_list.append(ch)

    for prog in xml.xpath("./programme"):
        prog = copy.deepcopy(prog)
        remove_icons(prog)
        start = prog.get("start")
        stop = prog.get("stop")
        match_start = re_time14.search(start) if start else None
        match_stop = re_time14.search(stop) if stop else None
        if match_start:
            prog.set("start", match_start.group() + " +0800")
        if match_stop:
            prog.set("stop", match_stop.group() + " +0800")
        programme_list.append(prog)

    print("✅ 外部日本EPG完成")
except Exception as err:
    print(f"⚠️ 外部日本源拉取失败：{err}")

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

print(f"\n🎉全部完成 -> 只保留 {OUTPUT_GZ}")
