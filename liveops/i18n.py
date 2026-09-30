"""Fixed UI strings, date formatting and language detection for en/de/fr/nl.

Knowledge-base facts (numbers, dates) live once in the document `facts`; every language renders
from them, which is how translation drift is prevented (see ADR-0004). Translations in this file
and in data/kb were drafted by an LLM and have not been reviewed by native speakers.
"""

import re
import unicodedata
from datetime import date

LANGS = ("en", "de", "fr", "nl")

MONTHS = {
    "en": [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ],
    "de": [
        "Januar",
        "Februar",
        "März",
        "April",
        "Mai",
        "Juni",
        "Juli",
        "August",
        "September",
        "Oktober",
        "November",
        "Dezember",
    ],
    "fr": [
        "janvier",
        "février",
        "mars",
        "avril",
        "mai",
        "juin",
        "juillet",
        "août",
        "septembre",
        "octobre",
        "novembre",
        "décembre",
    ],
    "nl": [
        "januari",
        "februari",
        "maart",
        "april",
        "mei",
        "juni",
        "juli",
        "augustus",
        "september",
        "oktober",
        "november",
        "december",
    ],
}


def fmt_date(d: date, lang: str) -> str:
    m = MONTHS[lang][d.month - 1]
    if lang == "en":
        return f"{m} {d.day}, {d.year}"
    if lang == "de":
        return f"{d.day}. {m} {d.year}"
    if lang == "fr" and d.day == 1:
        return f"1er {m} {d.year}"
    return f"{d.day} {m} {d.year}"


STOPWORDS = {
    "en": [
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "be",
        "to",
        "of",
        "in",
        "on",
        "for",
        "and",
        "or",
        "my",
        "i",
        "you",
        "it",
        "this",
        "that",
        "do",
        "does",
        "did",
        "can",
        "how",
        "what",
        "when",
        "where",
        "why",
        "with",
        "at",
        "from",
        "by",
        "not",
        "no",
        "there",
        "have",
        "has",
        "will",
    ],
    "de": [
        "der",
        "die",
        "das",
        "ein",
        "eine",
        "ist",
        "sind",
        "war",
        "wird",
        "zu",
        "von",
        "in",
        "auf",
        "für",
        "und",
        "oder",
        "mein",
        "ich",
        "du",
        "es",
        "dies",
        "dass",
        "kann",
        "wie",
        "was",
        "wann",
        "wo",
        "warum",
        "mit",
        "bei",
        "aus",
        "nicht",
        "kein",
        "gibt",
        "hat",
        "habe",
        "wird",
        "den",
        "dem",
    ],
    "fr": [
        "le",
        "la",
        "les",
        "un",
        "une",
        "est",
        "sont",
        "etait",
        "etre",
        "de",
        "du",
        "des",
        "en",
        "sur",
        "pour",
        "et",
        "ou",
        "mon",
        "ma",
        "mes",
        "je",
        "tu",
        "il",
        "ce",
        "cela",
        "que",
        "peut",
        "comment",
        "quand",
        "ou",
        "pourquoi",
        "avec",
        "chez",
        "pas",
        "aucun",
        "il",
        "y",
        "a",
        "ai",
        "suis",
    ],
    "nl": [
        "de",
        "het",
        "een",
        "is",
        "zijn",
        "was",
        "wordt",
        "te",
        "van",
        "in",
        "op",
        "voor",
        "en",
        "of",
        "mijn",
        "ik",
        "je",
        "jij",
        "het",
        "dit",
        "dat",
        "kan",
        "hoe",
        "wat",
        "wanneer",
        "waar",
        "waarom",
        "met",
        "bij",
        "uit",
        "niet",
        "geen",
        "er",
        "heeft",
        "heb",
        "word",
    ],
}

# Words that are strong language signals (also function words); used for detection only.
_SIGNAL = {
    "en": ["the", "is", "my", "what", "where", "when", "how", "are", "can", "does"],
    "de": [
        "der",
        "die",
        "das",
        "ist",
        "mein",
        "wie",
        "wann",
        "wo",
        "kann",
        "nicht",
        "ich",
        "warum",
        "gibt",
        "noch",
        "läuft",
        "wurde",
    ],
    "fr": [
        "le",
        "la",
        "est",
        "mon",
        "ma",
        "quand",
        "comment",
        "pas",
        "je",
        "pourquoi",
        "les",
        "des",
        "une",
        "il",
        "encore",
    ],
    "nl": [
        "de",
        "het",
        "is",
        "mijn",
        "hoe",
        "wanneer",
        "waar",
        "kan",
        "niet",
        "ik",
        "waarom",
        "een",
        "geen",
    ],
}


def fold(text: str) -> str:
    """Lowercase and strip accents so `été` matches `ete`."""
    t = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", fold(text))


def detect_lang(text: str) -> str:
    toks = set(tokens(text))
    best, best_n = "en", 0
    for lang in LANGS:
        n = len(toks & {fold(w) for w in _SIGNAL[lang]})
        if n > best_n:
            best, best_n = lang, n
    return best


MSG: dict[str, dict[str, str]] = {
    "expired": {
        "en": "Note: this ended on {date} and is no longer active.",
        "de": "Hinweis: Dies endete am {date} und ist nicht mehr aktiv.",
        "fr": "Remarque : ceci s'est terminé le {date} et n'est plus actif.",
        "nl": "Let op: dit eindigde op {date} en is niet meer actief.",
    },
    "upcoming": {
        "en": "Note: this has not started yet. It begins on {date}.",
        "de": "Hinweis: Dies hat noch nicht begonnen. Es beginnt am {date}.",
        "fr": "Remarque : ceci n'a pas encore commencé. Début le {date}.",
        "nl": "Let op: dit is nog niet begonnen. Het start op {date}.",
    },
    "handover_billing": {
        "en": "This is a billing question, so I am passing it to a human agent. "
        "They will review your case; I cannot decide on payments or refunds.",
        "de": "Das ist eine Abrechnungsfrage, deshalb gebe ich sie an einen menschlichen Mitarbeiter "
        "weiter. Er prüft Ihren Fall; ich kann nicht über Zahlungen oder Erstattungen entscheiden.",
        "fr": "Il s'agit d'une question de facturation, je la transmets donc à un agent humain. "
        "Il examinera votre cas ; je ne peux pas décider des paiements ni des remboursements.",
        "nl": "Dit is een factuurvraag, dus ik geef hem door aan een medewerker. Die bekijkt uw zaak; "
        "ik kan niet beslissen over betalingen of terugbetalingen.",
    },
    "handover_security": {
        "en": "Account security questions are handled only by a human agent, so I am passing this on. "
        "Do not share your password with anyone, including support.",
        "de": "Fragen zur Kontosicherheit bearbeitet nur ein menschlicher Mitarbeiter, deshalb gebe ich "
        "das weiter. Teilen Sie Ihr Passwort niemandem mit, auch nicht dem Support.",
        "fr": "Les questions de sécurité du compte sont traitées uniquement par un agent humain, je "
        "transmets donc. Ne partagez votre mot de passe avec personne, pas même le support.",
        "nl": "Vragen over accountbeveiliging worden alleen door een medewerker behandeld, dus ik geef "
        "dit door. Deel uw wachtwoord met niemand, ook niet met de support.",
    },
    "handover_upset": {
        "en": "I am sorry this has been frustrating. I am handing your conversation to a human agent "
        "who can look into it properly.",
        "de": "Es tut mir leid, dass das so ärgerlich ist. Ich übergebe Ihr Anliegen an einen "
        "menschlichen Mitarbeiter, der sich richtig darum kümmern kann.",
        "fr": "Je suis désolé que cela vous ait contrarié. Je transmets votre demande à un agent humain "
        "qui pourra s'en occuper correctement.",
        "nl": "Het spijt me dat dit zo vervelend is. Ik draag uw gesprek over aan een medewerker die er "
        "goed naar kan kijken.",
    },
    "handover_low_confidence": {
        "en": "I could not find a reliable answer in the current game information, so I am passing this "
        "to a human agent.",
        "de": "Ich konnte in den aktuellen Spielinformationen keine verlässliche Antwort finden und gebe "
        "dies an einen menschlichen Mitarbeiter weiter.",
        "fr": "Je n'ai pas trouvé de réponse fiable dans les informations actuelles du jeu, je transmets "
        "donc à un agent humain.",
        "nl": "Ik kon in de actuele spelinformatie geen betrouwbaar antwoord vinden en geef dit door aan "
        "een medewerker.",
    },
    "no_grant": {
        "en": "I can only quote the policy. I cannot grant or promise compensation; a human agent "
        "will review your request.",
        "de": "Ich kann nur die Richtlinie wiedergeben. Ich kann keine Entschädigung gewähren oder "
        "zusagen; ein menschlicher Mitarbeiter prüft Ihre Anfrage.",
        "fr": "Je peux seulement citer la politique. Je ne peux ni accorder ni promettre de "
        "compensation ; un agent humain examinera votre demande.",
        "nl": "Ik kan alleen het beleid citeren. Ik kan geen compensatie toekennen of beloven; een "
        "medewerker beoordeelt uw verzoek.",
    },
    "item_line": {
        "en": "Your order {order_ref} ({item}, {date}) has status: {status}.",
        "de": "Ihre Bestellung {order_ref} ({item}, {date}) hat den Status: {status}.",
        "fr": "Votre commande {order_ref} ({item}, {date}) a le statut : {status}.",
        "nl": "Uw bestelling {order_ref} ({item}, {date}) heeft de status: {status}.",
    },
    "no_purchases": {
        "en": "I found no purchases on your account.",
        "de": "Ich habe keine Käufe auf Ihrem Konto gefunden.",
        "fr": "Je n'ai trouvé aucun achat sur votre compte.",
        "nl": "Ik heb geen aankopen op uw account gevonden.",
    },
}

DELIVERY = {
    "delivered": {"en": "delivered", "de": "geliefert", "fr": "livré", "nl": "geleverd"},
    "pending": {"en": "pending", "de": "ausstehend", "fr": "en attente", "nl": "in behandeling"},
    "failed": {
        "en": "failed (a human agent must check it)",
        "de": "fehlgeschlagen (ein Mitarbeiter muss es prüfen)",
        "fr": "échoué (un agent doit le vérifier)",
        "nl": "mislukt (een medewerker moet dit controleren)",
    },
}


def msg(key: str, lang: str, **kw: str) -> str:
    return MSG[key][lang].format(**kw)
