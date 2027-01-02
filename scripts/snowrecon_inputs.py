"""Committed inputs of each SnowRecon product. Never record local cache paths."""
import hashlib
import json
from pathlib import Path
from types import MappingProxyType
import re

ROOT = Path(__file__).resolve().parents[1]
PLOTS = "docs/snowrecon_plots.geojson"
WINNERS = "data/snowrecon_winners.json"
OUTLINES = "data/snowrecon_outlines.geojson"
ROUTES = "docs/snowrecon_routes.json"
CONTEXT = "data/snowrecon_context.json"
DOYU_POLYGONS = "data/snowrecon_doyu_polygons.geojson"
DOYU_TABLE = "data/snowrecon_doyu_municipalities.json"
FOREST = "data/snowrecon_forest.json"
PERMITS = "data/snowrecon_permits.json"
TERRAIN = "data/snowrecon_terrain.json"
MESH = "data/snowrecon_mesh.json"
LANDUSE = "data/snowrecon_landuse.json"
# Pin the complete external source manifest (version and SHA-256 for every file).
LANDUSE_SOURCES = "821724e1fe4a8e3d0c064ad9a9754cddc24b1bd63a66d7e4ca70ab6d17a30527"
LOCAL = "data/snowrecon_local.json"
AUDIT = "data/snowrecon_floor_check.json"
V2_FIELDS = ("verdict_v2", "ski_base_m", "snowline_m_v1", "snowline_m_v2",
             "vert_above_snowline_m_v1", "vert_above_snowline_m_v2")
PUBLIC = "data/snowrecon_publicland.json"

OUTSIDE_BASIS = "outside-a13-forest"
OUTSIDE_SOURCE = "A13-15 L07/08/09 + 30 m"
NORTHERN = "幌加内町 枝幸町 浜頓別町 和寒町 剣淵町 羽幌町 遠別町 天塩町 中頓別町 猿払村 豊富町 幌延町 稚内市".split()
NORTH_EXTENSION = set(NORTHERN) - {"幌加内町", "枝幸町", "浜頓別町"}
GRID = "docs/snowrecon_opportunity.json"
TARGETS = "data/snowrecon_scan_targets.json"
VIEW_MANIFEST = "docs/shards/manifest.json"
POLICY = "scripts/snowrecon_policy.json"
GRID_INPUTS = (VIEW_MANIFEST, POLICY, "docs/snowrecon_snowline.json", AUDIT,
               "data/snowrecon_snowline.json", MESH, TERRAIN, ROUTES, DOYU_TABLE,
               "data/snowrecon_decks.json", WINNERS, "docs/snowrecon_v2.json", LANDUSE,
               FOREST, "docs/snowrecon_terrain.json", "data/snowrecon_resort_belt.json")

# Ordered upstream first. Terrain and route summaries cover their overlay shards.
RDCL = "data/snowrecon_gsi_rdcl_manifest.json"
BATCH = "data/snowrecon_batch.json"
HANDOFF_AUDIT = "data/snowrecon_handoff_audit.json"
WATCH = "data/snowrecon_doyu_watch.json"
PARK = "Niseko-Shakotan-Otaru Kaigan Quasi-National Park, ordinary zone (A10 11)"
RETURN_MAP_REV = "69c12efb2992f3983d529b0c8f7362c6a1df31e7"
TOYA_PARK = "Shikotsu-Toya National Park, ordinary zone (A10 11)"
MAP_REV = "4d8c7a3b231f89a379d999d1d3718665329ccc75"


def watch_fields(root=ROOT):
    if __package__:
        from .snowrecon_doyu_watch import HOST
    else:
        from snowrecon_doyu_watch import HOST
    watch = json.loads((root / WATCH).read_bytes())
    return dict(doyu_host=HOST, doyu_checked_at=watch["checked_at"])

COMPONENTS = "data/snowrecon_components.json"
SEEDS = "scripts/snowrecon_component_seeds.json"
RESTATION = "docs/snowrecon_restation.json"
TRIM = "data/snowrecon_trim.json"
BST_LANES = ("base+skithrough", "trim-bst", "doyu-outside")

POLICY_REPORT = "docs/snowrecon_policy_report.json"
PIPELINE = "data/snowrecon_pipeline_r80.json"
MINYURIN = "data/snowrecon_minyurin.json"
MINYURIN_SOURCES = {
    "03": [
        "https://www.geospatial.jp/ckan/dataset/777a39e1-6ceb-4ec6-9916-e42cf01682f4/resource/11905656-885a-4ff2-bedd-9b04f84659d1/download/03shiribeshiepsg2453.zip",
        "c1353102411409f872a98c9134dd826c9c0d4a513100ed658e12c49fa450c6f9"
    ],
    "04": [
        "https://www.geospatial.jp/ckan/dataset/777a39e1-6ceb-4ec6-9916-e42cf01682f4/resource/d7a3ef0b-ab5c-4002-9fd0-aaa7e2b5282e/download/04iburiepsg2454.zip",
        "336bf8d0c35ee1faa2f3a4cbec18734dac652e323b3da5440d67447649c68a62"
    ],
    "08": [
        "https://www.geospatial.jp/ckan/dataset/777a39e1-6ceb-4ec6-9916-e42cf01682f4/resource/025aa5e5-f900-4047-9fbd-6b524e259c8c/download/08kamikawaepsg2454.zip",
        "5a16217caeb9941a7c5ff98763eab54df8e93aa7c5dec5735f0ed32e2a1760be"
    ],
    "stats.xlsx": [
        "https://www.pref.hokkaido.lg.jp/fs/1/2/9/8/0/9/3/9/_/06_00_first_volume.xlsx",
        "88ee33c953c064e414b62b9a1e66acd95f39f7b44937703613b3807710a37f9f"
    ]
}
RETURN_SCALE = "docs/snowrecon_return_scale.json"
HONSHU_GATES = "scripts/snowrecon_honshu_gates.json"
HONSHU_CLOSED = "docs/snowrecon_honshu_closed.json"
HONSHU_ORDER = "docs/snowrecon_honshu_order.json"
HONSHU_LEDGER = "docs/snowrecon_honshu_ledger.json"
HONSHU_DISPOSALS = "docs/snowrecon_honshu_disposals.json"
KOKUYU_2025 = "docs/snowrecon_kokuyu2025.json"
HONSHU_CORRIDORS_B = "docs/snowrecon_honshu_corridors_b.json"
IWATE_P2 = "docs/snowrecon_iwate_p2.json"
HONSHU_PACKET = "docs/snowrecon_honshu_registry_packet.csv"
HONSHU_PAIRS = "docs/snowrecon_honshu_swarm_b.json"
IWATE = "data/snowrecon_iwate_prefforest.json"
IWATE_MAP = "docs/snowrecon_iwate.json"
IWATE_SOURCES = "scripts/snowrecon_iwate_sources.json"
IWATE_BUILD = "iwate_shinrinbo.py --licence --codes --join --validate"
TBAR_DECISION = "docs/snowrecon_tbar_decision.json"
CAPACITY_NEW_SITES = "docs/snowrecon_capacity_new_sites.json"
ASHIBETSU = "docs/snowrecon_ashibetsu_g02_22.json"
ASHIBETSU_PACKET = "data/snowrecon_handoff_ashibetsu.csv"
FRONTIER = "docs/snowrecon_capacity_frontier.json"
CAPACITY_AREAS = "docs/snowrecon_capacity_areas.json"
CAPACITY_SOURCES = "scripts/snowrecon_capacity_sources.json"
HONSHU_RESORTS = "docs/snowrecon_honshu_swarm_a.json"
ROUTE_LAYERS = "docs/snowrecon_route_layers.json"
FURANO_VERIFIED = "docs/snowrecon_furano_verified.json"
FURANO_VERIFIED_PACKET = "data/snowrecon_furano_verified.csv"
FURANO_VERIFIED_LEDGER = "data/snowrecon_furano_verified_ledger.csv"
FURANO_VERIFIED_CARDS = "docs/snowrecon_furano_verified_cards.json"
FURANO_MIDLOT = "docs/snowrecon_furano_midlot.json"
FURANO_MIDLOT_PACKET = "data/snowrecon_furano_midlot_pending_moj.csv"
FURANO_FOLLOWUP = "docs/snowrecon_furano_followup.json"
FURANO_FOLLOWUP_PACKET = "data/snowrecon_furano_followup_pending_moj.csv"
SAPPORO_FEWLOT_OPS = "docs/snowrecon_sapporo_fewlot_ops.json"
SAPPORO_HASHES = ("31195addf730", "80293abce640", "62a28bfeee5a", "109ee69e4b89",
                  "0ddefa6f8e4b", "3817b83ace2b", "05040787d087")
CANDIDATE_OPS_IDS = (
    "R93-1a6410910877",
    "R96-994343341272",
    "R99-d78acbb0226d",
    "R99-13ad02926dfd",
    "R99-8f38fa2177c5",
    "b0777f175b50adacb288eaf9a65b258da7ff0110d450b8c16f484fc0da248710",
    "R93-96bedbc615a1",
)
CANDIDATE_OPS = "docs/snowrecon_candidate_ops.json"
WHOLELOT = "docs/snowrecon_discretion.json"
CURRENT_CARDS = "docs/snowrecon_current_cards.json"
BACKLOG_106 = "docs/snowrecon_backlog_106.json"
BACKLOG_106_PACKET = "data/snowrecon_handoff_backlog_106.csv"
LIFT_GROWTH = "docs/snowrecon_lift_growth.json"
LIFT_GROWTH_PACKET = "data/snowrecon_handoff_lift_growth.csv"
FRINGE = "docs/snowrecon_fringe_g02_22.json"
FRINGE_PACKET = "data/snowrecon_handoff_fringe.csv"
FRINGE_RDCL = "data/snowrecon_gsi_rdcl_manifest_r99.json"
COVERAGE_BOUNDS = "docs/snowrecon_coverage_bounds.json"
COVERAGE_PACKET = "data/snowrecon_handoff_coverage.csv"
FURANO_ROADS = "docs/snowrecon_furano_roads.json"
FURANO_ROADS_PACKET = "data/snowrecon_handoff_furano.csv"
FURANO_ROADS_RDCL = "data/snowrecon_gsi_rdcl_manifest_r97.json"
RESUME = "docs/snowrecon_g02_22_resume.json"
RANKOSHI_FINISH = "docs/snowrecon_rankoshi_finish.json"
FINISH_PACKET = "data/snowrecon_handoff_rankoshi_finish.csv"
RANKOSHI_RESUME = "docs/snowrecon_rankoshi_resume.json"
RANKOSHI_PACKET = "data/snowrecon_handoff_rankoshi.csv"
RANKOSHI_MANIFEST = "data/snowrecon_gsi_rdcl_manifest_r98.json"
NISEKO_SEARCH = "docs/snowrecon_niseko_g02_22.json"
NISEKO_PACKET = "data/snowrecon_handoff_niseko.csv"
RESUME_PACKET = "data/snowrecon_handoff_resume.csv"
CURRENT_SEARCH = "docs/snowrecon_g02_22_search.json"
PREVIEW_SEARCH = "docs/snowrecon_preview_search.json"
G02_22 = "scripts/snowrecon_g02_22.json"
FLOOR_BASES = "scripts/snowrecon_floor_bases.json"
FLOOR_CURRENCY = "docs/snowrecon_floor_currency.json"
DECISIONS = "docs/snowrecon_decisions.json"
DECISION_PROOF = "scripts/snowrecon_decision_proof.json"
PREVIEW_CSV = "data/snowrecon_handoff_preview.csv"
DECISION_OVERLAYS = tuple(f"docs/snowrecon_batch/{pid}.json" for pid in ("HB-021", "HB-025", "HB-026", "HB-029"))
CAPACITY_INPUTS = (GRID, TARGETS, COMPONENTS, PIPELINE, LANDUSE, PERMITS, DOYU_TABLE, AUDIT,
                   DECISION_PROOF, "scripts/snowrecon_moj2026.json", "scripts/snowrecon_batch_stations.json",
                   CAPACITY_SOURCES)
US_GATE_INPUTS = ("scripts/snowrecon_us_gates.py", "scripts/snowrecon_us_gates.json",
                  "scripts/snowrecon_core.py", "scripts/snowrecon_snowline.py",
                  "data/snowrecon_snowline.json", "docs/snowrecon_v2.json")
CACHE_COMPLETE = "docs/snowrecon_cache_complete.json"
CACHE_COMPLETE_PACKET = "data/snowrecon_handoff_cache_complete.csv"
SKITHROUGH_PREVIEW = "docs/snowrecon_skithrough_preview.json"
SKITHROUGH_PREVIEW_PACKET = "data/snowrecon_handoff_skithrough_preview.csv"
CRB = "docs/snowrecon_crb.json"
SNOW_OBS_R141 = "data/snowrecon_r141_observations.json"
B71_R10 = "docs/snowrecon_b71_r10.json"
B71_R10_LEDGER = "docs/snowrecon_b71_r10_ledger.json"
B71_R9 = "docs/snowrecon_b71_r9.json"
B71_R9_LEDGER = "docs/snowrecon_b71_r9_ledger.json"
B71_R8 = "docs/snowrecon_b71_r8.json"
B71_R8_LEDGER = "docs/snowrecon_b71_r8_ledger.json"
B71_R7 = "docs/snowrecon_b71_r7.json"
B71_R7_LEDGER = "docs/snowrecon_b71_r7_ledger.json"
B71_R7_ARCHIVES = "docs/snowrecon_b71_r7_archives.json"
B71_R6 = "docs/snowrecon_b71_r6.json"
B71_R6_CENSUS = "docs/snowrecon_b71_r6_census.json"
HOK_B71_R5 = "docs/snowrecon_hok_b71_r5.json"
HOK_B71_R5_LEDGER = "docs/snowrecon_hok_b71_r5_ledger.json"
HOK_B71_R4_LEDGER = "docs/snowrecon_hok_b71_r4_ledger.json"
HOK_B71_R4 = "docs/snowrecon_hok_b71_r4.json"
HOK_B71_R4_CENSUS = "docs/snowrecon_hok_b71_r4_census.json"
HOK_B71_R3 = "docs/snowrecon_hok_b71_r3.json"
HOK_B71_R3_LEDGER = "docs/snowrecon_hok_b71_r3_ledger.json"
HOK_B71_R2 = "docs/snowrecon_hok_b71_r2.json"
HOK_B71_R2_LEDGER = "docs/snowrecon_hok_b71_r2_ledger.json"
HOK_B71 = "docs/snowrecon_hok_b71.json"
HOK_B71_CENSUS = "docs/snowrecon_hok_b71_census.json"
R146 = "docs/snowrecon_r146.json"
R151_CENSUS = "docs/snowrecon_r151_census.json"
R154_CENSUS = "docs/snowrecon_r154_census.json"
R154 = "docs/snowrecon_r154.json"
R155 = "docs/snowrecon_r155.json"
R161 = "docs/snowrecon_r161.json"
R179 = "docs/snowrecon_r179.json"
R178 = "docs/snowrecon_r178.json"
R177 = "docs/snowrecon_r177.json"
R176 = "docs/snowrecon_r176.json"
R175 = "docs/snowrecon_r175.json"
R174 = "docs/snowrecon_r174.json"
R173 = "docs/snowrecon_r173.json"
R172 = "docs/snowrecon_r172.json"
R171 = "docs/snowrecon_r171.json"
R170 = "docs/snowrecon_r170.json"
R169 = "docs/snowrecon_r169.json"
R168 = "docs/snowrecon_r168.json"
R167 = "docs/snowrecon_r167.json"
R166 = "docs/snowrecon_r166.json"
R165 = "docs/snowrecon_r165.json"
R164 = "docs/snowrecon_r164.json"
R163 = "docs/snowrecon_r163.json"
R162 = "docs/snowrecon_r162.json"
R160 = "docs/snowrecon_r160.json"
R159 = "docs/snowrecon_r159.json"
R158 = "docs/snowrecon_r158.json"
R157 = "docs/snowrecon_r157.json"
R156 = "docs/snowrecon_r156.json"
R153_CENSUS = "docs/snowrecon_r153_census.json"
R153 = "docs/snowrecon_r153.json"
R152 = "docs/snowrecon_r152.json"
R151 = "docs/snowrecon_r151.json"
R150 = "docs/snowrecon_r150.json"
R149 = "docs/snowrecon_r149.json"
R148 = "docs/snowrecon_r148.json"
R147 = "docs/snowrecon_r147.json"
R145_CENSUS = "docs/snowrecon_r145_census.json"
R145 = "docs/snowrecon_r145.json"
R144 = "docs/snowrecon_r144.json"
OTARU_R143 = "docs/snowrecon_otaru_r143.json"
OTARU_R142 = "docs/snowrecon_otaru_r142.json"
SNOW_R141 = "docs/snowrecon_snow_r141.json"
FREE_BASE = "docs/snowrecon_free_base.json"
TBAR_ROAD = "docs/snowrecon_tbar_road.json"
CRB_STATION = "docs/snowrecon_crb_station.json"
CRB_BELT = "docs/snowrecon_crb_belt.json"
RETURN_DEFINITION = "docs/snowrecon_return_definition.json"
P1_WHOLESITE = "docs/snowrecon_p1_wholesite.json"
FOREST_REVIEW = "docs/snowrecon_forest_review.json"
P1_BNB = "docs/snowrecon_p1_bnb.json"
REGISTRY_WORKLIST = "docs/snowrecon_registry_worklist.json"
DAY1 = "docs/snowrecon_day1.json"
FURANO_RUSUTSU_FRINGE = "docs/snowrecon_furano_rusutsu_fringe.json"
NISEKO_COAST = "docs/snowrecon_niseko_coast.json"
SAPPORO_VERIFIED = "docs/snowrecon_sapporo_verified.json"
SAPPORO_VERIFIED_PACKET = "data/snowrecon_sapporo_verified.csv"
SAPPORO_VERIFIED_LEDGER = "data/snowrecon_sapporo_verified_ledger.csv"
SWEETGRASS_NISEKO = "docs/snowrecon_sweetgrass_niseko.json"
HB035_TOMAMU = "docs/snowrecon_hb035_tomamu.json"
HB035_BLOCKS = "data/snowrecon_hb035_tomamu_blocks.csv"
YUBARI_RING_CARDS = "docs/snowrecon_yubari_ring_cards.json"
YUBARI_RING = "docs/snowrecon_yubari_ring.json"
VERIFIED_FRINGE = "docs/snowrecon_verified_fringe.json"
VERIFIED_FRINGE_PACKET = "data/snowrecon_verified_fringe.csv"
VERIFIED_FRINGE_LEDGER = "data/snowrecon_verified_fringe_ledger.csv"
NISEKO_MIDLOT = "docs/snowrecon_niseko_midlot.json"
NISEKO_MIDLOT_PACKET = "data/snowrecon_niseko_midlot.csv"
NISEKO_MIDLOT_PENDING = "data/snowrecon_niseko_midlot_pending_moj.csv"
DISCRETION_SWEEP = "docs/snowrecon_discretion_sweep.json"
RING115 = "docs/snowrecon_fewlot_niseko_ring.json"
RING115_CSV = "data/snowrecon_pending_moj_niseko_ring.csv"
FEWLOT_FURANO = "docs/snowrecon_fewlot_furano.json"
FEWLOT_FURANO_PACKET = "data/snowrecon_pending_moj_furano.csv"
VIEW_CLEAR = "docs/snowrecon_view_clear_dem1a.json"
VIEW_CLEAR_PACKET = "data/snowrecon_handoff_view_clear.csv"
BACKLOG_105 = "docs/snowrecon_backlog_105.json"
BACKLOG_105_PACKET = "data/snowrecon_handoff_backlog_105.csv"
VIEW_FIRST = "docs/snowrecon_view_first.json"
FEWLOT = "docs/snowrecon_fewlot.json"
FEWLOT_PACKET = "data/snowrecon_handoff_fewlot.csv"
VIEW_FIRST_PACKET = "data/snowrecon_handoff_view_first.csv"
# Earlier searches use the frozen Run 95 exclusion set. Feeding their own
# results back to them via the current book would create a dependency cycle.
BOOK95 = "docs/snowrecon_candidate_book.json"
CANDIDATE_BOOK = "docs/snowrecon_candidate_book_v2.json"
CANDIDATE_PACKET = "data/snowrecon_candidate_book.csv"
CANDIDATE_SHEET = "docs/snowrecon_edmund_decisions.md"
LOT_MIN = "docs/snowrecon_lot_min.json"
LOT_POLICY = "scripts/snowrecon_lot_policy.json"
BOOK_SOURCES = (RESUME, WHOLELOT, DECISIONS, FLOOR_CURRENCY, CURRENT_SEARCH, CURRENT_CARDS,
                FRONTIER, ROUTE_LAYERS, CAPACITY_SOURCES, LANDUSE, RDCL, "scripts/snowrecon_moj2026.json")
STORY = "docs/snowrecon_story.json"
STORY_US = (
    "docs/snowrecon_us/owner-blocks/west/id/lidar-north.json",
    "docs/snowrecon_us/owner-blocks/west/or/layouts.json",
    "docs/snowrecon_us/lidar-id-south-nv.json",
    "docs/snowrecon_us/fs-edge/ut.json",
    "docs/snowrecon_us/fs-edge/wy.json",
    "docs/snowrecon_us/fs-edge/mt.json",
    "docs/snowrecon_us/fs-edge/id.json",
    "docs/snowrecon_us/fs-edge/wa-north.json",
)
STORY_FACTS = tuple(f"data/snowrecon_story_facts_{region}.json" for region in ("jp","us"))
PRODUCTS = {
    "docs/snowrecon_search_areas.json": ((
        PLOTS, "data/snowrecon_decks.json", "docs/snowrecon_score_roads.json", MESH, PERMITS, LANDUSE,
        "docs/snowrecon_snowline.json", DOYU_TABLE, "scripts/snowrecon_moj2026.json",
        *(f"scripts/snowrecon_{name}.py" for name in (
            "search_areas", "japan", "forest", "terrain", "snowline", "lidar", "score_roads",
            "parcels_src", "routes", "dem", "core", "permits", "permit_rules", "landuse"))), "search_areas.py /path/to/hokkaido.osm.pbf"),
    STORY: ((*STORY_US, "docs/snowrecon_candidate_book_v2.json", "docs/snowrecon_terrain.json", "scripts/snowrecon_story.py", "scripts/snowrecon_story_sources.json",
             "scripts/snowrecon_story_wind.py","scripts/snowrecon_story_wind.json",
             "docs/snowrecon_us/dd-mt.json","docs/snowrecon_us/sweetgrass/sweetgrass.json",
             "docs/snowrecon_us/lidar-blocks-wywaut.json",
             "scripts/snowrecon_story_snapshot.py", "scripts/snowrecon_story_terrain.py",
             "scripts/snowrecon_story_gazetteer.json", "scripts/snowrecon_access_inventory.cjs",
             "docs/snowrecon_access.json", "docs/snowrecon_decisions.json",
             "docs/snowrecon_us/owner-blocks/layouts.json", HONSHU_ORDER, FOREST, PLOTS,
             "data/snowrecon_decks.json", *(p for p in STORY_FACTS if (ROOT/p).exists())), "story.py"),
    "docs/snowrecon_access.json": ((
        "scripts/snowrecon_access.py", "scripts/snowrecon_access_inventory.cjs",
        "scripts/snowrecon_access_sources.json", "data/snowrecon_outlines.geojson",
        "docs/snowrecon_plots.geojson"), "access.py /path/to/access-sources"),
    "docs/snowrecon_us/r2-shadow/id.json": ((
        "scripts/snowrecon_r2_dossiers_id.py", "scripts/snowrecon_r2_dossier.py",
        "scripts/snowrecon_us_gates.py", "scripts/snowrecon_us_gates.json",
        "docs/snowrecon_us/mtid-gaps/shadow.json", "data/snowrecon_us_snodas_truth.json",
        "docs/snowrecon_us/panhandle/index.json",
        *(f"data/snowrecon_us_r2_dossiers/ID-{n}.json" for n in range(1, 14))),
        "r2_dossiers_id.py"),
    "data/snowrecon_us_wy_snow_evidence.json": ((
        "scripts/snowrecon_wy_snow_evidence.py", "scripts/snowrecon_r2_lever.py",
        "scripts/snowrecon_us_gates.json", "scripts/snowrecon_snowline.py",
        "data/snowrecon_us_wy_terrain_first.json", "data/snowrecon_snowline.json"), "wy_snow_evidence.py"),
    "docs/snowrecon_us/wyoming/snow-evidence.json": ((
        "scripts/snowrecon_wy_snow_evidence.py", "data/snowrecon_us_wy_snow_evidence.json"), "wy_snow_evidence.py"),
    **{f"docs/snowrecon_us/alaska/{borough}.json": ((
        *(f"scripts/snowrecon_{s}.py" for s in ("ak_terrain_first", "ak5_land", "ak5_routes", "ak_lidar",
            "ak_matsu", "ak_matsu_land", "ak_matsu_routes", "ak_snowfit", "clearwater_mt", "mtidwy_assemblies",
            "mt_assemblies3", "swan", "terrain", "inholdings", "routes", "id_sweep")),
        *US_GATE_INPUTS, "data/snowrecon_us_ak_snowfit.json", "data/snowrecon_us_ak_snowfit_2.json",
        *(f"docs/snowrecon_us/alaska/{borough}/{file}.json" for file in ("cells","sources","report"))),
        f"ak_terrain_first.py publish {borough}") for borough in ("fairbanks","anchorage")},
    BOOK95: (BOOK_SOURCES, "candidate_book.py"),
    CANDIDATE_BOOK: ((*BOOK_SOURCES, BOOK95, NISEKO_SEARCH, FRINGE, CANDIDATE_PACKET,
                      CANDIDATE_SHEET, LOT_MIN, LOT_POLICY, "scripts/snowrecon_candidate_book.py",
                      "scripts/snowrecon_handoff_audit.py", "scripts/snowrecon_resorts.py"),
                     "candidate_book.py"),
    "docs/snowrecon_us/alaska/matsu.json": ((
        *(f"scripts/snowrecon_{name}.py" for name in ("ak_matsu","ak_matsu_land","ak_matsu_routes",
          "clearwater_mt","mtidwy_assemblies","mt_assemblies3","swan","terrain","inholdings","routes")),
        *US_GATE_INPUTS, "docs/snowrecon_us/alaska/matsu_cells.json",
        *(f"docs/snowrecon_us/alaska/matsu/{name}.json" for name in ("sources","ak0","report"))),
        "ak_matsu.py screen"),
    LOT_MIN: ((BOOK95, LOT_POLICY, VIEW_CLEAR, DECISION_PROOF, RESUME, NISEKO_SEARCH, FRINGE, BACKLOG_105, BACKLOG_106,
               GRID, G02_22, POLICY, LANDUSE, PERMITS, DOYU_TABLE, RDCL, FURANO_ROADS_RDCL,
               FRINGE_RDCL, "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
               "data/snowrecon_handoff_lot_min.csv", "data/snowrecon_snowline.json",
               *(f"scripts/snowrecon_{k}.py" for k in ("lot_min", "lift_growth", "fringe_g02_22",
                  "backlog_105", "batch", "bst", "trim", "components", "lidar", "tbar",
                  "g02_22_resume", "handoff_audit", "hb_discretion"))), "lot_min.py"),
    BACKLOG_106: ((BACKLOG_106_PACKET, LIFT_GROWTH, CACHE_COMPLETE, FRINGE, FRINGE_RDCL,
                   NISEKO_SEARCH, FURANO_ROADS, FURANO_ROADS_RDCL, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES,
                   GRID, CURRENT_SEARCH, RESUME, FLOOR_CURRENCY, LANDUSE, PERMITS, DOYU_TABLE, RDCL,
                   WHOLELOT, DECISIONS, BATCH, POLICY, CURRENT_CARDS, MESH, G02_22,
                   "docs/snowrecon_candidate_book.json", "data/snowrecon_floor_check.json",
                   "scripts/snowrecon_moj2026.json", "scripts/snowrecon_lift_growth_sources.json",
                   "scripts/snowrecon_us_gates.json", "data/snowrecon_snowline.json",
                   *(f"scripts/snowrecon_{k}.py" for k in ("backlog_106", "lift_growth", "tile_plan",
                     "fringe_g02_22", "g02_22_search", "g02_22_resume", "bst", "components", "restation",
                     "lidar", "handoff_audit", "scan", "hb_discretion", "niseko_g02_22", "tbar",
                     "terrain", "batch", "core", "preview_search", "routes", "parcels_src", "japan",
                     "tbar_decision", "bst_publish", "permits", "landuse", "forest", "opportunity", "snowline"))),
                  "backlog_106.py --max-new-tiles 3000"),
    LIFT_GROWTH: ((LIFT_GROWTH_PACKET, FRINGE, FRINGE_RDCL, NISEKO_SEARCH, FURANO_ROADS,
                   FURANO_ROADS_RDCL, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES, GRID, CURRENT_SEARCH,
                   RESUME, FLOOR_CURRENCY, LANDUSE, PERMITS, DOYU_TABLE, RDCL, WHOLELOT, DECISIONS,
                   BATCH, POLICY, CURRENT_CARDS, MESH, G02_22, "docs/snowrecon_candidate_book.json",
                   "data/snowrecon_floor_check.json", "scripts/snowrecon_moj2026.json",
                   "scripts/snowrecon_lift_growth_sources.json", "scripts/snowrecon_us_gates.json",
                   "data/snowrecon_snowline.json",
                   *(f"scripts/snowrecon_{k}.py" for k in ("lift_growth", "fringe_g02_22", "g02_22_search",
                     "g02_22_resume", "bst", "components", "restation", "lidar", "handoff_audit",
                     "scan", "hb_discretion", "niseko_g02_22", "tbar", "terrain", "batch", "core"))),
                  "lift_growth.py"),
    VIEW_FIRST: ((RANKOSHI_RESUME, RANKOSHI_MANIFEST, "scripts/snowrecon_view_first_sources.json",
                  CAPACITY_NEW_SITES, POLICY, GRID, FLOOR_CURRENCY, BATCH, CURRENT_CARDS, DECISIONS, WHOLELOT, RESUME,
                  NISEKO_SEARCH, FURANO_ROADS, FRINGE, DECISION_PROOF, DOYU_TABLE, LANDUSE,
                  PERMITS, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL, VIEW_FIRST_PACKET,
                  G02_22, MESH, POLICY_REPORT, TBAR_DECISION, "scripts/snowrecon_us_gates.json",
                  "data/snowrecon_floor_check.json", "data/snowrecon_snowline.json",
                  "docs/snowrecon_candidate_book.json", "scripts/snowrecon_moj2026.json",
                  *(f"scripts/snowrecon_{s}.py" for s in ("view_first", "fringe_g02_22",
                    "components", "batch", "bst", "scan", "landuse", "resorts", "core",
                    "lidar", "terrain", "g02_22_search", "g02_22_resume", "hb_discretion",
                    "restation", "handoff_audit", "parcels_src"))),
                 "view_first.py --towns 赤井川村,小樽市,仁木町,余市町,京極町,倶知安町,喜茂別町,蘭越町,ニセコ町,真狩村,伊達市,豊浦町,留寿都村"),
    CACHE_COMPLETE: ((RANKOSHI_RESUME, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES, POLICY, GRID, FLOOR_CURRENCY,
                      BATCH, CURRENT_CARDS, DECISIONS, WHOLELOT, RESUME, NISEKO_SEARCH, FURANO_ROADS, FRINGE,
                      DECISION_PROOF, DOYU_TABLE, LANDUSE, PERMITS, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL,
                      G02_22, MESH, POLICY_REPORT, TBAR_DECISION, "scripts/snowrecon_us_gates.json",
                      "data/snowrecon_floor_check.json", "data/snowrecon_snowline.json", CACHE_COMPLETE_PACKET,
                      "docs/snowrecon_candidate_book.json", "scripts/snowrecon_moj2026.json",
                      *(f"scripts/snowrecon_{s}.py" for s in ("cache_complete", "fringe_g02_22", "niseko_g02_22", "components",
                        "batch", "bst", "scan", "landuse", "resorts", "core", "lidar", "terrain",
                        "g02_22_search", "g02_22_resume", "hb_discretion", "restation", "handoff_audit",
                        "parcels_src", "coverage_bounds"))), "cache_complete.py --groups view-blocked,relief-band"),
    SKITHROUGH_PREVIEW: ((BACKLOG_106, BACKLOG_105, "scripts/snowrecon_skithrough_preview.py",
                   "scripts/snowrecon_bst_publish.py", "scripts/snowrecon_parcel_compare.py", CACHE_COMPLETE, VIEW_FIRST, "scripts/snowrecon_tile_plan.py",
                   "scripts/snowrecon_view_first.py", "scripts/snowrecon_backlog_105.py", RANKOSHI_RESUME, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES, POLICY, GRID, FLOOR_CURRENCY,
                      BATCH, CURRENT_CARDS, DECISIONS, WHOLELOT, RESUME, NISEKO_SEARCH, FURANO_ROADS, FRINGE,
                      DECISION_PROOF, DOYU_TABLE, LANDUSE, PERMITS, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL,
                      G02_22, MESH, POLICY_REPORT, TBAR_DECISION, "scripts/snowrecon_us_gates.json",
                      "data/snowrecon_floor_check.json", "data/snowrecon_snowline.json", SKITHROUGH_PREVIEW_PACKET,
                      "docs/snowrecon_candidate_book.json", "scripts/snowrecon_moj2026.json",
                      *(f"scripts/snowrecon_{s}.py" for s in ("cache_complete", "fringe_g02_22", "niseko_g02_22", "components",
                        "batch", "bst", "scan", "landuse", "resorts", "core", "lidar", "terrain",
                        "g02_22_search", "g02_22_resume", "hb_discretion", "restation", "handoff_audit",
                        "parcels_src", "coverage_bounds"))), "skithrough_preview.py --max-new-tiles 4000"),
    SNOW_OBS_R141: ((MESH, G02_22, "docs/snowrecon_snow_r141_method.md",
                     "scripts/snowrecon_snow_r141.py", "scripts/snowrecon_opportunity.py",
                     "scripts/snowrecon_snowline.py"), "snow_r141.py --observations"),
    B71_R10: ((B71_R10_LEDGER, "scripts/snowrecon_b71_r10_report.py"), "b71_r10_report.py"),
    B71_R10_LEDGER: ((B71_R9, B71_R9_LEDGER, "scripts/snowrecon_b71_r10.md",
                      "scripts/snowrecon_b71_r10_scope.json", "docs/snowrecon_b71_r10_census.json",
                      *(f"scripts/snowrecon_b71_r10_{k}.py" for k in
                        ("scope", "archive", "land", "osm", "snow", "restore", "graph", "grain", "bounds",
                         "batch", "census", "controls", "native", "resume", "dossier"))), "b71_r10_report.py"),
    B71_R9: ((B71_R9_LEDGER, "scripts/snowrecon_b71_r9_report.py"), "b71_r9_report.py"),
    B71_R9_LEDGER: ((B71_R8, B71_R8_LEDGER, "scripts/snowrecon_b71_r9.md",
                     "scripts/snowrecon_b71_r9_scope.json", "docs/snowrecon_b71_r9_windows.json",
                     *(f"scripts/snowrecon_b71_r9_{k}.py" for k in
                       ("scope", "hills", "native", "cadastre", "lots"))), "b71_r9_report.py"),
    B71_R8: ((B71_R8_LEDGER, "scripts/snowrecon_b71_r8_report.py"), "b71_r8_report.py"),
    B71_R8_LEDGER: ((B71_R7, B71_R7_LEDGER, "scripts/snowrecon_b71_r8.md",
                     "scripts/snowrecon_b71_r8_scope.json",
                     *(f"docs/snowrecon_b71_r8_{k}.json" for k in ("census","sets","windows","lots")),
                     *(f"scripts/snowrecon_b71_r8_{k}.py" for k in
                       ("scope","hills","sets","lines","native","report","lots","prior"))),
                    "b71_r8_report.py"),
    B71_R7: ((B71_R7_LEDGER, "scripts/snowrecon_b71_r7_report.py"), "b71_r7_report.py"),
    B71_R7_LEDGER: ((B71_R6, B71_R7_ARCHIVES, "scripts/snowrecon_b71_r7.md",
                     "scripts/snowrecon_b71_r7_scope.json",
                     *(f"scripts/snowrecon_b71_r7_{k}.py" for k in
                       ("archives","scope","measure","tiles","land","cover","road","snow","report","controls"))),
                    "b71_r7_report.py"),
    B71_R6: ((B71_R6_CENSUS, "scripts/snowrecon_b71_r6.md", "scripts/snowrecon_b71_r6_scope.json",
              "scripts/snowrecon_b71_r6.py", "scripts/snowrecon_b71_r6_status.py",
              "scripts/snowrecon_b71_r6_measure.py", "scripts/snowrecon_b71_r6_land.py",
              "scripts/snowrecon_b71_r6_native.py", "scripts/snowrecon_b71_r6_report.py"), "b71_r6_report.py"),
    HOK_B71_R5: ((HOK_B71_R5_LEDGER, "scripts/snowrecon_hok_b71_r5_report.py"), "hok_b71_r5_report.py"),
    HOK_B71_R5_LEDGER: ((HOK_B71_R4, HOK_B71_R4_LEDGER, HOK_B71_R4_CENSUS, CRB_STATION, R144, SNOW_OBS_R141,
                         "scripts/snowrecon_hok_b71_r5_scope.json", "scripts/snowrecon_hok_b71_r5.md",
                         "scripts/snowrecon_hok_b71_r5.py", "scripts/snowrecon_hok_b71_r5_land.py",
                         "scripts/snowrecon_hok_b71_r5_snow.py", "scripts/snowrecon_hok_b71_r5_a4.py",
                         "scripts/snowrecon_hok_b71_r5_sources.py","scripts/snowrecon_hok_b71_r5_report.py"), "hok_b71_r5_report.py"),
    HOK_B71_R4: ((HOK_B71_R4_LEDGER,"scripts/snowrecon_access_sources.json","scripts/snowrecon_hok_b71_r4_report.py"), "hok_b71_r4_report.py build"),
    HOK_B71_R4_LEDGER: ((HOK_B71_R4_CENSUS,"scripts/snowrecon_hok_b71_r4_measure.py",
                         "scripts/snowrecon_hok_b71_r4_report.py","scripts/snowrecon_r146.cpp",
                         "scripts/snowrecon_r145_measure.py","scripts/snowrecon_otaru_r143.py",
                         "scripts/snowrecon_crb.cpp","scripts/snowrecon_hok_b71_r2_measure.py"), "hok_b71_r4_report.py build"),
    HOK_B71_R4_CENSUS: ((HOK_B71_R3,HOK_B71_R3_LEDGER,HOK_B71_R2,HOK_B71,HOK_B71_CENSUS,
                         "scripts/snowrecon_hok_b71_r4_scope.json","scripts/snowrecon_hok_b71_r4_scope.py",
                         "scripts/snowrecon_hok_b71_r4.md","scripts/snowrecon_hok_b71_r4.py",
                         "scripts/snowrecon_hok_b71_r4.cpp","scripts/snowrecon_hok_b71_r3.py"), "hok_b71_r4.py census4"),
    HOK_B71_R3: ((HOK_B71_R3_LEDGER,"scripts/snowrecon_access_sources.json"), "hok_b71_r3.py build"),
    HOK_B71_R3_LEDGER: ((HOK_B71_R2, HOK_B71_R2_LEDGER, HOK_B71, HOK_B71_CENSUS, R145_CENSUS,
                        "scripts/snowrecon_hok_b71_r3_scope.json","scripts/snowrecon_hok_b71_r3_scope.py",
                        "scripts/snowrecon_hok_b71_r3.md","scripts/snowrecon_hok_b71_r3.py",
                        "scripts/snowrecon_hok_b71_r2_measure.py","scripts/snowrecon_hok_b71_r2.py",
                        "scripts/snowrecon_r146_batch.py","scripts/snowrecon_r145_measure.py"), "hok_b71_r3.py build"),
    HOK_B71_R2: ((HOK_B71_R2_LEDGER, "scripts/snowrecon_access_sources.json",
                  "scripts/snowrecon_yubari_ring.py", "scripts/snowrecon_r144.py"), "hok_b71_r2_report.py"),
    HOK_B71_R2_LEDGER: ((HOK_B71, HOK_B71_CENSUS, "scripts/snowrecon_hok_b71_r2_scope.json",
                         "scripts/snowrecon_hok_b71_r2_scope.py", "scripts/snowrecon_hok_b71_r2.md",
                         "scripts/snowrecon_hok_b71_r2.cpp", "scripts/snowrecon_hok_b71_r2.py",
                         "scripts/snowrecon_hok_b71_r2_measure.py", "scripts/snowrecon_hok_b71_r2_report.py",
                         "scripts/snowrecon_hok_b71_measure.py", "scripts/snowrecon_r145_measure.py",
                         VIEW_FIRST), "hok_b71_r2_report.py"),
    HOK_B71: ((HOK_B71_CENSUS, "scripts/snowrecon_hok_b71_measure.py", "scripts/snowrecon_hok_b71_map.py",
               "scripts/snowrecon_r145_measure.py", "scripts/snowrecon_r145_report.py",
               "scripts/snowrecon_r146_batch.py", "scripts/snowrecon_r146.cpp",
               "scripts/snowrecon_access_sources.json"), "hok_b71_measure.py"),
    HOK_B71_CENSUS: ((R145_CENSUS, R146, "scripts/snowrecon_moj2026.json",
                      "scripts/snowrecon_hok_b71_exclusions.json", "scripts/snowrecon_hok_b71_exclusions.py",
                      "scripts/snowrecon_hok_b71_sets.cpp", "scripts/snowrecon_hok_b71.md",
                      "scripts/snowrecon_hok_b71.py", "scripts/snowrecon_r145.py"), "hok_b71.py"),
    R151_CENSUS: (( "scripts/snowrecon_r151_scope.json", "scripts/snowrecon_r151_method.md",
            "scripts/snowrecon_r151_bounds.cpp", *(f"scripts/snowrecon_r151{name}.py" for name in
            ("", "_cells", "_controls", "_land", "_screen", "_blocks", "_bounds", "_census")), LANDUSE, DOYU_TABLE, HOK_B71_CENSUS, R149, R147, HOK_B71_R3, SNOW_R141, MESH, G02_22,
            "scripts/snowrecon_moj2026.json", "scripts/snowrecon_r145.py", "scripts/snowrecon_r146.py",
            "scripts/snowrecon_hok_b71_r2_measure.py", "scripts/snowrecon_r150_scope.py"), "r151_census.py"),
    R179: ((R168, R172, R178, "docs/snowrecon_r167_census.json", "docs/snowrecon_sapporo_verified.json",
            "scripts/snowrecon_moj2026.json", "docs/snowrecon_r174_ledger.json.gz", "docs/snowrecon_r176_plan.json.gz",
            *(f"docs/snowrecon_r{n}.json" for n in (144,145,148,149,150,"151_census",152,153,"153_census",154,155,156,159,160,161,162,"162_ledger",163,164)),
            "scripts/snowrecon_r179_method.md", "scripts/snowrecon_r179.cpp", "scripts/snowrecon_r179_terrain.py",
            "scripts/snowrecon_r179.py"), "r179.py"),
    R178: ((R177, R176, R174, "docs/snowrecon_r174_census.json", "docs/snowrecon_r174_ledger.json.gz",
            "docs/snowrecon_r176_plan.json.gz", "docs/snowrecon_r177_ledger.json.gz",
            "docs/snowrecon_r178_plan.json.gz", "docs/snowrecon_r178_ledger.json.gz",
            "scripts/snowrecon_r167_fit.py", "scripts/snowrecon_r177_native.py",
            "scripts/snowrecon_r178_method.md", "scripts/snowrecon_continuous_return.py",
            *(f"scripts/snowrecon_r178{s}.py" for s in ("", "_plan", "_lift", "_native", "_return", "_void"))), "r178.py"),
    R177: ((R176, R174, "docs/snowrecon_r174_census.json", "docs/snowrecon_r174_ledger.json.gz",
            "docs/snowrecon_r176_plan.json.gz", "docs/snowrecon_r176_ledger.json.gz",
            "docs/snowrecon_r177_plan.json.gz", "docs/snowrecon_r177_ledger.json.gz",
            "scripts/snowrecon_r167_fit.py", "scripts/snowrecon_r174_ceiling.py",
            "scripts/snowrecon_r174_witness.py", "scripts/snowrecon_r177_method.md",
            *(f"scripts/snowrecon_r177{s}.py" for s in ("", "_plan", "_fetch", "_native", "_ceiling"))), "r177.py"),
    R176: ((R175, R174, "docs/snowrecon_r174_census.json", "docs/snowrecon_r174_ledger.json.gz",
            "docs/snowrecon_r176_plan.json.gz", "docs/snowrecon_r176_ledger.json.gz",
            "scripts/snowrecon_r167_fit.py", "scripts/snowrecon_r176_method.md",
            *(f"scripts/snowrecon_r176{s}.py" for s in ("", "_plan", "_fetch", "_gap", "_bounds"))), "r176.py"),
    R175: ((R174, R173, R145, "data/snowrecon_snowline.json", "scripts/snowrecon_moj2026.json",
            "scripts/snowrecon_r175_method.md", "scripts/snowrecon_r175.py", "scripts/snowrecon_r145.py",
            "scripts/snowrecon_access_sources.json"), "r175.py"),
    R174: ((R173, R172, R159, R166, R167, DOYU_TABLE, HOK_B71_CENSUS, "docs/snowrecon_r174_census.json",
            "docs/snowrecon_r174_ledger.json.gz","scripts/snowrecon_moj2026.json",
            "scripts/snowrecon_r174_method.md", "scripts/snowrecon_r167_fit.py", "scripts/snowrecon_r167_sets.cpp",
            *(f"scripts/snowrecon_r174{s}.py" for s in ("","_history","_native","_ceiling","_return","_witness","_refine","_report"))), "snowrecon_r174_report.py"),
    R173: ((R172, OTARU_R142, OTARU_R143, "docs/snowrecon_r173_census.json",
            "scripts/snowrecon_r173_method.md", "scripts/snowrecon_r173_census.py",
            "scripts/snowrecon_r173_preserve.py", "scripts/snowrecon_moj2026.json",
            "scripts/snowrecon_r169_targets.json", "scripts/snowrecon_r167_fit.py",
            "scripts/snowrecon_access_sources.json", "scripts/snowrecon_r173.py"), "snowrecon_r173.py"),
    R172: ((R171, R149, OTARU_R142, OTARU_R143, HOK_B71_R4, HOK_B71_R5, R159,
            "docs/snowrecon_r167_census.json", "docs/snowrecon_peaks_hokkaido.json",
            "scripts/snowrecon_r172_method.md", "scripts/snowrecon_r172.py"), "r172.py --rebuild"),
    R171: ((R170, R166, R158, OTARU_R143, OTARU_R142, SNOW_R141,
            "scripts/snowrecon_r171_method.md", "scripts/snowrecon_r171_sources.py",
            "scripts/snowrecon_r171.py"), "snowrecon_r171.py"),
    R170: ((R169, R168, R167, R166, HOK_B71_R4_CENSUS, DOYU_TABLE,
            "docs/snowrecon_r167_census.json", "scripts/snowrecon_moj2026.json",
            "scripts/snowrecon_r169_targets.json", "scripts/snowrecon_r169_fetch.py",
            "scripts/snowrecon_doyu_watch.py", "scripts/snowrecon_r170_method.md",
            "scripts/snowrecon_r170_sources.py", "scripts/snowrecon_r170.py"), "snowrecon_r170.py"),
    R169: ((R168, R167, R166, "docs/snowrecon_r167_census.json",
            "scripts/snowrecon_moj2026.json", "scripts/snowrecon_r168_recover.py",
            "scripts/snowrecon_r169_method.md", "scripts/snowrecon_r169_targets.json",
            "scripts/snowrecon_r169_fetch.py", "scripts/snowrecon_r169.py"), "snowrecon_r169.py"),
    R168: ((R167, R166, "docs/snowrecon_r167_census.json", DOYU_TABLE, MESH,
            "scripts/snowrecon_moj2026.json", "scripts/snowrecon_hok_b71_r4.py",
            "scripts/snowrecon_r145.py", "scripts/snowrecon_r145_measure.py",
            "scripts/snowrecon_r160_roads.py", "scripts/snowrecon_snowline.py",
            "scripts/snowrecon_r168_method.md", "scripts/snowrecon_r168_recover.py",
            "scripts/snowrecon_r168.py"), "snowrecon_r168.py"),
    R167: ((R166, R165, R164, R163, R162, R161, R160, R159, R158, R157, R156,
            R155, R154, R153, R152, R151, R147, R146, R145, HOK_B71_CENSUS,
            HOK_B71_R4_CENSUS, MESH, DOYU_TABLE, "docs/snowrecon_r167_census.json",
            "docs/snowrecon_r167_bounds.json.gz", "scripts/snowrecon_r167_method.md",
            "scripts/snowrecon_r167_sets.cpp", "scripts/snowrecon_field102.py",
            "scripts/snowrecon_r165.py", "scripts/snowrecon_r151_report.py",
            "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json",
            *(f"scripts/snowrecon_r167{x}.py" for x in ("", "_land", "_census", "_bounds", "_fit", "_report"))),
            "snowrecon_r167_report.py"),
    R166: ((R149, R151, R158, R160, R161, R162, R163, R164, R165,
            "docs/snowrecon_r160_census.json", "docs/snowrecon_r165_ledger.json",
            "docs/snowrecon_b71_r15.json", "scripts/snowrecon_r165.py",
            "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json",
            "scripts/snowrecon_r151_report.py", "scripts/snowrecon_r166_method.md", "scripts/snowrecon_r166.py"), "snowrecon_r166.py"),
    R165: ((R164, "docs/snowrecon_r164_ledger.json", "docs/snowrecon_r163_ledger.json",
            "docs/snowrecon_r162_ledger.json", "docs/snowrecon_r165_ledger.json",
            "scripts/snowrecon_r165_method.md", "scripts/snowrecon_r165.py",
            "scripts/snowrecon_continuous_return.py","scripts/snowrecon_field102.py"), "snowrecon_r165.py"),
    R164: ((R163, R155, "docs/snowrecon_r163_ledger.json", "docs/snowrecon_r162_ledger.json",
            "docs/snowrecon_r164_ledger.json", "scripts/snowrecon_r164_method.md",
            "scripts/snowrecon_r164.py"), "snowrecon_r164.py"),
    R163: ((R162, "docs/snowrecon_r162_ledger.json", "docs/snowrecon_r163_ledger.json",
            "scripts/snowrecon_r163_method.md", "scripts/snowrecon_r163.py"), "snowrecon_r163.py"),
    R162: ((R161, R160, R159, "docs/snowrecon_r161_census.json",
            "docs/snowrecon_r161_land.json", "docs/snowrecon_r161_screen.json",
            "docs/snowrecon_r162_ledger.json", "scripts/snowrecon_field102.py",
            "scripts/snowrecon_r162_method.md", "scripts/snowrecon_r162.py",
            "scripts/snowrecon_r162_fit.py", "scripts/snowrecon_r162_report.py"), "r162_report.py"),
    R161: ((R160, R159, R151_CENSUS, HOK_B71_CENSUS, HOK_B71_R4_CENSUS, OTARU_R142,
            "docs/snowrecon_r160_slivers.json", "docs/snowrecon_r160_census.json",
            "docs/snowrecon_r161_census.json", "docs/snowrecon_r161_land.json", "docs/snowrecon_r161_screen.json", "scripts/snowrecon_r161_method.md",
            *("scripts/snowrecon_r161_"+suffix+".py" for suffix in ("growth","corridor","measure","report","finish","new"))), "r161_new.py"),
    R160: ((R159, R158, R157, R156, R152, R151, R151_CENSUS, R149, R147, HOK_B71, HOK_B71_CENSUS,
            HOK_B71_R4, HOK_B71_R4_CENSUS, HOK_B71_R4_LEDGER, HOK_B71_R5, OTARU_R142, VIEW_FIRST,
            "docs/snowrecon_r160_census.json", "docs/snowrecon_r160_slivers.json", "scripts/snowrecon_r160_method.md", "scripts/snowrecon_r160_scope.json",
            *("scripts/snowrecon_r160"+suffix+".py" for suffix in ("", "_fit", "_land", "_native", "_proof", "_report", "_roads", "_screen", "_slivers", "_rules", "_delta"))), "r160_report.py"),
    R159: ((HOK_B71_R5, R145_CENSUS, HOK_B71_CENSUS, HOK_B71_R4_CENSUS, R151_CENSUS, R153_CENSUS, R154_CENSUS,
            B71_R6_CENSUS, B71_R7_ARCHIVES, R152, R153, R154, R155, R156, R157, R158,
            "scripts/snowrecon_moj2026.json", "scripts/snowrecon_r159_method.md", "scripts/snowrecon_r159.py",
            "scripts/snowrecon_r159_ledger.py", "scripts/snowrecon_r159_replay.py", "scripts/snowrecon_r159_report.py"), "r159_report.py"),
    R158: ((R144, R146, R147, R148, R149, R150, R156, R157, HOK_B71_R4, HOK_B71_R5, HOK_B71_R5_LEDGER,
            "scripts/snowrecon_r158.py", "scripts/snowrecon_r158_method.md"), "r158.py"),
    R157: ((R156, R155, R153, CRB_STATION, OTARU_R142, HOK_B71_R4_CENSUS,
            *(f"scripts/snowrecon_r157{name}" for name in (".py", "_land.py", "_pairs.cpp", "_search.py", "_report.py", "_scope.json", "_subsets.json", "_method.md")),
            "scripts/snowrecon_tbar.py", "scripts/snowrecon_r156_discretion.py",
            "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json"), "r157_report.py"),
    R156: ((R145_CENSUS, R145, R146, R147, R149, R150, R151, R152, R154, R155,
            HOK_B71_R2, HOK_B71_R3, HOK_B71_R4, HOK_B71_R4_CENSUS, HOK_B71_R5,
            "scripts/snowrecon_r156_discretion.py", "scripts/snowrecon_tbar.py", "scripts/snowrecon_r156_scope.json", "scripts/snowrecon_r156_method.md",
            *(f"scripts/snowrecon_r156{name}.py" for name in ("", "_scope", "_growth", "_native", "_roads", "_report")),
            "scripts/snowrecon_r145_measure.py", "scripts/snowrecon_free_base.py",
            "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json"), "r156_report.py"),
    R155: ((R152, R153, R153_CENSUS, R154, "scripts/snowrecon_r155_method.md",
            "scripts/snowrecon_r155.py", "scripts/snowrecon_r155_archives.py", "scripts/snowrecon_r155_report.py",
            "scripts/snowrecon_r154_audit.py", "scripts/snowrecon_r151_native.py", "scripts/snowrecon_r152_report.py",
            "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json"), "r155_report.py"),
    R154_CENSUS: ((R153_CENSUS, "scripts/snowrecon_r154_method.md", "scripts/snowrecon_r154_scope.json",
            "scripts/snowrecon_g02_22.json", "data/snowrecon_snowline.json", "scripts/snowrecon_r153_layers.json",
            "scripts/snowrecon_r151_bounds.py", "scripts/snowrecon_r153_land.py", "scripts/snowrecon_r153_census.py",
            *(f"scripts/snowrecon_r154{name}.py" for name in ("", "_belt", "_lots", "_land", "_census"))), "r154_census.py"),
    R154: ((R154_CENSUS, R153, "scripts/snowrecon_r154_audit.py", "scripts/snowrecon_r154_report.py",
            "scripts/snowrecon_r154_native.py", "scripts/snowrecon_r153_native.py", "scripts/snowrecon_r151_native.py",
            "scripts/snowrecon_r152_measure.py", "scripts/snowrecon_r152_report.py", "scripts/snowrecon_tbar.py",
            "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json"), "r154_report.py"),
    R153_CENSUS: (("scripts/snowrecon_r153_scope.json", "scripts/snowrecon_r153_layers.json",
            "scripts/snowrecon_r153_method.md", "scripts/snowrecon_honshu_sweep_sources.json",
            "scripts/snowrecon_r151_bounds.py", "scripts/snowrecon_honshu_sweep.py",
            *(f"scripts/snowrecon_r153{suffix}.py" for suffix in ("", "_belt", "_land", "_census"))), "r153_census.py"),
    R153: ((R152, R153_CENSUS, "scripts/snowrecon_r153_method.md",
            "scripts/snowrecon_r153_scope.json", "scripts/snowrecon_r153_layers.json",
            *(f"scripts/snowrecon_r153{suffix}.py" for suffix in ("", "_belt", "_land", "_census", "_native", "_report")),
            "scripts/snowrecon_r152_measure.py", "scripts/snowrecon_r152_report.py", "scripts/snowrecon_r151_native.py",
            "scripts/snowrecon_honshu_sweep.py", "scripts/snowrecon_honshu_sweep_sources.json",
            "scripts/snowrecon_access_sources.json", "scripts/snowrecon_access.py", "data/snowrecon_snowline.json"), "r153_report.py"),
    R152: ((R151, R151_CENSUS, "scripts/snowrecon_r152_method.md", "scripts/snowrecon_r152_scope.json",
            "scripts/snowrecon_r152.py", "scripts/snowrecon_r152_measure.py", "scripts/snowrecon_r152_report.py",
            "scripts/snowrecon_r151_native.py", "scripts/snowrecon_r151_report.py", "scripts/snowrecon_hok_b71_r3.py",
            "scripts/snowrecon_hok_b71_r2.py", "scripts/snowrecon_moj2026.json", "scripts/snowrecon_access_sources.json",
            "scripts/snowrecon_access.py", MESH, G02_22), "r152_report.py"),
    R151: ((R151_CENSUS, "scripts/snowrecon_r151_native.py", "scripts/snowrecon_r151_backup.py", "scripts/snowrecon_r151_report.py",
            R150, R149, R148, R147, R146, R145, R145_CENSUS, R144, OTARU_R143, OTARU_R142, SNOW_R141,
            FREE_BASE, TBAR_ROAD, HOK_B71, HOK_B71_CENSUS, HOK_B71_R2, HOK_B71_R3,
            "scripts/snowrecon_access_sources.json", "scripts/snowrecon_moj2026.json",
            "scripts/snowrecon_hok_b71_r3.py", "scripts/snowrecon_r145.py", "scripts/snowrecon_r145_measure.py",
            "scripts/snowrecon_r146.cpp", "scripts/snowrecon_free_base.py", "scripts/snowrecon_access.py"), "r151_report.py"),
    R150: ((R149, R147, R144, HOK_B71_CENSUS, LANDUSE, DOYU_TABLE, "scripts/snowrecon_r150_method.md",
            *(f"scripts/snowrecon_{name}.py" for name in ("r150", "r150_scope", "r150_routes", "r150_a4", "r150_land", "r150_sources",
            "r150_report", "r149", "r149_land", "r149_a4", "r148", "r144", "r144_melt", "otaru_r143", "otaru_r142",
            "routes", "bst", "access", "scan", "lidar", "sweetgrass"))), "r150_report.py"),
    R149: ((R148, R147, R145_CENSUS, HOK_B71_CENSUS, LANDUSE, DOYU_TABLE, OTARU_R143,
            "scripts/snowrecon_hok_b71_exclusions.json", "scripts/snowrecon_r149_method.md",
            "scripts/snowrecon_r146.cpp", "scripts/snowrecon_crb.cpp", "scripts/snowrecon_otaru_r142_sources.json",
            *(f"scripts/snowrecon_{name}.py" for name in ("r149", "r149_a4", "r149_land", "r149_sources", "r149_report",
            "r148", "r147", "r147_roads", "r146_batch", "r145_measure", "tbar", "free_base", "otaru_r143",
            "r144", "otaru_r142", "continuous_return", "lidar", "scan", "routes", "crb_sites"))), "r149_report.py"),
    R148: ((R147, R146, R145, R145_CENSUS, LANDUSE, VIEW_FIRST, HOK_B71_CENSUS,
            "scripts/snowrecon_hok_b71_exclusions.json", "scripts/snowrecon_r148_method.md",
            "scripts/snowrecon_r146.cpp", "scripts/snowrecon_crb.cpp",
            *(f"scripts/snowrecon_{name}.py" for name in ("r148", "r148_terrain", "r148_report",
            "r147", "r147_roads", "r146", "r146_batch", "r145_measure", "tbar", "free_base",
            "continuous_return", "lidar", "scan", "routes", "access", "yubari_ring", "backlog_105"))), "r148_report.py"),
    R147: ((R146, R145, R145_CENSUS, CACHE_COMPLETE, BACKLOG_105, CAPACITY_NEW_SITES, LIFT_GROWTH,
            CRB_STATION, FREE_BASE, SNOW_R141, OTARU_R142, OTARU_R143, LANDUSE,
            "scripts/snowrecon_r147_method.md", "scripts/snowrecon_r147.cpp", "scripts/snowrecon_r146.cpp",
            "scripts/snowrecon_crb.cpp", *(f"scripts/snowrecon_{name}.py" for name in
            ("r147", "r147_context", "r147_report", "r147_roads", "r146", "r146_batch",
             "r145", "r145_measure", "tbar", "free_base", "continuous_return", "lidar", "scan", "routes"))), "r147_report.py"),
    R146: ((R145, R145_CENSUS, DOYU_TABLE, LANDUSE, CRB_STATION, "docs/snowrecon_r146_method.md",
            "scripts/snowrecon_r146.cpp", "scripts/snowrecon_crb.cpp", "scripts/snowrecon_access_sources.json",
            *(f"scripts/snowrecon_{s}.py" for s in ("r146","r146_batch","r146_report","r146_map","r145","r145_measure",
               "lidar","free_base","tbar","continuous_return","crb_belt","crb_station","access","doyu_watch"))), "r146_report.py"),
    R145_CENSUS: ((R144, SNOW_R141, SNOW_OBS_R141, OTARU_R142, OTARU_R143, TBAR_ROAD, FREE_BASE, CRB_STATION,
                   FEWLOT, VIEW_FIRST, LANDUSE, PERMITS, DOYU_TABLE, MESH, G02_22, "data/snowrecon_snowline.json",
                   "scripts/snowrecon_moj2026.json", "docs/snowrecon_r145_method.md", "scripts/snowrecon_r145.py",
                   "scripts/snowrecon_fewlot.py", "scripts/snowrecon_snow_r141.py", "scripts/snowrecon_batch.py"), "r145.py"),
    R145: ((R144, SNOW_OBS_R141, CRB_STATION, FREE_BASE, MESH, G02_22, "docs/snowrecon_r145_method.md",
            R145_CENSUS, "scripts/snowrecon_moj2026.json", "scripts/snowrecon_access_sources.json",
            *(f"scripts/snowrecon_{s}.py" for s in ("r145","r145_measure","r145_report","fewlot","scan","free_base","tbar","lidar",
               "continuous_return","crb_belt","crb_station","snow_r141","access"))), "r145_report.py"),
    R144: ((OTARU_R143, OTARU_R142, SNOW_OBS_R141, LANDUSE, PERMITS, DOYU_TABLE,
            "docs/snowrecon_r144_method.md", "scripts/snowrecon_r144.py",
            "scripts/snowrecon_r144_daily.py", "scripts/snowrecon_r144_melt.py",
            "scripts/snowrecon_otaru_r143.py", "scripts/snowrecon_moj2026.json",
            "scripts/snowrecon_access_sources.json", "scripts/snowrecon_scan.py",
            "scripts/snowrecon_access.py", "scripts/snowrecon_lidar.py"), "r144.py"),
    OTARU_R143: ((OTARU_R142, SNOW_R141, SNOW_OBS_R141, FREE_BASE, TBAR_ROAD,
                  CRB_STATION, CRB_BELT, VIEW_FIRST, DOYU_TABLE, LANDUSE, PERMITS,
                  "docs/snowrecon_otaru_r143_method.md", "scripts/snowrecon_otaru_r143.py",
                  "scripts/snowrecon_otaru_r142.py", "scripts/snowrecon_moj2026.json",
                  "scripts/snowrecon_snow_r141.py", "scripts/snowrecon_pool_r141.py",
                  "scripts/snowrecon_tbar_road.py", "scripts/snowrecon_crb_station.py",
                  "scripts/snowrecon_scan.py", "scripts/snowrecon_access_sources.json",
                  "scripts/snowrecon_access.py", "scripts/snowrecon_lidar.py"), "otaru_r143.py"),
    OTARU_R142: ((SNOW_R141, FREE_BASE, LANDUSE, PERMITS, DOYU_TABLE, RDCL,
                  "scripts/snowrecon_access_sources.json", "scripts/snowrecon_moj2026.json",
                  "scripts/snowrecon_otaru_r142_sources.json", "docs/snowrecon_otaru_r142_method.md", "scripts/snowrecon_otaru_r142.py",
                  "scripts/snowrecon_access.py", "scripts/snowrecon_crb_station.py",
                  "scripts/snowrecon_forest.py", "scripts/snowrecon_scan.py",
                  "scripts/snowrecon_batch.py", "scripts/snowrecon_lidar.py"), "otaru_r142.py"),
    SNOW_R141: ((FREE_BASE, TBAR_ROAD, POLICY, LANDUSE, G02_22,
                  SNOW_OBS_R141, "docs/snowrecon_snow_r141_method.md",
                  "scripts/snowrecon_snow_r141.py", "scripts/snowrecon_trials_r141.py",
                  "scripts/snowrecon_pool_r141.py", "scripts/snowrecon_free_base.py",
                  "scripts/snowrecon_crb_station.py", "scripts/snowrecon_crb_belt.py",
                  "scripts/snowrecon_tbar.py", "scripts/snowrecon_p1_bnb.py",
                  "scripts/snowrecon_snowline.py", "scripts/snowrecon_moj2026.json",
                  "scripts/snowrecon_access_sources.json", "data/snowrecon_snowline.json",
                  *("docs/snowrecon_" + n + ".json" for n in (
                      "crb_belt", "sweetgrass_niseko", "fewlot_furano", "furano_midlot",
                      "niseko_g02_22", "rankoshi_resume", "rankoshi_finish", "discretion",
                      "return_scale", "cache_complete", "view_first", "furano_verified",
                      "fewlot_niseko_ring", "crb_station", "p1_wholesite", "p1_bnb",
                      "hb035_tomamu", "lift_growth", "fewlot", "candidate_book_v2",
                      "furano_followup", "furano_verified_cards", "discretion_sweep", "tbar_decision",
                      "niseko_midlot", "g02_22_resume", "fringe_g02_22", "furano_rusutsu_fringe",
                      "verified_fringe", "backlog_105",
                  ))), "snow_r141.py"),
    FREE_BASE: ((CRB_STATION, TBAR_ROAD, P1_BNB, POLICY, BATCH, LANDUSE, VIEW_FIRST, G02_22,
                 "data/snowrecon_snowline.json", "scripts/snowrecon_moj2026.json",
                 "scripts/snowrecon_free_base.py", "scripts/snowrecon_tbar_road.py", "scripts/snowrecon_tbar.py",
                 "scripts/snowrecon_crb_station.py", "scripts/snowrecon_crb_belt.py", "scripts/snowrecon_crb_sites.py",
                 "scripts/snowrecon_continuous_return.py", "scripts/snowrecon_crb.cpp", "scripts/snowrecon_lidar.py",
                 "scripts/snowrecon_p1_bnb.py", "scripts/snowrecon_p1_wholesite.py", "scripts/snowrecon_bst.py"),
                "free_base.py --max-new-tiles 3000"),
    TBAR_ROAD: ((CRB_STATION, LIFT_GROWTH, BACKLOG_106, P1_BNB, RDCL,
                 "data/snowrecon_gsi_rdcl_manifest_r139.json", "scripts/snowrecon_moj2026.json",
                 "scripts/snowrecon_tbar_road.py", "scripts/snowrecon_tbar.py", "scripts/snowrecon_bst.py",
                 "scripts/snowrecon_crb_station.py", "scripts/snowrecon_continuous_return.py",
                 "scripts/snowrecon_crb_belt.py", "scripts/snowrecon_scan.py", "scripts/snowrecon_lidar.py",
                 "scripts/snowrecon_p1_bnb.py", "scripts/snowrecon_p1_wholesite.py", "data/snowrecon_snowline.json"),
                "tbar_road.py --phases lift,growth,road,tiles,snow --max-new-tiles 2500 --max-road-tiles 1500"),
    CRB_STATION: ((CRB_BELT, CRB, P1_WHOLESITE, VIEW_FIRST, DOYU_TABLE, LANDUSE, PERMITS, G02_22,
                   "scripts/snowrecon_access_sources.json", "scripts/snowrecon_moj2026.json",
                   "scripts/snowrecon_access.py", "data/snowrecon_snowline.json", "docs/snowrecon_hb035_tomamu.json",
                   "scripts/snowrecon_crb_station.py", "scripts/snowrecon_crb_belt.py",
                   "scripts/snowrecon_continuous_return.py", "scripts/snowrecon_crb.cpp",
                   "scripts/snowrecon_lidar.py", "scripts/snowrecon_us_gates.json"),
                  "crb_station.py --controls --review --extensions --max-new-tiles 3000"),
    CRB_BELT: ((CRB, RETURN_DEFINITION, P1_WHOLESITE, P1_BNB,
                "scripts/snowrecon_crb_belt.py", "scripts/snowrecon_continuous_return.py",
                "scripts/snowrecon_crb.cpp", "scripts/snowrecon_lidar.py", "scripts/snowrecon_us_gates.json",
                "scripts/snowrecon_moj2026.json", "docs/snowrecon_parcels.geojson", VIEW_FIRST,
                *(f"docs/snowrecon_{n}.json" for n in ("backlog_105", "skithrough_preview", "fewlot",
                  "discretion_sweep", "niseko_midlot", "sweetgrass_niseko", "verified_fringe", "furano_verified",
                  "sapporo_verified", "yubari_ring", "niseko_coast", "fewlot_niseko_ring", "hb035_tomamu"))),
               "crb_belt.py --phases station,sweep,gaps,mp08 --max-new-tiles 4000"),
    CRB: ((RETURN_DEFINITION, "docs/snowrecon_lands.js", "data/snowrecon_return_definition_effect.csv",
           "data/snowrecon_crb_effect.csv", "scripts/snowrecon_continuous_return.py",
           "scripts/snowrecon_crb.cpp", "scripts/snowrecon_crb_sites.py",
           "scripts/snowrecon_us_gates.json", "docs/snowrecon_story.json",
           "docs/snowrecon_routes.json", "docs/snowrecon_terrain.json",
           "docs/snowrecon_us/sweetgrass/sweetgrass.json",
           *(f"docs/snowrecon_{n}.json" for n in ("yubari_ring", "sapporo_verified", "verified_fringe",
             "furano_verified", "furano_followup", "fringe_g02_22", "niseko_g02_22", "discretion_sweep",
             "sweetgrass_niseko", "capacity_new_sites", "sapporo_fewlot_ops", "g02_22_search",
             "hb035_tomamu", "g02_22_resume", "candidate_book_v2"))),
          "continuous_return.py --apply --countries japan,usa --sites RN-01,MP-08,MP-14,SR-OSA-B01,N44-10 --max-new-tiles 1500"),
    RETURN_DEFINITION: ((P1_WHOLESITE, "docs/snowrecon_return_scale.json", "docs/snowrecon_candidate_book.json",
                         "docs/snowrecon_access.json", "docs/snowrecon_plots.geojson", "docs/snowrecon_score_roads.json",
                         "docs/snowrecon_us/sweetgrass/close.json", "docs/snowrecon_us/sweetgrass/sweetgrass.json",
                         "scripts/snowrecon_moj2026.json", "scripts/snowrecon_return_definition.py",
                         "scripts/snowrecon_return_paths.cpp", "scripts/research_inventory.cjs",
                         "data/snowrecon_outlines.geojson", "docs/snowrecon_score_sources.json",
                         *(f"data/snowrecon_us_{n}.json" for n in ("lidar_west", "lidar_pending_west", "lidar_audit_idwanv",
                           "lidar_id_north", "lidar_fsedge_idwy", "lidar_fsedge_ut", "evidence_gaps", "lidar_blocks_wywaut",
                           "lidar_id_south_nv", "benewah_lidar", "lidar_audit_mtwy", "r2_route_detail")),
                         "scripts/snowrecon_terrain.py", "scripts/snowrecon_lidar.py",
                         "data/snowrecon_return_definition_effect.csv"),
                        "return_definition.py --calibrate --sites N44-10,SR-OSA-B01,MP-01,N44-04,R93-1a6410910877 --lists all --max-new-tiles 3000"),
    P1_WHOLESITE: ((VIEW_FIRST, LANDUSE, CAPACITY_SOURCES, G02_22, "data/snowrecon_snowline.json",
                    "data/snowrecon_p1_wholesite.csv", "scripts/snowrecon_access_sources.json",
                    "scripts/snowrecon_site_rules_v3.json", "scripts/snowrecon_us_gates.json",
                    "scripts/snowrecon_moj2026.json",
                    *(f"scripts/snowrecon_{n}.py" for n in ("p1_wholesite", "hb035_tomamu", "verified_fringe",
                      "forest_review", "yubari_ring", "day1", "access", "lidar", "batch", "backlog_105",
                      "hb_discretion", "snowline", "capacity_frontier", "batch_rank"))),
                   "p1_wholesite.py --max-new-tiles 5000"),
    FOREST_REVIEW: ((BOOK95, CANDIDATE_BOOK, DECISIONS, HB035_TOMAMU, SWEETGRASS_NISEKO, VERIFIED_FRINGE,
                     SAPPORO_VERIFIED, YUBARI_RING, YUBARI_RING_CARDS, NISEKO_COAST, FURANO_RUSUTSU_FRINGE,
                     "docs/snowrecon_furano_verified_cards.json", "scripts/snowrecon_moj2026.json", POLICY,
                     "scripts/snowrecon_access_sources.json", "scripts/snowrecon_site_rules_v3.json", "scripts/snowrecon_us_gates.json",
                     *(f"data/snowrecon_{n}.csv" for n in ("forest_review", "sweetgrass_niseko", "verified_fringe",
                         "furano_verified", "sapporo_verified", "hb035_tomamu_blocks", "yubari_ring", "yubari_ring_review")),
                     *(f"scripts/snowrecon_{n}.py" for n in ("forest_review", "minyurin", "verified_fringe", "yubari_ring",
                         "access", "core", "forest", "lidar", "hb_discretion", "furano_rusutsu_fringe"))),
                    "forest_review.py --offline"),
    P1_BNB: ((P1_WHOLESITE, "scripts/snowrecon_p1_wholesite.py", REGISTRY_WORKLIST, VIEW_FIRST, LANDUSE, CAPACITY_SOURCES, G02_22, "data/snowrecon_snowline.json",
              "data/snowrecon_p1_bnb.csv", "scripts/snowrecon_access_sources.json",
              "scripts/snowrecon_site_rules_v3.json", "scripts/snowrecon_us_gates.json", "scripts/snowrecon_moj2026.json",
              *(f"scripts/snowrecon_{n}.py" for n in ("p1_bnb", "registry_worklist", "hb035_tomamu", "verified_fringe",
                "access", "lidar", "batch", "backlog_105", "hb_discretion", "snowline", "capacity_frontier", "batch_rank"))),
             "p1_bnb.py --sites 12 --max-evals 25000 --max-new-tiles 4000"),
    REGISTRY_WORKLIST: ((FOREST_REVIEW,
        "docs/snowrecon_access.json", "docs/snowrecon_story.json", "docs/snowrecon_view_first.json",
        "docs/snowrecon_candidate_book_v2.json", "docs/snowrecon_hb035_tomamu.json",
        "docs/snowrecon_lot_min.json", "docs/snowrecon_decisions.json", "docs/snowrecon_g02_22_resume.json",
        "docs/snowrecon_niseko_g02_22.json", "docs/snowrecon_fringe_g02_22.json",
        "docs/snowrecon_backlog_105.json", "docs/snowrecon_backlog_106.json", "data/snowrecon_batch.json",
        "docs/snowrecon_sweetgrass_niseko.json", "docs/snowrecon_discretion_sweep.json",
        "docs/snowrecon_furano_verified.json", "docs/snowrecon_verified_fringe.json",
        "docs/snowrecon_furano_verified_cards.json", "docs/snowrecon_sapporo_verified.json",
        "docs/snowrecon_yubari_ring_cards.json", "data/snowrecon_candidate_book.csv",
        "data/snowrecon_day1_lookup.csv", "data/snowrecon_discretion_sweep.csv",
        "data/snowrecon_discretion_sweep_pending_moj.csv", "data/snowrecon_furano_followup_pending_moj.csv",
        "data/snowrecon_furano_midlot_pending_moj.csv", "data/snowrecon_furano_rusutsu_fringe.csv",
        "data/snowrecon_furano_rusutsu_fringe_pending_moj.csv", "data/snowrecon_furano_verified.csv",
        "data/snowrecon_handoff_ashibetsu.csv", "data/snowrecon_handoff_backlog_105.csv",
        "data/snowrecon_handoff_backlog_106.csv", "data/snowrecon_handoff_batch.csv",
        "data/snowrecon_handoff_cache_complete.csv", "data/snowrecon_handoff_conditional.csv",
        "data/snowrecon_handoff_coverage.csv", "data/snowrecon_handoff_discretion.csv",
        "data/snowrecon_handoff_exclusions.csv", "data/snowrecon_handoff_fewlot.csv",
        "data/snowrecon_handoff_fringe.csv", "data/snowrecon_handoff_furano.csv",
        "data/snowrecon_handoff_lift_growth.csv", "data/snowrecon_handoff_lot_min.csv",
        "data/snowrecon_handoff_niseko.csv", "data/snowrecon_handoff_preview.csv",
        "data/snowrecon_handoff_rankoshi.csv", "data/snowrecon_handoff_rankoshi_finish.csv",
        "data/snowrecon_handoff_resume.csv", "data/snowrecon_handoff_skithrough_preview.csv",
        "data/snowrecon_handoff_view_clear.csv", "data/snowrecon_handoff_view_first.csv",
        "data/snowrecon_hb035_tomamu_blocks.csv", "data/snowrecon_niseko_coast_pending_moj.csv",
        "data/snowrecon_niseko_midlot.csv", "data/snowrecon_niseko_midlot_pending_moj.csv",
        "data/snowrecon_pending_moj_furano.csv", "data/snowrecon_pending_moj_niseko_ring.csv",
        "data/snowrecon_sapporo_verified.csv", "data/snowrecon_sweetgrass_niseko.csv",
        "data/snowrecon_verified_fringe.csv", "data/snowrecon_yubari_ring.csv",
        "data/snowrecon_yubari_ring_review.csv", "scripts/snowrecon_registry_worklist.py",
        "data/snowrecon_registry_worklist.csv",
    ), "registry_worklist.py --offline"),
    DAY1: ((NISEKO_COAST, FURANO_RUSUTSU_FRINGE, RING115, FEWLOT_FURANO, SAPPORO_FEWLOT_OPS,
            FURANO_FOLLOWUP, DISCRETION_SWEEP, FURANO_MIDLOT, NISEKO_MIDLOT, VERIFIED_FRINGE, FURANO_VERIFIED,
            BOOK95, CANDIDATE_BOOK, DECISIONS, HB035_TOMAMU, FLOOR_CURRENCY, DOYU_TABLE, POLICY, LANDUSE, VIEW_FIRST,
            "scripts/snowrecon_moj2026.json", "scripts/snowrecon_access_sources.json", "data/snowrecon_day1_lookup.csv",
            "scripts/snowrecon_site_rules_v3.json", "scripts/snowrecon_us_gates.json", "tests/fixtures/day1/synthetic.zip",
            *(f"scripts/snowrecon_{x}.py" for x in ("day1", "niseko_coast", "furano_rusutsu_fringe", "yubari_ring",
                "verified_fringe", "handoff_audit", "access", "minyurin", "hb_discretion", "batch", "core", "lidar", "bst"))),
            "day1.py --dry-run"),
    FURANO_RUSUTSU_FRINGE: ((RING115, VIEW_FIRST, FLOOR_CURRENCY, LANDUSE, DOYU_TABLE, POLICY,
                    YUBARI_RING, FEWLOT_FURANO, PERMITS, "data/snowrecon_snowline.json",
                    "data/snowrecon_furano_rusutsu_fringe_ledger.csv", "data/snowrecon_furano_rusutsu_fringe_pending_moj.csv",
                    "data/snowrecon_furano_rusutsu_fringe.csv", "scripts/snowrecon_site_rules_v3.json",
                    "scripts/snowrecon_access_sources.json", "scripts/snowrecon_us_gates.json",
                    *(f"scripts/snowrecon_{x}.py" for x in ("furano_rusutsu_fringe", "niseko_coast", "access", "verified_fringe",
                    "fewlot_niseko_ring", "niseko_midlot", "fewlot_furano", "hb_discretion", "batch", "lidar", "core", "tbar",
                    "bst", "handoff_audit", "sapporo_verified", "yubari_ring", "view_clear_dem1a", "view_first", "fringe_g02_22",
                    "components", "terrain", "scan", "landuse", "forest"))),
                    "furano_rusutsu_fringe.py --towns 三笠市,恵庭市,千歳市 --phase auto --max-new-tiles 5000"),
    NISEKO_COAST: ((RING115, SAPPORO_VERIFIED, HB035_TOMAMU, VIEW_FIRST, FLOOR_CURRENCY, LANDUSE, DOYU_TABLE, POLICY,
                    "data/snowrecon_niseko_coast_ledger.csv", "data/snowrecon_niseko_coast_pending_moj.csv",
                    "scripts/snowrecon_access_sources.json", "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
                    *(f"scripts/snowrecon_{x}.py" for x in ("niseko_coast", "access", "verified_fringe", "fewlot_niseko_ring",
                    "niseko_midlot", "fewlot_furano", "hb_discretion", "batch", "lidar", "core", "tbar", "bst", "handoff_audit"))),
                    "niseko_coast.py --phase auto --max-new-tiles 5000"),
    SAPPORO_VERIFIED: ((SAPPORO_VERIFIED_PACKET, SAPPORO_VERIFIED_LEDGER, VERIFIED_FRINGE,
                       "scripts/snowrecon_verified_fringe.py", "scripts/snowrecon_site_rules_v2.json", RING115, SAPPORO_FEWLOT_OPS,
                       AUDIT, FLOOR_CURRENCY, VIEW_FIRST, FEWLOT_FURANO, LANDUSE, PERMITS, RDCL, FRINGE_RDCL,
                       FURANO_ROADS_RDCL, RANKOSHI_MANIFEST, FRINGE, DOYU_TABLE, POLICY, "data/snowrecon_snowline.json",
                       "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
                       *(f"scripts/snowrecon_{x}.py" for x in ("sapporo_verified", "decision_deck", "niseko_midlot",
                       "fewlot_niseko_ring", "fewlot_furano", "view_clear_dem1a", "view_first", "handoff_audit",
                       "batch", "terrain", "lidar", "core", "route_layers", "tbar", "hb_discretion", "bst",
                       "scan", "landuse", "forest", "backlog_105", "components", "restation"))),
                       "sapporo_verified.py --wards all-with-g02-22-pass --towns 島牧村 --rejudge-steep 283 --max-new-tiles 6000"),
    SWEETGRASS_NISEKO: ((VIEW_FIRST, CACHE_COMPLETE, BACKLOG_105, VIEW_CLEAR, SKITHROUGH_PREVIEW, FEWLOT,
                         BOOK95, CANDIDATE_BOOK, RESUME, NISEKO_SEARCH, FRINGE, BACKLOG_106, LOT_MIN,
                         LIFT_GROWTH, DISCRETION_SWEEP, CURRENT_SEARCH, FEWLOT_FURANO, LANDUSE, PERMITS,
                         RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL, RANKOSHI_MANIFEST, G02_22, MESH, DOYU_TABLE,
                         "scripts/snowrecon_site_rules.json", "scripts/snowrecon_moj2026.json",
                         "scripts/snowrecon_us_gates.json", "data/snowrecon_snowline.json",
                         "data/snowrecon_sweetgrass_niseko.csv", "data/snowrecon_sweetgrass_niseko_all.csv",
                         *(f"scripts/snowrecon_{s}.py" for s in ("sweetgrass_niseko","discretion_sweep",
                           "skithrough_preview","route_layers","view_first","view_clear_dem1a","backlog_105",
                           "batch","bst","components","core","lidar","terrain","routes","scan","forest",
                           "japan","landuse","tbar","handoff_audit","hb_discretion","g02_22_resume",
                           "g02_22_search","pipeline","resorts","opportunity","snowline","parcels_src"))),
                        "sweetgrass_niseko.py --max-new-tiles 6000"),
    HB035_TOMAMU: ((HB035_BLOCKS, CANDIDATE_BOOK, "docs/snowrecon_access.json", CAPACITY_SOURCES,
                POLICY, FLOOR_CURRENCY, VIEW_FIRST, FURANO_FOLLOWUP, LANDUSE, RDCL, MINYURIN, DOYU_TABLE,
                "scripts/snowrecon_moj2026.json", "scripts/snowrecon_site_rules_v2.json", "scripts/snowrecon_us_gates.json",
                "data/snowrecon_snowline.json", *(f"scripts/snowrecon_{x}.py" for x in
                ("hb035_tomamu", "verified_fringe", "niseko_midlot", "fewlot_niseko_ring", "handoff_audit",
                 "capacity_new_sites", "candidate_book", "minyurin", "resorts", "furano_followup", "opportunity",
                 "view_clear_dem1a", "view_first", "hb_discretion", "batch", "bst", "lidar", "terrain",
                 "scan", "components", "route_layers", "restation", "tbar", "core"))),
                "hb035_tomamu.py --max-new-tiles 2500"),
    YUBARI_RING_CARDS: ((YUBARI_RING, "scripts/snowrecon_yubari_ring.py"),
                "yubari_ring.py --towns 夕張市,赤平市,美唄市,岩見沢市 --max-new-tiles 6000"),
    YUBARI_RING: ((VERIFIED_FRINGE, SWEETGRASS_NISEKO, "docs/snowrecon_access.json", "scripts/snowrecon_access_sources.json",
                "data/snowrecon_yubari_ring.csv", "data/snowrecon_yubari_ring_ledger.csv",
                "data/snowrecon_yubari_ring_review.csv", "scripts/snowrecon_site_rules_v3.json", POLICY, FLOOR_CURRENCY, VIEW_FIRST,
                FEWLOT_FURANO, FURANO_FOLLOWUP, NISEKO_MIDLOT, SAPPORO_FEWLOT_OPS, RING115, DISCRETION_SWEEP,
                PERMITS, LANDUSE, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL, RANKOSHI_MANIFEST, FRINGE, DOYU_TABLE,
                "scripts/snowrecon_moj2026.json", "scripts/snowrecon_site_rules_v2.json", "scripts/snowrecon_us_gates.json",
                "data/snowrecon_snowline.json", *(f"scripts/snowrecon_{x}.py" for x in
                ("yubari_ring", "verified_fringe", "access", "g02_22_resume", "tbar_decision", "cache_complete", "niseko_midlot", "fewlot_furano", "fewlot_niseko_ring", "handoff_audit",
                 "backlog_105", "view_clear_dem1a", "view_first", "hb_discretion", "batch", "bst", "lidar",
                 "terrain", "scan", "components", "route_layers", "restation", "tbar", "core"))),
                "yubari_ring.py --towns 夕張市,赤平市,美唄市,岩見沢市 --max-new-tiles 6000"),
    VERIFIED_FRINGE: ((VERIFIED_FRINGE_PACKET, VERIFIED_FRINGE_LEDGER, POLICY, FLOOR_CURRENCY, VIEW_FIRST,
                FEWLOT_FURANO, FURANO_FOLLOWUP, NISEKO_MIDLOT, SAPPORO_FEWLOT_OPS, RING115, DISCRETION_SWEEP,
                PERMITS, LANDUSE, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL, RANKOSHI_MANIFEST, FRINGE, DOYU_TABLE,
                "scripts/snowrecon_moj2026.json", "scripts/snowrecon_site_rules_v2.json", "scripts/snowrecon_us_gates.json",
                "data/snowrecon_snowline.json", *(f"scripts/snowrecon_{x}.py" for x in
                ("verified_fringe", "niseko_midlot", "fewlot_furano", "fewlot_niseko_ring", "handoff_audit",
                 "backlog_105", "view_clear_dem1a", "view_first", "hb_discretion", "batch", "bst", "lidar",
                 "terrain", "scan", "components", "route_layers", "restation", "tbar", "core"))),
                "verified_fringe.py --towns 富良野市,共和町,泊村,神恵内村,古平町 --sapporo-audit --max-new-tiles 6000"),
    NISEKO_MIDLOT: ((FEWLOT, DISCRETION_SWEEP, RING115, CACHE_COMPLETE, SKITHROUGH_PREVIEW, LIFT_GROWTH, LOT_POLICY,
               NISEKO_MIDLOT_PACKET, NISEKO_MIDLOT_PENDING, "scripts/snowrecon_us_gates.json",
               VIEW_CLEAR, VIEW_FIRST, BACKLOG_105, BACKLOG_106, FLOOR_CURRENCY, POLICY, GRID,
               BATCH, DECISIONS, CURRENT_CARDS, RESUME, NISEKO_SEARCH, FRINGE, FURANO_ROADS,
               CANDIDATE_BOOK, WHOLELOT, CAPACITY_NEW_SITES, RANKOSHI_RESUME, PERMITS, LANDUSE,
               RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL, RANKOSHI_MANIFEST, DOYU_TABLE,
               "data/snowrecon_snowline.json", *(f"scripts/snowrecon_{s}.py" for s in
               ("niseko_midlot", "hb_discretion", "handoff_audit", "tbar", "fringe_g02_22",
                "g02_22_resume", "fewlot_niseko_ring", "view_clear_dem1a", "view_first", "backlog_105", "outlines",
                "components", "bst", "batch", "lidar", "preview_search", "scan"))),
              "niseko_midlot.py --min-lots 4 --max-lots 6 --max-new-tiles 3500"),
    DISCRETION_SWEEP: ((SAPPORO_FEWLOT_OPS, VIEW_FIRST, CACHE_COMPLETE, BACKLOG_105, VIEW_CLEAR, SKITHROUGH_PREVIEW,
                        RING115, LOT_POLICY, POLICY, LANDUSE, DOYU_TABLE, "scripts/snowrecon_us_gates.json",
                        "data/snowrecon_discretion_sweep.csv", "data/snowrecon_discretion_sweep_pending_moj.csv",
                        *(f"scripts/snowrecon_{name}.py" for name in ("discretion_sweep", "hb_discretion",
                         "fewlot_niseko_ring", "backlog_105", "view_clear_dem1a", "view_first", "bst", "batch",
                         "components", "lidar", "handoff_audit", "fringe_g02_22", "g02_22_resume"))),
                       "discretion_sweep.py --max-new-tiles 2000"),
    RING115: ((VIEW_CLEAR, VIEW_FIRST, BACKLOG_105, BACKLOG_106, FLOOR_CURRENCY, POLICY, GRID,
               BATCH, DECISIONS, CURRENT_CARDS, RESUME, NISEKO_SEARCH, FRINGE, FURANO_ROADS,
               CANDIDATE_BOOK, WHOLELOT, CAPACITY_NEW_SITES, RANKOSHI_RESUME, PERMITS, LANDUSE,
               RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL, RANKOSHI_MANIFEST, DOYU_TABLE, RING115_CSV,
               "data/snowrecon_snowline.json", *(f"scripts/snowrecon_{s}.py" for s in
               ("fewlot_niseko_ring", "view_clear_dem1a", "view_first", "backlog_105", "outlines",
                "components", "bst", "batch", "lidar", "preview_search", "scan"))),
              "fewlot_niseko_ring.py --max-lots 3 --max-new-tiles 2500"),
    FEWLOT_FURANO: ((VIEW_CLEAR, BACKLOG_106, LIFT_GROWTH, SKITHROUGH_PREVIEW, BACKLOG_105, CACHE_COMPLETE, VIEW_FIRST, "scripts/snowrecon_tile_plan.py",
                      RANKOSHI_RESUME, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES, POLICY, GRID, FLOOR_CURRENCY,
                      BATCH, CURRENT_CARDS, DECISIONS, WHOLELOT, RESUME, NISEKO_SEARCH, FURANO_ROADS, FRINGE,
                      DECISION_PROOF, DOYU_TABLE, LANDUSE, PERMITS, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL,
                      G02_22, MESH, POLICY_REPORT, TBAR_DECISION, "scripts/snowrecon_us_gates.json",
                      "data/snowrecon_floor_check.json", "data/snowrecon_snowline.json", FEWLOT_FURANO_PACKET,
                      "docs/snowrecon_candidate_book.json", "scripts/snowrecon_moj2026.json",
                      *(f"scripts/snowrecon_{s}.py" for s in ("fewlot_furano", "view_clear_dem1a", "view_first", "backlog_105",
                        "cache_complete", "fringe_g02_22", "niseko_g02_22", "components",
                        "batch", "bst", "scan", "landuse", "resorts", "core", "lidar", "terrain",
                        "g02_22_search", "g02_22_resume", "hb_discretion", "restation", "handoff_audit",
                        "parcels_src", "coverage_bounds", "tbar", "routes", "forest", "permits", "snowline", "outlines", "japan", "opportunity", "tbar_decision", "bst_publish"))), "fewlot_furano.py --max-lots 3 --max-new-tiles 2500"),
    VIEW_CLEAR: ((ASHIBETSU, BACKLOG_105, CACHE_COMPLETE, VIEW_FIRST, "scripts/snowrecon_tile_plan.py",
                      RANKOSHI_RESUME, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES, POLICY, GRID, FLOOR_CURRENCY,
                      BATCH, CURRENT_CARDS, DECISIONS, WHOLELOT, RESUME, NISEKO_SEARCH, FURANO_ROADS, FRINGE,
                      DECISION_PROOF, DOYU_TABLE, LANDUSE, PERMITS, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL,
                      G02_22, MESH, POLICY_REPORT, TBAR_DECISION, "scripts/snowrecon_us_gates.json",
                      "data/snowrecon_floor_check.json", "data/snowrecon_snowline.json", VIEW_CLEAR_PACKET,
                      "docs/snowrecon_candidate_book.json", "scripts/snowrecon_moj2026.json",
                      *(f"scripts/snowrecon_{s}.py" for s in ("view_clear_dem1a", "view_first", "backlog_105",
                        "cache_complete", "fringe_g02_22", "niseko_g02_22", "components",
                        "batch", "bst", "scan", "landuse", "resorts", "core", "lidar", "terrain",
                        "g02_22_search", "g02_22_resume", "hb_discretion", "restation", "handoff_audit",
                        "parcels_src", "coverage_bounds", "tbar", "routes", "forest", "permits", "snowline"))), "view_clear_dem1a.py --max-new-tiles 3500"),
    FEWLOT: ((VIEW_CLEAR, BACKLOG_105, BACKLOG_106, LIFT_GROWTH, "scripts/snowrecon_fewlot.py", "scripts/snowrecon_view_first_sources.json", CACHE_COMPLETE, VIEW_FIRST, "scripts/snowrecon_tile_plan.py",
                   "scripts/snowrecon_view_first.py", "scripts/snowrecon_backlog_105.py", RANKOSHI_RESUME, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES, POLICY, GRID, FLOOR_CURRENCY,
                      BATCH, CURRENT_CARDS, DECISIONS, WHOLELOT, RESUME, NISEKO_SEARCH, FURANO_ROADS, FRINGE,
                      DECISION_PROOF, DOYU_TABLE, LANDUSE, PERMITS, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL,
                      G02_22, MESH, POLICY_REPORT, TBAR_DECISION, "scripts/snowrecon_us_gates.json",
                      "data/snowrecon_floor_check.json", "data/snowrecon_snowline.json", FEWLOT_PACKET,
                      "docs/snowrecon_candidate_book.json", "scripts/snowrecon_moj2026.json",
                      *(f"scripts/snowrecon_{s}.py" for s in ("cache_complete", "fringe_g02_22", "niseko_g02_22", "components",
                        "batch", "bst", "scan", "landuse", "resorts", "core", "lidar", "terrain",
                        "g02_22_search", "g02_22_resume", "hb_discretion", "restation", "handoff_audit",
                        "parcels_src", "coverage_bounds", "tbar", "routes", "forest", "permits", "snowline",
                        "preview_search", "japan", "bst_publish", "opportunity"))), "fewlot.py --max-lots 3 --max-new-tiles 2000"),
    BACKLOG_105: ((CACHE_COMPLETE, VIEW_FIRST, "scripts/snowrecon_tile_plan.py",
                   "scripts/snowrecon_view_first.py", "scripts/snowrecon_backlog_105.py", RANKOSHI_RESUME, RANKOSHI_MANIFEST, CAPACITY_NEW_SITES, POLICY, GRID, FLOOR_CURRENCY,
                      BATCH, CURRENT_CARDS, DECISIONS, WHOLELOT, RESUME, NISEKO_SEARCH, FURANO_ROADS, FRINGE,
                      DECISION_PROOF, DOYU_TABLE, LANDUSE, PERMITS, RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL,
                      G02_22, MESH, POLICY_REPORT, TBAR_DECISION, "scripts/snowrecon_us_gates.json",
                      "data/snowrecon_floor_check.json", "data/snowrecon_snowline.json", BACKLOG_105_PACKET,
                      "docs/snowrecon_candidate_book.json", "scripts/snowrecon_moj2026.json",
                      *(f"scripts/snowrecon_{s}.py" for s in ("cache_complete", "fringe_g02_22", "niseko_g02_22", "components",
                        "batch", "bst", "scan", "landuse", "resorts", "core", "lidar", "terrain",
                        "g02_22_search", "g02_22_resume", "hb_discretion", "restation", "handoff_audit",
                        "parcels_src", "coverage_bounds"))), "backlog_105.py --max-new-tiles 4000"),
    FRINGE: ((GRID, CURRENT_SEARCH, RESUME, FLOOR_CURRENCY, COVERAGE_BOUNDS, DECISION_PROOF,
              LANDUSE, PERMITS, DOYU_TABLE, RDCL, WHOLELOT, DECISIONS, POLICY_REPORT, TBAR_DECISION,
              BATCH, POLICY, CURRENT_CARDS, MESH, G02_22, FRINGE_PACKET, FRINGE_RDCL,
              "docs/snowrecon_candidate_book.json", "data/snowrecon_floor_check.json",
              "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
              "data/snowrecon_snowline.json",
              *(f"scripts/snowrecon_{k}.py" for k in ("fringe_g02_22", "opportunity", "g02_22_search",
                "g02_22_resume", "bst", "components", "restation", "lidar", "handoff_audit",
                "scan", "hb_discretion", "pinned_json", "niseko_g02_22", "coverage_bounds"))), "fringe_g02_22.py --groups rusutsu-south"),
    COVERAGE_BOUNDS: ((CURRENT_SEARCH, CURRENT_CARDS, DECISIONS, POLICY_REPORT, TBAR_DECISION,
                       DECISION_PROOF, FLOOR_CURRENCY, COMPONENTS, PIPELINE, SEEDS, TRIM, GRID,
                       DOYU_TABLE, MESH, G02_22, LANDUSE, PERMITS, "scripts/snowrecon_moj2026.json",
                       CAPACITY_SOURCES, "data/snowrecon_snowline.json", POLICY, BATCH,
                       "scripts/snowrecon_us_gates.json", "scripts/snowrecon_hb_discretion.py",
                       "scripts/snowrecon_coverage_bounds.py", COVERAGE_PACKET), "coverage_bounds.py"),
    "data/snowrecon_us_winter_access_3.json": ((
        "scripts/snowrecon_winter_access_3.py", "scripts/snowrecon_winter_access.py",
        "scripts/snowrecon_site_profiles.py", "data/snowrecon_us_r2_decision_table.json",
        "data/snowrecon_us_wy_terrain_first.json", "docs/snowrecon_us/alaska/anchorage.json",
    ), "winter_access_3.py"),
    **{f"docs/snowrecon_us/{deck}/winter_access.json": ((
        "scripts/snowrecon_winter_access.py", "scripts/snowrecon_site_profiles.py",
        f"docs/snowrecon_us/{deck}/index.json",
        *(("docs/snowrecon_us/mtidwy-assemblies/sites.json",) if deck=="mtidwy-assemblies" else ())),
        "winter_access.py build") for deck in ("mtidwy-assemblies","pnw-assemblies")},
    "docs/snowrecon_us/mt-assemblies-3/index.json": ((
        *(f"scripts/snowrecon_{s}.py" for s in ("mt_assemblies3", "public_contact", "mt_assemblies2", "nv_sweep", "mtidwy_assemblies", "mtidwy_recovery", "id_sweep",
            "mtid_gaps", "clearwater_mt", "clearwater", "swmt", "swan", "bigbelt", "inholdings",
            "terrain", "routes", "wyoming")), *US_GATE_INPUTS,
        *(f"docs/snowrecon_us/{d}/index.json" for d in ("clearwater", "mtidwy-recovery", "swmt",
            "mtidwy-assemblies", "swan-bigbelt", "garnet", "bigbelt-seam")),
        "scripts/snowrecon_public_contact.json", "docs/snowrecon_us/mt-assemblies-2/assemblies.json",
        "docs/snowrecon_us/mt-assemblies-2/seeds.json", "docs/snowrecon_us/clearwater/mt-fits.json",
        "docs/snowrecon_inholdings.json", "docs/snowrecon_us/colorado/montana-index.json",
        "docs/snowrecon_us/mtidwy-assemblies/seeds.json", "docs/snowrecon_us/mtidwy-assemblies/assemblies.json",
        "docs/snowrecon_us/wave2/plots.json", "docs/bitterroot/index.json",
        *(f"docs/snowrecon_us/mt-assemblies-3/{f}.json" for f in ("seeds","plan","report","assemblies","example"))),
        "mt_assemblies3.py build"),
    "docs/snowrecon_us/mt-assemblies-2/index.json": ((
        *(f"scripts/snowrecon_{s}.py" for s in ("mt_assemblies2", "nv_sweep", "mtidwy_assemblies", "mtidwy_recovery", "id_sweep",
            "mtid_gaps", "clearwater_mt", "clearwater", "swmt", "swan", "bigbelt", "inholdings",
            "terrain", "routes", "wyoming")), *US_GATE_INPUTS,
        *(f"docs/snowrecon_us/{d}/index.json" for d in ("clearwater", "mtidwy-recovery", "swmt",
            "mtidwy-assemblies", "swan-bigbelt", "garnet", "bigbelt-seam")),
        "docs/snowrecon_us/clearwater/mt-fits.json",
        "docs/snowrecon_inholdings.json", "docs/snowrecon_us/colorado/montana-index.json",
        "docs/snowrecon_us/mtidwy-assemblies/seeds.json", "docs/snowrecon_us/mtidwy-assemblies/assemblies.json",
        "docs/snowrecon_us/wave2/plots.json", "docs/bitterroot/index.json",
        *(f"docs/snowrecon_us/mt-assemblies-2/{f}.json" for f in ("seeds","plan","report","assemblies"))),
        "mt_assemblies2.py build"),
    "docs/snowrecon_us/mtidwy-assemblies/sites.json": ((
        "scripts/snowrecon_site_profiles.py", "docs/snowrecon_us/mtidwy-assemblies/index.json",
        "docs/snowrecon_us/mtidwy-assemblies/assemblies.json", *US_GATE_INPUTS), "site_profiles.py build"),
    "docs/snowrecon_us/mtidwy-assemblies/index.json": ((
        *(f"scripts/snowrecon_{s}.py" for s in ("mtidwy_assemblies", "mtidwy_recovery", "id_sweep",
            "mtid_gaps", "clearwater_mt", "clearwater", "swmt", "swan", "bigbelt", "inholdings",
            "terrain", "routes", "wyoming")), *US_GATE_INPUTS,
        *(f"docs/snowrecon_us/{d}/index.json" for d in ("clearwater", "id-sweep", "mtid-gaps",
            "payette", "panhandle", "swan-bigbelt", "garnet", "bigbelt-seam")),
        "docs/snowrecon_us/wave2/plots.json", "docs/bitterroot/index.json",
        *(f"docs/snowrecon_us/mtidwy-assemblies/{f}.json" for f in ("seeds","plan","report","assemblies"))),
        "mtidwy_assemblies.py build"),
    "docs/snowrecon_us/idwy-assemblies-2/index.json": ((
        *(f"scripts/snowrecon_{s}.py" for s in ("idwy_assemblies2", "mtidwy_assemblies", "mtidwy_recovery", "id_sweep",
            "mtid_gaps", "clearwater_mt", "clearwater", "swmt", "swan", "bigbelt", "inholdings",
            "terrain", "routes", "wyoming")), *US_GATE_INPUTS,
        *(f"docs/snowrecon_us/{d}/index.json" for d in ("clearwater", "id-sweep", "mtid-gaps",
            "payette", "panhandle", "swan-bigbelt", "garnet", "bigbelt-seam")),
        "docs/snowrecon_us/mtidwy-assemblies/assemblies.json", "docs/snowrecon_us/mtidwy-assemblies/seeds.json",
        "docs/snowrecon_inholdings.json", "docs/snowrecon_us/wyoming/screen.json",
        "docs/snowrecon_us/wy-ranch/index.json", "docs/snowrecon_us/mtidwy-recovery/index.json",
        "docs/snowrecon_us/bear-river/plots.json", "docs/snowrecon_us/id-sweep/sources.json",
        "docs/snowrecon_us/mtid-gaps/sources.json", "docs/snowrecon_us/wave2/plots.json", "docs/bitterroot/index.json",
        *(f"docs/snowrecon_us/idwy-assemblies-2/{f}.json" for f in ("seeds","plan","report","assemblies"))),
        "idwy_assemblies2.py build"),
    "docs/snowrecon_us/mtidwy-recovery/index.json": (("scripts/snowrecon_mtidwy_recovery.py",
        "scripts/snowrecon_clearwater.py", "scripts/snowrecon_clearwater_mt.py",
        "scripts/snowrecon_swmt.py", "scripts/snowrecon_bigbelt.py", "scripts/snowrecon_swan.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot_evidence.py",
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", *US_GATE_INPUTS,
        "docs/bitterroot/evidence/base_usfs.json", "docs/bitterroot/evidence/index.json",
        *(f"docs/snowrecon_us/mtidwy-recovery/{s}.json" for s in ("coverage","audit","report"))),
        "mtidwy_recovery.py build"),
    "docs/snowrecon_us/nv-sweep/index.json": (("scripts/snowrecon_nv_sweep.py",
        "scripts/snowrecon_clearwater.py", "scripts/snowrecon_clearwater_mt.py",
        "scripts/snowrecon_swmt.py", "scripts/snowrecon_bigbelt.py", "scripts/snowrecon_swan.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py",
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", *US_GATE_INPUTS,
        "docs/nevada/index.json", "docs/snowrecon_us/carson/index.json", PLOTS,
        "docs/snowrecon_us/snake-schell/plots.json", "docs/snowrecon_us/truckee/plots.json",
        *("docs/snowrecon_us/nv-sweep/" + f for f in ("fits.json", "plan.json", "report.json", "masks"))),
        "nv_sweep.py scan"),
    "docs/snowrecon_us/pnw-sweep/index.json": (("scripts/snowrecon_pnw_sweep.py",
        "scripts/snowrecon_clearwater.py", "scripts/snowrecon_clearwater_mt.py",
        "scripts/snowrecon_swmt.py", "scripts/snowrecon_bigbelt.py", "scripts/snowrecon_swan.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py",
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", *US_GATE_INPUTS,
        *(f"scripts/snowrecon_{s}.py" for s in ("east_or", "warners", "south_cascades", "central_cascades", "wa_west")),
        PLOTS, *(f"docs/snowrecon_us/{s}/index.json" for s in ("east-or", "warners-east-cascades",
            "south-cascades", "central-cascades", "wa-west")),
        *(f"docs/snowrecon_us/pnw-sweep/{s}.json" for s in ("fits", "report", "sources", "mask"))),
        "pnw_sweep.py"),
    "docs/snowrecon_us/clearwater/index.json": (("scripts/snowrecon_clearwater.py",
        "scripts/snowrecon_clearwater_mt.py", "scripts/snowrecon_swmt.py", "scripts/snowrecon_bigbelt.py",
        "scripts/snowrecon_swan.py", "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py",
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", *US_GATE_INPUTS,
        *("docs/snowrecon_us/clearwater/" + f + ".json" for f in ("fits", "report", "sources", "mt-fits", "mt-mask"))),
        "clearwater.py build"),
    "docs/snowrecon_us/mtid-gaps/index.json": (("scripts/snowrecon_mtid_gaps.py", "scripts/snowrecon_clearwater.py",
        "scripts/snowrecon_panhandle.py", "scripts/snowrecon_wave2.py",
        "scripts/snowrecon_clearwater_mt.py", "scripts/snowrecon_swmt.py", "scripts/snowrecon_bigbelt.py",
        "scripts/snowrecon_swan.py", "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py",
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", *US_GATE_INPUTS,
        *("docs/snowrecon_us/mtid-gaps/" + f + ".json" for f in ("fits", "report", "sources"))),
        "mtid_gaps.py build"),
    ASHIBETSU: ((GRID, CURRENT_SEARCH, RESUME, FLOOR_CURRENCY, COVERAGE_BOUNDS, DECISION_PROOF,
                 LANDUSE, PERMITS, DOYU_TABLE, RDCL, WHOLELOT, DECISIONS, POLICY_REPORT, TBAR_DECISION,
                 BATCH, POLICY, CURRENT_CARDS, MESH, G02_22, NISEKO_SEARCH, ASHIBETSU_PACKET,
                 "docs/snowrecon_candidate_book.json", "data/snowrecon_floor_check.json",
                 "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
                 "data/snowrecon_snowline.json",
                 *(f"scripts/snowrecon_{k}.py" for k in ("ashibetsu_g02_22", "tile_plan", "opportunity",
                   "g02_22_search", "g02_22_resume", "bst", "components", "restation", "lidar", "handoff_audit",
                   "scan", "hb_discretion", "niseko_g02_22", "coverage_bounds"))), "ashibetsu_g02_22.py --survey-only"),
    "docs/snowrecon_us/id-sweep/index.json": (("scripts/snowrecon_id_sweep.py", "scripts/snowrecon_clearwater.py",
        "scripts/snowrecon_panhandle.py", "scripts/snowrecon_wave2.py",
        "scripts/snowrecon_clearwater_mt.py", "scripts/snowrecon_swmt.py", "scripts/snowrecon_bigbelt.py",
        "scripts/snowrecon_swan.py", "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py",
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", *US_GATE_INPUTS,
        *("docs/snowrecon_us/id-sweep/" + f + ".json" for f in ("fits", "report", "sources"))),
        "id_sweep.py"),
    FRONTIER: ((BATCH, DECISIONS, POLICY_REPORT, *CAPACITY_INPUTS), "capacity_frontier.py --sites verified,graded,tbar-flag"),
    CAPACITY_NEW_SITES: (
        (RESUME, WHOLELOT, CURRENT_CARDS, NISEKO_SEARCH, FRINGE, FRONTIER, *CAPACITY_INPUTS,
         *(f"scripts/snowrecon_{k}.py" for k in ("capacity_new_sites", "capacity_frontier",
           "batch_rank", "decision_deck", "resorts", "batch", "bst", "lidar", "core"))),
        "capacity_new_sites.py"),
    CAPACITY_AREAS: ((FRONTIER, *CAPACITY_INPUTS), "capacity_frontier.py --areas belt --top 20"),
    DECISIONS: ((BATCH, POLICY_REPORT, HANDOFF_AUDIT, PREVIEW_CSV, AUDIT, MESH, LANDUSE,
                 DECISION_PROOF, "scripts/snowrecon_batch_ids.json", "scripts/snowrecon_moj2026.json",
                 TBAR_DECISION, "scripts/snowrecon_tbar_seeds.json",
                 "data/snowrecon_handoff_batch.csv", *DECISION_OVERLAYS), "decision_deck.py"),
    "data/snowrecon_us_snodas_truth_west.json": ((*US_GATE_INPUTS, "scripts/snowrecon_snodas.py",
        "scripts/snowrecon_snodas_truth_west.py", "scripts/snowrecon_east_or.py",
        "scripts/snowrecon_pnw_sweep.py", "docs/nevada/report.json", "docs/nevada/index.json",
        "docs/snowrecon_us/pnw-sweep/fits.json", "docs/snowrecon_us/nv-sweep/fits.json",
        "docs/snowrecon_us/or-gaps/shadow.json", "docs/snowrecon_us/east-or/index.json",
        "docs/snowrecon_us/pnw-sweep/index.json", "docs/snowrecon_us/pnw-assemblies/index.json",
        "docs/snowrecon_us/orwa-assemblies-2/index.json"), "snodas_truth_west.py"),
    "docs/nevada/index.json": (("scripts/snowrecon_nevada.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", PLOTS), "nevada.py"),
    "docs/snowrecon_inholdings.json": (("scripts/snowrecon_inholdings.py", *US_GATE_INPUTS,
                                         "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py"), "inholdings.py"),
    "docs/bitterroot/index.json": (("scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS),
                                    "bitterroot.py ~/.cache/snowrecon/bitterroot"),
    "data/snowrecon_us_snodas_truth.json": ((*US_GATE_INPUTS, "scripts/snowrecon_snodas.py",
        "scripts/snowrecon_snodas_truth.py", "scripts/snowrecon_mtid_gaps.py",
        "scripts/snowrecon_inholdings.py", "data/snowrecon_us_ladder_validation.json",
        "docs/snowrecon_us/mtid-gaps/shadow.json", "docs/snowrecon_us/clearwater/mt-fits.json",
        "docs/snowrecon_us/id-sweep/fits.json", "docs/snowrecon_us/wy-sweep/fits.json",
        "docs/snowrecon_us/clearwater/fits.json", "docs/snowrecon_us/wy-sweep/idaho/fits.json"),
        "snodas_truth.py"),
    "data/snowrecon_us_ladder_validation.json": ((*US_GATE_INPUTS, "scripts/snowrecon_ladder_controls.py",
        "scripts/snowrecon_ladder_validation.py", "scripts/snowrecon_inholdings.py",
        "data/snowrecon_us_calibration.json", "docs/bitterroot/index.json"), "ladder_validation.py"),
    "data/snowrecon_ladder_controls.json": ((*US_GATE_INPUTS, "scripts/snowrecon_ladder_controls.py",
        "data/snowrecon_us_calibration.json"), "ladder_controls.py ~/.cache/snowrecon/us-controls"),
    "data/snowrecon_us_calibration.json": ((*US_GATE_INPUTS, "docs/bitterroot/index.json",
                                           "docs/snowrecon_inholdings.json", "docs/snowrecon_terrain.json"),
                                          "us_gates.py ~/.cache/snowrecon/us-controls"),
    HONSHU_RESORTS: ((PLOTS, "data/snowrecon_decks.json", "scripts/snowrecon_moj2026.json",
                      "scripts/snowrecon_honshu_swarm_a_sources.json", "scripts/snowrecon_honshu_swarm_a_lifts.json",
                      MESH, "data/snowrecon_snowline.json", "docs/snowrecon_routes"), "honshu_swarm_a.py all"),
    FURANO_VERIFIED: ((FURANO_VERIFIED_PACKET, FURANO_VERIFIED_LEDGER, FURANO_VERIFIED_CARDS,
                     FURANO_MIDLOT, DISCRETION_SWEEP, NISEKO_MIDLOT,
                     "scripts/snowrecon_furano_verified.py", "scripts/snowrecon_niseko_midlot.py",
                     "scripts/snowrecon_fewlot_niseko_ring.py", "scripts/snowrecon_cache_complete.py",
                     "scripts/snowrecon_restation.py", "scripts/snowrecon_parcel_compare.py", FEWLOT_FURANO, FURANO_FOLLOWUP, CANDIDATE_BOOK,
                     "scripts/snowrecon_furano_midlot.py", "scripts/snowrecon_furano_followup.py",
                     "scripts/snowrecon_route_layers.py", "scripts/snowrecon_sapporo_fewlot_ops.py",
                     "scripts/snowrecon_lot_policy.json", "scripts/snowrecon_fewlot_furano.py",
                     POLICY, VIEW_FIRST, BACKLOG_105, BACKLOG_106, SKITHROUGH_PREVIEW, LIFT_GROWTH, VIEW_CLEAR,
                     FURANO_ROADS, LANDUSE, BATCH, CURRENT_CARDS, DECISIONS, RESUME, RANKOSHI_RESUME, WHOLELOT,
                     NISEKO_SEARCH, FRINGE, CAPACITY_NEW_SITES, TBAR_DECISION, G02_22, MESH, FLOOR_CURRENCY,
                     DECISION_PROOF, PERMITS, DOYU_TABLE, RDCL, FRINGE_RDCL, FURANO_ROADS_RDCL, RANKOSHI_MANIFEST,
                     "data/snowrecon_snowline.json", "docs/snowrecon_candidate_book.json",
                     "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
                     *(f"scripts/snowrecon_{n}.py" for n in ("view_first","view_clear_dem1a","backlog_105",
                        "batch","bst","components","core","lidar","terrain","routes","scan","forest","outlines",
                        "japan","landuse","lift_growth","tbar","tbar_decision","handoff_audit","hb_discretion",
                        "g02_22_resume","resorts","opportunity","snowline"))),
                     "furano_verified.py --towns 美瑛町,上富良野町,中富良野町,南富良野町,占冠村,新得町 --audit-amx --max-new-tiles 6000"),
    FURANO_MIDLOT: ((FURANO_MIDLOT_PACKET, FEWLOT_FURANO, FURANO_FOLLOWUP, CANDIDATE_BOOK,
                     "scripts/snowrecon_furano_midlot.py", "scripts/snowrecon_furano_followup.py",
                     "scripts/snowrecon_route_layers.py", "scripts/snowrecon_sapporo_fewlot_ops.py",
                     "scripts/snowrecon_lot_policy.json", "scripts/snowrecon_fewlot_furano.py",
                     POLICY, VIEW_FIRST, BACKLOG_105, BACKLOG_106, SKITHROUGH_PREVIEW, LIFT_GROWTH, VIEW_CLEAR,
                     FURANO_ROADS, LANDUSE, BATCH, CURRENT_CARDS, DECISIONS, RESUME, RANKOSHI_RESUME, WHOLELOT,
                     NISEKO_SEARCH, FRINGE, CAPACITY_NEW_SITES, TBAR_DECISION, G02_22, MESH, FLOOR_CURRENCY,
                     DECISION_PROOF, PERMITS, DOYU_TABLE, RDCL, FRINGE_RDCL, FURANO_ROADS_RDCL, RANKOSHI_MANIFEST,
                     "data/snowrecon_snowline.json", "docs/snowrecon_candidate_book.json",
                     "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
                     *(f"scripts/snowrecon_{n}.py" for n in ("view_first","view_clear_dem1a","backlog_105",
                        "batch","bst","components","core","lidar","terrain","routes","scan","forest","outlines",
                        "japan","landuse","lift_growth","tbar","tbar_decision","handoff_audit","hb_discretion",
                        "g02_22_resume","resorts","opportunity","snowline"))),
                     "furano_midlot.py --min-lots 4 --max-lots 6 --max-new-tiles 3500"),
    FURANO_FOLLOWUP: ((FURANO_FOLLOWUP_PACKET, POLICY, VIEW_FIRST, LANDUSE, CAPACITY_SOURCES, FLOOR_CURRENCY, RDCL, FRINGE_RDCL, FURANO_ROADS_RDCL, RANKOSHI_MANIFEST,
                       BATCH, CURRENT_CARDS, DECISIONS, RESUME, RANKOSHI_RESUME, WHOLELOT,
                       NISEKO_SEARCH, FRINGE, FURANO_ROADS, LIFT_GROWTH, BACKLOG_106, BACKLOG_105,
                       SKITHROUGH_PREVIEW, VIEW_CLEAR, CAPACITY_NEW_SITES, TBAR_DECISION, G02_22,
                       MESH, PERMITS, DOYU_TABLE, DECISION_PROOF, "docs/snowrecon_candidate_book.json",
                       "data/snowrecon_snowline.json", "data/snowrecon_floor_check.json",
                       "scripts/snowrecon_lot_policy.json", "scripts/snowrecon_us_gates.json",
                       *(f"scripts/snowrecon_{name}.py" for name in ("furano_followup","backlog_105",
                           "components","outlines","landuse","forest","restation","handoff_audit",
                           "fringe_g02_22","g02_22_resume","g02_22_search","japan","snowline","hb_discretion","sapporo_fewlot_ops",
                           "candidate_ops","capacity_new_sites","candidate_book","route_layers","batch_rank","view_first",
                           "view_clear_dem1a","batch","bst","lidar","tbar","core","routes","scan","lift_growth","resorts"))),
                      "furano_followup.py --max-new-tiles 800 --max-total-lots 5"),
    SAPPORO_FEWLOT_OPS: ((RING115, "scripts/snowrecon_fewlot_niseko_ring.py",
                        VIEW_FIRST, POLICY, LANDUSE, PERMITS, CAPACITY_SOURCES, CANDIDATE_BOOK,
                        RDCL, FURANO_ROADS_RDCL, FRINGE_RDCL, FRINGE, RANKOSHI_MANIFEST,
                        "data/snowrecon_snowline.json", G02_22, DOYU_TABLE,
                        *(f"docs/snowrecon_sapporo_fewlot_ops/{key}.geojson" for key in SAPPORO_HASHES),
                        *(f"scripts/snowrecon_{name}.py" for name in (
                            "sapporo_fewlot_ops", "candidate_ops", "candidate_book", "route_layers",
                            "capacity_new_sites", "batch_rank", "view_first", "view_clear_dem1a",
                            "backlog_105", "lift_growth", "components", "bst", "batch", "core", "scan",
                            "tbar", "lidar", "routes", "resorts", "g02_22_resume", "fringe_g02_22"))),
                        "sapporo_fewlot_ops.py --max-total-lots 5 --max-new-tiles 1500"),
    CANDIDATE_OPS: ((CAPACITY_NEW_SITES, VIEW_FIRST, RESUME, WHOLELOT, NISEKO_SEARCH, FRINGE,
                     "scripts/snowrecon_moj2026.json", *(f"docs/snowrecon_candidate_ops/{name}.geojson" for name in CANDIDATE_OPS_IDS),
                     *(f"scripts/snowrecon_{name}.py" for name in (
                         "candidate_ops", "capacity_new_sites", "view_first", "route_layers", "routes",
                         "core", "terrain", "lidar", "bst", "tbar", "trim", "handoff_audit"))),
                    "candidate_ops.py"),
    ROUTE_LAYERS: ((DECISIONS, TBAR_DECISION, FLOOR_CURRENCY, "scripts/snowrecon_batch_ids.json",
                    "scripts/snowrecon_tbar_seeds.json", "scripts/snowrecon_moj2026.json",
                    "scripts/snowrecon_tbar.py", "scripts/snowrecon_lidar.py", "scripts/snowrecon_terrain.py",
                    "scripts/snowrecon_route_layers.py", BATCH), "route_layers.py"),
    WHOLELOT: ((BATCH, TRIM, COMPONENTS, RESTATION, RETURN_SCALE, PIPELINE, TBAR_DECISION,
                DECISIONS, PREVIEW_SEARCH, FLOOR_CURRENCY, CURRENT_SEARCH, "scripts/snowrecon_us_gates.json",
                SEEDS, DECISION_PROOF, "scripts/snowrecon_batch_ids.json", "scripts/snowrecon_moj2026.json",
                "scripts/snowrecon_hokkaido_wholelot.py", "scripts/snowrecon_hb_discretion.py",
                LANDUSE, PERMITS), "hokkaido_wholelot.py --region hokkaido --retest"),
    CURRENT_CARDS: ((CURRENT_SEARCH, DECISIONS, BATCH, HANDOFF_AUDIT, "scripts/snowrecon_us_gates.json",
                     "scripts/snowrecon_batch_ids.json", FLOOR_CURRENCY, DECISION_PROOF,
                     "scripts/snowrecon_moj2026.json", CAPACITY_SOURCES), "current_cards.py"),
    RANKOSHI_FINISH: ((CURRENT_SEARCH, CURRENT_CARDS, BATCH, DECISIONS, TBAR_DECISION, DECISION_PROOF,
                     FLOOR_CURRENCY, POLICY, G02_22, LANDUSE, PERMITS, "scripts/snowrecon_moj2026.json",
                     "scripts/snowrecon_us_gates.json", "scripts/snowrecon_hb_discretion.py",
                     "scripts/snowrecon_g02_22_resume.py", GRID, RESUME, WHOLELOT, COVERAGE_BOUNDS, AUDIT,
                     "data/snowrecon_snowline.json", "scripts/snowrecon_niseko_g02_22.py",
                     "scripts/snowrecon_coverage_bounds.py", NISEKO_SEARCH,
                     "docs/snowrecon_candidate_book.json", "scripts/snowrecon_restation.py",
                     "scripts/snowrecon_rankoshi_resume.py", RANKOSHI_RESUME,
                     "scripts/snowrecon_rankoshi_finish.py", FINISH_PACKET),
                    "rankoshi_finish.py"),
    RANKOSHI_RESUME: ((CURRENT_SEARCH, CURRENT_CARDS, BATCH, DECISIONS, TBAR_DECISION, DECISION_PROOF,
                     FLOOR_CURRENCY, POLICY, G02_22, LANDUSE, PERMITS, "scripts/snowrecon_moj2026.json",
                     "scripts/snowrecon_us_gates.json", "scripts/snowrecon_hb_discretion.py",
                     "scripts/snowrecon_g02_22_resume.py", GRID, RESUME, WHOLELOT, COVERAGE_BOUNDS, AUDIT,
                     "data/snowrecon_snowline.json", "scripts/snowrecon_niseko_g02_22.py",
                     "scripts/snowrecon_coverage_bounds.py", NISEKO_SEARCH,
                     "docs/snowrecon_candidate_book.json", "scripts/snowrecon_restation.py",
                     "scripts/snowrecon_rankoshi_resume.py", RANKOSHI_PACKET, RANKOSHI_MANIFEST),
                    "rankoshi_resume.py"),
    FURANO_ROADS: ((GRID, CURRENT_SEARCH, RESUME, FLOOR_CURRENCY, COVERAGE_BOUNDS, DECISION_PROOF,
              LANDUSE, PERMITS, DOYU_TABLE, RDCL, WHOLELOT, DECISIONS, POLICY_REPORT, TBAR_DECISION,
              BATCH, POLICY, CURRENT_CARDS, MESH, G02_22, FURANO_ROADS_PACKET, FURANO_ROADS_RDCL,
              "data/snowrecon_floor_check.json",
              "scripts/snowrecon_moj2026.json", "scripts/snowrecon_us_gates.json",
              "data/snowrecon_snowline.json",
              *(f"scripts/snowrecon_{k}.py" for k in ("furano_roads", "opportunity", "g02_22_search",
                "g02_22_resume", "bst", "components", "restation", "lidar", "handoff_audit",
                "scan", "hb_discretion", "pinned_json"))), "furano_roads.py --groups furano-core,minami"),
    NISEKO_SEARCH: ((CURRENT_SEARCH, CURRENT_CARDS, BATCH, DECISIONS, TBAR_DECISION, DECISION_PROOF,
                     FLOOR_CURRENCY, POLICY, G02_22, LANDUSE, PERMITS, "scripts/snowrecon_moj2026.json",
                     "scripts/snowrecon_us_gates.json", "scripts/snowrecon_hb_discretion.py",
                     "scripts/snowrecon_g02_22_resume.py", GRID, RESUME, WHOLELOT, COVERAGE_BOUNDS, AUDIT,
                     "data/snowrecon_snowline.json", "scripts/snowrecon_niseko_g02_22.py",
                     "scripts/snowrecon_coverage_bounds.py", NISEKO_PACKET), "niseko_g02_22.py"),
    RESUME: ((CURRENT_SEARCH, CURRENT_CARDS, BATCH, DECISIONS, TBAR_DECISION, DECISION_PROOF,
              FLOOR_CURRENCY, POLICY, G02_22, LANDUSE, PERMITS, "scripts/snowrecon_moj2026.json",
              "scripts/snowrecon_us_gates.json", "scripts/snowrecon_hb_discretion.py",
              "scripts/snowrecon_g02_22_resume.py", RESUME_PACKET), "g02_22_resume.py"),
    CURRENT_SEARCH: ((GRID, BATCH, LANDUSE, PERMITS, PLOTS, POLICY, POLICY_REPORT, TBAR_DECISION,
                      DOYU_TABLE, SEEDS, "scripts/snowrecon_moj2026.json", FLOOR_CURRENCY,
                      G02_22, AUDIT, DECISION_PROOF), "g02_22_search.py"),
    "docs/snowrecon_honshu_snowbelt.json": (("scripts/snowrecon_honshu_snowbelt.py", "scripts/snowrecon_honshu_snowbelt_sources.json", "data/snowrecon_snowline.json", "docs/snowrecon_honshu_snowbelt_packet.csv"), "honshu_snowbelt.py publish"),
    "docs/snowrecon_honshu_corridors_a.json": (("scripts/snowrecon_honshu_corridors.py", "scripts/snowrecon_honshu_corridors_sources.json", "scripts/snowrecon_honshu_snowbelt_sources.json", "docs/snowrecon_honshu_snowbelt.json", "scripts/snowrecon_honshu_swarm_a_lifts.json", "data/snowrecon_snowline.json", "docs/snowrecon_honshu_corridors_a_packet.csv"), "honshu_corridors.py"),
    "docs/snowrecon_honshu_mojgaps.json": (("scripts/snowrecon_honshu_mojgaps.py", "scripts/snowrecon_honshu_mojgaps_sources.json", "docs/snowrecon_honshu_corridors_a.json", "docs/snowrecon_honshu_swarm_a.json", "scripts/snowrecon_honshu_swarm_a_lifts.json", "docs/snowrecon_lifts", "data/snowrecon_tbar.json", "docs/snowrecon_honshu_mojgaps_packet.csv"), "honshu_mojgaps.py publish"),
    "docs/snowrecon_honshu_gassan.json": (("scripts/snowrecon_honshu_gassan.py", "scripts/snowrecon_honshu_gassan_sources.json", "scripts/snowrecon_honshu_corridors.py", "scripts/snowrecon_honshu_snowbelt.py", "docs/snowrecon_honshu_snowbelt.json", "scripts/snowrecon_honshu_swarm_a_lifts.json", "data/snowrecon_snowline.json", "docs/snowrecon_honshu_gassan_packet.csv"), "honshu_gassan.py"),
    "docs/snowrecon_sugawa_resort_history.json": ((
        "scripts/snowrecon_sugawa_resort_history.py", "scripts/snowrecon_sugawa_resort_history_sources.json",
        "scripts/snowrecon_honshu_belt_sweep.py", "scripts/snowrecon_honshu_sweep.py",
        "scripts/snowrecon_honshu_order.py", "scripts/snowrecon_honshu_amx.py"), "sugawa_resort_history.py"),
    "docs/snowrecon_sugawa_canopy.json": ((
        "docs/snowrecon_honshu_belt_sweep.json", "scripts/snowrecon_sugawa_canopy.py",
        "scripts/snowrecon_sugawa_canopy_sources.json", "scripts/snowrecon_tsukioka_canopy.py",
        "scripts/snowrecon_tsukioka.py", "scripts/snowrecon_honshu_belt_sweep.py",
        "scripts/snowrecon_honshu_belt_sweep_sources.json", "scripts/snowrecon_honshu_sweep.py",
        "scripts/snowrecon_honshu_amx.py", "scripts/snowrecon_routes.py", "scripts/snowrecon_terrain.py",
        HONSHU_GATES), "sugawa_canopy.py"),
    "docs/snowrecon_sugawa_access_staged.json": ((
        "docs/snowrecon_honshu_belt_sweep.json", "scripts/snowrecon_sugawa.py",
        "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json"), "sugawa.py stage"),
    "docs/snowrecon_honshu_amx_belt.json": (("scripts/snowrecon_honshu_amx_belt.py",
        "docs/snowrecon_honshu_amx_belt", "scripts/snowrecon_honshu_amx_belt_sources.json", "scripts/snowrecon_honshu_amx.py",
        "scripts/snowrecon_honshu_sweep.py", "scripts/snowrecon_honshu_belt_sweep.py",
        "scripts/snowrecon_honshu_rules.py", "scripts/snowrecon_honshu_dem5a.py",
        "scripts/snowrecon_honshu_snowbelt.py", "scripts/snowrecon_honshu_closed.py",
        "docs/snowrecon_honshu_closed.json", "scripts/snowrecon_access.py",
        "scripts/snowrecon_access_sources.json", "data/snowrecon_snowline.json",
        "scripts/snowrecon_honshu_snowbelt_sources.json"), "honshu_amx_belt.py publish"),
    "docs/snowrecon_honshu_amx_south.json": (("scripts/snowrecon_honshu_amx_south.py",
        "scripts/snowrecon_honshu_amx_belt.py",
        "docs/snowrecon_honshu_amx_south", "scripts/snowrecon_honshu_amx_south_sources.json", "scripts/snowrecon_honshu_amx.py",
        "scripts/snowrecon_honshu_sweep.py", "scripts/snowrecon_honshu_belt_sweep.py",
        "scripts/snowrecon_honshu_rules.py", "scripts/snowrecon_honshu_dem5a.py",
        "scripts/snowrecon_honshu_snowbelt.py", "scripts/snowrecon_honshu_closed.py",
        "docs/snowrecon_honshu_closed.json", "scripts/snowrecon_access.py",
        "scripts/snowrecon_access_sources.json", "data/snowrecon_snowline.json",
        "scripts/snowrecon_honshu_snowbelt_sources.json"), "honshu_amx_south.py publish"),
    "docs/snowrecon_honshu_amx_nearmiss.json": ((
        "scripts/snowrecon_honshu_amx_nearmiss.py", "scripts/snowrecon_honshu_amx_nearmiss_sources.json",
        "docs/snowrecon_honshu_amx_belt.json", "docs/snowrecon_honshu_amx_south.json",
        "scripts/snowrecon_honshu_amx_belt_sources.json", "scripts/snowrecon_honshu_amx_south_sources.json",
        "scripts/snowrecon_honshu_amx_belt.py", "scripts/snowrecon_honshu_amx_south.py",
        "scripts/snowrecon_honshu_amx.py", "scripts/snowrecon_honshu_dem5a.py",
        "scripts/snowrecon_honshu_sweep.py", "scripts/snowrecon_honshu_rules.py",
        "scripts/snowrecon_honshu_belt_sweep.py", "scripts/snowrecon_honshu_resume.py",
        "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json",
        "data/snowrecon_snowline.json"), "honshu_amx_nearmiss.py publish"),
    "docs/snowrecon_honshu_reopen.json": (("docs/snowrecon_honshu_amx_nearmiss.json",
        "scripts/snowrecon_honshu_reopen.py",
        "docs/snowrecon_honshu_amx_belt.json", "docs/snowrecon_honshu_amx_south.json",
        "scripts/snowrecon_honshu_reopen_queue.json", "scripts/snowrecon_honshu_reopen_sources.json",
        "scripts/snowrecon_moj2026.json", "scripts/snowrecon_honshu_swarm_a_sources.json",
        "scripts/snowrecon_honshu_belt_sweep_sources.json", "scripts/snowrecon_sugawa_sources.json",
        "docs/snowrecon_honshu_closed.json", "docs/snowrecon_honshu_retry.json",
        "docs/snowrecon_honshu_sweep.json", "docs/snowrecon_honshu_swarm_a.json",
        "docs/snowrecon_honshu_cardlots.json", "docs/snowrecon_honshu_closeout.json"), "honshu_reopen.py queue"),
    "docs/snowrecon_honshu_closeout.json": ((POLICY, "data/snowrecon_snowline.json",
        "scripts/snowrecon_sugawa.py", "docs/snowrecon_sugawa_access_staged.json",
        "docs/snowrecon_sugawa_resort_history.json", "docs/snowrecon_sugawa_canopy.json",
        "docs/snowrecon_honshu_actions.csv", "docs/snowrecon_honshu_tsukioka_actions.csv",
        "scripts/snowrecon_honshu_closeout.py", "scripts/snowrecon_honshu_amx_sources.json",
        HONSHU_LEDGER, "docs/snowrecon_honshu_sweep.json", "docs/snowrecon_honshu_belt_sweep.json",
        "docs/snowrecon_honshu_amx.json", HONSHU_CLOSED, "docs/snowrecon_honshu_corridors_a.json",
        "docs/snowrecon_honshu_corridors_b.json", "docs/snowrecon_honshu_mojgaps.json",
        "docs/snowrecon_honshu_dem5a.json"), "honshu_closeout.py publish"),
    "docs/snowrecon_honshu_belt_sweep.json": ((
        "scripts/snowrecon_sugawa.py", "scripts/snowrecon_sugawa_sources.json",
        "scripts/snowrecon_access.py", "scripts/snowrecon_access_sources.json", "scripts/snowrecon_tsukioka.py",
        "scripts/snowrecon_honshu_belt_sweep.py", "scripts/snowrecon_honshu_belt_sweep_sources.json",
        "scripts/snowrecon_honshu_snowbelt_sources.json", "scripts/snowrecon_honshu_snowbelt.py",
        "scripts/snowrecon_honshu_sweep.py", "scripts/snowrecon_honshu_dem5a.py",
        "scripts/snowrecon_honshu_amx.py", "scripts/snowrecon_honshu_rules.py",
        "scripts/snowrecon_honshu_gassan.py", "scripts/snowrecon_kokuyu2025.py",
        "scripts/snowrecon_honshu_ledger.py", "scripts/snowrecon_honshu_resume.py",
        "docs/snowrecon_honshu_snowbelt.json", "docs/snowrecon_honshu_corridors_a.json",
        "docs/snowrecon_honshu_corridors_b.json", "docs/snowrecon_honshu_mojgaps.json",
        "docs/snowrecon_honshu_belt_sweep_packet.csv", "data/snowrecon_snowline.json", HONSHU_GATES),
        "sugawa.py publish"),
    "docs/snowrecon_tsukioka_canopy.json": ((
        "scripts/snowrecon_tsukioka_canopy.py", "scripts/snowrecon_tsukioka_canopy_sources.json",
        "scripts/snowrecon_tsukioka.py", "scripts/snowrecon_honshu_sweep.py",
        "scripts/snowrecon_honshu_sweep_sources.json", "scripts/snowrecon_routes.py",
        "scripts/snowrecon_terrain.py", "docs/snowrecon_tsukioka.json", "docs/snowrecon_honshu_sweep.json"),
        "tsukioka_canopy.py"),
    "docs/snowrecon_honshu_tsukioka_actions.json": (("docs/snowrecon_tsukioka_canopy.json",
        "scripts/snowrecon_honshu_nishiwaga.py", "scripts/snowrecon_honshu_nishiwaga_tiles.json",
        "docs/snowrecon_honshu_tsukioka_actions.csv", "docs/snowrecon_honshu_sweep.json",
        "docs/snowrecon_honshu_cardlots.json", "docs/snowrecon_tsukioka.json",
        "scripts/snowrecon_honshu_sweep_sources.json"), "honshu_nishiwaga.py publish"),
    "docs/snowrecon_honshu_dem5a.json": ((
        "scripts/snowrecon_honshu_dem5a.py", "scripts/snowrecon_honshu_dem5a_tiles.json",
        "docs/snowrecon_honshu_amx.json", "scripts/snowrecon_honshu_amx_sources.json",
        "docs/snowrecon_honshu_edge.json", "docs/snowrecon_honshu_swarm_b.json",
        "scripts/snowrecon_lidar.py", "scripts/snowrecon_terrain.py", "scripts/snowrecon_honshu_rules.py"),
        "honshu_dem5a.py publish"),
    "docs/snowrecon_honshu_amx.json": ((
        "scripts/snowrecon_honshu_amx.py", "scripts/snowrecon_honshu_amx_sources.json",
        "scripts/snowrecon_honshu_sweep_resume_sources.json", "scripts/snowrecon_honshu_swarm_a_sources.json",
        "scripts/snowrecon_honshu_swarm_b_sources.json", "scripts/snowrecon_iwate_p2_sources.json",
        "scripts/snowrecon_honshu_snowbelt_sources.json",
        "scripts/snowrecon_honshu_sweep.py", "scripts/snowrecon_honshu_sweep_sources.json",
        "scripts/snowrecon_honshu_rules.py", "scripts/snowrecon_honshu_resume.py",
        "scripts/snowrecon_g02_22.json", "scripts/snowrecon_moj2026.json",
        "docs/snowrecon_honshu_edge.json", "data/snowrecon_snowline.json", HONSHU_GATES),
        "honshu_amx.py publish"),
    "docs/snowrecon_honshu_cardlots.json": (("scripts/snowrecon_honshu_amx.py", "scripts/snowrecon_honshu_nishiwaga_tiles.json", "scripts/snowrecon_honshu_cardlots.py", "tests/fixtures/honshu_card_lots.json", "docs/snowrecon_honshu_cardlots", "docs/snowrecon_honshu_swarm_a.json", "scripts/snowrecon_honshu_swarm_a_sources.json", "scripts/snowrecon_moj2026.json", "scripts/snowrecon_honshu_sweep_resume_sources.json", "scripts/snowrecon_honshu_sweep_sources.json", "scripts/snowrecon_honshu_snowbelt_sources.json", "scripts/snowrecon_honshu_swarm_a.py", "scripts/snowrecon_honshu_resume.py", "scripts/snowrecon_honshu_sweep.py", HONSHU_ORDER), "honshu_cardlots.py"),
    "docs/snowrecon_honshu_sweep.json": (("scripts/snowrecon_honshu_amx.py", "scripts/snowrecon_honshu_nishiwaga_tiles.json", "scripts/snowrecon_honshu_resume.py", "scripts/snowrecon_honshu_sweep_resume_sources.json", HONSHU_CLOSED, "scripts/snowrecon_honshu_sweep.py", "scripts/snowrecon_honshu_sweep_sources.json",
            "docs/snowrecon_honshu_sweep_packet.csv", "scripts/snowrecon_honshu_rules.py", "docs/snowrecon_honshu_edge.json",
            "docs/snowrecon_honshu_mojgaps.json", HONSHU_LEDGER, HONSHU_CORRIDORS_B, KOKUYU_2025,
            "data/snowrecon_snowline.json", HONSHU_GATES), "honshu_sweep.py publish"),
    "docs/snowrecon_tsukioka.json": (("scripts/snowrecon_tsukioka.py", "scripts/snowrecon_tsukioka_sources.json",
            "docs/snowrecon_honshu_edge.json", "scripts/snowrecon_honshu_edge_sources.json",
            "scripts/snowrecon_honshu_gassan.py", "scripts/snowrecon_honshu_gassan_sources.json",
            "scripts/snowrecon_honshu_snowbelt_sources.json", "scripts/snowrecon_routes.py",
            "scripts/snowrecon_tbar.py", "scripts/snowrecon_terrain.py", "docs/evidence/tsukioka-z17.jpg"), "tsukioka.py"),
    "docs/snowrecon_honshu_retry.json": (("scripts/snowrecon_honshu_retry.py",
            "scripts/snowrecon_honshu_retry_archives.py", "scripts/snowrecon_honshu_retry_sources.json",
            "scripts/snowrecon_honshu_closed_sources.json", "scripts/snowrecon_honshu_closed.py",
            "scripts/snowrecon_honshu_rules.py", "docs/snowrecon_honshu_rules.json", HONSHU_CLOSED,
            "scripts/snowrecon_kokuyu2025_sources.json", "docs/snowrecon_honshu_mojgaps.json",
            "scripts/snowrecon_honshu_corridors.py", "scripts/snowrecon_honshu_ledger.py", HONSHU_GATES,
            HONSHU_LEDGER, KOKUYU_2025), "honshu_retry.py"),
    "docs/snowrecon_honshu_rules.json": (("scripts/snowrecon_honshu_rules.py", "docs/snowrecon_honshu_rules_packet.csv",
            "scripts/snowrecon_honshu_rules_sources.json", "scripts/snowrecon_honshu_closed_sources.json",
            "docs/snowrecon_honshu_edge.json", "docs/snowrecon_honshu_gassan.json", HONSHU_LEDGER,
            KOKUYU_2025, HONSHU_CLOSED, HONSHU_GATES, "docs/snowrecon_honshu_mojgaps.json",
            "docs/snowrecon_honshu_corridors_a.json", HONSHU_CORRIDORS_B), "honshu_rules.py"),
    HONSHU_CLOSED: (("scripts/snowrecon_honshu_closed.py", "scripts/snowrecon_honshu_closed_sources.json",
                      "docs/snowrecon_honshu_closed_packet.csv", "scripts/snowrecon_story_japan.json",
                      "scripts/snowrecon_honshu_mojgaps.py", "scripts/snowrecon_honshu_corridors.py",
                      "data/snowrecon_decks.json", HONSHU_LEDGER, HONSHU_ORDER, HONSHU_GATES, MESH, G02_22), "honshu_closed.py publish"),
    HONSHU_ORDER: (("scripts/snowrecon_honshu_order.py", "data/snowrecon_decks.json", FOREST, PLOTS,
                    "docs/snowrecon_honshu_edge.json", HONSHU_LEDGER, "data/snowrecon_story_facts_jp.json"), "honshu_order.py --offline"),
    "docs/snowrecon_honshu_edge.json": (("scripts/snowrecon_honshu_sweep_resume_sources.json", "scripts/snowrecon_honshu_rules_sources.json", "scripts/snowrecon_honshu_rules.py", "scripts/snowrecon_honshu_edge.py", "scripts/snowrecon_honshu_edge_sources.json", "docs/snowrecon_honshu_gassan.json", HONSHU_LEDGER), "honshu_edge.py"),
    PREVIEW_SEARCH: ((GRID, BATCH, LANDUSE, PERMITS, PLOTS, POLICY, POLICY_REPORT, RETURN_SCALE, TBAR_DECISION,
                      MESH, DOYU_TABLE, SEEDS, TRIM, "scripts/snowrecon_moj2026.json",
                      "data/snowrecon_snowline.json", "scripts/snowrecon_tbar_seeds.json"),
                     "preview_search.py"),
    FLOOR_CURRENCY: ((G02_22, FLOOR_BASES, GRID, POLICY, BATCH, MESH, AUDIT, RETURN_SCALE,
                      TBAR_DECISION, POLICY_REPORT, "scripts/snowrecon_batch_ids.json",
                      "data/snowrecon_snowline.json"), "floor_currency.py"),
    TBAR_DECISION: (("scripts/snowrecon_tbar_seeds.json", RETURN_SCALE, POLICY_REPORT, LANDUSE, PERMITS, PLOTS, DOYU_TABLE,
                     "scripts/snowrecon_moj2026.json", "data/snowrecon_snowline.json", POLICY),
                    "tbar_decision.py --scenarios gate,flag --graded off,on"),
    IWATE: ((IWATE_SOURCES, "scripts/snowrecon_moj2026.json", PERMITS, MESH, "data/snowrecon_snowline.json",
             PLOTS, "data/snowrecon_decks.json"), IWATE_BUILD),
    "docs/snowrecon_us/nvca-assemblies/index.json": (("scripts/snowrecon_nvca_assemblies.py",
        "scripts/snowrecon_nevada.py", "scripts/snowrecon_nv_sweep.py", "scripts/snowrecon_truckee.py",
        "scripts/snowrecon_carson.py", "scripts/snowrecon_inholdings.py", "scripts/snowrecon_swmt.py",
        "scripts/snowrecon_wave2.py", "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py",
        *US_GATE_INPUTS, PLOTS, "docs/nevada/index.json", "docs/snowrecon_us/nv-sweep/index.json",
        "docs/snowrecon_us/carson/index.json", "docs/snowrecon_us/truckee/plots.json",
        "docs/snowrecon_us/snake-schell/plots.json", "docs/snowrecon_us/nvca-assemblies/seeds.json",
        "docs/snowrecon_us/nvca-assemblies/report.json"), "nvca_assemblies.py build"),
    "docs/snowrecon_us/sierra-west/plots.json": (("scripts/snowrecon_sierra_west.py",
        "scripts/snowrecon_carson.py", "scripts/snowrecon_truckee.py", "scripts/snowrecon_clearwater_mt.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_rich.py", "scripts/snowrecon_wave2.py",
        *US_GATE_INPUTS, "docs/snowrecon_us/sierra-west/fits.json", "docs/snowrecon_us/sierra-west/plan.json",
        "docs/snowrecon_us/sierra-west/mask.json", "docs/snowrecon_us/sierra-west/report.json"),
        "sierra_west.py build"),
    "docs/snowrecon_us/truckee/plots.json": (("scripts/snowrecon_truckee.py",
        "scripts/snowrecon_sierra_evidence.py", "scripts/snowrecon_bitterroot_evidence.py",
        "scripts/snowrecon_carson.py", "scripts/snowrecon_rich.py", "scripts/snowrecon_wave2.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py",
        "docs/nevada/index.json", "docs/snowrecon_us/carson/index.json",
        "docs/snowrecon_us/truckee/fits.json", "docs/snowrecon_us/truckee/report.json",
        "docs/snowrecon_us/truckee/evidence.json"), "truckee.py rebuild"),
    "docs/snowrecon_us/payette/index.json": (("scripts/snowrecon_payette.py", "scripts/snowrecon_wyoming.py",
        "scripts/snowrecon_swmt.py", "scripts/snowrecon_garnet.py", "scripts/snowrecon_wave2.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", PLOTS, "docs/snowrecon_inholdings.json",
        "docs/snowrecon_us/payette/fits.json", "docs/snowrecon_us/payette/report.json"), "payette.py build"),
    "docs/snowrecon_us/or-gaps/index.json": (("scripts/snowrecon_or_gaps.py", *US_GATE_INPUTS,
        "docs/snowrecon_us/or-gaps/sources.json", "docs/snowrecon_us/or-gaps/report.json"), "or_gaps.py"),
    "docs/snowrecon_us/or-gaps/shadow.json": (("scripts/snowrecon_or_gaps.py", *US_GATE_INPUTS, PLOTS,
        "scripts/snowrecon_or_gaps_crest.json", "scripts/snowrecon_clearwater_mt.py",
        *(f"scripts/snowrecon_{s}.py" for s in ("east_or_evidence", "east_or", "warners", "wa_west",
            "south_cascades", "central_cascades", "clearwater", "swmt", "swan", "bigbelt", "bitterroot",
            "terrain", "inholdings", "routes")),
        *(f"docs/snowrecon_us/{s}/index.json" for s in ("east-or", "east-or-evidence",
            "warners-east-cascades", "south-cascades", "central-cascades", "wa-west"))), "or_gaps.py"),
    "docs/snowrecon_us/wa-west/index.json": (("scripts/snowrecon_wa_west.py",
        "scripts/snowrecon_south_cascades.py", "scripts/snowrecon_central_cascades.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py",
        "docs/snowrecon_us/wa-west/fits.json", "docs/snowrecon_us/wa-west/report.json",
        "docs/snowrecon_us/wa-west/neighbors"), "wa_west.py"),
    "docs/snowrecon_us/wy-sweep/rescreen/report.json": ((
        "scripts/snowrecon_wy_sweep_rescreen.py", "scripts/snowrecon_wy_sweep.py",
        "scripts/snowrecon_mtidwy_assemblies.py", "scripts/snowrecon_idwy_assemblies3.py",
        "scripts/snowrecon_idwy_newsites.py", "scripts/snowrecon_nv_awdb.py", *US_GATE_INPUTS,
        "data/snowrecon_us_awdb_impact.json", "data/snowrecon_us_awdb_manual.json",
        *("docs/snowrecon_us/wy-sweep/" + f + ".json" for f in ("index", "fits", "report", "rescreen")),
        *("docs/snowrecon_us/" + deck + "/assemblies.json" for deck in
          ("mtidwy-assemblies", "idwy-assemblies-2", "idwy-assemblies-3", "idwy-newsites")),
        "docs/snowrecon_us/wy-ranch/index.json", "docs/snowrecon_us/wyoming/screen.json"),
        "wy_sweep_rescreen.py"),
    "docs/snowrecon_us/wy-sweep/index.json": (("scripts/snowrecon_wy_sweep.py", "scripts/snowrecon_wy_ranch.py",
        "docs/snowrecon_us/id-sweep/index.json",
        "scripts/snowrecon_swmt.py", "scripts/snowrecon_bigbelt.py", "scripts/snowrecon_swan.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py",
        *("docs/snowrecon_us/wy-sweep/" + f + ".json" for f in ("fits", "report", "idaho/fits", "idaho/report"))),
        "wy_sweep.py build"),
    "docs/snowrecon_us/plateaus/index.json": (("scripts/snowrecon_plateaus.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py"), "plateaus.py"),
    IWATE_MAP: ((IWATE,), IWATE_BUILD),
    # Like PREVIEW_CSV, hash the non-JSON companion in the product that publishes it.
    HONSHU_LEDGER: ((KOKUYU_2025, HONSHU_CORRIDORS_B, HONSHU_RESORTS, HONSHU_PAIRS, HONSHU_PACKET, HONSHU_GATES, IWATE_P2, G02_22, MESH, "data/snowrecon_snowline.json",
                     "scripts/snowrecon_moj2026.json", "scripts/snowrecon_honshu_swarm_a_sources.json",
                     "scripts/snowrecon_honshu_swarm_b_sources.json"), "honshu_ledger.py publish"),
    HONSHU_DISPOSALS: (("scripts/snowrecon_honshu_disposals.py", "scripts/snowrecon_honshu_disposals_sources.json", "docs/snowrecon_honshu_disposals_packet.csv", "scripts/snowrecon_honshu_swarm_a_lifts.json", "scripts/snowrecon_honshu_snowbelt_sources.json", "docs/snowrecon_honshu_snowbelt.json", KOKUYU_2025, HONSHU_GATES, G02_22, MESH, "data/snowrecon_snowline.json"), "honshu_disposals.py publish"),
    KOKUYU_2025: (("scripts/snowrecon_kokuyu2025_sources.json", HONSHU_CORRIDORS_B, HONSHU_PAIRS, "scripts/snowrecon_honshu_swarm_b_sources.json"), "kokuyu2025.py publish"),
    HONSHU_CORRIDORS_B: (("scripts/snowrecon_honshu_corridors_b_sources.json", "docs/snowrecon_honshu_corridors_b_packet.csv", IWATE_P2, HONSHU_GATES, G02_22, MESH, "data/snowrecon_snowline.json", "scripts/snowrecon_iwate_p2_sources.json"), "honshu_ledger.py publish"),
    IWATE_P2: ((IWATE_SOURCES, "scripts/snowrecon_iwate_p2_sources.json", PERMITS, "scripts/snowrecon_moj2026.json"), "honshu_ledger.py publish"),
    HONSHU_PAIRS: (("scripts/snowrecon_moj2026.json", "scripts/snowrecon_honshu_swarm_b_sources.json",
                    MESH, "data/snowrecon_snowline.json"), "honshu_swarm_b.py"),
    "docs/snowrecon_us/carson/index.json": (("scripts/snowrecon_carson.py", "scripts/check_carson.py",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py"), "carson.py"),
    "docs/snowrecon_us/utah/index.json": (("scripts/snowrecon_utah.py", "scripts/check_utah.py",
        "docs/snowrecon_us/ut-verify/UT-WEBER-230440009--230440010.json",
        "scripts/snowrecon_inholdings.py", "scripts/snowrecon_bitterroot.py", *US_GATE_INPUTS,
        "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py"), "utah.py"),
    RETURN_SCALE: ((PIPELINE, COMPONENTS, TRIM, RESTATION, POLICY_REPORT, BATCH, LANDUSE, SEEDS, POLICY,
                    "scripts/snowrecon_moj2026.json", "data/snowrecon_snowline.json"), "return_scale.py"),
    MINYURIN: ((DOYU_TABLE, BATCH, POLICY, "scripts/snowrecon_forest_dem.json",
                "scripts/snowrecon_moj2026.json"), "minyurin.py --calibrate --zones 03,04,08"),
    RESTATION: ((BATCH, POLICY_REPORT, LANDUSE, MESH, "scripts/snowrecon_moj2026.json",
                 POLICY), "batch.py --region hokkaido --restation road --all-road"),
    PIPELINE: ((GRID, TARGETS, TRIM, RESTATION, BATCH, HANDOFF_AUDIT, POLICY_REPORT, "scripts/snowrecon_moj2026.json",
                POLICY), 'pipeline.py --model "$MODEL"'),
    POLICY_REPORT: ((BATCH, HANDOFF_AUDIT, FOREST, "docs/snowrecon_snowline.json",
                     POLICY, "data/snowrecon_handoff_batch.csv"), "policy_report.py"),
    COMPONENTS: ((GRID, TRIM, SEEDS, FOREST, BATCH, PLOTS, DOYU_TABLE, LANDUSE, PERMITS, MESH,
                  "scripts/snowrecon_moj2026.json", POLICY,
                  "data/snowrecon_snowline.json"), "components.py"),
    TRIM: ((BATCH, FOREST, OUTLINES, PLOTS, DOYU_TABLE, LANDUSE, PERMITS, MESH,
            "data/snowrecon_snowline.json", "data/snowrecon_handoff.json",
            "scripts/snowrecon_moj2026.json", POLICY), "trim.py"),
    HANDOFF_AUDIT: ((BATCH, PLOTS, "scripts/snowrecon_moj2026.json", POLICY),
                    "handoff_audit.py"),
    BATCH: ((RDCL, "scripts/snowrecon_batch_stations.json", TARGETS, GRID, FOREST, WATCH, "docs/snowrecon_parcels.geojson", "scripts/snowrecon_batch_ids.json",
             "scripts/snowrecon_moj2026.json", POLICY, "scripts/snowrecon_forest_dem.json",
             "data/snowrecon_handoff.json", "data/snowrecon_snowline.json", MESH,
             DOYU_TABLE, PLOTS, LANDUSE, PERMITS, "data/snowrecon_decks.json"), "batch.py --region japan --prepare && python3 scripts/snowrecon_batch.py --upgrade-near-misses --graded-return --grow-return && python3 scripts/snowrecon_batch.py --region hokkaido --towns 美瑛町,上富良野町,富良野市,中富良野町 --floor v2-preview && python3 scripts/snowrecon_batch_rank.py MODEL && python3 scripts/snowrecon_handoff_audit.py"),
    LANDUSE: ((WINNERS, OUTLINES, PLOTS, "data/snowrecon_screen_pool.json",
               "data/snowrecon_resort_belt.json"), "landuse.py"),
    "data/snowrecon_legacy.json": ((WINNERS,), "legacy.py"),
    CONTEXT: ((WINNERS, OUTLINES), "context.py"),
    FOREST: ((WINNERS, OUTLINES, PLOTS, DOYU_TABLE), "forest.py"),
    "data/snowrecon_resorts.json": ((WINNERS, OUTLINES, PLOTS), "resorts.py"),
    "data/snowrecon_decks.json": ((FOREST, CONTEXT, PLOTS), "honshu.py"),
    TERRAIN: ((PLOTS,), "terrain.py"),
    ROUTES: ((PLOTS, CONTEXT), "routes.py"),
    PUBLIC: ((PLOTS,), 'publicland.py --padus "$PADUS" --convert'),
    "docs/snowrecon_v2.json": ((PUBLIC, WINNERS, "data/snowrecon_decks.json"), 'west.py "$SCAN" "$MODEL" --metrics-only'),
    LOCAL: ((TERRAIN, MESH, WINNERS, "data/snowrecon_decks.json", "docs/snowrecon_v2.json"),
            "snowline.py (SNOWRECON_REFRESH_LOCAL=1)"),
    "data/snowrecon_snowline.json": ((WINNERS, "data/snowrecon_decks.json",
                                      "docs/snowrecon_v2.json", TERRAIN, CONTEXT, MESH, LOCAL, AUDIT), "snowline.py"),
    "data/snowrecon_resort_belt.json": ((DOYU_TABLE, MESH, "data/snowrecon_snowline.json"), "scan.py resort_belt"),
    "data/snowrecon_floor_check.json": (("data/snowrecon_snowline.json", MESH, WINNERS,
                                       "data/snowrecon_decks.json", "docs/snowrecon_v2.json", TERRAIN), "floor_check.py"),
    "docs/snowrecon_floor_check.json": (("data/snowrecon_floor_check.json",), "floor_check.py"),
    "docs/snowrecon_snowline.json": (("data/snowrecon_snowline.json",), "merge.py"),
    "data/snowrecon_screen_pool.json": ((WINNERS, DOYU_TABLE), 'snapshot.py --screen --repo "$REPO" --ref "$REF"'),
    "data/snowrecon_screen.json": (("data/snowrecon_screen_pool.json", "data/snowrecon_snowline.json"), "screen.py"),
    PERMITS: ((WINNERS, OUTLINES, PLOTS, "data/snowrecon_resort_belt.json",
               "data/snowrecon_screen_pool.json", "data/snowrecon_screen.json"), "permits.py"),
    "data/snowrecon_tbar.json": ((PLOTS, CONTEXT, ROUTES,
                                  "docs/snowrecon_routes", "docs/snowrecon_v2.json",
                                  "data/snowrecon_decks.json"), "tbar.py"),
    "docs/snowrecon_tbar.json": (("data/snowrecon_tbar.json",), "merge.py"),
    "docs/snowrecon_terrain.json": ((TERRAIN, "data/snowrecon_tbar.json"), "merge.py"),
    GRID: (GRID_INPUTS, "opportunity.py"),
    TARGETS: (GRID_INPUTS + (GRID,), "opportunity.py"),
}


PRODUCTS["docs/snowrecon_us/idwy-assemblies-3/index.json"] = ((
    *PRODUCTS["docs/snowrecon_us/idwy-assemblies-2/index.json"][0],
    "scripts/snowrecon_idwy_assemblies3.py", "scripts/snowrecon_public_contact.py",
    "scripts/snowrecon_public_contact.json", "docs/snowrecon_us/wy-sweep/index.json",
    *(f"docs/snowrecon_us/idwy-assemblies-3/{f}.json" for f in ("seeds", "plan", "report", "assemblies"))),
    "idwy_assemblies3.py build")

PRODUCTS["docs/snowrecon_us/idwy-newsites/index.json"] = ((
    *PRODUCTS["docs/snowrecon_us/idwy-assemblies-3/index.json"][0],
    "scripts/snowrecon_idwy_newsites.py",
    *(f"docs/snowrecon_us/idwy-newsites/{f}.json" for f in ("sources", "seeds", "plan", "report", "assemblies"))),
    "idwy_newsites.py build")

PRODUCTS["docs/snowrecon_us/id-residual/report.json"] = ((
    "scripts/snowrecon_id_residual.py", "scripts/snowrecon_id_sweep.py",
    "scripts/snowrecon_mtidwy_recovery.py", "scripts/snowrecon_clearwater_mt.py",
    "docs/snowrecon_us/id-residual/sources.json", "docs/snowrecon_us/mtid-gaps/shadow.json",
    *(f"docs/snowrecon_us/id-sweep/{f}.json" for f in ("fits", "report", "index")),
    *(f"docs/snowrecon_us/{d}/assemblies.json" for d in (
        "mtidwy-assemblies", "idwy-assemblies-2", "idwy-assemblies-3", "idwy-newsites"))),
    "id_residual.py build")

PRODUCTS["docs/snowrecon_us/pnw-assemblies/shadow_dossier.json"] = ((
    "scripts/snowrecon_pnw_assemblies.py", "scripts/snowrecon_pnw_sweep.py",
    "scripts/snowrecon_or_gaps.py", "scripts/snowrecon_or_gaps_crest.json",
    "scripts/snowrecon_east_or_evidence.py", "scripts/snowrecon_swan.py", *US_GATE_INPUTS,
    "docs/snowrecon_us/or-gaps/shadow.json", "docs/snowrecon_us/pnw-sweep/mask.json",
    *(f"docs/snowrecon_us/{slug}/index.json" for slug in ("pnw-sweep", "pnw-recovery",
        "wa-west", "south-cascades", "warners-east-cascades", "east-or", "east-or-evidence")),
    "docs/snowrecon_us/pnw-assemblies/seeds.json", "docs/snowrecon_us/pnw-assemblies/plan.json"),
    "pnw_assemblies.py")


PRODUCTS["data/snowrecon_us_base_usfs_shadow_2.json"] = ((
    "scripts/snowrecon_base_usfs_shadow2.py", "scripts/snowrecon_base_usfs_shadow.py",
    "scripts/snowrecon_bitterroot_evidence.py", "scripts/snowrecon_public_contact.py",
    "scripts/snowrecon_public_contact.json", "scripts/snowrecon_terrain.py", *US_GATE_INPUTS,
    "data/snowrecon_us_base_usfs_shadow.json", "data/snowrecon_us_base_usfs_shadow.plan.json",
    "data/snowrecon_us_base_usfs_shadow_2.plan.json"), "base_usfs_shadow2.py build")
PRODUCTS["docs/snowrecon_us/base-usfs/index.json"] = ((
    "scripts/snowrecon_base_usfs_shadow2.py", "data/snowrecon_us_base_usfs_shadow_2.json"),
    "base_usfs_shadow2.py build")


PRODUCTS["docs/snowrecon_us/pnw-recovery/index.json"] = ((
    *PRODUCTS["docs/snowrecon_us/pnw-sweep/index.json"][0],
    "docs/snowrecon_us/pnw-sweep/index.json", "scripts/snowrecon_pnw_recovery.py",
    "docs/snowrecon_us/pnw-recovery/audit.json", "docs/snowrecon_us/pnw-recovery/report.json",
    "docs/snowrecon_us/east-or/closeout.json"), "pnw_recovery.py")


PRODUCTS["docs/snowrecon_us/pnw-assemblies/index.json"] = ((
    *PRODUCTS["docs/snowrecon_us/pnw-recovery/index.json"][0],
    "scripts/snowrecon_pnw_assemblies.py", "scripts/snowrecon_pnw_expand.py",
    *(f"docs/snowrecon_us/pnw-assemblies/{name}.json" for name in ("seeds", "plan", "assemblies", "report"))),
    "pnw_expand.py")


PRODUCTS["docs/snowrecon_us/orwa-assemblies-2/index.json"] = ((
    *PRODUCTS["docs/snowrecon_us/pnw-assemblies/index.json"][0],
    "scripts/snowrecon_orwa_assemblies2.py", "scripts/snowrecon_mtidwy_assemblies.py",
    "docs/snowrecon_us/pnw-assemblies/index.json", "docs/snowrecon_us/pnw-recovery/index.json",
    "docs/snowrecon_us/pnw-sweep/fits.json", "docs/snowrecon_us/pnw-sweep/report.json",
    *(f"docs/snowrecon_us/orwa-assemblies-2/{name}.json" for name in ("seeds", "assemblies", "report"))),
    "orwa_assemblies2.py")


PRODUCTS["data/snowrecon_us_nv_shadow.json"] = ((
    "scripts/snowrecon_nv_shadow.py", "scripts/snowrecon_nevada.py", "scripts/snowrecon_nv_sweep.py",
    "scripts/snowrecon_ak_kenai.py", "scripts/snowrecon_mtidwy_assemblies.py",
    "scripts/snowrecon_idwy_assemblies3.py", "scripts/snowrecon_id_sweep.py",
    "scripts/snowrecon_clearwater_mt.py", "scripts/snowrecon_clearwater.py",
    "scripts/snowrecon_bitterroot.py", "scripts/snowrecon_inholdings.py",
    "scripts/snowrecon_terrain.py", "scripts/snowrecon_routes.py", *US_GATE_INPUTS,
    "docs/snowrecon_us/nv-sweep/fits.json", "data/nv_shadow/relief.json", "data/nv_shadow/sources.json",
    "docs/nevada/index.json", "docs/nevada/terrain_shadow.json",
    *(f"docs/snowrecon_us/{name}/index.json" for name in ("nv-sweep", "carson", "nvca-assemblies"))),
    "nv_shadow.py fits terrain masks acquire publish")


def dependencies(product, root=ROOT):
    paths = PRODUCTS[product][0]
    if product in (FOREST, BATCH) and (root / DOYU_POLYGONS).is_file():
        return paths + (DOYU_POLYGONS,)
    return paths


PRODUCTS["docs/snowrecon_us/east-or/evidence_sheet.json"] = ((
    "scripts/snowrecon_orwa_assemblies3.py", "docs/snowrecon_us/east-or/closeout.json",
    "docs/snowrecon_us/orwa-assemblies-2/report.json",
    "docs/snowrecon_us/pnw-sweep/fits.json", "data/snowrecon_us_ladder_validation.json",
    *US_GATE_INPUTS), "orwa_assemblies3.py")

PRODUCTS["docs/snowrecon_us/orwa-assemblies-3/index.json"] = ((
    *PRODUCTS["docs/snowrecon_us/orwa-assemblies-2/index.json"][0],
    "docs/snowrecon_us/orwa-assemblies-2/index.json", "scripts/snowrecon_orwa_assemblies3.py",
    "scripts/snowrecon_public_contact.py", "scripts/snowrecon_public_contact.json",
    *(f"docs/snowrecon_us/orwa-assemblies-3/{name}.json" for name in ("plan", "seeds", "assemblies", "report"))),
    "orwa_assemblies3.py")


def cached_payload(product, root=ROOT):
    """Reuse cached metrics only if the product still matches its inputs."""
    import json
    data = json.loads((root / product).read_bytes())
    expected = stamp(dependencies(product, root), root, product=product)
    if product == BATCH:
        expected.update(tile_stamps(data))
    if data.get("_inputs") != expected:
        raise ValueError(f"gate-only refresh requires current inputs for {product}")
    if product == EDGE_REPORT:
        data = json.loads(edge_terrain((root / product).read_bytes(), root, ()))
    return payload(product, data, root)


def v1_projection(data):
    """#112, screen and belt consume only v1. Exclude the feedback edge."""
    data.pop("regions_g02_22", None)
    for path in (LOCAL, AUDIT):
        data["_inputs"].pop(path, None)
    for fit in data["regions"].values():
        fit.pop("floor_v2", None)
    for row in data["plots"].values():
        for key in V2_FIELDS:
            row.pop(key, None)
    return data


BATCH_KEYS = frozenset("""_inputs funnel backup sources near_misses plots honshu_leads
    companion return_audit bounded_audit northern belt_resume outside""".split())


def check_batch(data):
    extra = data.keys() - BATCH_KEYS
    if extra:
        raise ValueError(f"unknown batch sections {sorted(extra)}. Use data/snowrecon_runs/")


def encode_policy(values):
    # Keep the region block open even when empty. A switch before regions and
    # one after it then edit separate lines, including the final JSON comma.
    text = json.dumps(values, sort_keys=True, indent=2, allow_nan=False)
    return (text.replace('  "regions": {}', '  "regions": {\n  }') + "\n").encode()


def policy(root=ROOT, *, optional=False, preview=False, source=None):
    path = root / POLICY
    if optional and not path.exists():
        return {}
    raw = path.read_bytes()
    values = json.loads(raw)
    if not isinstance(values, dict):
        raise ValueError("expected a policy object")
    extra = values.keys() - set().union(*POLICY_READS.values()) - POLICY_DEFAULTS.keys()
    if extra:
        raise ValueError(f"unregistered policy keys {sorted(extra)}")
    if raw != encode_policy(values):
        raise ValueError("expected sorted policy, one key per line, formatted with encode_policy()")
    if values.get("mesh_src", "G02-12") not in ("G02-12", "G02-22"):
        raise ValueError("invalid mesh_src")
    if values.get("tbar_role", "gate") not in ("gate", "flag"):
        raise ValueError("invalid tbar_role")
    if source is not None and (not preview or source != "G02-22"):
        raise ValueError("current search requires a read-only preview")
    if preview:
        if any(values.get(k) != v for k, v in POLICY_DEFAULTS.items() if k in values) or (
                values.get("regions") or values["SNOWRECON_FLOOR_POLICY"] != "v1"):
            raise ValueError("preview requires the reviewed default baseline")
        return MappingProxyType(dict(values, mesh_src=source or values.get("mesh_src", "G02-12"), return_graded=True, tbar_role="flag",
                                     regions=MappingProxyType({"Kamikawa": "v2"})))
    return values


def lift_pass(fits, settings):
    return fits is True or (fits is False and settings.get("tbar_role") == "flag")


load_policy = policy  # Callers with an explicit policy override may shadow policy().
FLOOR = {"SNOWRECON_FLOOR_POLICY", "regions"}
SURFACE = {"accept_rinya_laser", "accept_bounded_voids"}
GATES = SURFACE | {"tbar_role", "allow_near_miss_replay", "accept_a13_outside", "return_graded", "allow_skithrough"}
POLICY_DEFAULTS = dict(dict.fromkeys(GATES, False), tbar_role="gate", mesh_src="G02-12")
POLICY_READS = {
    SNOW_R141: FLOOR | GATES | {"mesh_src"},
    FREE_BASE: FLOOR | GATES | {"mesh_src"},
    "docs/snowrecon_honshu_closeout.json": FLOOR,
    LOT_MIN: FLOOR | GATES | {"mesh_src"},
    BACKLOG_106: FLOOR | GATES | {"mesh_src"},
    LIFT_GROWTH: FLOOR | GATES | {"mesh_src"},
    VIEW_FIRST: FLOOR | GATES | {"mesh_src"},
    CACHE_COMPLETE: FLOOR | GATES | {"mesh_src"},
    SKITHROUGH_PREVIEW: FLOOR | GATES | {"mesh_src"},
    DISCRETION_SWEEP: FLOOR | GATES | {"mesh_src"},
    FOREST_REVIEW: FLOOR | GATES | {"mesh_src"},
    DAY1: FLOOR | GATES | {"mesh_src"},
    FURANO_RUSUTSU_FRINGE: FLOOR | GATES | {"mesh_src"},
    NISEKO_COAST: FLOOR | GATES | {"mesh_src"},
    SAPPORO_VERIFIED: FLOOR | GATES | {"mesh_src"},
    RING115: FLOOR | GATES | {"mesh_src"},
    FURANO_VERIFIED: FLOOR | GATES | {"mesh_src"},
    YUBARI_RING: FLOOR | GATES | {"mesh_src"},
    VERIFIED_FRINGE: FLOOR | GATES | {"mesh_src"},
    HB035_TOMAMU: FLOOR | GATES | {"mesh_src"},
    FURANO_MIDLOT: FLOOR | GATES | {"mesh_src"},
    NISEKO_MIDLOT: FLOOR | GATES | {"mesh_src"},
    FURANO_FOLLOWUP: FLOOR | GATES | {"mesh_src"},
    SAPPORO_FEWLOT_OPS: FLOOR | GATES | {"mesh_src"},
    VIEW_CLEAR: FLOOR | GATES | {"mesh_src"},
    FEWLOT_FURANO: FLOOR | GATES | {"mesh_src"},
    BACKLOG_105: FLOOR | GATES | {"mesh_src"},
    FEWLOT: FLOOR | GATES | {"mesh_src"},
    FRINGE: FLOOR | GATES | {"mesh_src"},
    COVERAGE_BOUNDS: FLOOR | GATES | {"mesh_src"},
    FURANO_ROADS: FLOOR | GATES | {"mesh_src"},
    NISEKO_SEARCH: FLOOR | GATES | {"mesh_src"},
    RANKOSHI_FINISH: FLOOR | GATES | {"mesh_src"},
    RANKOSHI_RESUME: FLOOR | GATES | {"mesh_src"},
    RESUME: FLOOR | GATES | {"mesh_src"},
    ASHIBETSU: FLOOR | GATES | {"mesh_src"},
    CURRENT_SEARCH: FLOOR | GATES | {"mesh_src"},
    PREVIEW_SEARCH: FLOOR | GATES,
    FLOOR_CURRENCY: {"mesh_src"},
    RETURN_SCALE: FLOOR | SURFACE | {"tbar_role"},  # BST and trim replay. Policy scenarios use POLICY_REPORT.
    MINYURIN: GATES | {"regions"},
    TBAR_DECISION: FLOOR | GATES,
    GRID: FLOOR, TARGETS: FLOOR, BATCH: FLOOR | GATES,
    HANDOFF_AUDIT: GATES | {"regions"}, POLICY_REPORT: GATES | {"regions"},
    COMPONENTS: FLOOR | SURFACE | {"return_graded", "tbar_role"}, TRIM: FLOOR | SURFACE | {"tbar_role"},
    RESTATION: FLOOR | {"tbar_role"}, PIPELINE: FLOOR | GATES,
}


def policy_bytes(product, values):
    # Retain the original opportunity digest for the two required floor settings.
    keys = POLICY_READS[product] & values.keys()
    active = {k: values[k] for k in sorted(keys)
              if k not in POLICY_DEFAULTS or values[k] != POLICY_DEFAULTS[k] or type(values[k]) is not type(POLICY_DEFAULTS[k])}
    return (json.dumps(active) + "\n").encode()


LOTS = set("municipality lane parcels base_parcels skithru_parcels".split())
PROOF = LOTS | set("chiban_source parcel_geometries parcel_count area_ha handoff_lane".split())
READY = PROOF | set("""terrain_basis coverage_ratio bounded dem1a_sha256 manifest_id forest_sha256
    relief_1a return_msr steep_msr return_mode graded_3m graded_5m lidar_grids lidar_return_5m
    lidar_return_10m lidar_min_deg lidar_max_deg lidar_track_m parent_id doyu_basis doyu_src
    doyu_pct base_clear base_ha skithru_ha floor floor_v2 cat tbar road_m land_use permit""".split())
HANDOFF = READY | set("""area_crs forest_office_m vertical_m floor_v1 return_m steep_m ski_through_edge_m
    prefecture pref_forest lidar_coverage park_zone special_zone_m return_1a steep_1a graded_1a
    return_track_km return_switchbacks planner_rank planner road_src rdCtg""".split())

# Preserve membership and ordering, including the original indices of road misses.
BATCH_READS = {
    FREE_BASE: {"plots": LOTS | {"parcel_geometries"}},
    REGISTRY_WORKLIST: {"plots": {"municipality", "parcels", "parcel_geometries", "steep_m"}},
    BACKLOG_106: {"plots": LOTS | {"parcel_geometries"}},
    LIFT_GROWTH: {"plots": LOTS | {"parcel_geometries"}},
    VIEW_FIRST: {"plots": LOTS | {"parcel_geometries"}},
    CACHE_COMPLETE: {"plots": LOTS | {"parcel_geometries"}},
    SKITHROUGH_PREVIEW: {"plots": LOTS | {"parcel_geometries"}},
    FURANO_VERIFIED: {"plots": LOTS | {"parcel_geometries"}},
    FURANO_MIDLOT: {"plots": LOTS | {"parcel_geometries"}},
    FURANO_FOLLOWUP: {"plots": LOTS | {"parcel_geometries"}},
    RING115: {"plots": LOTS | {"parcel_geometries"}},
    NISEKO_MIDLOT: {"plots": LOTS | {"parcel_geometries"}},
    VIEW_CLEAR: {"plots": LOTS | {"parcel_geometries"}},
    FEWLOT_FURANO: {"plots": LOTS | {"parcel_geometries"}},
    BACKLOG_105: {"plots": LOTS | {"parcel_geometries"}},
    FEWLOT: {"plots": LOTS | {"parcel_geometries"}},
    FRINGE: {"plots": LOTS | {"parcel_geometries"}},
    COVERAGE_BOUNDS: {"plots": LOTS},
    ASHIBETSU: {"plots": LOTS | {"parcel_geometries"}},
    FRONTIER: {"plots": PROOF | {"planner","routes"}},
    DECISIONS: {"plots": HANDOFF | {"routes", "run", "lift", "return_max_deg", "overlay_sha256"}},
    ROUTE_LAYERS: {"plots": {"dem", "dem1a_sha256", "return_single_3m", "lift"}},
    WHOLELOT: {"plots": set("municipality relief_1a relief return_msr graded_3m graded_5m graded "
                             "return_mode needs floor gate stop km median p25".split()),
                "near_misses": set("region municipality mesh area_ha parcel_count vertical_m return_m "
                                   "lidar_return_5m lidar_return_10m lidar_grids reserved_id return_mode".split())},
    CURRENT_CARDS: {"plots": READY | {"vertical_m"},
                    "near_misses": {"reserved_id", "municipality", "failed", "lidar_return_5m", "lidar_return_10m"}},
    FURANO_ROADS: {"plots": LOTS | {"parcel_geometries"}},
    NISEKO_SEARCH: {"plots": LOTS | {"parcel_geometries"}},
    RANKOSHI_FINISH: {"plots": LOTS | {"parcel_geometries"}},
    RANKOSHI_RESUME: {"plots": LOTS | {"parcel_geometries"}},
    RESUME: {"plots": LOTS},
    CURRENT_SEARCH: {"plots": LOTS},
    PREVIEW_SEARCH: {"plots": LOTS},
    FLOOR_CURRENCY: {"plots": {"municipality", "run", "floor", "floor_v1", "floor_v2"}},
    MINYURIN: {"plots": READY | {"kokuyu_pct", "hoan_pct"}},
    RETURN_SCALE: {"plots": LOTS, "sources": {"osm"},
                   "outside": {"coverage"}, "northern": {"coverage"}, "belt_resume": {"coverage"},
                   "near_misses": set("failed municipality area_ha parcel_count vertical_m mesh road_m "
                                      "steep_m land_use cat tbar floor return_m".split())},
    HANDOFF_AUDIT: {"plots": HANDOFF},
    PIPELINE: {"plots": READY},
    POLICY_REPORT: {"plots": HANDOFF | {"region", "terrain_failure", "routes", "terrain", "lift"}},
    TRIM: {"plots": LOTS | {"parent_id"}},
    COMPONENTS: {"plots": PROOF | {"component_hash"}, "belt_resume": {"grown", "cells"}},
    RESTATION: {"plots": {"run", "road_m", "parcel_geometries"},
                "near_misses": set("failed municipality area_ha parcel_count vertical_m mesh road_m".split()),
                "belt_resume": {"coverage", "road"}},
}


def select(row, fields):
    return {k: v for k, v in row.items() if k in fields}


def batch_projection(product, data):
    check_batch(data)
    result = {}
    if product == COVERAGE_BOUNDS:
        # Replay compares the complete historical miss, including the gate.
        result["near_misses"] = [r for r in data["near_misses"]
                                 if r.get("lidar_coverage") == "partial"
                                 or r.get("replayed", {}).get("gate") == "coverage"]
    for section, fields in BATCH_READS[product].items():
        if section == "near_misses":
            if product == WHOLELOT:
                # Preserve the original indices, including non-road and non-reserved rows.
                result[section] = [(i, select(r, fields)) for i, r in enumerate(data[section])
                                   if r.get("municipality") or r.get("mesh") or r.get("reserved_id")]
                continue
            gates = {"road", "boundary"} if product == RETURN_SCALE else {"road"}
            result[section] = [(i, select(r, fields)) for i, r in enumerate(data[section])
                               if (r.get("reserved_id") if product == CURRENT_CARDS else r["failed"] in gates)]
        elif section == "sources":
            result[section] = select(data[section], fields)
        else:
            result[section] = {i: select(r, fields) for i, r in data[section].items()}
    return result


def view_projection(raw, root, paths):
    # Only the SnowRecon view matters. Hourly unrelated shard rotations are common.
    view = json.loads(raw).get("views", {}).get("snowrecon", {})
    sha = view.get("sha256")
    if not re.fullmatch("[a-f0-9]{64}", sha or "") or view.get("path") != f"shards/snowrecon.{sha}.json":
        raise ValueError("invalid SnowRecon view manifest")
    raw = (root / "docs" / view["path"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError("stale SnowRecon view shard")
    # Run 61 consumes the Run 59 grid. Keep downstream HB cards
    # out of its inputs after validating the full shard above.
    if b'"hokkaido-batch"' in raw:
        if __package__:
            from .shards import encode_view
        else:
            from shards import encode_view
        # The listing job advances age daily. Reconstruct age as of
        # the merged Run 76 view (4e4504c4) for grid inputs only.
        # first_seen and every other upstream field remain hashed.
        from datetime import date
        cards = [r for r in json.loads(raw) if r.get("deck") != "hokkaido-batch"]
        for card in cards:
            if "days_on_market" in card and card.get("first_seen"):
                first = date.fromisoformat(card["first_seen"])
                card["days_on_market"] = (date(2026, 12, 27) - first).days
        _, raw = encode_view(cards)
    return raw


def snowline_projection(raw, root, paths):
    if b'"regions_g02_22"' in raw:
        data = json.loads(raw)
        del data["regions_g02_22"]
        raw = (json.dumps(data, indent=1) + "\n").encode()
    if AUDIT not in paths and any(
            key in paths for key in (WINNERS, DOYU_TABLE, "data/snowrecon_screen_pool.json")):
        raw = (json.dumps(v1_projection(json.loads(raw)), indent=1) + "\n").encode()
    return raw


def plot_projection(raw, root, paths):
    # HB owns its independent evidence. Do not invalidate other decks
    # or create a self-dependency when its outlines are replaced.
    if BATCH not in paths and b'"hokkaido-batch"' in raw:
        bundle = json.loads(raw)
        bundle["features"] = [f for f in bundle["features"]
                              if f["properties"]["deck"] != "hokkaido-batch"]
        raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode()
    # RB diagnostics live in the belt product and its own shards. Keep
    # the original byte digest for every other deck and its dependencies.
    if (b'"resort-belt"' in raw
            and "data/snowrecon_resort_belt.json" not in paths):
        bundle = json.loads(raw)
        bundle["features"] = [f for f in bundle["features"]
                              if f["properties"]["deck"] != "resort-belt"]
        raw = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).encode()
    return raw


def audit_status(data):
    return {i: select(r, {"input_sha256", "status"}) for i, r in data["plots"].items()}


def json_projection(select_data):
    def encode(raw, root, paths):
        return json.dumps(select_data(json.loads(raw)), separators=(",", ":")).encode()
    return encode


# (consumer, input) -> projected bytes. None applies to all consumers, including
# standalone stamps. Preserve the existing encodings for views, outlines and v1.
SNOW_COLUMNS = ("g02_22_cm", "g02_22_verdict", "hold", "snow_current_note")
SNOW_HOLD = "unverified (snow hold)"
SNOW_NOTE = "https://github.com/Horizon88/land-app/blob/main/docs/snowrecon_handoff_note.md"


def snow_labels():
    # Labels only. The Run 89 comparison must never affect CSV membership.
    data = json.loads((ROOT / FLOOR_CURRENCY).read_bytes())
    return {r["id"]: r["G02-22"] for r in data["sites"]}


def snow_fields(site):
    if not site:
        return ["", "unavailable", "snow: comparison unavailable", SNOW_NOTE]
    hold = "snow: fails 1991–2020 normals (G02-22)" if site["verdict"] == "fail" else ""
    return [site["cm"], site["verdict"], hold, SNOW_NOTE]


def gate_csv(raw, root, paths):
    """Keep annotation-only fields out of the upstream gate/decision stamps."""
    import csv, io
    rows = csv.reader(io.StringIO(raw.decode()))
    header = next(rows)
    if not set(SNOW_COLUMNS).intersection(header):
        return raw
    keep = [i for i,k in enumerate(header) if k not in SNOW_COLUMNS]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow([header[i] for i in keep])
    for row in rows:
        if "check" in header and row[header.index("check")] == SNOW_HOLD:
            row[header.index("check")] = ""
        writer.writerow([row[i] for i in keep])
    return out.getvalue().encode()


def book95_bytes(raw, root, paths):
    # Reproduce exactly the exclusion snapshot read by the earlier searches.
    data = json.loads(raw)
    data.pop("_inputs", None)
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


# Display metadata only. Canopy is downstream of the terrain sweep, so feeding
# it back into the terrain inputs would introduce a cycle. Keep the reviewed
# snapshot even offline, and verify it against the canopy product in tests.
EDGE_REPORT = "docs/snowrecon_honshu_edge.json"
EDGE_DISPLAY = {
    "blocker_advisory": "canopy_closed",
    "canopy_advisory": "Advisory canopy (Meta/WRI 1 m, imagery 2018-11-04): return 50/1068 sampled pixels under 2 m. Ski-through very likely needs clearing, which is not allowed on 622-1. Site visit decides.",
}


def edge_terrain(raw, root, paths):
    data = json.loads(raw)
    for key, value in EDGE_DISPLAY.items():
        if data["card"].pop(key, None) != value:
            raise ValueError("Unreviewed canopy advisory")
    return (json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


PROJECTIONS = {
    (None, EDGE_REPORT): edge_terrain,
    ("docs/snowrecon_search_areas.json", "docs/snowrecon_snowline.json"):
        json_projection(lambda data: data["regions"]["North44"]["floor_v2"]),
    (None, BOOK95): book95_bytes,
    (None, "data/snowrecon_handoff_batch.csv"): gate_csv,
    (None, PREVIEW_CSV): gate_csv,
    (HONSHU_RESORTS, PLOTS): json_projection(lambda data: [
        f for f in data["features"] if f["properties"]["deck"] == "honshu"]),
    (HONSHU_RESORTS, "data/snowrecon_decks.json"): json_projection(lambda data: [
        r for r in data["cards"] if r["deck"] == "honshu"]),
    (HONSHU_RESORTS, "data/snowrecon_snowline.json"): json_projection(
        lambda data: data["regions"]["Tohoku"]["floor_v2"]),
    (HONSHU_LEDGER, "data/snowrecon_snowline.json"): lambda raw, root, paths: raw,
    (FLOOR_CURRENCY, "data/snowrecon_snowline.json"): lambda raw, root, paths: raw,
    (None, VIEW_MANIFEST): view_projection,
    (None, PLOTS): plot_projection,
    (None, "data/snowrecon_snowline.json"): snowline_projection,
    (None, "docs/snowrecon_snowline.json"): snowline_projection,
    (COMPONENTS, TRIM): json_projection(lambda data: {
        i: select(r, {"municipality", "bases_3ha"}) for i, r in data["parents"].items()}),
    (RESTATION, POLICY_REPORT): json_projection(lambda data: data["verified_ids"]),
    (POLICY_REPORT, HANDOFF_AUDIT): json_projection(audit_status),
    (PIPELINE, HANDOFF_AUDIT): json_projection(audit_status),
    (PIPELINE, RESTATION): json_projection(lambda data: [r["town"] for r in data["rows"]]),
}
PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"] = json_projection(
    lambda data: {"discretion_margin_m": data["discretion_margin_m"]})
PROJECTIONS[VIEW_CLEAR, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[FEWLOT_FURANO, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[NISEKO_MIDLOT, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[LOT_MIN, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[FURANO_VERIFIED, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[FURANO_MIDLOT, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[FURANO_FOLLOWUP, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[BACKLOG_106, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[SKITHROUGH_PREVIEW, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[FEWLOT, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[LIFT_GROWTH, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[FRINGE, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[COVERAGE_BOUNDS, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[
    CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[WHOLELOT, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[FURANO_ROADS, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[NISEKO_SEARCH, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[RANKOSHI_FINISH, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[RANKOSHI_RESUME, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[RESUME, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[ASHIBETSU, "scripts/snowrecon_us_gates.json"] = PROJECTIONS[CURRENT_CARDS, "scripts/snowrecon_us_gates.json"]
PROJECTIONS[PIPELINE, TRIM] = PROJECTIONS[COMPONENTS, TRIM]
PROJECTIONS[PIPELINE, POLICY_REPORT] = PROJECTIONS[RESTATION, POLICY_REPORT]
for consumer in BATCH_READS:
    PROJECTIONS[consumer, BATCH] = json_projection(lambda data, p=consumer: batch_projection(p, data))
for consumer in POLICY_READS:
    PROJECTIONS[consumer, POLICY] = lambda raw, root, paths, p=consumer: policy_bytes(p, policy(root))


def project_bytes(product, key, paths, root):
    project = PROJECTIONS.get((product, key), PROJECTIONS.get((None, key)))
    if key in (BATCH, POLICY) and not project:
        raise ValueError(f"missing projection for {product} <- {key}")
    raw = None if key == POLICY else (root / key).read_bytes()
    return project(raw, root, paths) if project else raw


def stamp(paths, root=ROOT, *, product=None):
    paths = tuple(paths)
    if product is None:
        canonical = tuple(p for p in paths if p != DOYU_POLYGONS)
        product = next((p for p, (deps, _) in PRODUCTS.items() if deps == canonical), None)

    def digest(key):
        path = root / key
        if not path.is_dir():
            return hashlib.sha256(project_bytes(product, key, paths, root)).hexdigest()
        # Cat-route endpoints live in the shards, outside the route summary.
        result = hashlib.sha256()
        pattern = "HON-*.json" if product == HONSHU_RESORTS else "*.json"
        if key in ("docs/snowrecon_honshu_amx_belt", "docs/snowrecon_honshu_amx_south"):
            pattern = "*.json.gz"
        if key == "docs/snowrecon_honshu_cardlots":
            pattern = "*.geojson"
        if key == "docs/snowrecon_us/nv-sweep/masks":
            pattern = "*.bin"
        for file in sorted(path.glob(pattern)):
            result.update(file.name.encode() + b"\0" + hashlib.sha256(file.read_bytes()).digest())
        return result.hexdigest()

    stamps = {path: digest(path) for path in paths}
    if WATCH in paths:
        stamps.update(watch_fields(root))
    return stamps


def tile_stamps(data):
    tiles = {}
    for pid, row in data["plots"].items():
        digest = row.get("dem1a_sha256")
        if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("invalid DEM1A provenance")
        tiles[f"dem1a/{pid}"] = digest
    for key, row in data.get("bounded_audit", {}).items():
        digest = row["mask_sha256"]
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("invalid gap mask")
        tiles[f"gap-mask/{key}"] = digest
    return tiles


def stamped(product, data, root=ROOT):
    if isinstance(data, MappingProxyType) or isinstance(data.get("plots"), MappingProxyType):
        raise ValueError("search objective cannot be stamped")
    inputs = stamp(dependencies(product, root), root, product=product)
    if product == BATCH:
        inputs.update(tile_stamps(data))
    result = {"_inputs": inputs, **payload(product, data, root)}
    if product == EDGE_REPORT:
        result["card"] = {**result["card"], **EDGE_DISPLAY}
    return result


def payload(product, data, root=ROOT):
    """Keep metadata out of plot iteration, without opening a free-text field."""
    if product == BATCH:
        check_batch(data)
    if product == LANDUSE:
        manifest = json.dumps(data.get("sources"), sort_keys=True).encode()
        if hashlib.sha256(manifest).hexdigest() != LANDUSE_SOURCES:
            raise ValueError("unreviewed land-use source versions or hashes")
    if "_inputs" not in data:
        return data
    inputs = data["_inputs"]
    if product == BATCH and isinstance(inputs, dict):
        inputs = inputs.copy()
        stations = json.loads((root / "scripts/snowrecon_batch_stations.json").read_bytes())
        for row in data["plots"].values():
            if "planner" in row:
                validate_planner(row["planner"], stations)
        for key, digest in tile_stamps(data).items():
            if inputs.pop(key, None) != digest:
                raise ValueError("invalid DEM1A provenance")
        if any(inputs.pop(k, None) != v for k, v in watch_fields(root).items()):
            raise ValueError("invalid DOP provenance")
    if (not isinstance(inputs, dict) or inputs.keys() != set(dependencies(product, root))
            or not all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v)
                       for v in inputs.values())):
        raise ValueError(f"invalid _inputs for {product}")
    return {k: v for k, v in data.items() if k != "_inputs"}


PARCEL_SOURCES = {
    "amx2024": {
        "url": "https://data.source.coop/smartmaps/amx-2024-04/MojMap_amx_2024.pmtiles",
        "release": "2024-04-18",
    },
    "mojxml": {
        "url": "https://www.geospatial.jp/ckan/dataset/houmusyouchizu-2026-1-72",
        "release": "2026-04-15",
    },
}


def parcel_source():
    import os
    name = os.environ.get("SNOWRECON_PARCEL_SOURCE", "amx2024")
    if name not in PARCEL_SOURCES:
        raise ValueError("unknown SNOWRECON_PARCEL_SOURCE")
    return dict(name=name, **PARCEL_SOURCES[name])


def companion(forest, cards, mapped_ids=()):
    # Keep legacy mapped references separate from XML-replayed HB assemblies.
    metrics = {r["snowrecon_id"]: r.get("metrics", {}) for r in cards}
    result = {}
    for pid, r in sorted(forest.items()):
        if not (r.get("base_clear") == r.get("doyu_basis") == "unverified"
                and r.get("kokuyu_pct") == r.get("hoan_pct") == 0):
            continue
        m = metrics.get(pid, {})
        refs = m.get("chiban") or []
        mapped = (pid in mapped_ids and len(refs) == m.get("parcel_count") and refs
                  and all(re.fullmatch(r"[一-龯ぁ-んァ-ヶー々０-９0-9－・ノ -]+ [0-9]+(?:-[0-9]+)*", x)
                          for x in refs))
        result[pid] = dict(
            municipality=r["doyu_muni"], base_clear=r["base_clear"], kokuyu_pct=0, hoan_pct=0,
            outline="legacy parcel assembly (not XML replayed)" if mapped else
                    "outline not parcel-exact: resolve before lookup",
            parcels=[dict(zip(("所在", "地番"), x.rsplit(" ", 1))) for x in refs] if mapped else [],
        )
    return result


def lidar_failure(row):
    """Fail closed on stale policy inputs, even during a stdlib-only merge."""
    grids = row.get("lidar_grids", [])
    if [g["step_m"] for g in grids] != [5, 10]:
        return "lidar_incomplete"
    if any(g["steep_m"] is not None and g["steep_m"] >= 100 for g in grids):
        return "lidar_steep"
    covered = [g for g in grids if g["cells"] and g["covered"] == g["cells"]]
    if row["return_mode"] == "natural" and any(g["return_m"] < 150 for g in covered):
        return "lidar_return"
    if not any(g["valid"] == g["cells"] and g["steep_m"] is not None for g in covered):
        return "lidar_incomplete"
    if row["return_mode"] == "graded" and not (
        8 <= row.get("lidar_min_deg", 0) <= row.get("lidar_max_deg", 90) <= 25
        and row.get("lidar_track_m", 0) >= 150
    ):
        return "lidar_track"
    return None


# Shared with the raster pipeline so offline policy reviews need no GIS packages.
RETURN_MIN = 150
RETURN_P25_MIN = 135
STEEP_LIMIT = 100


def natural_pass(stats):
    return stats["median"] >= RETURN_MIN and stats["p25"] >= RETURN_P25_MIN


def terrain_failure(row, policy=None):
    """Never promote a partial surface or override a prior lane veto."""
    if row.get("terrain_basis") == "rinya-laser":
        from snowrecon_forest_dem import trusted
        if not trusted(row):
            return "pending"
    elif row.get("terrain_basis") != "dem1a":
        return "pending"
    if row.get("coverage_ratio") != 1 or "bounded" in row:
        from snowrecon_lidar import accepted_bound
        if policy is None:
            policy = load_policy()
        if not accepted_bound(row, policy):
            return "pending"
    if any(row.get(key) is None for key in ("relief_1a", "return_msr", "steep_msr")):
        return "pending"
    if row["relief_1a"] < 150:
        return "relief"
    if row["steep_msr"]["median"] >= STEEP_LIMIT:
        return "steep"
    if row.get("return_mode") == "graded":
        if any((row.get(k) or 0) < RETURN_MIN for k in ("graded_3m", "graded_5m")):
            return "track"
    elif not natural_pass(row["return_msr"]):
        return "return"
    if "lane" in row and row["lane"] not in BST_LANES:
        reason = lidar_failure(row)
        if reason:
            return reason.removeprefix("lidar_")
    if row.get("handoff_lane") == "verify-doyu" and any(
        row.get(key) is not None and row[key] < 150 for key in ("lidar_return_5m", "lidar_return_10m")
    ):
        return "return"
    return None


def parcel_refs(row):
    if row.get("lane") in BST_LANES:
        return row["base_parcels"] + row["skithru_parcels"]
    return row.get("parcels", [])


REPLAY_LANES = ("replay-access", "replay-boundary")


def replay_allowed(row, policy):
    """Mixed-town evidence cannot bypass the replay policy by dropping its lane."""
    lane = row.get("lane")
    if " / " in row.get("municipality", "") and lane != "replay-boundary":
        return False
    return lane not in REPLAY_LANES or policy.get("allow_near_miss_replay") is True


def require_replay_policy(rows, policy):
    if any(not replay_allowed(row, policy) for row in rows):
        raise ValueError("near-miss publication requires allow_near_miss_replay and the appropriate lane")


def ready(row, policy):
    if isinstance(policy, MappingProxyType) or isinstance(policy.get("regions"), MappingProxyType):
        raise ValueError("search objective cannot verify a batch row")
    if row.get("lane") == "conditional" or not replay_allowed(row, policy):
        return False
    if row.get("terrain_basis") == "rinya-laser" and policy.get("accept_rinya_laser") is not True:
        return False
    if row.get("lane") == "trim-bst" and (not row.get("parent_id") or row.get("terrain_basis") != "dem1a"):
        return False
    if row.get("lane") in BST_LANES:
        outside = row["lane"] == "doyu-outside"
        if outside and (policy.get("accept_a13_outside") is not True
                        or row.get("doyu_basis") != OUTSIDE_BASIS or row.get("doyu_src") != OUTSIDE_SOURCE
                        or row.get("doyu_pct") != 0 or row.get("terrain_basis") != "dem1a"):
            return False
        base_only = outside and row.get("skithru_parcels") == [] and row.get("skithru_ha") == 0
        if ((not base_only and policy.get("allow_skithrough") is not True) or row.get("base_clear") is not True
                or row.get("base_ha", 0) < 3 or (not base_only and not 0 < row.get("skithru_ha", 0) <= 3 * row["base_ha"])
                or not row.get("base_parcels") or (not base_only and not 1 <= len(row.get("skithru_parcels", [])) <= 10)):
            return False
        if "floor_v2" in row and policy.get("regions", {}).get("Kamikawa") != "v2":
            return False
    if terrain_failure(row, policy) or row.get("handoff_lane") == "verify-doyu" or row.get("base_clear") is False:
        return False
    if (not row.get("cat") or not lift_pass(row.get("tbar"), policy) or row.get("road_m", 1001) > 1000
            or row.get("land_use") not in ("none", "notice") or row.get("permit") not in ("standard", "light")):
        return False
    if row.get("return_mode") == "graded" and policy.get("return_graded") is not True:
        return False
    if row.get("lane") == "kamikawa-v2":
        return policy.get("regions", {}).get("Kamikawa") == "v2" and row["floor_v2"] == "pass"
    return row["floor"] == "pass"


PASSING = {"ok", "seam fixed", "re-survey flag"}


def load_audit():
    path = ROOT / HANDOFF_AUDIT
    return payload(HANDOFF_AUDIT, json.loads(path.read_bytes()))["plots"] if path.exists() else {}


def parcel_digest(row):
    fields = [row["municipality"], row.get("chiban_source"), parcel_refs(row), row["parcel_geometries"]]
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


MIN_VIEW_CLEARANCE_M = 5


def view_flags(name, km, margins):
    clear = [k for k, m in margins.items() if m is not None and m >= MIN_VIEW_CLEARANCE_M]
    return dict(view_targets=clear, resort_view=name in clear, yotei_view="yotei" in clear,
                nearby_view=km <= 25 and bool(clear))


def validate_planner(p, manifest):
    """Closed public schema shared by privacy and offline evidence checks."""
    import math
    def number(v):
        return type(v) in (int, float) and math.isfinite(v)

    fields = """gate resort resort_km observer dem view_clear_m view_method view_targets view_osm
                resort_view yotei_view nearby_view station_id station station_km series_sha256 observed_pairs storm_days
                capacity_days lasts_to_refill model_test assumptions"""
    refs = dict(niseko="relation/14756845", rusutsu="way/1081650975", furano="way/598421263",
                kiroro="way/1081650641", yotei="node/204683948")
    if set(p) != set(fields.split()) or p["gate"] not in ("verified", "lane", "pending"):
        raise ValueError("planner fields")
    name, km = p["resort"], p["resort_km"]
    margins = p["view_clear_m"]
    if (name not in refs or name == "yotei" or not number(km) or km < 0
            or p["view_method"] != "GSI DEM line of sight"
            or set(margins) != {name, "yotei"} or p["view_osm"] != {k: refs[k] for k in margins}
            or not all(v is None or number(v) for v in margins.values())
            or any(p[k] != v for k, v in view_flags(name, km, margins).items())
            or any(type(p[k]) is not bool for k in ("resort_view", "yotei_view", "nearby_view"))
            or set(p["dem"]) - {"DEM1A", "DEM5A", "DEM10B"}
            or not (len(p["observer"]) == 3 and all(map(number, p["observer"])))):
        raise ValueError("planner DEM evidence")
    key = p["station_id"]
    if key is None:
        if any(p[k] is not None for k in ("station", "station_km", "series_sha256", "observed_pairs", "storm_days", "capacity_days")):
            raise ValueError("planner missing station")
    elif (key not in manifest["series"] or p["series_sha256"] != manifest["series"][key]
          or p["station"] != manifest["stations"][key]["enName"]
          or not number(p["station_km"]) or not 0 <= p["station_km"] <= 30
          or type(p["observed_pairs"]) is not int or p["observed_pairs"] < 0):
        raise ValueError("planner station")
    check = p["model_test"]
    reference = {"connected_ac": 145.31, "ski_m": 591, "route_drop_m": 172.1}
    if (set(check) != {"id", "metrics", "passed"} or check["id"] != "T84"
            or check["metrics"].keys() != reference.keys()
            or any(a != reference[k] or b is not None and not number(b)
                   for k, (a, b) in check["metrics"].items())
            or check["passed"] is not all(b is not None and abs(b-a) <= .01*a
                                          for a,b in check["metrics"].values())):
        raise ValueError("planner terrain benchmark")
    days, interval = p["capacity_days"], p["storm_days"]
    if (p["assumptions"] != dict(riders=12, laps_per_day=6, track_width_m=8, usable_share=.5)
            or interval is not None and (not number(interval) or interval <= 0 or not p["observed_pairs"])
            or days is not None and (not check["passed"] or not number(days) or days < 0 or not p["observed_pairs"])
            or p["lasts_to_refill"] is not (days >= interval if None not in (days, interval) else None)):
        raise ValueError("planner capacity")


def batch_csv(plots, sent, audit=None, *, policy=None):
    import io, csv

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    if policy is None:
        policy = load_policy()
    snow = snow_labels()
    returns = ["terrain_basis", "coverage_ratio", "relief_1a", "return_1a"]
    stats = ["return_msr_median", "return_msr_p25", "return_stable"]
    tracks = ["steep_1a", "graded_1a", "return_mode", "return_track_km", "return_switchbacks"]
    extra = ["prefecture", "pref_forest", "floor_v1", "floor_v2", "lidar_coverage",
             "lidar_return_5m", "lidar_return_10m", "park_zone", "special_zone_m"]
    if audit is None:
        audit = load_audit()
    ranking = "planner_rank resort resort_km view_method view_targets storm_days capacity_days station station_id station_km observed_pairs lasts_to_refill".split()
    access = ["road_src", "rdCtg", "parcel_municipality"] if any("road_src" in r for r in plots.values()) else []
    roles = any(r.get("lane") in BST_LANES and ready(r, policy) for r in plots.values())
    trim = any(r.get("lane") == "trim-bst" and ready(r, policy) for r in plots.values())
    watch = stamp([WATCH])
    provenance = [watch[WATCH], watch["doyu_checked_at"], watch["doyu_host"]]
    writer.writerow(
        "id municipality 所在 地番 parcel_area_m2 projected_crs holding forest_office assembly_area_ha vertical_m floor(active) return_m steep road_m cat tbar land_use permit ski_through_edge_m map_link lane check".split() + extra + ["watch_sha256", "watch_checked_at", "watch_host"] + returns + stats + tracks + (["role"] if roles else []) + (["parent_id"] if trim else []) + ["audit"] + ranking + access + list(SNOW_COLUMNS)
    )
    for pid, r in sorted(plots.items(), key=lambda item: item[1].get("planner_rank", 0)):
        plan = r.get("planner", {})
        if pid in set(sent) | {"RB-002", "RN-07"}:
            raise ValueError("excluded handoff")
        if r.get("lane") == "trim-bst" and r.get("parent_id") in set(sent) | {"RB-002", "RN-07"}:
            raise ValueError("excluded trim parent")
        report = audit.get(pid, {})
        if (not ready(r, policy) or report.get("status") not in PASSING
                or report.get("input_sha256") != parcel_digest(r)):
            continue
        verify = r.get("handoff_lane") == "verify-doyu"
        tab = "verify-doyu" if verify else "returns" if "lane" in r else "hokkaido-batch"
        revision = RETURN_MAP_REV if "lane" in r else MAP_REV
        bst = r.get("lane") in BST_LANES
        if bst:
            tab = "hokkaido-batch" if r["lane"] in ("trim-bst", "doyu-outside") else "bst"
            revision = "main"  # Pin to the first published map when available.
        for i, parcel in enumerate(parcel_refs(r)):
            role = "skithru" if bst and i >= len(r["base_parcels"]) else "base"
            writer.writerow(
                [
                    pid,
                    r["municipality"],
                    parcel["所在"],
                    parcel["地番"],
                    parcel["area_m2"],
                    f"EPSG:{r['area_crs']} WGS84 UTM",
                    "HB-006 + HB-007 contiguous holding (~61 ha), verify title separately"
                    if pid in {"HB-006", "HB-007"} and all(ready(plots.get(k, {}), policy) for k in ("HB-006", "HB-007")) else "",
                    f"Confirm 国有林 boundary ({r['forest_office_m']} m)" if r["forest_office_m"] is not None else "",
                    r["area_ha"],
                    r["vertical_m"],
                    r["floor_v1"] if r.get("lane") == "kamikawa-v2" else r["floor"],
                    r["return_m"],
                    r["steep_m"],
                    r["road_m"],
                    r["cat"],
                    r["tbar"],
                    r["land_use"],
                    r["permit"],
                    r["ski_through_edge_m"],
                    f"https://raw.githack.com/Horizon88/land-app/{revision}/docs/index.html?plot={pid}#snowrecon-{tab}",
                    r.get("lane", tab),
                    ("Purchase or lease only, no clearing, lifts or buildings. Check private vs municipal title. "
                     "A cat track through 保安林 may require permits or clearing. Reject routes requiring clearing.")
                    if role == "skithru" else
                    "Confirm title is not 北海道 (道有林)" if verify or r.get("lane") == "doyu-outside" else
                    "Kamikawa v2 pending" + (" / graded return pending" if r["return_mode"] == "graded" else "")
                    if r.get("lane") == "kamikawa-v2" else
                    "Graded return pending" if r.get("return_mode") == "graded" else
                    SNOW_HOLD if snow.get(pid, {}).get("verdict") == "fail" else "",
                    *(round(r[k], 2) if k.startswith("lidar_return") and r.get(k) is not None
                      else r.get(k, "") for k in extra),
                    *(provenance if verify else ["", "", ""]),
                    *(r.get(k, "") for k in returns),
                    *(r["return_msr"][k] for k in ("median", "p25", "stable")),
                    *(r.get(k, "") for k in tracks),
                    *([role] if roles else []),
                    *([r.get("parent_id", "")] if trim else []),
                    report["status"],
                    r.get("planner_rank", ""),
                    *(", ".join(plan.get(k, [])) if k == "view_targets" else plan.get(k) for k in ranking[1:]),
                    *([r.get("road_src", "osm"), r.get("rdCtg", ""), parcel.get("municipality", r["municipality"])]
                      if access else []),
                    *snow_fields(snow.get(pid)),
                ]
            )
    return output.getvalue()

def exclusion_csv(misses):
    """No parcel references or map links for withdrawn sites."""
    import csv, io

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow("reserved_id municipality decision failed return_m lidar_return_5m lidar_return_10m park_zone special_zone_m".split())
    for r in sorted(misses, key=lambda m: m.get("reserved_id", "")):
        if r.get("reserved_id"):
            for grid in r.get("lidar_grids", []):
                r = dict(r, **{f"lidar_return_{grid['step_m']}m": grid["return_m"]})
            writer.writerow([r["reserved_id"], r["municipality"], "EXCLUDED - do not pursue",
                             r["failed"], r["return_m"],
                             *(round(r[k], 2) if r.get(k) is not None else "" for k in
                               ("lidar_return_5m", "lidar_return_10m")),
                             r.get("park_zone", ""), r.get("special_zone_m", "")])
    return output.getvalue()
