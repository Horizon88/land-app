"""Parcel use and Panama tenure from public listing evidence only."""
import re


UNBUILDABLE = re.compile(
    r"\b(?:unbuildable|non[- ]?buildable|not buildable|no building permits?|"
    # "ne građevinsko", "NE-građevinsko", "negradjevinsko": any spacing or punctuation.
    r"ne[\s\-–.,/]*gra(?:đ|dj)evinsk\w*|(?:nije|izvan|van)[\s\-–.,/]+gra(?:đ|dj)evinsk\w*|"
    r"non edificabile|no edificable|(?:no|non) urbanizable|inconstructible|"
    r"freiland|grünland)\b|市街化調整区域", re.I)
FOREST = re.compile(
    r"\b(?:forest(?: ?land)?(?! views?\b)|"
    r"šum[aeiu]|šumom|šumama|pošumljen\w*|šumsk\w* (?:zemlji\w*|parcel\w*|čestic\w*|površin\w*|teren\w*|posjed\w*)|"
    r"suma|šumsko|sumsko)\b|山林|保安林|ที่ป่าไม้", re.I)
AGRICULTURAL = re.compile(
    r"\b(?:(?<!non-)(?<!non )agricultur\w*|farm ?land|arable|pastures?|orchards?|vineyards?|olive groves?|"
    r"plantation|poljo?p\w*|oranic\w*|livad(?:a|e|u|om|ama)|pašnja\w*|maslinik\w*|"
    r"vinograd(?:a|e|i|u|om|ima)?|voćnja\w*|agricol\w*|r[uú]stic[oa]|landwirtschaft\w*|"
    r"ackerland|weideland|sor ?por ?kor|s\.?p\.?k\.?)\b|農地|田畑|"
    r"ที่นา|ที่ดิน(?:การ)?เกษตร|เกษตรกรรม|เพื่อ(?:การ)?เกษตร|สวนยาง|สวนปาล์ม|ส\.ป\.ก", re.I)
BUILDING = re.compile(
    r"\b(?:građevinsk\w*|gradjevinsk\w*|građ\.|building (?:plot|land|permit)|buildable|residential|"
    r"stambeno|komercijalno|bauland|bauplatz|wohngebiet|edificabile|edificable|urbani[sz]able|terreno urbano|"
    r"construction land|zoned for)|住居|商業|ที่อยู่อาศัย|ปลูกบ้าน", re.I)
# A use word right after one of these, in the same phrase (no comma or dash
# between), describes the surroundings.
NEARBY = re.compile(
    r"((?:overlooking|near|nearby|next to|close to|beside|adjacent to|surrounded by|bordering|borders?|"
    r"views? (?:of|over|to|across)|facing|opposite|uz|pored|pokraj|kraj|blizu|u blizini|"
    r"pogled(?:om)? na|graniči\w*|okružen\w*|iznad|ispod))\s+(?:\w+\s+){0,2}$", re.I)
NOT_BUILDABLE = ("agricultural", "forest", "unbuildable", "mixed")


def mentions(pattern, text, places):
    """Spans of `pattern` that describe the parcel itself."""
    found = []
    for m in pattern.finditer(text):
        if m.group(0).casefold() in places:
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
    copy = " ".join(str(r.get(k) or "") for k in ("name", "title", "desc", "description", "t"))
    for text in [str(r.get(k) or "") for k in fields] + [copy]:
        text = text.strip()
        if not text:
            continue
        if text.casefold() in (*NOT_BUILDABLE, "building"):
            return text.casefold()
        if text == "เกษตร":
            return "agricultural"
        unbuildable = mentions(UNBUILDABLE, text, places)
        # Read negations first so "not buildable" never counts as buildable.
        for start, end in unbuildable:
            text = text[:start] + " " * (end - start) + text[end:]
        forest = mentions(FOREST, text, places)
        farm = mentions(AGRICULTURAL, text, places)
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


def possession_rights(*fields):
    for value in fields:
        text = re.sub(r"[-_\s]+", " ", str(value or ""))
        for m in ROP.finditer(text):
            if not re.search(r"\b(?:not|no|without|sin)(?: an?)? $", text[:m.start()], re.I):
                return True
    return False
