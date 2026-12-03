import requests
import gzip
from lxml import etree

# =========在这里勾选你想要的地区，删掉不需要的=========
REGIONS = [
    "HK",   # 中国香港
    "TW",   # 中国台湾地区
    "JP",   # 日本
    # "KR", # 韩国，需要就取消注释
    # "CN", # 内地
]
OUTPUT = "epg.xml"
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
        # gzip解压
        raw = gzip.decompress(rq.content)
        xml = etree.fromstring(raw)
        # 合并频道
        for ch in xml.xpath("./channel"):
            tv_root.append(ch)
        # 合并节目
        for prog in xml.xpath("./programme"):
            tv_root.append(prog)
        print(f"✅ {r} 地区拉取完成")
    except Exception as e:
        print(f"❌ 地区 {r} 失败：{e}")

tree = etree.ElementTree(tv_root)
tree.write(OUTPUT, encoding="utf-8", xml_declaration=True)
print("✅ 全部合并完成 -> " + OUTPUT)