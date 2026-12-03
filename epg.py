import requests
import gzip
from io import BytesIO
from lxml import etree
import re

def clean_xml_illegal_chars(raw_text):
    # 清除XML1.0规范不允许的控制字符，解决HK源报错
    illegal_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
    return illegal_re.sub('', raw_text)

# =========在这里勾选你想要的地区，删掉不需要的=========
REGIONS = [
    "HK",   # 中国香港
    "TW",   # 中国台湾地区
    "JP",   # 日本
    # "KR", # 韩国，需要就取消注释
    # "CN", # 内地
]
OUTPUT = "epg.xml.gz"
# ====================================================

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
        # 解码 + 清洗非法控制字符
        raw_str = raw_gz.decode("utf-8", errors="replace")
        clean_str = clean_xml_illegal_chars(raw_str)
        clean_bytes = clean_str.encode("utf-8")
        xml = etree.fromstring(clean_bytes)
        # 合并频道
        for ch in xml.xpath("./channel"):
            tv_root.append(ch)
        # 合并节目
        for prog in xml.xpath("./programme"):
            tv_root.append(prog)
        print(f"✅ {r} 地区拉取完成")
    except Exception as e:
        print(f"❌ 地区 {r} 失败：{e}")

# 写入压缩gz
tree = etree.ElementTree(tv_root)
buf = BytesIO()
tree.write(buf, encoding="utf-8", xml_declaration=True)
buf.seek(0)

with gzip.open(OUTPUT, "wb") as f:
    f.write(buf.read())

print("✅ 全部合并压缩完成 -> " + OUTPUT)
