"""Japan plot inventory and MLIT N03-20250101 municipality checks."""
import hashlib
import json
import os
from pathlib import Path
import zipfile

from shapely.geometry import shape
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("A13_DIR", "/tmp/a13"))
DECKS = {"japan", "rankoshi", "furano", "north44", "multiparcel"}

# Municipalities listed in the prefecture's FY2021 森林資源コード表.
# Page 1 lists 南富良野町, but omits 富良野市, 中富良野町, 上富良野町
# and 留寿都村. Exclude 渡島 and leave parenthesized entries unverified.
# An unlisted municipality or a buffer spanning districts remains unknown.
DISTRICTS = {
    "1991200": "寿都町 黒松内町 蘭越町 ニセコ町 真狩村 喜茂別町 京極町 倶知安町 豊浦町",
    "1991300": "安平町 厚真町 むかわ町 夕張市 由仁町",
    "1991600": "江別市 当別町 岩見沢市 三笠市 美唄市 奈井江町 新十津川町 月形町 浦臼町 赤平市 滝川市 芦別市 歌志内市 上砂川町 深川市 雨竜町",
    "1991800": "増毛町 留萌市 小平町 苫前町 初山別村",
    "1991900": "旭川市 東川町 当麻町 愛別町 上川町 南富良野町",
    "1992100": "士別市 名寄市 美深町 音威子府村 中川町",
}


def inventory(plots):
    winners = {p["id"]: p["region"] for p in json.loads(
        (ROOT/"data/snowrecon_winners.json").read_bytes())["plots"] if p["country"] == "Japan"}
    # Four original cards still have source outlines only. Published unions take precedence.
    outlines = {f["properties"]["id"]: f["geometry"] for f in json.loads(
        (ROOT/"data/snowrecon_outlines.geojson").read_bytes())["features"]
        if f["properties"]["id"] in winners}
    outlines.update({f["properties"]["id"]: f["geometry"] for f in plots["features"]
                     if f["properties"]["deck"] in DECKS})
    return {pid: (geometry, winners.get(pid) == "Iwate") for pid, geometry in outlines.items()}


def japan_lots():
    plots = json.loads((ROOT/"docs/snowrecon_plots.geojson").read_bytes())
    return {pid: (shape(g).buffer(0), iwate) for pid, (g, iwate) in inventory(plots).items()}


def municipalities(lots):
    with zipfile.ZipFile(CACHE/"n03.zip") as archive:
        features = json.loads(archive.read("N03-20250101_01.geojson"))["features"]
    tree = STRtree([shape(f["geometry"]) for f in features])
    codes = {town: code for code, towns in DISTRICTS.items() for town in towns.split()}
    result = {}
    for pid, (lot, iwate) in lots.items():
        if iwate:
            continue
        matches = tree.query(lot, predicate="intersects")
        if not len(matches):
            raise ValueError(f"{pid} outside Hokkaido")
        for i in matches:
            p = features[i]["properties"]
            if p["N03_002"].startswith(("渡島", "檜山")) or p["N03_004"] == "岩内町":
                raise ValueError(f"{pid} in excluded municipality")
        nearby = tree.query(lot.buffer(.007), predicate="intersects")
        districts = {codes.get(features[i]["properties"]["N03_004"]) for i in nearby}
        if len(districts) == 1:
            result[pid] = districts.pop()
    return result


def fingerprint(records):
    return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()
