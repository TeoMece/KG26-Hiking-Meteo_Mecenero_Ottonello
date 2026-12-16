#!/usr/bin/env python3
"""Entity Definition (Phase 4) - entity matching of the places (5).

A trail of the SAT catalogue starts at, ends at or passes through a trail point (trail_points.csv, Phase 2). When
that point is a place we already have from OpenStreetMap or from the list of the agriturismi (a hut, a malga, a
pass, a peak, a lake, a parking), the two are the same entity: the specific place stays and the trail point goes
(Purpose Formalization Sheet: "the specific POI when the endpoint is one, otherwise a TrailPoint"). The same holds
for a place that is twice in OpenStreetMap, and for a trail point that is twice in the SAT catalogue. Reads the
cleaned datasets of Phase 2 and writes

  matching/place_matches.csv   placeId (to replace), samePlaceAs (the one that stays), rule, metres, names, type

The cleaned datasets do not change: replace() applies the table to the columns that hold a placeId.

    python3 entity_matching.py        (standard library only; uses the name and distance functions of clean_data.py)
"""
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
csv.field_size_limit(10 ** 9)  # the geometries
sys.dont_write_bytecode = True  # no __pycache__ in the Phase 2 folder
sys.path.insert(0, str(HERE.parent / "Phase 2 - Language Definition" / "data_layer"))
from clean_data import haversine, norm_name, read_csv  # noqa: E402

OUT = HERE / "matching" / "place_matches.csv"
FIELDS = ["placeId", "samePlaceAs", "rule", "metres", "name", "sameName", "sameType", "elevation", "sameElevation"]

# Distances (m) between the SAT point and the place
SAME_TYPE_M = 100   # same type of place, and a word of the name in common
SAME_NAME_M = 250   # the whole name, only for passes and lakes: they are wide, a hut and a summit are a point
POSITION_M = 15     # the position: huts, passes and peaks only. On the named points, the nearest hut, pass or peak
#                     within 15 m has a word of the name in common in 155 cases of 165
DUPLICATE_M = 50    # the same name twice in OpenStreetMap
TWIN_M = 60         # the same name and elevation on two trail points: 28 pairs up to 58 m, the next one is at 119 m

# Same place, checked by hand (70 m at most, the same type of place, written in another way or in another language)
BY_HAND = {"tp:46.40456,11.60828": "osm:node/29540123",     # Passo Carezza - Jouf de Ciareja = Passo di Costalunga
           "tp:46.34359,11.70143": "osm:node/4798244929",   # Pas de Lujia = Passo Lusia
           "tp:46.34374,11.70121": "osm:node/4798244929",
           "tp:46.15970,10.81363": "osm:node/310139031",    # Passo Bandalors = Passo Bregn de l'Ors
           "tp:46.45742,11.86477": "osm:way/107176081",     # Capanna Cima 11 = Rifugio Cima Undici
           "tp:46.25136,11.14150": "osm:node/1411029986",   # Rifugio e Malga Craun = Malga Kraun
           "tp:45.97100,11.18595": "osm:way/1287114357",    # Bivacco Vigolana = Bivacco Giacomelli alla Madonnina
           "tp:46.41673,11.71932": "osm:way/168921354",     # Malga Crocefisso = Malga Crocifisso
           "tp:46.50499,11.70775": "odt:186"}               # Malga Sassopiatto - o del Luch = Malga Sasso Piatto
# Kept as two places (team decision of 16/12): near and of the same type, but no source gives the two names together
NOT_SAME = {"tp:45.99444,11.43685"}                        # Baite Lanzòla, 9 m from Bivacco Aldo e Mario
# The same place twice in OpenStreetMap under two names, checked by hand (26 m at most): replaced -> the one that stays
TWICE = {"osm:node/1336725512": "odt:191",               # Fogajard = Chalet Fogajard
         "osm:node/9845827818": "odt:235",               # Cantina Madonna delle Vittorie = Madonna delle Vittorie
         "osm:way/255119471": "odt:270",                 # Malga Vallazza = Malga Vallazza Agritur
         "osm:node/3096744952": "osm:node/3096744951",   # Ristorante Rifugio Predaia = Rifugio Predaia
         "osm:node/5083826693": "osm:way/320980323",     # Maranza = Rifugio Maranza
         "osm:node/6709617864": "osm:way/160080025",     # Ristorante Valbiolo = Rifugio Malga Valbiolo
         "osm:node/9524677473": "osm:way/162774975",     # Doss del Sabion = Rifugio Doss del Sabion
         "osm:node/11138943607": "osm:way/94750442",     # Rifugio Val Amola-Giovanni Segantini = Rifugio Segantini
         "osm:node/292021580": "osm:node/13352898314",   # Pizzeria Quattro Stagioni = Ristorante Pizzeria 4 Stagioni
         "osm:node/4315381290": "osm:node/4945613322",   # Lago d'oro = Ristorante Lago d'oro
         "osm:node/4773487682": "osm:node/5052297238",   # Col de Costabela = Cima di Costabella
         "osm:node/3461744776": "osm:node/5126109261",   # a peak without a name in the position of Cima Spiaz
         "osm:node/14315959409": "osm:node/14315942275"} # two viewpoints without a name in the same position
# First word of a SAT name -> where the place can be (file, kind), in order of preference
HUT, FOOD = ("shelters", ""), ("food_places", "")
TYPES = {w: places for words, places in (
    ("RIFUGIO RIFUGI RIF BIVACCO BIV CAPANNA BAITA BAITE BAITO BAIT RICOVERO", (HUT, FOOD)),
    ("MALGA RISTORANTE TRATTORIA BAR ALBERGO AGRITUR CHALET", (FOOD, HUT)),
    ("PASSO PAS PASS BOCCA BOCCHETTA BOCHET FORCELLA SFORCELA FORZELETA FORZELON FORCOLOTTA FORCIA SELLA SELLETTA SELA "
     "VALICO PORTA PORTE", (("landforms", "mountain pass"),)),
    ("MONTE CIMA COL DOS DOSS DOSSO PIZ BECCO PALA MAZZA CORNO PUNTA CROZ SASSO SAS SPIZ TORRE", (("landforms", "peak"),)),
    ("LAGO LAGHETTO LAGHI", (("scenic_spots", "lake"),)),
    ("PARCHEGGIO PARCHEGGI", (("parkings", ""),))) for w in words.split()}
ARTICLES = set("A AI AL ALLA ALLE D DA DAL DE DEI DEL DELL DELLA DELLE DELLO DI E ED EL I IL L LA LE LO O UN".split())
# words that alone do not make two names the same
WEAK = set(TYPES) | set("ALTA ALTO BASSA BASSO CASA EX GRANDE HOTEL NORD NUOVA PIAN PICCOLA PICCOLO PIZZERIA PRA SAN SANT "
                        "SANTA SOPRA SOTTO SUD VAL VALLE VECCHIA HUTTE".split())


def words(s):
    """The words of a name in order, without accents."""
    return re.findall(r"[A-Z0-9]+", norm_name(s))


def plain(ws):
    """The words as a set, without articles (unless there is nothing else: 'Bocca da Lè'). Double letters and j are
    written in more than one way in the dialects ('Pas de Laussa' / 'Passo di Lausa', 'Iuribrutto' / 'Juribrutto')."""
    return frozenset(re.sub(r"(.)\1", r"\1", w.replace("J", "I")) for w in [w for w in ws if w not in ARTICLES] or ws)


def clauses(name):
    """'PASSO LE SELLE - PAS DE LE SELE', 'Passo Paradiso (o del Monticello)' -> the names one by one."""
    return [c for c in (words(x) for x in re.split(r"\s+-\s+|\s*/\s*|\(|;|\s+o\s+|-(?=Rif)", name)) if c]


def strip_type(ws):
    return (ws[0], plain(ws[1:])) if ws and ws[0] in TYPES else (None, plain(ws))


class Places:
    """The places by position."""
    def __init__(self):
        self.cells = defaultdict(list)
        for f in ("shelters", "food_places", "landforms", "scenic_spots", "parkings"):
            for r in read_csv(f + ".csv")[1]:
                r.update(file=f, p=(float(r["latitude"]), float(r["longitude"])), kind=r.get("kind", ""))
                r["names"] = [(plain(c), strip_type(c)[1]) for c in clauses(r["name"])]
                self.cells[self.cell(r["p"])].append(r)
        self.by_id = {r["placeId"]: r for c in self.cells.values() for r in c}

    @staticmethod
    def cell(p):
        return int(p[0] * 250), int(p[1] * 250)  # 440 m x 310 m: two cells around cover SAME_NAME_M

    def near(self, p, metres):
        i, j = self.cell(p)
        found = ((haversine(p, r["p"]), r) for a in range(-2, 3) for b in range(-2, 3) for r in self.cells[i + a, j + b])
        return sorted(((d, r) for d, r in found if d <= metres), key=lambda x: (x[0], x[1]["placeId"]))


def match_name(point, places):
    """(place, distance) with the name of the trail point, or None. The clauses of the name are tried in order: the
    first is the point itself, the others are a second name or what else is there ('FORCELLA GRANDE - Bivacco')."""
    first = None
    near = places.near(point["p"], SAME_NAME_M)
    for c in clauses(point["name"]):
        kind, core = strip_type(c)
        if not core and kind:  # 'MALGA CAMPA - Bivacco'
            core = first or frozenset()
        first = first or core
        if not core:
            continue
        if kind is None:  # no type ('I CROZZETTI'): the whole name of a natural place
            for d, r in near:
                if d <= SAME_TYPE_M and r["file"] in ("landforms", "scenic_spots") and any(core == full for full, _ in r["names"]):
                    return r, d
            continue
        for file, sub in TYPES[kind]:
            found = []
            for d, r in near:
                if r["file"] == file and sub in r["kind"]:
                    same = (d <= SAME_TYPE_M or sub in ("mountain pass", "lake")) and any(core == rest for _, rest in r["names"])
                    part = d <= SAME_TYPE_M and any((core & rest) - plain(WEAK) for _, rest in r["names"])
                    if same or part:
                        found.append((not same, d, r["placeId"], r))
            if found:
                _, d, _, r = min(found, key=lambda x: x[:3])
                return r, d
    return None


def match_position(point, places):
    """A trail point on a hut, a pass or a peak, when it has no name, or the name is of the same type of place ('PASSO
    CAREZZA' is 11 m from 'Passo di Costalunga', the same pass) or has a word in common ('pr. BOCCA DE SAVÀL' is 0 m
    from 'Bocca Saval')."""
    name = plain(words(point["name"])) - plain(WEAK)
    types = [TYPES[c[0]] for c in clauses(point["name"]) if c[0] in TYPES]
    for d, r in places.near(point["p"], POSITION_M):
        if r["file"] in ("shelters", "landforms") and (
                not point["name"] or any(name & full for full, _ in r["names"]) or any(r["file"] == f and k in r["kind"] for t in types for f, k in t)):
            return r, d
    return None


def duplicates(places):
    """The same place twice in OpenStreetMap: the ones of TWICE, and the ones with the same name (not empty) in the same
    file, or in the huts and in the restaurants. The hut stays before the restaurant, the agriturismo of the official
    list before the OSM element."""
    rank = lambda r: (r["file"] != "shelters", not r["placeId"].startswith("odt:"), r["placeId"])
    by_id = places.by_id
    out = {a: (by_id[a], by_id[b], haversine(by_id[a]["p"], by_id[b]["p"])) for a, b in TWICE.items()}
    for r in sorted((r for c in list(places.cells.values()) for r in c if r["name"] and r["file"] != "parkings"), key=rank):
        for d, s in places.near(r["p"], DUPLICATE_M):
            if (s["placeId"] != r["placeId"] and s["placeId"] not in out and r["placeId"] not in out
                    and Counter(words(s["name"])) == Counter(words(r["name"]))
                    and (s["file"] == r["file"] or (r["file"], s["file"]) == ("shelters", "food_places"))):
                out[s["placeId"]] = (s, r, d)
    return out


def twins(points, matched):
    """The same trail point twice: SAT gives the same name and the same elevation to the ends of tracks that do not touch
    ('SERRADA', on the two sides of a road). One stays: the one that is already a place, or else a junction."""
    by_name, out = defaultdict(list), {}
    for t in points:
        if t["name"] and t["elevation"]:
            by_name[tuple(words(t["name"]))].append(t)
    for t in sorted(points, key=lambda t: (t["placeId"] not in matched, "junction" not in t["kind"], t["placeId"])):
        if t["placeId"] not in out:
            for s in by_name[tuple(words(t["name"]))]:
                if (s is not t and s["placeId"] not in matched and s["placeId"] not in out and haversine(s["p"], t["p"]) <= TWIN_M
                        and abs(int(s["elevation"]) - int(t["elevation"])) <= 5):
                    out[s["placeId"]] = (s, t)
    return out


def match():
    places = Places()
    same = duplicates(places)
    rows = [{"placeId": s["placeId"], "samePlaceAs": r["placeId"], "rule": "twice in OpenStreetMap", "metres": round(d),
             "name": s["name"], "sameName": r["name"], "sameType": r["kind"], "elevation": s["elevation"],
             "sameElevation": r["elevation"]} for s, r, d in same.values()]
    points, matched = read_csv("trail_points.csv")[1], {}

    def add(t, r, rule):
        rows.append({"placeId": t["placeId"], "samePlaceAs": r["placeId"], "rule": rule, "metres": round(haversine(t["p"], r["p"])),
                     "name": t["name"], "sameName": r["name"], "elevation": t["elevation"], "sameElevation": r["elevation"],
                     "sameType": r["kind"] or r["file"]})

    for t in points:
        t["p"] = (float(t["latitude"]), float(t["longitude"]))
        if t["placeId"] in NOT_SAME:
            continue
        rule, found = "name", match_name(t, places) if t["name"] else None
        if t["placeId"] in BY_HAND:
            r = places.by_id[BY_HAND[t["placeId"]]]
            rule, found = "by hand", (r, haversine(t["p"], r["p"]))
        if not found:
            rule, found = "position", match_position(t, places)
        if found:
            r = found[0]
            matched[t["placeId"]] = same[r["placeId"]][1] if r["placeId"] in same else r
            add(t, matched[t["placeId"]], rule)
    for s, t in twins(points, matched).values():
        add(s, matched.get(t["placeId"], t), "twice in SAT")
    return sorted(rows, key=lambda r: (r["rule"], r["placeId"]))


def replace(path, table=None):
    """A row of trails, routes or via_ferratas with the places that stay in startsAt, endsAt and passesThrough (which
    never holds the start, the end or the same place twice)."""
    table = table or load()
    start, end = (table.get(path.get(c), path.get(c)) for c in ("startsAt", "endsAt"))
    out = {**path, "startsAt": start, "endsAt": end}
    if "passesThrough" in path:
        through = dict.fromkeys(table.get(p, p) for p in path["passesThrough"].split(";") if p)
        out["passesThrough"] = ";".join(p for p in through if p not in (start, end))
    return out


def replace_links(rows, table=None):
    """The rows of isNear or passesNear with the places that stay: no link twice, and none from a place to itself (a
    trail that starts at a parking: the trail point near the parking is now the parking, and isNear is irreflexive)."""
    table = table or load()
    links = dict.fromkeys(tuple(table.get(v, v) for v in r.values()) for r in rows)
    return [dict(zip(rows[0], link)) for link in links if link[0] != link[1]]


def load():
    with open(OUT, encoding="utf-8") as f:
        return {r["placeId"]: r["samePlaceAs"] for r in csv.DictReader(f)}


def main():
    rows = match()
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    table = load()
    assert len(table) == len(rows) and not set(table) & set(table.values()), "a place is replaced twice, or by a replaced one"
    print(f"-> {OUT.name}: {len(rows)} rows; {dict(Counter(r['rule'] for r in rows))}")
    print("   type of the place that stays:", dict(Counter(r["sameType"] for r in rows if r["rule"][:5] != "twice").most_common()))
    for name in ("trails", "routes", "via_ferratas"):
        paths = [replace(p, table) for p in read_csv(name + ".csv")[1]]
        for c in ("startsAt", "endsAt", "passesThrough"):
            if c in paths[0]:
                print(f"   {name}: {c} at a place of another type than TrailPoint: "
                      f"{sum(any(x and not x.startswith('tp:') for x in p[c].split(';')) for p in paths)} of {len(paths)}")


if __name__ == "__main__":
    main()
