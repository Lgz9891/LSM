import os
os.environ["PYTHONUTF8"] = "1"

import requests
import gzip
import copy
from io import BytesIO
from lxml import etree
import re

def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u2011]')
    return illegal_re.sub('', raw_text)

re_time14 = re.compile(r"\d{14}")

# =========配置=========
REGIONS = ["HK","TW","SG","MY","JP"]
EXTERN_JP_GZ_URL = "https://svenouu.github.io/jp-epg/epg-merged.xml.gz"
OUTPUT_XML = "epg.xml"
OUTPUT_GZ = "epg.xml.gz"
# ======================

tv_root = etree.Element("tv", attrib={
    "generator-info-name": "ku9epg merge",
    "source-info-name": "epg.pw HK/TW/SG/MY/JP + svenouu jp-epg"
})
headers = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}

channel_list = []
programme_list = []

# 处理 epg.pw 各个地区
for r in REGIONS:
    url = f"https://epg.pw/xmltv/epg_{r}.xml.gz"
    try:
        print(f"拉取 epg.pw -> {r}")
        resp = requests.get(url, headers=headers, timeout=60)
        resp.raise_for_status()
        raw_gz = gzip.decompress(resp.content)
        raw_str = raw_gz.decode("utf-8", errors="replace")
        clean_str = clean_xml_illegal_chars(raw_str)
        xml = etree.fromstring(clean_str.encode("utf-8"))

        for ch in xml.xpath("./channel"):
            ch = copy.deepcopy(ch)
            channel_list.append(ch)

        for prog in xml.xpath("./programme"):
            prog = copy.deepcopy(prog)
            s = prog.get("start")
            e = prog.get("stop")
            if r in ["HK","TW","SG","MY"]:
                m_s = re_time14.search(s) if s else None
                m_e = re_time14.search(e) if e else None
                if m_s:
                    prog.set("start", m_s.group() + " +0800")
                if m_e:
                    prog.set("stop", m_e.group() + " +0800")
            else:
                m_s = re_time14.search(s) if s else None
                m_e = re_time14.search(e) if e else None
                if m_s:
                    prog.set("start", m_s.group() + " +0900")
                if m_e:
                    prog.set("stop", m_e.group() + " +0900")
            programme_list.append(prog)
        print(f"✅ epg.pw {r} 完成")
    except Exception as err:
        print(f"❌ epg.pw {r} 失败：{err}")

# 处理 svenouu 外部日本EPG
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
        channel_list.append(ch)

    for prog in xml.xpath("./programme"):
        prog = copy.deepcopy(prog)
        s = prog.get("start")
        e = prog.get("stop")
        if s:
            m_s = re_time14.search(s)
            if m_s:
                prog.set("start", m_s.group() + " +0900")
        if e:
            m_e = re_time14.search(e)
            if m_e:
                prog.set("stop", m_e.group() + " +0900")
        programme_list.append(prog)
    print("✅ 外部日本EPG合并完成（日本当地时间+0900）")
except Exception as err:
    print(f"⚠️外部日本源拉取失败：{err}")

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
with open(OUTPUT_GZ, "wb") as f:
    f.write(gzip.compress(xml_data))

# 新增：生成压缩包之后删除裸xml，避免超大文件提交失败
if os.path.exists(OUTPUT_XML):
    os.remove(OUTPUT_XML)

print(f"\n🎉全部完成 -> 只保留 {OUTPUT_GZ}")