#!/usr/bin/env python3
"""Validate the generated short-card dictionary payload."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TERMS_PATH = ROOT / "data" / "terms.json"

REQUIRED_FIELDS = {
    "id",
    "term",
    "pronunciation",
    "zh",
    "category",
    "importance",
    "definition",
    "plainExplanation",
    "abbreviation",
    "searchTerms",
    "sourceCounts",
    "links",
}

FORBIDDEN_LONG_CARD_FIELDS = {
    "researchContext",
    "usageNote",
    "whatItTests",
    "howToRead",
    "example",
    "commonMisread",
    "aliases",
    "related",
}

REQUIRED_TERMS = {
    "extracellular DNA",
    "intracellular DNA",
    "ASV",
    "OTU",
    "Mantel test",
    "PERMANOVA",
    "PERMDISP",
    "paired design",
    "pseudoreplication",
    "genome-resolved metagenomics",
    "reference-assembly bias",
    "average nucleotide identity",
    "DRAM",
    "oxalate-extractable aluminum",
    "Chilean Coastal Cordillera",
    "Pan de Azúcar",
    "Santa Gracia",
    "La Campana",
    "Nahuelbuta",
}

REQUIRED_PRONUNCIATIONS = {
    "ASV": "A. S. V.",
    "DNA": "D. N. A.",
    "DRAM": "dram",
    "OTU": "O. T. U.",
    "QIIME 2": "chime two",
}

FORBIDDEN_VISIBLE_SYNONYMS = {
    "Nullarbor",
    "internal transcribed spacer",
    "Bray-Curtis",
    "UniFrac",
    "Firmicutes",
    "Bacteroidetes",
    "flagella",
    "water-holding capacity",
    "additive log-ratio transformation",
    "microbial carbon use efficiency",
    "nitrate ammonification",
    "pedogenesis",
    "salinity",
    "deep biosphere",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    payload = json.loads(TERMS_PATH.read_text(encoding="utf-8"))
    terms = payload.get("terms")
    require(isinstance(terms, list), "terms.json must contain a terms list")
    require(len(terms) >= 850, f"expected a substantial curated catalog, found {len(terms)}")

    ids = [item.get("id") for item in terms]
    english = [item.get("term") for item in terms]
    chinese = [item.get("zh") for item in terms]
    require(not [key for key, count in Counter(ids).items() if count > 1], "duplicate ids")
    require(not [key for key, count in Counter(english).items() if count > 1], "duplicate English terms")
    require(not [key for key, count in Counter(chinese).items() if count > 1], "duplicate Chinese labels")

    for item in terms:
        missing = REQUIRED_FIELDS - item.keys()
        require(not missing, f"{item.get('term')}: missing fields {sorted(missing)}")
        leaked = FORBIDDEN_LONG_CARD_FIELDS & item.keys()
        require(not leaked, f"{item['term']}: long-card fields leaked into public data: {sorted(leaked)}")
        require(1 <= item["importance"] <= 5, f"{item['term']}: importance outside 1-5")
        require(item["pronunciation"].strip(), f"{item['term']}: missing pronunciation")
        require(len(item["definition"].strip()) >= 18, f"{item['term']}: definition is too short")
        require("属于" not in item["plainExplanation"] or "术语" not in item["plainExplanation"], f"{item['term']}: template explanation")
        counts = item["sourceCounts"]
        require(counts["academia"] >= 0 and counts["zotero"] >= 0, f"{item['term']}: negative source count")
        require(counts["total"] == counts["academia"] + counts["zotero"], f"{item['term']}: invalid source total")
        if item["abbreviation"]:
            abbreviation = item["abbreviation"]
            require(abbreviation.get("fullName"), f"{item['term']}: abbreviation lacks full name")
            require(abbreviation.get("parts"), f"{item['term']}: abbreviation lacks parts")

    visible = set(english)
    require(not (REQUIRED_TERMS - visible), f"missing required terms: {sorted(REQUIRED_TERMS - visible)}")
    require(not (FORBIDDEN_VISIBLE_SYNONYMS & visible), f"unmerged synonyms: {sorted(FORBIDDEN_VISIBLE_SYNONYMS & visible)}")
    by_term = {item["term"]: item for item in terms}
    for term, expected in REQUIRED_PRONUNCIATIONS.items():
        require(
            by_term[term]["pronunciation"] == expected,
            f"{term}: expected pronunciation {expected!r}",
        )
    print(f"validated {len(terms)} curated terms")


if __name__ == "__main__":
    main()
