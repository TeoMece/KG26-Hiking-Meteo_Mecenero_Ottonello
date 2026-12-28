#!/usr/bin/env python3
"""Entity Definition (Phase 4) - check of the RDF made with Karma.

Builds from every file of karma/csv/ the triples that Karma has to write and compares them with karma/rdf/. The name of
the file gives the class and the names of the columns the properties (see prepare_karma.md); the class of a linked
entity and the datatype of a value are the range of the property in hmkg.owl.

    python3 check_karma.py             # all the files, without the weather
    python3 check_karma.py --weather   # the weather files, about 10 seconds each
                                       (standard library only)
"""
import csv
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
CSV, RDF = HERE / "karma" / "csv", HERE / "karma" / "rdf"
ETYPE = "http://knowdive.disi.unitn.it/etype#"
XSD = "http://www.w3.org/2001/XMLSchema#"
TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"
TRIPLE = re.compile(r'(<[^>]*>) (<[^>]*>) (<[^>]*>|"(?:[^"\\]|\\.)*"(?:\^\^<[^>]*>)?) \.')

# what the ontology leaves open: from and to have no range, isInValley no single domain
JOURNEYS = {"CarJourney": {"from": "Municipality", "to": "Parking"},
            "PublicTransportJourney": {"from": "PublicTransportStop", "to": "PublicTransportStop"}}
DOMAINS = {"isInValley": "HikingPath"}


def triples(path):
    """The triples of a file of Karma (one per line), every term as it is written."""
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                m = TRIPLE.fullmatch(line.strip())
                assert m, f"{path.name}, line {n}: not a triple"
                yield m.groups()


def ontology():
    """Domain and range of the properties: {name without has_: {"domain": ..., "range": ...}}."""
    rdf, rdfs, owl = ("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}", "{http://www.w3.org/2000/01/rdf-schema#}",
                      "{http://www.w3.org/2002/07/owl#}")
    root, found = ET.parse(HERE / "hmkg.owl").getroot(), {}
    for p in [*root.iter(f"{owl}ObjectProperty"), *root.iter(f"{owl}DatatypeProperty")]:
        about = p.get(f"{rdf}about")
        if about:
            found[about.removeprefix(f"{ETYPE}has_")] = {
                k: p.find(rdfs + k).get(f"{rdf}resource") if p.find(rdfs + k) is not None else None
                for k in ("domain", "range")}
    return found


def expected(path, properties):
    """The triples of a CSV file. A file is an EType, or a link table: <property>, <property>_<class of the first
    column>, or HikingPath_geometry."""
    name = "WeatherObservation" if path.stem.startswith("WeatherObservation") else path.stem
    first, _, second = name.partition("_")
    if first in properties:
        etype, prop = second or DOMAINS.get(first) or properties[first]["domain"].removeprefix(ETYPE), first
    else:
        etype, prop = first, second
    with open(path, encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        columns = [prop] if prop else next(rows)[1:]
        if prop:
            next(rows)
        ranges = [ETYPE + JOURNEYS[name][c] if c in JOURNEYS.get(name, ()) else properties[c]["range"] or ""
                  for c in columns]
        for uri, *values in rows:
            yield f"<{uri}>", TYPE, f"<{ETYPE}{etype}>"
            for column, range_, value in zip(columns, ranges, values):
                if not value:
                    continue
                if range_.startswith(ETYPE):
                    yield f"<{value}>", TYPE, f"<{range_}>"
                    term = f"<{value}>"
                else:
                    term = '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
                    if range_.startswith(XSD) and range_ != f"{XSD}string":
                        term += f"^^<{range_}>"
                yield f"<{uri}>", f"<{ETYPE}has_{column}>", term


def check(path, properties):
    want, got = set(expected(path, properties)), set(triples(RDF / f"{path.stem}.ttl"))
    lost, added = want - got, got - want
    print(f"  {path.stem}: {len(got)} triples, " + (f"{len(lost)} lost, {len(added)} added" if lost or added else "ok"))
    for sign, different in (("-", lost), ("+", added)):
        for t in sorted(different)[:3]:
            print(f"     {sign} {' '.join(t)[:200]}")
    return got


def summary(graph):
    classes = defaultdict(set)
    for s, p, o in graph:
        if p == TYPE:
            classes[s].add(o[len(ETYPE) + 1:-1])
    linked = {o for _, p, o in graph if p != TYPE and o.startswith("<")}
    print(f"  {len(graph)} different triples")
    print("  " + ", ".join(f"{c} {n}" for c, n in sorted(Counter(c for cs in classes.values() for c in cs).items())))
    # the superclass comes from the link tables: the precise class has to come from the file of the entity
    for c in ("Place", "HikingPath"):
        print(f"  {sum(cs == {c} for cs in classes.values())} entities with only the class {c}")
    print(f"  {len(linked - classes.keys())} linked entities without a class")


def main():
    csv.field_size_limit(10 ** 7)  # a geometry can have 780,000 characters
    properties = ontology()
    if "--weather" in sys.argv:
        for path in sorted((CSV / "weather").glob("*.csv")):
            check(path, properties)
        return
    graph = set()
    for path in sorted(CSV.glob("*.csv")):
        if path.stem != "WeatherObservation_sample":  # only used to make the model
            graph |= check(path, properties)
    summary(graph)


if __name__ == "__main__":
    main()
