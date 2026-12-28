#!/usr/bin/env python3
"""Entity Definition (Phase 4) - files with the namespace prefixes.

Lecture 21 (slides 73-75) opens the file of Karma in Protege and saves it again, to have the prefixes. Here a script
does it: it reads karma/rdf/ and writes entity_graph/, with the triples of the same entity together. The triples stay
the same. The weather files are left out: they are too big for the repository, and GraphDB reads them as they are.

    python3 check_karma.py     # first
    python3 add_prefixes.py    (standard library only)
"""
import re
from collections import defaultdict

from check_karma import ETYPE, HERE, RDF, TYPE, XSD, triples

OUT = HERE / "entity_graph"
BASE = "http://knowdive.disi.unitn.it/hmkg/"
PREFIXES = {"etype": ETYPE, "xsd": XSD, **{e: f"{BASE}{e}/" for e in (
    "hikingpath", "place", "municipality", "valley", "mountaingroup", "weatherpoint", "carjourney",
    "publictransportjourney")}}
NAMES = {namespace: prefix for prefix, namespace in PREFIXES.items()}
IRI = re.compile(r"<([^>]*[/#])(\w(?:[\w.-]*[\w-])?)>", re.ASCII)  # a local name that needs no escape in Turtle


def short(term):
    """<namespace><name> -> prefix:name, also in the datatype of a value."""
    if term == TYPE:
        return "a"
    value, mark, iri = term.rpartition("^^") if term.startswith('"') and term.endswith(">") else ("", "", term)
    m = IRI.fullmatch(iri)
    return f"{value}{mark}{NAMES[m[1]]}:{m[2]}" if m and m[1] in NAMES else term


def main():
    OUT.mkdir(exist_ok=True)
    for path in sorted(RDF.glob("*.ttl")):
        if path.stem.startswith("WeatherObservation"):
            continue
        entities, used = defaultdict(lambda: defaultdict(dict)), set()  # dict as an ordered set
        for triple in triples(path):
            s, p, o = map(short, triple)
            entities[s][p][o] = None
            used |= {t.rpartition("^^")[2].partition(":")[0] for t in (s, p, o)}
        with open(OUT / path.name, "w", encoding="utf-8") as f:
            f.writelines(f"@prefix {p}: <{n}> .\n" for p, n in PREFIXES.items() if p in used)
            for s, values in entities.items():
                lines = [f"{p} {', '.join(values[p])}" for p in sorted(values, key=lambda p: (p != "a", p))]
                f.write(f"\n{s} " + " ;\n    ".join(lines) + " .\n")
        print(f"  -> {path.name}: {len(entities)} entities")


if __name__ == "__main__":
    main()
