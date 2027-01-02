"""Parcel use and Panama tenure from public listing evidence only."""
import re


UNBUILDABLE = re.compile(
    r"\b(?:unbuildable|non[- ]?buildable|not buildable|no building permits?|"
    # "ne građevinsko", "NE-građevinsko", "negradjevinsko": any spacing or punctuation.
    r"ne[\s\-–.,/]*gra(?:đ|dj)evinsk\w*|(?:nije|izvan|van)[\s\-–.,/]+gra(?:đ|dj)evinsk\w*|"
    r"non edificabile|no edificable|(?:no|non) urbanizable|inconstructible|"
    r"freiland|grünland)\b|市街化調整区域", re.I)
FOREST = re.compile(
    r"\b(?:forest[- ]?land|timber[- ]?land|forest (?:parcel|plot)|forestry zone|"
    r"šum[aeiu]|šumom|šumama|pošumljen\w*|šumsk\w* (?:zemlji\w*|parcel\w*|čestic\w*|površin\w*|teren\w*|posjed\w*)|"
    r"šumsko|sumsko)\b|山林|ที่ป่าไม้|"
    # Generated protection-forest shares include zeroes. A standalone flag still counts.
    r"保安林(?!\s*[:：=]?\s*(?:[0０]+(?:[.．][0０]+)?(?![\d.．])|[-−]\d|なし|無|不明|(?:false|no|unknown|n/a)\b))", re.I)
# Without the accent this is also a common Spanish word ("de suma belleza").
CROATIAN_SUMA = re.compile(r"\bsuma\b", re.I)
AGRICULTURAL = re.compile(
    r"\b(?:(?<!non-)(?<!non )agricultur\w*|farm ?land|arable|pastures?|orchards?|vineyards?|olive groves?|"
    r"plantation|poljo?p\w*|oranic\w*|livad(?:a|e|u|om|ama)|pašnja\w*|maslinik\w*|"
    r"vinograd(?:a|e|i|u|om|ima)?|voćnja\w*|agricol\w*|r[uú]stic[oa]|landwirtschaft\w*|"
    r"ackerland|weideland)\b|農地|田畑", re.I)
# A crop describes the present use, not a restriction on a Thai deed.
THAI_AG_TITLE = re.compile(
    r"\b(?:sor[- ]?por[- ]?kor|s\.? ?p\.? ?k)\b|ส\s*\.?\s*ป\s*\.?\s*ก|"
    r"\b(?:ag|agriculture|agricultural(?: (?:use|purposes))?)[- ]only\b|"
    r"(?:เพื่อ(?:การ)?เกษตร(?:กรรม)?|เกษตรกรรม)\s*เท่านั้น", re.I)
NEGATED_TITLE = re.compile(r"(?:\b(?:not|no|without)(?: an?)?|ไม่ใช่|ไม่เป็น)\s*$", re.I)
BUILDING = re.compile(
    r"\b(?:građevinsk\w*|gradjevinsk\w*|građ\.|building (?:plot|land|permit)|buildable|residential|"
    r"stambeno|komercijalno|bauland|bauplatz|wohngebiet|edificabile|edificable|urbani[sz]able|terreno urbano|"
    r"construction land|zoned for)|住居|商業|ที่อยู่อาศัย|ปลูกบ้าน", re.I)
# Allow intervening name components ("Timberland Ridge Rd"), but not prose
# such as "Timberland near Oak Village".
FOREST_NAME_END = re.compile(
    r"(?:[ \t]+(?!(?i:near|by|for|in|at|on|along|with)\b)[A-Z][\w’'-]*){0,3}[ \t]+"
    r"(?:(?i:heights|estates|village|subdivision)|(?=[A-Z])(?i:estate|avenue|ave|road|rd|drive|dr|street|st|"
    r"boulevard|blvd|lane|ln|court|ct|circle|cir|way|parkway|pkwy))\b")
# Some Rizal project listings shorten "Timberland Heights" to "Timberland".
RIZAL_PROJECT = re.compile(r"\b(?:(?:The Glades|Celestia) Timberland\b|Timberland(?= Lot\b[^|.,;]{0,32}\bSan Mateo\b))", re.I)
# A use word right after one of these, in the same phrase (no comma or dash
# between), describes the surroundings.
NEARBY = re.compile(
    r"((?:overlooking|near|nearby|next to|close to|beside|adjacent to|surrounded by|bordering|borders?|"
    r"views? (?:of|over|to|across)|facing|opposite|uz|pored|pokraj|kraj|blizu|u blizini|"
    r"pogled(?:om)? na|graniči\w*|okružen\w*|iznad|ispod))\s+(?:\w+\s+){0,2}$", re.I)
# Longer coordinated descriptions, e.g. "across vast public and private forestland".
FOREST_BEFORE = re.compile(
    r"\b(?:across (?:\w+ ){0,2}(?:from|public|national|state)|hunting across|borders?)\s+(?:\w+\s+){0,3}$", re.I)
# The forest can be the subject. Keep "forest land borders a creek" as parcel evidence.
FOREST_AFTER = re.compile(
    r"\s+(?:(?:is |lies )?nearby\b|runs? from the (?:\w+ )?boundary\b|"
    r"(?:borders?|adjoins?|abuts?|surrounds?|(?:is |lies )?(?:beside|next to|adjacent to|near|opposite)) "
    r"(?:(?:most|part|all) of )?(?:(?:the|this|our|your) )?(?:property|parcel|plot|lot|ranch|farm|site|tract)\b)", re.I)
NOT_BUILDABLE = ("agricultural", "forest", "unbuildable", "mixed")


def mentions(pattern, text, places):
    """Spans of `pattern` that describe the parcel itself."""
    found = []
    for m in pattern.finditer(text):
        if m.group(0).casefold() in places:
            continue
        if pattern is FOREST:
            if FOREST_NAME_END.match(text, m.end()):
                continue
            if FOREST_BEFORE.search(text[max(0, m.start() - 64):m.start()]) or FOREST_AFTER.match(text, m.end()):
                continue
        near = NEARBY.search(text[max(0, m.start() - 40):m.start()])
        # A cue that is the locality itself ("Donji Kraj", "Uz") is no preposition.
        if near and not set(re.findall(r"\w+", near.group(1).casefold())) <= places:
            continue
        found.append(m.span())
    return found


def land_use(r):
    """Specific source labels take precedence over the title and description."""
    if r.get("ag_land") is True:
        return "agricultural"
    places = {w.casefold() for k in ("a", "city", "rg") for w in re.findall(r"\w+", str(r.get(k) or ""))}
    fields = ("land_type", "land_use", "zoning", "land_status", "land_cat")
    copy = " | ".join(str(r.get(k) or "") for k in ("name", "title", "desc", "description", "t"))
    if r.get("cf") == "Philippines" and r.get("rg") == "Rizal":
        copy = RIZAL_PROJECT.sub(" ", copy)
    labels = [(k, str(r.get(k) or "").strip()) for k in fields]
    thai = r.get("cf") == "Thailand"
    # A restriction can be recorded separately from the listing's use or zoning.
    if thai or not r.get("cf"):
        deeds = ("title_deed", "deed_type", "tenure", "title_note", "ownership")
        evidence = [text for _, text in labels] + [copy] + [str(r.get(k) or "") for k in deeds]
        if any(not NEGATED_TITLE.search(text[:m.start()])
               for text in evidence for m in THAI_AG_TITLE.finditer(text)):
            return "agricultural"
    for field, text in labels + [(None, copy)]:
        if not text:
            continue
        label = text.casefold()
        if field == "zoning" and label in ("mixed", "mixed-use", "mixed use"):
            return "building"
        if field and label in (*NOT_BUILDABLE, "building"):
            if thai and label == "agricultural":
                continue
            return label
        unbuildable = mentions(UNBUILDABLE, text, places)
        # Read negations first so "not buildable" never counts as buildable.
        for start, end in unbuildable:
            text = text[:start] + " " * (end - start) + text[end:]
        forest = mentions(FOREST, text, places)
        if not forest and r.get("cf") == "Croatia":
            forest = mentions(CROATIAN_SUMA, text, places)
        farm = not thai and mentions(AGRICULTURAL, text, places)
        building = mentions(BUILDING, text, places)
        if (farm or unbuildable or forest) and building:
            return "mixed"
        if forest:
            return "forest"
        if farm:
            return "agricultural"
        if unbuildable:
            return "unbuildable"
        if building:
            return "building"
    return None


def land_pool(land_class):
    """Unlabelled plots can still support ordinary sales, never restricted uses."""
    return land_class if land_class in NOT_BUILDABLE else None


def listing_pool(r):
    """For Thai seller signals, computed before the ranking pass."""
    return land_pool(land_use(r)) if r.get("tp") == "land" else None


ROP = re.compile(r"\b(?:rights? of possession|possession rights?|possessory rights?|"
                 r"derechos? posesorios?|r\.?\s*o\.?\s*p)\b", re.I)


FORMER_OR_NEGATED_ROP = re.compile(
    r"\b(?:not|no(?: longer)?|without|sin|ya no|former(?:ly)?|previously|"
    r"converted from|converted out of|antes|convertid[oa] de)(?: (?:an?|the|under|held as))? $", re.I)
CONVERTED_ROP = re.compile(
    r"^[.,: ]+(?:(?:(?:has been|was|now) )?converted to (?:a )?title|now titled|ya titulad[oa])\b", re.I)


def possession_rights(*fields):
    for value in fields:
        text = re.sub(r"[-_\s]+", " ", str(value or ""))
        for m in ROP.finditer(text):
            if FORMER_OR_NEGATED_ROP.search(text[:m.start()]) or CONVERTED_ROP.match(text[m.end():]):
                continue
            return True
    return False
