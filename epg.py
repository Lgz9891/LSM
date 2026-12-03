import requests
import gzip
from io import BytesIO
from lxml import etree
import re
from datetime import datetime, timedelta, timezone
from dateutil.parser import parse

def clean_xml_illegal_chars(raw_text):
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
    return illegal_re.sub('', raw_text)

def to_cst_time(time_str):
    dt = parse(time_str)
    cst_tz = timezone(timedelta(hours=8))
    cst = dt.astimezone(cst_tz)
    return cst.strftime("%Y%m%d%H%M%S +0800")

# =========配置区域=========
REGIONS = [
    "HK",
    "TW",
    "JP",
]
OUTPUT_XML = "epg.xml"
OUTPUT_GZ = "epg.xml.gz"
# =========================

tv_root = etree.Element("tv", attrib={
    "generator-info-name": "epg.pw",
    "source-info-name": "epg.pw"
})
headers = {"User-Agent":"Mozilla/5.0"}

for r in REGIONS:
    url = f"https://epg.pw/xmltv/epg_{r}.xml.gz"
    try:
        print(f"正在拉取地区：{r}")
        rq = requests.get(url, headers=headers, timeout=60)
        rq.raise_for_status()
        raw_gz = gzip.decompress(rq.content)
        raw_str = raw_gz.decode("utf-8", errors="replace")
        clean_str = clean_xml_illegal_chars(raw_str)
        clean_bytes = clean_str.encode("utf-8")
        xml = etree.fromstring(clean_bytes)

        for ch in xml.xpath("./channel"):
            tv_root.append(ch)
        for prog in xml.xpath("./programme"):
            s = prog.get("start")
            e = prog.get("stop")
            if s:
                prog.set("start", to_cst_time(s))
            if e:
                prog.set("stop", to_cst_time(e))
            tv_root.append(prog)

        print(f"✅ {r} 地区拉取+时区转换完成")
    except Exception as e:
        print(f"❌ 地区 {r} 失败：{e}")

tree = etree.ElementTree(tv_root)
buf = BytesIO()
tree.write(buf, encoding="utf-8", xml_declaration=True)
buf.seek(0)
xml_data = buf.read()

# 输出明文 xml
with open(OUTPUT_XML, "wb") as f:
    f.write(xml_data)

# 输出 gz 压缩包
with gzip.open(OUTPUT_GZ, "wb") as f:
    f.write(xml_data)

print(f"✅ 完成：{OUTPUT_XML} 、 {OUTPUT_GZ}")