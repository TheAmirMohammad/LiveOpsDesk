import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from liveops.i18n import fold


@dataclass
class Match:
    rule_id: str
    mode: str


@lru_cache(maxsize=4)
def load_rules(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _hits(text: str, keywords: list[str]) -> bool:
    t = fold(text)
    return any(re.search(r"(?<![a-z0-9])" + re.escape(fold(k)), t) for k in keywords)


def _shouting(text: str, ratio: float) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 12 and sum(c.isupper() for c in letters) / len(letters) > ratio


def check(cfg: dict, text: str, lang: str) -> Match | None:
    """First matching escalation rule, or None. Matching is done in the player's language
    but also against all other languages so mixed-language messages still escalate."""
    for rule in cfg["rules"]:
        kws = rule["keywords"].get(lang, [])
        others = [k for lg, ks in rule["keywords"].items() if lg != lang for k in ks]
        if _hits(text, kws) or _hits(text, others):
            return Match(rule["id"], rule["mode"])
        if rule["id"] == "upset":
            n = rule.get("exclamation_marks", 99)
            if text.count("!") >= n or _shouting(text, rule.get("shouting_ratio", 2.0)):
                return Match(rule["id"], rule["mode"])
    return None


def intent_item_status(cfg: dict, text: str, lang: str) -> bool:
    return _hits(text, cfg["intents"]["item_status"]["keywords"].get(lang, []))
