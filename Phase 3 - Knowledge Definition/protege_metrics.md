# Protégé metrics – Knowledge Definition (Phase 3)

Taken from Protégé desktop (*Active ontology → Ontology metrics*) on 2 Dec 2026, on the files of commit `d039a27`:

- `hmkg.owx`: knowledge teleontology (`http://knowdive.disi.unitn.it/etype`)
- `hmkg_teleology.owx`: knowledge teleology (`http://knowdive.disi.unitn.it/etype/teleology`)

**Consistency:** HermiT runs on both files with no error ("Reasoner active"), and no class is unsatisfiable (none in red, none under `owl:Nothing`). There are no individuals yet, so the check covers the classes and properties only.

If the OWL files change, these numbers have to be taken again.

| Metric | Teleontology `hmkg.owx` | Teleology `hmkg_teleology.owx` |
|---|---|---|
| Axiom | 624 | 545 |
| Logical axiom count | 207 | 157 |
| Declaration axioms count | 90 | 67 |
| Class count | 41 | 17 |
| Object property count | 16 | 16 |
| Data property count | 31 | 31 |
| Individual count | 0 | 0 |
| Annotation property count | 5 | 6 |
| **Class axioms** | | |
| SubClassOf | 61 | 13 |
| EquivalentClasses | 0 | 0 |
| DisjointClasses | 4 | 2 |
| GCI count / Hidden GCI count | 0 / 0 | 0 / 0 |
| **Object property axioms** | | |
| FunctionalObjectProperty | 7 | 7 |
| SymmetricObjectProperty | 2 | 2 |
| IrreflexiveObjectProperty | 2 | 2 |
| ObjectPropertyDomain | 16 | 16 |
| ObjectPropertyRange | 16 | 16 |
| SubObjectPropertyOf, Equivalent, Inverse, Disjoint, InverseFunctional, Transitive, Asymmetric, Reflexive, SubPropertyChainOf | 0 | 0 |
| **Data property axioms** | | |
| FunctionalDataProperty | 28 | 28 |
| DataPropertyDomain | 31 | 31 |
| DataPropertyRange | 31 | 31 |
| SubDataPropertyOf, EquivalentDataProperties, DisjointDataProperties | 0 | 0 |
| **Individual axioms** (all kinds) | 0 | 0 |
| **Annotation axioms** | | |
| AnnotationAssertion | 327 | 321 |

- Protégé counts the 9 `HasKey` axioms in the logical axiom count but does not list them in a row of their own (207 and 157 include them).
- Check: Axiom = logical + declaration + annotation assertions (207 + 90 + 327 = 624; 157 + 67 + 321 = 545). The same counts come out of the OWL/XML files.
- The teleontology has 41 classes because it also holds the superclasses (HikingPath, Place, Journey) and the OSM and schema.org classes they are aligned to (61 SubClassOf). The teleology keeps only the 17 entity types with data, flat under `owl:Thing`, with the same 16 object and 31 data properties.
