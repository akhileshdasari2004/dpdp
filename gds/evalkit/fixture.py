"""Deterministic synthetic fixture for comparing personal-data detection engines.

Everything here is invented. Names are random combinations of common given and
family names, organisations are made up, e-mail domains are reserved example
domains, IP addresses come from documentation ranges and phone numbers mostly
come from ranges that regulators set aside for fiction. Identifiers carry valid
public checksums but belong to nobody.

Standard library only. ``build()`` returns the same documents for the same seed.

Template markers, written inside ``⟨ ⟩``:

* ``⟨TYPE⟩`` or ``⟨TYPE#key:opt,opt⟩`` inserts a value and records a gold span.
  A ``key`` reuses the same identity or value within one document.
* ``⟨~kind⟩`` inserts a look-alike that is not personal data (no span).
* ``⟨?a|b|c⟩`` picks one wording (no span).
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import string
import unicodedata

NAME = "synthetic_compare_v1"
SEED = 20261231

PER_LANGUAGE = {"prose": 72, "structured": 24, "negative": 24}

_MARKER = re.compile(r"⟨([^⟨⟩]*)⟩")
_UPPER = string.ascii_uppercase
_DIGITS = string.digits
_ALNUM = string.ascii_letters + string.digits

# ---------------------------------------------------------------------------
# Name, place and organisation material
# ---------------------------------------------------------------------------

_GIVEN = {
    "en": {
        "m": ["Oliver", "James", "Harry", "Thomas", "Daniel", "Ryan", "Callum", "Arjun",
              "Mohammed", "Kwame", "Liam", "Ethan", "Marcus", "Piotr", "Sean", "Hassan"],
        "f": ["Amelia", "Olivia", "Grace", "Hannah", "Chloe", "Megan", "Priya", "Aisha",
              "Siobhan", "Emily", "Rebecca", "Zoe", "Niamh", "Fatima", "Joanna", "Mei"],
    },
    "de": {
        "m": ["Lukas", "Jonas", "Felix", "Maximilian", "Jürgen", "Stefan", "Tobias", "Emre",
              "Björn", "Sebastian", "Matthias", "Florian", "Paweł", "Ali", "Günther", "Niklas"],
        "f": ["Anna", "Lena", "Katharina", "Sophie", "Johanna", "Ursula", "Jana", "Elif",
              "Miriam", "Franziska", "Sabine", "Lea", "Marlene", "Zeynep", "Käthe", "Nadine"],
    },
    "fr": {
        "m": ["Julien", "Nicolas", "Mathieu", "Hugo", "Antoine", "Jérôme", "Karim", "Loïc",
              "Sébastien", "Théo", "Guillaume", "Mehdi", "François", "Rémi", "Jean-Baptiste",
              "Pierre-Yves"],
        "f": ["Camille", "Élodie", "Manon", "Chloé", "Léa", "Nathalie", "Amira", "Inès",
              "Aurélie", "Margaux", "Céline", "Fatou", "Hélène", "Maëlys", "Anne-Sophie",
              "Marie-Claire"],
    },
}

_FAMILY = {
    "en": ["Smith", "Jones", "Taylor", "Brown", "Williams", "Wilson", "Evans", "Roberts",
           "Patel", "Khan", "O'Connor", "Walker", "Hughes", "Green", "Hall", "Wood",
           "Okafor", "Nguyen", "Campbell", "Kowalski", "Fraser-Hart", "Murphy", "Bailey",
           "Price", "Chaudhry", "MacLeod"],
    "de": ["Müller", "Schmidt", "Schneider", "Fischer", "Weber", "Wagner", "Becker", "Hoffmann",
           "Schäfer", "Koch", "Richter", "Klein", "Wolf", "Schröder", "Neumann", "Yılmaz",
           "Zimmermann", "Krüger", "Weiß", "von Ahlen", "Nowak", "Baumgartner", "Sommer",
           "Lange", "Özdemir", "Hartmann-Voss"],
    "fr": ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Richard", "Petit", "Durand",
           "Leroy", "Moreau", "Lefèvre", "Mercier", "Girard", "Bonnet", "Dupont", "Lambert",
           "Fontaine", "Rousseau", "Benali", "Diallo", "Le Gall", "de Villiers", "Garnier",
           "Chevalier", "N'Diaye", "Perrin-Roux"],
}

_CITIES = {
    "en": ["Bristol", "Leeds", "Manchester", "Sheffield", "Glasgow", "Cardiff", "Norwich",
           "Dublin", "Brighton", "Nottingham", "York", "Belfast", "Cork", "Edinburgh",
           "London", "Liverpool", "Exeter", "Aberdeen"],
    "de": ["Berlin", "Hamburg", "München", "Köln", "Leipzig", "Dresden", "Nürnberg", "Freiburg",
           "Münster", "Bremen", "Hannover", "Stuttgart", "Kiel", "Augsburg", "Wien", "Zürich",
           "Frankfurt am Main", "Würzburg"],
    "fr": ["Paris", "Lyon", "Marseille", "Toulouse", "Nantes", "Strasbourg", "Bordeaux", "Lille",
           "Rennes", "Grenoble", "Dijon", "Angers", "Montpellier", "Clermont-Ferrand",
           "Saint-Étienne", "Besançon", "Bruxelles", "Genève"],
}

_STREETS = {
    "en": ["Harrow Lane", "Mill Road", "Station Approach", "Kingfisher Close", "Albion Street",
           "Church Walk", "Victoria Terrace", "Orchard Way", "Canal Side", "Beech Avenue",
           "St Andrew's Crescent", "Foundry Yard"],
    "de": ["Lindenstraße", "Bahnhofstraße", "Am Mühlenbach", "Gartenweg", "Schillerplatz",
           "Rosenthaler Straße", "Birkenallee", "Hauptstr.", "Kirchgasse", "Goethestraße",
           "An der Alten Ziegelei", "Uferweg"],
    "fr": ["rue des Tilleuls", "avenue Victor-Hugo", "boulevard de la Liberté", "rue du Moulin",
           "place des Halles", "allée des Acacias", "impasse des Lilas", "chemin des Vignes",
           "rue Saint-Michel", "quai des Tanneurs", "cours Gambetta", "rue de l'Église"],
}

_ORG_ROOTS = {
    "en": ["Quillbrook", "Oakmere", "Brenvik", "Lumerel", "Harbourfen", "Tessaline", "Vantrell",
           "Northquill", "Copperlane", "Elmsworth", "Fernhollow", "Stonegate Vale"],
    "de": ["Nordquell", "Brennhagen", "Kessel & Braun", "Lindwerk", "Falkenried", "Ostermühl",
           "Tannfeld", "Rheinkontor Velm", "Sonnhalde", "Eibenbach", "Werkhaus Trell",
           "Morgentau"],
    "fr": ["Atelier Verrine", "Belcourbe", "Maison Orvelle", "Clairvanne", "Sorelune",
           "Valmérie", "Hautebrise", "Pontclair", "Lunevigne", "Ferrandis & Fils",
           "Groupe Aubépine", "Océvia"],
}

_ORG_TAILS = {
    "en": ["Ltd", "Logistics", "Analytics", "Health Partners", "Consulting Ltd", "PLC",
           "Insurance", "Labs", "Housing Association"],
    "de": ["GmbH", "AG", "Logistik GmbH", "GmbH & Co. KG", "Versicherung", "Software AG",
           "Pflegedienst", "e.V.", "Energie GmbH"],
    "fr": ["SARL", "SAS", "Logistique", "Conseil", "Assurances", "SA", "Santé", "Énergie",
           "Distribution"],
}

_IT_PEOPLE = [("Marco", "Bellandi", "m"), ("Giulia", "Ferraresi", "f"),
              ("Luca", "Montanari", "m"), ("Chiara", "Vassallo", "f")]

# ---------------------------------------------------------------------------
# Checksummed identifiers
# ---------------------------------------------------------------------------


def _digits(rng, n):
    return "".join(rng.choice(_DIGITS) for _ in range(n))


def _chars(rng, alphabet, n):
    return "".join(rng.choice(alphabet) for _ in range(n))


def _group(value, sizes, sep):
    parts, pos = [], 0
    for size in sizes:
        parts.append(value[pos:pos + size])
        pos += size
    if pos < len(value):
        parts.append(value[pos:])
    return sep.join(p for p in parts if p)


_CF_ODD = {
    "0": 1, "1": 0, "2": 5, "3": 7, "4": 9, "5": 13, "6": 15, "7": 17, "8": 19, "9": 21,
    "A": 1, "B": 0, "C": 5, "D": 7, "E": 9, "F": 13, "G": 15, "H": 17, "I": 19, "J": 21,
    "K": 2, "L": 4, "M": 18, "N": 20, "O": 11, "P": 3, "Q": 6, "R": 8, "S": 12, "T": 14,
    "U": 16, "V": 10, "W": 22, "X": 25, "Y": 24, "Z": 23,
}


def _cf_check(body):
    total = 0
    for i, ch in enumerate(body):
        if i % 2 == 0:  # odd position, counting from one
            total += _CF_ODD[ch]
        else:
            total += int(ch) if ch.isdigit() else _UPPER.index(ch)
    return _UPPER[total % 26]


def _es_control(ten_digits):
    weights = (1, 2, 4, 8, 5, 10, 9, 7, 3, 6)
    value = 11 - sum(int(d) * w for d, w in zip(ten_digits, weights)) % 11
    return str({10: 1, 11: 0}.get(value, value))


def _bban(rng, country):
    if country == "DE":
        return _digits(rng, 8) + _digits(rng, 10)
    if country == "FR":
        bank, branch, account = _digits(rng, 5), _digits(rng, 5), _digits(rng, 11)
        key = 97 - (89 * int(bank) + 15 * int(branch) + 3 * int(account)) % 97
        return bank + branch + account + f"{key:02d}"
    if country == "GB":
        return rng.choice(["XMPL", "SYNT", "DEMQ", "QZBK"]) + _digits(rng, 14)
    if country == "ES":
        bank, branch, account = _digits(rng, 4), _digits(rng, 4), _digits(rng, 10)
        return bank + branch + _es_control("00" + bank + branch) + _es_control(account) + account
    if country == "IT":
        rest = _digits(rng, 5) + _digits(rng, 5) + _digits(rng, 12)
        return _cf_check(rest) + rest
    if country == "NL":
        while True:
            head = _digits(rng, 9)
            partial = sum(int(d) * (10 - i) for i, d in enumerate(head))
            last = (-partial) % 11
            if last < 10:
                return rng.choice(["XMPL", "SYNT", "DEMQ"]) + head + str(last)
    if country == "BE":
        head = _digits(rng, 10)
        return head + f"{int(head) % 97 or 97:02d}"
    if country == "AT":
        return _digits(rng, 16)
    raise ValueError(country)


def _iban(rng, country):
    bban = _bban(rng, country)
    numeric = "".join(str(int(c, 36)) for c in bban + country + "00")
    value = f"{country}{98 - int(numeric) % 97:02d}{bban}"
    style = rng.random()
    if style < 0.55:
        return _group(value, [4] * 8, " ")
    if style < 0.62:
        return value[:4] + " " + value[4:]
    return value


def _luhn_digit(body):
    total = 0
    for i, ch in enumerate(reversed(body)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def _card(rng):
    prefix, length = rng.choice([("400000", 16), ("424242", 16), ("555555", 16),
                                 ("222300", 16), ("37828", 15), ("601111", 16)])
    body = prefix + _digits(rng, length - len(prefix) - 1)
    value = body + _luhn_digit(body)
    sep = rng.choice([" ", " ", "-", ""])
    if not sep:
        return value
    return _group(value, [4, 6, 5] if length == 15 else [4, 4, 4, 4], sep)


def _de_tax_id(rng):
    while True:
        # nine distinct-or-repeated digits: exactly one digit occurs twice
        base = rng.sample(_DIGITS, 9)
        base.insert(rng.randrange(10), rng.choice(base))
        if base[0] != "0":
            break
    product = 10
    for d in base:
        s = (int(d) + product) % 10 or 10
        product = (s * 2) % 11
    check = (11 - product) % 10
    value = "".join(base) + str(check)
    return _group(value, [2, 3, 3, 3], " ") if rng.random() < 0.5 else value


def _fr_nir(rng):
    dept = rng.choice([n for n in range(1, 96) if n != 20])
    parts = [rng.choice("12"), f"{rng.randrange(45, 100):02d}", f"{rng.randrange(1, 13):02d}",
             f"{dept:02d}", f"{rng.randrange(1, 700):03d}", f"{rng.randrange(1, 999):03d}"]
    key = 97 - int("".join(parts)) % 97
    parts.append(f"{key:02d}")
    return " ".join(parts) if rng.random() < 0.6 else "".join(parts)


def _uk_nino(rng):
    while True:
        prefix = rng.choice("ABCEGHJKLMNOPRSTWXYZ") + rng.choice("ABCEGHJKLMNPRSTWXYZ")
        if prefix not in ("BG", "GB", "NK", "KN", "TN", "NT", "ZZ"):
            break
    value = prefix + _digits(rng, 6) + rng.choice("ABCD")
    return _group(value, [2, 2, 2, 2, 1], " ") if rng.random() < 0.55 else value


def _es_dni(rng):
    number = _digits(rng, 8)
    letter = "TRWAGMYFPDXBNJZSQVHLCKE"[int(number) % 23]  # pragma: allowlist secret
    style = rng.random()
    if style < 0.6:
        return number + letter
    if style < 0.8:
        return number + "-" + letter
    return _group(number, [2, 3, 3], ".") + "-" + letter


def _cf_part(word, is_given):
    letters = [c for c in word.upper() if c in _UPPER]
    consonants = [c for c in letters if c not in "AEIOU"]
    vowels = [c for c in letters if c in "AEIOU"]
    if is_given and len(consonants) >= 4:
        consonants = [consonants[0], consonants[2], consonants[3]]
    return "".join(consonants + vowels + ["X", "X", "X"])[:3]


def _it_fiscal_code(rng, given, family, gender):
    day = rng.randrange(1, 29) + (40 if gender == "f" else 0)
    body = (_cf_part(family, False) + _cf_part(given, True) + f"{rng.randrange(50, 100):02d}"
            + rng.choice("ABCDEHLMPRST") + f"{day:02d}"
            + rng.choice("ABCDEFGHILM") + f"{rng.randrange(1, 1000):03d}")
    return body + _cf_check(body)


def _nl_bsn(rng):
    while True:
        head = str(rng.randrange(1, 10)) + _digits(rng, 7)
        check = sum(int(d) * (9 - i) for i, d in enumerate(head)) % 11
        if check < 10:
            break
    value = head + str(check)
    style = rng.random()
    if style < 0.65:
        return value
    return _group(value, [4, 2, 3], ".") if style < 0.82 else _group(value, [3, 3, 3], " ")


def _passport(rng, language):
    restricted = "CFGHJKLMNPRTVWXYZ0123456789"  # pragma: allowlist secret
    if language == "de":
        return rng.choice("CFGHJK") + _chars(rng, restricted, 8)
    if language == "fr":
        return _digits(rng, 2) + _chars(rng, _UPPER, 2) + _digits(rng, 5)
    if rng.random() < 0.6:
        return rng.choice("123456789") + _digits(rng, 8)
    return _chars(rng, "ABEKLMNPX", 2) + _digits(rng, 7)


def _api_key(rng):
    # Prefixes are joined at run time so this file holds no key-shaped literal.
    kind = rng.randrange(6)
    if kind == 0:
        return "".join(["s", "k", "-"]) + _chars(rng, _ALNUM, 40)
    if kind == 1:
        return "".join(["AK", "IA"]) + _chars(rng, _UPPER + "234567", 16)
    if kind == 2:
        return "".join(["gh", "p", "_"]) + _chars(rng, _ALNUM, 36)
    if kind == 3:
        return "_".join(["s" + "k", "te" + "st", _chars(rng, _ALNUM, 24)])
    if kind == 4:
        return "".join(["AI", "za"]) + _chars(rng, _ALNUM + "_-", 35)
    head = "".join(["ey", "J"])
    return ".".join([head + _chars(rng, _ALNUM, 33), head + _chars(rng, _ALNUM, 60),
                     _chars(rng, _ALNUM + "_-", 43)])


def _ip(rng):
    if rng.random() < 0.18:
        tail = [format(rng.randrange(1, 0xFFFF), "x") for _ in range(2)]
        if rng.random() < 0.5:
            return "2001:db8::" + ":".join(tail)
        mid = [format(rng.randrange(0, 0xFFFF), "x") for _ in range(4)]
        return ":".join(["2001", "db8"] + mid + tail)
    net = rng.choice(["192.0.2", "198.51.100", "203.0.113"])
    return f"{net}.{rng.randrange(1, 255)}"


# ---------------------------------------------------------------------------
# Contact details, places, dates
# ---------------------------------------------------------------------------


def _phone(rng, language):
    if language == "de":
        if rng.random() < 0.4:
            area, number = rng.choice([("171", "39200" + _digits(rng, 2)),
                                       ("176", "040690" + _digits(rng, 2))])
        else:
            area, stem = rng.choice([("30", "23125"), ("69", "90009"), ("40", "66969"),
                                     ("89", "99998")])
            number = stem + _digits(rng, 3)
        cut = len(number) - 3
        return rng.choice([
            f"+49 {area} {number}",
            f"+49 {area} {number[:cut]} {number[cut:]}",
            f"0{area} {number}",
            f"0{area} / {number[:cut]}-{number[cut:]}",
            f"(0{area}) {number}",
            f"0{area}-{number}",
            f"0049 {area} {number}",
            f"+49{area}{number}",
            f"+49 (0){area} {number}",
        ])
    if language == "fr":
        stem = rng.choice(["1 99 00", "2 61 91", "3 53 01", "4 65 71", "5 36 49", "6 39 98"])
        digits = stem.replace(" ", "") + _digits(rng, 4)
        pairs = [digits[1:3], digits[3:5], digits[5:7], digits[7:9]]
        first = digits[0]
        return rng.choice([
            "0" + first + " " + " ".join(pairs),
            "0" + first + " " + " ".join(pairs),
            "0" + first + "." + ".".join(pairs),
            "0" + first + "".join(pairs),
            "0" + first + "-" + "-".join(pairs),
            "+33 " + first + " " + " ".join(pairs),
            "+33 (0)" + first + " " + " ".join(pairs),
            "+33" + digits,
            "0033 " + first + " " + " ".join(pairs),
        ])
    kind = rng.randrange(4)
    tail = _digits(rng, 3)
    if kind == 0:
        return rng.choice([f"07700 900{tail}", f"+44 7700 900{tail}", f"07700900{tail}",
                           f"+447700900{tail}", f"+44 (0)7700 900{tail}"])
    if kind == 1:
        return rng.choice([f"020 7946 0{tail}", f"(020) 7946 0{tail}", f"+44 20 7946 0{tail}"])
    if kind == 2:
        return rng.choice([f"0161 496 0{tail}", f"+44 161 496 0{tail}", f"0113 496 0{tail}",
                           f"0117-496-0{tail}"])
    area = rng.choice(["202", "312", "415", "646"])
    line = f"01{rng.randrange(0, 100):02d}"
    return rng.choice([f"+1 {area} 555 {line}", f"+1-{area}-555-{line}", f"({area}) 555-{line}",
                       f"{area}.555.{line}"])


def _address(rng, language):
    street = rng.choice(_STREETS[language])
    city = rng.choice(_CITIES[language][:12])
    number = rng.randrange(1, 160)
    if language == "en":
        postcode = (rng.choice(["BS", "LS", "M", "S", "G", "CF", "NR", "NG", "EX"])
                    + f"{rng.randrange(1, 20)} {rng.randrange(1, 10)}"
                    + _chars(rng, "ABDEFGHJLNPQRSTUWXYZ", 2))
        return rng.choice([
            f"{number} {street}, {city} {postcode}",
            f"{number} {street}, {city}, {postcode}",
            f"Flat {rng.randrange(1, 30)}, {number} {street}, {city} {postcode}",
            f"{number} {street}",
            f"{number}{rng.choice('ABC')} {street}, {city}",
        ])
    if language == "de":
        postcode = f"{rng.randrange(1, 10)}{_digits(rng, 4)}"
        return rng.choice([
            f"{street} {number}, {postcode} {city}",
            f"{street} {number}, {postcode} {city}",
            f"{street} {number}{rng.choice('abc')}, {postcode} {city}",
            f"{street} {number}",
        ])
    postcode = f"{rng.randrange(1, 96):02d}{rng.choice(['000', '100', '200', '300', '800'])}"
    return rng.choice([
        f"{number} {street}, {postcode} {city}",
        f"{number} {street}, {postcode} {city}",
        f"{number} bis {street}, {postcode} {city}",
        f"{number}, {street}, {postcode} {city}",
        f"{number} {street}",
    ])


_MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
           "septembre", "octobre", "novembre", "décembre"],
}


def _date(rng, language, years, numeric=False):
    year = rng.randrange(*years)
    month = rng.randrange(1, 13)
    day = rng.randrange(1, 29)
    name = _MONTHS[language][month - 1]
    iso = f"{year}-{month:02d}-{day:02d}"
    if language == "de":
        forms = [f"{day:02d}.{month:02d}.{year}", f"{day:02d}.{month:02d}.{year}",
                 f"{day}.{month}.{year}", iso]
        words = [f"{day}. {name} {year}"]
    elif language == "fr":
        forms = [f"{day:02d}/{month:02d}/{year}", f"{day:02d}/{month:02d}/{year}",
                 f"{day:02d}.{month:02d}.{year}", f"{day:02d}-{month:02d}-{year}", iso]
        words = [f"{'1er' if day == 1 else day} {name} {year}"]
    else:
        suffix = {1: "st", 2: "nd", 3: "rd", 21: "st", 22: "nd", 23: "rd"}.get(day, "th")
        forms = [f"{day:02d}/{month:02d}/{year}", f"{day:02d}/{month:02d}/{year}",
                 f"{day:02d}-{month:02d}-{year}", iso]
        words = [f"{day} {name} {year}", f"{name} {day}, {year}", f"{day}{suffix} {name} {year}",
                 f"{day} {name[:3]} {year}"]
    return rng.choice(forms if numeric else forms + words * 2)


def _ascii(text):
    for src, dst in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("ı", "i"),
                     ("ł", "l"), ("Ö", "Oe")):
        text = text.replace(src, dst)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9.-]", "", text.lower())


def _email(rng, language, person):
    if person is None:
        given = rng.choice(_GIVEN[language][rng.choice("mf")])
        family = rng.choice(_FAMILY[language])
    else:
        given, family = person[0], person[1]
    g, f = _ascii(given), _ascii(family)
    local = rng.choice([f"{g}.{f}", f"{g}.{f}", f"{g[0]}.{f}", f"{g}{f}", f"{f}.{g}",
                        f"{g}_{f}", f"{g}.{f}{rng.randrange(2, 99)}", f"{g[0]}{f}",
                        f"{g}+{rng.choice(['work', 'news', 'shop'])}"])
    domain = rng.choice(["example.com", "example.com", "example.org", "example.net",
                         "mail.example.com", "corp.example.org"])
    return f"{local}@{domain}"


# ---------------------------------------------------------------------------
# Look-alikes (never annotated)
# ---------------------------------------------------------------------------


def _lookalike(rng, language, kind):
    if kind == "order":
        return rng.choice([
            f"ORD-{_digits(rng, 8)}", f"#{_digits(rng, 7)}",
            f"{_digits(rng, 3)}-{_digits(rng, 7)}-{_digits(rng, 7)}",
            f"PO{_digits(rng, 10)}",
        ])
    if kind == "ticket":
        return rng.choice([f"INC{_digits(rng, 7)}", f"TCK-{_digits(rng, 5)}",
                           f"JIRA-{_digits(rng, 4)}", f"#{_digits(rng, 5)}"])
    if kind == "invoice":
        return rng.choice([f"INV-2026-{_digits(rng, 5)}", f"RE-{_digits(rng, 6)}",
                           f"2026/{_digits(rng, 6)}", f"F{_digits(rng, 9)}"])
    if kind == "longref":
        body = rng.choice("123456789") + _digits(rng, 14)
        wrong = (int(_luhn_digit(body)) + rng.randrange(1, 10)) % 10
        return body + str(wrong)
    if kind == "ver":
        a, b, c = rng.randrange(1, 15), rng.randrange(0, 30), rng.randrange(0, 90)
        return rng.choice([f"{a}.{b}.{c}", f"v{a}.{b}.{c}", f"{a}.{b}.{c}-rc.{rng.randrange(1, 5)}",
                           f"{a}.{b}.{c}.{rng.randrange(1000, 30000)}"])
    if kind == "date":
        return _date(rng, language, (2024, 2028))
    if kind == "time":
        return f"{rng.randrange(0, 24):02d}:{rng.randrange(0, 60):02d}"
    if kind == "ts":
        return (f"2026-{rng.randrange(1, 13):02d}-{rng.randrange(1, 29):02d}T"
                f"{rng.randrange(0, 24):02d}:{rng.randrange(0, 60):02d}:{rng.randrange(0, 60):02d}Z")
    if kind == "price":
        whole, cents = rng.randrange(3, 4800), rng.randrange(0, 100)
        if language == "en":
            return rng.choice([f"£{whole}.{cents:02d}", f"€{whole:,}.{cents:02d}",
                               f"GBP {whole}.{cents:02d}"])
        if language == "de":
            return rng.choice([f"{whole},{cents:02d} €", f"EUR {whole},{cents:02d}"])
        return rng.choice([f"{whole},{cents:02d} €", f"{whole},{cents:02d} EUR"])
    if kind == "sku":
        return rng.choice([f"SKU-{_chars(rng, _UPPER, 2)}-{_digits(rng, 5)}",
                           f"{_chars(rng, _UPPER, 3)}{_digits(rng, 4)}-{_chars(rng, _UPPER, 2)}",
                           f"978-{_digits(rng, 1)}-{_digits(rng, 4)}-{_digits(rng, 4)}-{_digits(rng, 1)}",
                           f"EAN {_digits(rng, 13)}"])
    if kind == "uuid":
        hexa = "0123456789abcdef"
        return "-".join(_chars(rng, hexa, n) for n in (8, 4, 4, 4, 12))
    if kind == "sha":
        return _chars(rng, "0123456789abcdef", rng.choice([7, 12, 40]))
    if kind == "num":
        return str(rng.randrange(2, 500))
    if kind == "big":
        return str(rng.randrange(10_000, 9_999_999))
    if kind == "room":
        return f"{rng.choice('ABCD')}{rng.randrange(1, 5)}.{rng.randrange(1, 40):02d}"
    raise ValueError(kind)


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

_PROSE = {}
_STRUCTURED = {}
_NEGATIVE = {}

_PROSE["en"] = [
    "Hi team,\n\n⟨PERSON#a⟩ called this morning because the confirmation e-mail never arrived. "
    "Please resend it to ⟨EMAIL#a⟩ and ring back on ⟨PHONE⟩ once it has gone.\n\nThanks,\n⟨PERSON#b:first⟩",
    "Hello, my name is ⟨PERSON#a⟩ and I was born on ⟨DOB⟩. I moved last week, so please send all "
    "letters to ⟨ADDR⟩ from now on. You can still reach me at ⟨EMAIL#a⟩.",
    "Ticket ⟨~ticket⟩: customer reports a double charge of ⟨~price⟩ on card ⟨CARD⟩. "
    "Cardholder is ⟨PERSON⟩. Refund requested ⟨?today|this week|before month end⟩.",
    "Please set up the new starter. ⟨PERSON#a⟩ joins ⟨ORG⟩ on ⟨~date⟩. National Insurance number "
    "⟨NINO⟩, date of birth ⟨DOB⟩. Salary account: ⟨IBAN:GB⟩.",
    "Clinic note: ⟨PERSON#a:f⟩ (DOB ⟨DOB⟩) attended with a persistent cough. She lives in ⟨CITY⟩ "
    "and was advised to return in two weeks. Next of kin: ⟨PERSON#b⟩, ⟨PHONE⟩.",
    "hey, can you ping ⟨PERSON:first⟩ about the VPN? they're getting blocked from ⟨IP⟩ again "
    "and i can't see why",
    "We received your transfer to ⟨IBAN⟩ but the reference was missing. Could you confirm that "
    "invoice ⟨~invoice⟩ is the one you meant to settle?",
    "Dear Mr ⟨PERSON#a:m,last⟩,\n\nThank you for your application to ⟨ORG#o⟩. We would like to invite "
    "you to an interview at our ⟨CITY⟩ office on ⟨~date⟩ at ⟨~time⟩.\n\nKind regards,\n⟨PERSON#b⟩\n⟨ORG#o⟩",
    "Security alert: the API token ⟨KEY⟩ was committed to a public branch by ⟨PERSON#a⟩. "
    "It was used from ⟨IP⟩ twenty minutes later. Revoke it now.",
    "Travel desk: ⟨PERSON#a⟩ needs a flight to ⟨CITY⟩ next month. Passport number ⟨PASS⟩, "
    "born ⟨DOB⟩. Send the itinerary to ⟨EMAIL#a⟩.",
    "I spoke to the landlord, ⟨PERSON⟩, who confirmed that the flat at ⟨ADDR⟩ is free from the "
    "first of the month. Deposit is ⟨~price⟩.",
    "Payroll query from ⟨PERSON#a⟩ (⟨EMAIL#a⟩): the May payslip shows the old account. The new "
    "IBAN is ⟨IBAN:GB⟩. Please correct before the run on ⟨~date⟩.",
    "Our colleague ⟨PERSON#a⟩ transfers from the Spanish subsidiary next month. DNI ⟨DNI⟩ is on "
    "file; they will live in ⟨CITY⟩ and can be reached on ⟨PHONE⟩ until the work phone arrives.",
    "Claim summary: the policyholder, ⟨PERSON#a:f⟩, reported water damage at ⟨ADDR⟩. ⟨ORG⟩ sent "
    "an assessor, who put the loss at ⟨~price⟩. She prefers contact by phone: ⟨PHONE⟩.",
    "Hi ⟨PERSON#a:first⟩,\n\njust a reminder that the Dutch payroll form still needs your BSN. You "
    "sent ⟨BSN⟩ last time but the scan was unreadable, so please confirm it.\n\n⟨PERSON#b:first⟩",
    "For the Milan secondment we have registered ⟨CFNAME#a⟩ with codice fiscale ⟨CF#a⟩. "
    "The housing allowance goes to ⟨IBAN:IT⟩.",
    "Complaint received from ⟨PERSON⟩ of ⟨CITY⟩: three marketing calls to ⟨PHONE⟩ despite opting "
    "out on ⟨~date⟩. Please suppress the number.",
    "Meeting notes (release ⟨~ver⟩): ⟨PERSON#a:first⟩ will rotate the key ⟨KEY⟩, ⟨PERSON#b:first⟩ "
    "takes the firewall rule for ⟨IP⟩, and we review again on Thursday.",
    "To whom it may concern: I am writing on behalf of my mother, ⟨PERSON:f⟩, born ⟨DOB⟩, to request "
    "a copy of all records you hold about her. Please post them to ⟨ADDR⟩.",
    "Subject: Expense claim ⟨~invoice⟩\n\nI paid the hotel in ⟨CITY⟩ with my own card, ⟨CARD⟩. "
    "The amount was ⟨~price⟩. Receipt attached.\n\n⟨PERSON⟩",
    "Occupational health referral for ⟨PERSON#a⟩. NI number ⟨NINO⟩. Line manager ⟨PERSON#b⟩ notes "
    "repeated absences since ⟨~date⟩. Employee contact: ⟨PHONE⟩ / ⟨EMAIL#a⟩.",
    "Good afternoon. I'd like to close my account with ⟨ORG⟩. My details: ⟨PERSON#a⟩, ⟨ADDR⟩. "
    "Please pay the remaining balance to ⟨IBAN⟩.",
    "Login anomaly: account ⟨EMAIL⟩ signed in from ⟨IP⟩ and then from ⟨IP⟩ within four minutes. "
    "Session ⟨~uuid⟩ has been terminated.",
    "⟨PERSON#a⟩ asked us to update their mobile from ⟨PHONE⟩ to ⟨PHONE⟩. Identity was checked "
    "against passport ⟨PASS⟩.",
    "Following the audit, ⟨ORG⟩ will take over facilities in ⟨CITY⟩ and ⟨CITY⟩. Your contact "
    "there is ⟨PERSON#a⟩, reachable at ⟨EMAIL#a⟩ or ⟨PHONE⟩.",
    "The candidate's references: ⟨PERSON⟩ at ⟨ORG⟩ and ⟨PERSON⟩ at ⟨ORG⟩. Only the first has "
    "replied so far.",
    "Parcel ⟨~order⟩ could not be delivered to ⟨ADDR⟩. The courier tried ⟨PHONE⟩ without success; "
    "recipient ⟨PERSON⟩ has been e-mailed.",
    "Hi, I accidentally pasted our staging credential ⟨KEY⟩ into the chat with the supplier. "
    "Can someone disable it? Sorry. ⟨PERSON:first⟩",
    "Finance note: ⟨ORG⟩ has changed banks. From ⟨~date⟩ pay them on ⟨IBAN⟩. The change was "
    "confirmed by phone with ⟨PERSON⟩.",
    "Dr ⟨PERSON#d:last⟩ reviewed the results on ⟨~date⟩. Patient ⟨PERSON#a⟩, born ⟨DOB⟩, of "
    "⟨CITY⟩, needs a follow-up scan; the surgery will write to ⟨EMAIL#a⟩.",
]

_PROSE["de"] = [
    "Hallo zusammen,\n\n⟨PERSON#a⟩ hat heute Morgen angerufen, weil die Bestätigungsmail nicht "
    "angekommen ist. Bitte schickt sie noch einmal an ⟨EMAIL#a⟩ und ruft unter ⟨PHONE⟩ zurück."
    "\n\nDanke\n⟨PERSON#b:first⟩",
    "Guten Tag, ich heiße ⟨PERSON#a⟩ und bin am ⟨DOB⟩ geboren. Ich bin letzte Woche umgezogen; "
    "bitte senden Sie alle Schreiben künftig an ⟨ADDR⟩. Per E-Mail erreichen Sie mich weiterhin "
    "unter ⟨EMAIL#a⟩.",
    "Ticket ⟨~ticket⟩: Der Kunde meldet eine doppelte Abbuchung über ⟨~price⟩ von der Karte "
    "⟨CARD⟩. Karteninhaber ist ⟨PERSON⟩. Erstattung bitte ⟨?noch heute|diese Woche|bis Monatsende⟩.",
    "Bitte den neuen Mitarbeiter anlegen: ⟨PERSON:m⟩ beginnt am ⟨~date⟩ bei ⟨ORG⟩. "
    "Steuer-ID ⟨TAXID⟩, Geburtsdatum ⟨DOB⟩, Gehaltskonto ⟨IBAN:DE⟩.",
    "Praxisnotiz: Frau ⟨PERSON#a:f,last⟩ (geb. ⟨DOB⟩) stellte sich mit anhaltendem Husten vor. "
    "Sie wohnt in ⟨CITY⟩ und soll in zwei Wochen wiederkommen. Angehörige Person: ⟨PERSON#b⟩, "
    "⟨PHONE⟩.",
    "hi, kannst du ⟨PERSON:first⟩ wegen dem VPN anschreiben? von ⟨IP⟩ aus wird schon wieder "
    "alles geblockt und ich sehe nicht warum",
    "Ihre Überweisung auf ⟨IBAN⟩ ist eingegangen, leider ohne Verwendungszweck. Können Sie "
    "bestätigen, dass Sie die Rechnung ⟨~invoice⟩ begleichen wollten?",
    "Sehr geehrter Herr ⟨PERSON#a:m,last⟩,\n\nvielen Dank für Ihre Bewerbung bei ⟨ORG#o⟩. Wir laden "
    "Sie am ⟨~date⟩ um ⟨~time⟩ Uhr zu einem Gespräch an unserem Standort in ⟨CITY⟩ ein.\n\n"
    "Mit freundlichen Grüßen\n⟨PERSON#b⟩\n⟨ORG#o⟩",
    "Sicherheitswarnung: ⟨PERSON⟩ hat den API-Schlüssel ⟨KEY⟩ in einen öffentlichen Branch "
    "eingecheckt. Zwanzig Minuten später wurde er von ⟨IP⟩ aus benutzt. Bitte sofort sperren.",
    "Reisestelle: ⟨PERSON#a⟩ braucht nächsten Monat einen Flug nach ⟨CITY⟩. Reisepassnummer "
    "⟨PASS⟩, geboren am ⟨DOB⟩. Den Reiseplan bitte an ⟨EMAIL#a⟩.",
    "Ich habe mit der Vermieterin, Frau ⟨PERSON:f⟩, gesprochen. Die Wohnung (⟨ADDR⟩) ist ab "
    "dem Ersten frei, die Kaution beträgt ⟨~price⟩.",
    "Rückfrage zur Abrechnung von ⟨PERSON#a⟩ (⟨EMAIL#a⟩): Auf der Mai-Abrechnung steht noch das "
    "alte Konto. Die neue IBAN lautet ⟨IBAN:DE⟩. Bitte vor dem Lauf am ⟨~date⟩ korrigieren.",
    "Unsere Kollegin ⟨PERSON#a:f⟩ wechselt nächsten Monat aus der spanischen Niederlassung zu uns. "
    "Die DNI ⟨DNI⟩ liegt vor; sie zieht nach ⟨CITY⟩ und ist bis dahin unter ⟨PHONE⟩ erreichbar.",
    "Schadenmeldung: ⟨PERSON⟩ meldet einen Wasserschaden, Anschrift: ⟨ADDR⟩. ⟨ORG⟩ hat einen "
    "Gutachter geschickt, der den Schaden auf ⟨~price⟩ schätzt. Rückruf unter ⟨PHONE⟩ erbeten.",
    "Hallo ⟨PERSON#a:first⟩,\n\nfür die Lohnabrechnung in den Niederlanden fehlt noch deine BSN. "
    "Der Scan mit ⟨BSN⟩ war unleserlich, bitte bestätige die Nummer kurz.\n\nViele Grüße\n⟨PERSON#b:first⟩",
    "Für die Entsendung nach Mailand ist ⟨CFNAME#a⟩ mit dem Codice Fiscale ⟨CF#a⟩ gemeldet. "
    "Der Wohnzuschuss geht auf ⟨IBAN:IT⟩.",
    "Beschwerde von ⟨PERSON⟩ aus ⟨CITY⟩: dreimal Werbeanrufe unter ⟨PHONE⟩ trotz Widerspruch vom "
    "⟨~date⟩. Bitte die Nummer sperren.",
    "Protokoll zum Release ⟨~ver⟩: ⟨PERSON#a:first⟩ tauscht den Schlüssel ⟨KEY⟩, "
    "⟨PERSON#b:first⟩ kümmert sich um die Firewallregel für ⟨IP⟩, am Donnerstag schauen wir erneut.",
    "Sehr geehrte Damen und Herren, ich schreibe im Namen meiner Mutter ⟨PERSON:f⟩, geboren am "
    "⟨DOB⟩, und bitte um eine Kopie aller über sie gespeicherten Daten. Bitte an ⟨ADDR⟩ senden.",
    "Betreff: Spesenabrechnung ⟨~invoice⟩\n\ndas Hotel in ⟨CITY⟩ habe ich mit meiner privaten "
    "Karte ⟨CARD⟩ bezahlt, Betrag ⟨~price⟩. Beleg hängt an.\n\nGruß\n⟨PERSON⟩",
    "Meldung an den Betriebsarzt für ⟨PERSON#a⟩, Steuer-ID ⟨TAXID⟩. Die Teamleitung ⟨PERSON#b⟩ "
    "berichtet von häufigen Fehlzeiten seit dem ⟨~date⟩. Kontakt: ⟨PHONE⟩ bzw. ⟨EMAIL#a⟩.",
    "Guten Tag, ich möchte mein Konto bei ⟨ORG⟩ kündigen. Meine Angaben: ⟨PERSON⟩, ⟨ADDR⟩. "
    "Das Restguthaben bitte auf ⟨IBAN⟩ überweisen.",
    "Auffällige Anmeldung: Das Konto ⟨EMAIL⟩ war innerhalb von vier Minuten von ⟨IP⟩ und dann "
    "von ⟨IP⟩ aus angemeldet. Sitzung ⟨~uuid⟩ wurde beendet.",
    "⟨PERSON⟩ bittet, die Mobilnummer von ⟨PHONE⟩ auf ⟨PHONE⟩ zu ändern. Die Identität wurde "
    "anhand des Reisepasses ⟨PASS⟩ geprüft.",
    "Nach dem Audit übernimmt ⟨ORG⟩ die Gebäudeverwaltung in ⟨CITY⟩ und ⟨CITY⟩. Ansprechperson "
    "ist ⟨PERSON#a⟩, erreichbar unter ⟨EMAIL#a⟩ oder ⟨PHONE⟩.",
    "Referenzen zur Bewerbung: ⟨PERSON⟩ von ⟨ORG⟩ und ⟨PERSON⟩ von ⟨ORG⟩. Bisher hat nur die "
    "erste Stelle geantwortet.",
    "Die Sendung ⟨~order⟩ konnte nicht an ⟨ADDR⟩ zugestellt werden. Unter ⟨PHONE⟩ war niemand "
    "erreichbar; wir haben ⟨PERSON⟩ per Mail informiert.",
    "Mist, ich habe unseren Testschlüssel ⟨KEY⟩ in den Chat mit dem Dienstleister kopiert. Kann "
    "den bitte jemand deaktivieren? Sorry, ⟨PERSON:first⟩",
    "Buchhaltung: ⟨ORG⟩ hat die Bank gewechselt. Ab dem ⟨~date⟩ bitte auf ⟨IBAN⟩ zahlen. "
    "Telefonisch bestätigt durch ⟨PERSON⟩.",
    "Dr. ⟨PERSON#d:last⟩ hat die Befunde am ⟨~date⟩ geprüft. ⟨PERSON#a⟩, geboren am ⟨DOB⟩, aus "
    "⟨CITY⟩ braucht eine Kontrolluntersuchung; die Praxis schreibt an ⟨EMAIL#a⟩.",
]

_PROSE["fr"] = [
    "Bonjour à tous,\n\n⟨PERSON#a⟩ a appelé ce matin : le courriel de confirmation n'est jamais "
    "arrivé. Merci de le renvoyer à ⟨EMAIL#a⟩ puis de rappeler au ⟨PHONE⟩.\n\nBien à vous,\n⟨PERSON#b:first⟩",
    "Bonjour, je m'appelle ⟨PERSON#a⟩ et ma date de naissance est le ⟨DOB⟩. J'ai déménagé la "
    "semaine dernière, merci d'envoyer désormais le courrier au ⟨ADDR⟩. Mon adresse électronique "
    "reste ⟨EMAIL#a⟩.",
    "Ticket ⟨~ticket⟩ : le client signale un double prélèvement de ⟨~price⟩ sur la carte ⟨CARD⟩. "
    "Titulaire : ⟨PERSON⟩. Remboursement demandé ⟨?aujourd'hui|cette semaine|avant la fin du mois⟩.",
    "Merci de créer le dossier du nouvel arrivant : ⟨PERSON:m⟩ commence le ⟨~date⟩ chez ⟨ORG⟩. "
    "Numéro de sécurité sociale ⟨NIR⟩, date de naissance ⟨DOB⟩, compte pour le salaire ⟨IBAN:FR⟩.",
    "Note de consultation : Mme ⟨PERSON#a:f,last⟩ (née le ⟨DOB⟩) consulte pour une toux "
    "persistante. Elle habite à ⟨CITY⟩ et doit revenir dans deux semaines. Personne à prévenir : "
    "⟨PERSON#b⟩, ⟨PHONE⟩.",
    "salut, tu peux écrire à ⟨PERSON:first⟩ pour le VPN ? ça bloque encore depuis ⟨IP⟩ et je "
    "comprends pas pourquoi",
    "Nous avons bien reçu votre virement sur le compte ⟨IBAN⟩, mais sans référence. Pouvez-vous "
    "confirmer qu'il concerne la facture ⟨~invoice⟩ ?",
    "Monsieur ⟨PERSON#a:m,last⟩,\n\nMerci pour votre candidature chez ⟨ORG#o⟩. Nous vous proposons "
    "un entretien à ⟨CITY⟩ le ⟨~date⟩ à ⟨~time⟩.\n\nCordialement,\n⟨PERSON#b⟩\n⟨ORG#o⟩",
    "Alerte sécurité : ⟨PERSON⟩ a publié la clé d'API ⟨KEY⟩ sur une branche publique. Elle a été "
    "utilisée depuis ⟨IP⟩ vingt minutes plus tard. À révoquer immédiatement.",
    "Service voyages : ⟨PERSON#a⟩ a besoin d'un vol pour ⟨CITY⟩ le mois prochain. Passeport "
    "n° ⟨PASS⟩, date de naissance ⟨DOB⟩. Envoyer l'itinéraire à ⟨EMAIL#a⟩.",
    "J'ai eu la propriétaire, Mme ⟨PERSON:f⟩, au téléphone. L'appartement situé ⟨ADDR⟩ est libre "
    "à partir du premier ; le dépôt de garantie est de ⟨~price⟩.",
    "Question sur la paie de ⟨PERSON#a⟩ (⟨EMAIL#a⟩) : le bulletin de mai indique encore l'ancien "
    "compte. Le nouvel IBAN est ⟨IBAN:FR⟩. À corriger avant le traitement du ⟨~date⟩.",
    "Notre collègue ⟨PERSON#a:f⟩ arrive le mois prochain de la filiale espagnole. Son DNI ⟨DNI⟩ "
    "est au dossier ; elle s'installe à ⟨CITY⟩ et reste joignable au ⟨PHONE⟩.",
    "Déclaration de sinistre : ⟨PERSON⟩ signale un dégât des eaux au ⟨ADDR⟩. ⟨ORG⟩ a mandaté un "
    "expert, qui chiffre les dommages à ⟨~price⟩. Rappel souhaité au ⟨PHONE⟩.",
    "Bonjour ⟨PERSON#a:first⟩,\n\nil nous manque ton numéro BSN pour la paie aux Pays-Bas. Le "
    "scan avec ⟨BSN⟩ était illisible, peux-tu confirmer ?\n\n⟨PERSON#b:first⟩",
    "Pour le détachement à Milan, ⟨CFNAME#a⟩ est enregistré avec le codice fiscale ⟨CF#a⟩. "
    "L'indemnité de logement sera versée sur ⟨IBAN:IT⟩.",
    "Réclamation reçue de ⟨PERSON⟩, à ⟨CITY⟩ : trois appels publicitaires au ⟨PHONE⟩ malgré "
    "l'opposition du ⟨~date⟩. Merci de bloquer le numéro.",
    "Compte rendu de la version ⟨~ver⟩ : ⟨PERSON#a:first⟩ renouvelle la clé ⟨KEY⟩, "
    "⟨PERSON#b:first⟩ s'occupe de la règle de pare-feu pour ⟨IP⟩, nouveau point jeudi.",
    "Madame, Monsieur, j'écris au nom de ma mère, ⟨PERSON:f⟩, née le ⟨DOB⟩, pour obtenir une copie "
    "de toutes les données que vous détenez à son sujet. Merci de l'adresser au ⟨ADDR⟩.",
    "Objet : note de frais ⟨~invoice⟩\n\nJ'ai réglé l'hôtel à ⟨CITY⟩ avec ma carte personnelle "
    "⟨CARD⟩, pour un montant de ⟨~price⟩. Justificatif en pièce jointe.\n\n⟨PERSON⟩",
    "Orientation vers la médecine du travail pour ⟨PERSON#a⟩, NIR ⟨NIR⟩. Le responsable, "
    "⟨PERSON#b⟩, signale des absences répétées depuis le ⟨~date⟩. Contact : ⟨PHONE⟩ ou ⟨EMAIL#a⟩.",
    "Bonjour, je souhaite clôturer mon compte chez ⟨ORG⟩. Mes coordonnées : ⟨PERSON⟩, ⟨ADDR⟩. "
    "Merci de virer le solde sur ⟨IBAN⟩.",
    "Connexion suspecte : le compte ⟨EMAIL⟩ s'est connecté depuis ⟨IP⟩ puis depuis ⟨IP⟩ en moins "
    "de quatre minutes. La session ⟨~uuid⟩ a été fermée.",
    "⟨PERSON⟩ demande à remplacer son numéro ⟨PHONE⟩ par le ⟨PHONE⟩. Identité vérifiée avec le "
    "passeport ⟨PASS⟩.",
    "Après l'audit, ⟨ORG⟩ reprend la gestion des locaux à ⟨CITY⟩ et à ⟨CITY⟩. Votre contact : "
    "⟨PERSON#a⟩, joignable à ⟨EMAIL#a⟩ ou au ⟨PHONE⟩.",
    "Références pour la candidature : ⟨PERSON⟩ chez ⟨ORG⟩ et ⟨PERSON⟩ chez ⟨ORG⟩. Seule la "
    "première a répondu pour l'instant.",
    "Le colis ⟨~order⟩ n'a pas pu être livré au ⟨ADDR⟩. Le livreur a tenté le ⟨PHONE⟩ sans "
    "succès ; ⟨PERSON⟩ a reçu un courriel.",
    "Oups, j'ai collé notre clé de test ⟨KEY⟩ dans la discussion avec le prestataire. Quelqu'un "
    "peut la désactiver ? Désolé, ⟨PERSON:first⟩",
    "Comptabilité : ⟨ORG⟩ a changé de banque. À compter du ⟨~date⟩, payer sur ⟨IBAN⟩. "
    "Confirmé par téléphone avec ⟨PERSON⟩.",
    "Le Dr ⟨PERSON#d:last⟩ a relu les résultats le ⟨~date⟩. ⟨PERSON#a⟩, date de naissance ⟨DOB⟩, "
    "domicile à ⟨CITY⟩, doit passer un contrôle ; le cabinet écrira à ⟨EMAIL#a⟩.",
]

_STRUCTURED["en"] = [
    '{"customer_id": ⟨~big⟩, "full_name": "⟨PERSON#a⟩", "email": "⟨EMAIL#a⟩", "phone": "⟨PHONE⟩", '
    '"city": "⟨CITY⟩", "created_at": "⟨~ts⟩"}',
    "name,date_of_birth,nino,iban\n⟨PERSON⟩,⟨DOB:numeric⟩,⟨NINO⟩,⟨IBAN:GB⟩\n⟨PERSON⟩,⟨DOB:numeric⟩,⟨NINO⟩,⟨IBAN:GB⟩",
    "⟨~ts⟩ INFO auth login_success user=⟨EMAIL⟩ src_ip=⟨IP⟩ request_id=⟨~uuid⟩\n"
    "⟨~ts⟩ WARN auth token_reuse token=⟨KEY⟩ src_ip=⟨IP⟩",
    "Name: ⟨PERSON#a⟩\nDate of birth: ⟨DOB⟩\nAddress: ⟨ADDR⟩\nTelephone: ⟨PHONE⟩\nE-mail: ⟨EMAIL#a⟩",
    '{"payment": {"holder": "⟨PERSON⟩", "card_number": "⟨CARD⟩", "amount": "⟨~price⟩", '
    '"order": "⟨~order⟩"}, "client_ip": "⟨IP⟩"}',
    'surname_first,organisation,address\n"⟨PERSON:rev⟩",⟨ORG⟩,"⟨ADDR⟩"\n"⟨PERSON:rev⟩",⟨ORG⟩,"⟨ADDR⟩"',
    "Passenger: ⟨PERSON⟩ | Passport: ⟨PASS⟩ | DOB: ⟨DOB:numeric⟩ | From: ⟨CITY⟩ | To: ⟨CITY⟩",
    "export PAYMENTS_API_KEY=⟨KEY⟩\nexport ADMIN_EMAIL=⟨EMAIL⟩\nexport DB_HOST=⟨IP⟩\nexport APP_VERSION=⟨~ver⟩",
    '{"employee": "⟨CFNAME#a⟩", "codice_fiscale": "⟨CF#a⟩", "iban": "⟨IBAN:IT⟩", '
    '"dni_contact": "⟨DNI⟩", "bsn": "⟨BSN⟩"}',
    "[⟨~ts⟩] sms.send to=⟨PHONE⟩ recipient=\"⟨PERSON⟩\" status=delivered msg_id=⟨~sha⟩",
    "Supplier: ⟨ORG⟩\nContact: ⟨PERSON⟩\nIBAN: ⟨IBAN⟩\nVAT invoice: ⟨~invoice⟩\nTotal: ⟨~price⟩",
    '<patient>\n  <name>⟨PERSON⟩</name>\n  <born>⟨DOB:numeric⟩</born>\n  <nino>⟨NINO⟩</nino>\n'
    "  <town>⟨CITY⟩</town>\n</patient>",
]

_STRUCTURED["de"] = [
    '{"kunden_nr": ⟨~big⟩, "name": "⟨PERSON#a⟩", "email": "⟨EMAIL#a⟩", "telefon": "⟨PHONE⟩", '
    '"ort": "⟨CITY⟩", "angelegt": "⟨~ts⟩"}',
    "Name;Geburtsdatum;Steuer-ID;IBAN\n⟨PERSON⟩;⟨DOB:numeric⟩;⟨TAXID⟩;⟨IBAN:DE⟩\n⟨PERSON⟩;⟨DOB:numeric⟩;⟨TAXID⟩;⟨IBAN:DE⟩",
    "⟨~ts⟩ INFO auth Anmeldung erfolgreich user=⟨EMAIL⟩ ip=⟨IP⟩ anfrage=⟨~uuid⟩\n"
    "⟨~ts⟩ WARN auth Token mehrfach verwendet token=⟨KEY⟩ ip=⟨IP⟩",
    "Name: ⟨PERSON#a⟩\nGeburtsdatum: ⟨DOB⟩\nAnschrift: ⟨ADDR⟩\nTelefon: ⟨PHONE⟩\nE-Mail: ⟨EMAIL#a⟩",
    '{"zahlung": {"inhaber": "⟨PERSON⟩", "kartennummer": "⟨CARD⟩", "betrag": "⟨~price⟩", '
    '"bestellung": "⟨~order⟩"}, "client_ip": "⟨IP⟩"}',
    'Nachname_Vorname,Firma,Adresse\n"⟨PERSON:rev⟩",⟨ORG⟩,"⟨ADDR⟩"\n"⟨PERSON:rev⟩",⟨ORG⟩,"⟨ADDR⟩"',
    "Fluggast: ⟨PERSON⟩ | Reisepass: ⟨PASS⟩ | geb.: ⟨DOB:numeric⟩ | Von: ⟨CITY⟩ | Nach: ⟨CITY⟩",
    "export PAYMENTS_API_KEY=⟨KEY⟩\nexport ADMIN_EMAIL=⟨EMAIL⟩\nexport DB_HOST=⟨IP⟩\nexport APP_VERSION=⟨~ver⟩",
    '{"mitarbeiter": "⟨CFNAME#a⟩", "codice_fiscale": "⟨CF#a⟩", "iban": "⟨IBAN:IT⟩", '
    '"dni_kontakt": "⟨DNI⟩", "bsn": "⟨BSN⟩"}',
    "[⟨~ts⟩] sms.send an=⟨PHONE⟩ empfaenger=\"⟨PERSON⟩\" status=zugestellt msg_id=⟨~sha⟩",
    "Lieferant: ⟨ORG⟩\nAnsprechperson: ⟨PERSON⟩\nIBAN: ⟨IBAN:AT⟩\nRechnung: ⟨~invoice⟩\nSumme: ⟨~price⟩",
    '<patient>\n  <name>⟨PERSON⟩</name>\n  <geboren>⟨DOB:numeric⟩</geboren>\n  <steuerid>⟨TAXID⟩</steuerid>\n'
    "  <wohnort>⟨CITY⟩</wohnort>\n</patient>",
]

_STRUCTURED["fr"] = [
    '{"client_id": ⟨~big⟩, "nom_complet": "⟨PERSON#a⟩", "courriel": "⟨EMAIL#a⟩", '
    '"telephone": "⟨PHONE⟩", "ville": "⟨CITY⟩", "cree_le": "⟨~ts⟩"}',
    "nom;date_naissance;nir;iban\n⟨PERSON:caps⟩;⟨DOB:numeric⟩;⟨NIR⟩;⟨IBAN:FR⟩\n⟨PERSON:caps⟩;⟨DOB:numeric⟩;⟨NIR⟩;⟨IBAN:FR⟩",
    "⟨~ts⟩ INFO auth connexion réussie utilisateur=⟨EMAIL⟩ ip=⟨IP⟩ requete=⟨~uuid⟩\n"
    "⟨~ts⟩ WARN auth jeton réutilisé jeton=⟨KEY⟩ ip=⟨IP⟩",
    "Nom : ⟨PERSON#a⟩\nDate de naissance : ⟨DOB⟩\nAdresse : ⟨ADDR⟩\nTéléphone : ⟨PHONE⟩\nCourriel : ⟨EMAIL#a⟩",
    '{"paiement": {"titulaire": "⟨PERSON⟩", "numero_carte": "⟨CARD⟩", "montant": "⟨~price⟩", '
    '"commande": "⟨~order⟩"}, "ip_client": "⟨IP⟩"}',
    'nom_prenom,societe,adresse\n"⟨PERSON:rev⟩",⟨ORG⟩,"⟨ADDR⟩"\n"⟨PERSON:rev⟩",⟨ORG⟩,"⟨ADDR⟩"',
    "Passager : ⟨PERSON:caps⟩ | Passeport : ⟨PASS⟩ | Né(e) le : ⟨DOB:numeric⟩ | Départ : ⟨CITY⟩ | Arrivée : ⟨CITY⟩",
    "export PAYMENTS_API_KEY=⟨KEY⟩\nexport ADMIN_EMAIL=⟨EMAIL⟩\nexport DB_HOST=⟨IP⟩\nexport APP_VERSION=⟨~ver⟩",
    '{"salarie": "⟨CFNAME#a⟩", "codice_fiscale": "⟨CF#a⟩", "iban": "⟨IBAN:IT⟩", '
    '"dni_contact": "⟨DNI⟩", "bsn": "⟨BSN⟩"}',
    "[⟨~ts⟩] sms.send vers=⟨PHONE⟩ destinataire=\"⟨PERSON⟩\" statut=remis msg_id=⟨~sha⟩",
    "Fournisseur : ⟨ORG⟩\nContact : ⟨PERSON⟩\nIBAN : ⟨IBAN:BE⟩\nFacture : ⟨~invoice⟩\nTotal : ⟨~price⟩",
    '<patient>\n  <nom>⟨PERSON⟩</nom>\n  <naissance>⟨DOB:numeric⟩</naissance>\n  <nir>⟨NIR⟩</nir>\n'
    "  <commune>⟨CITY⟩</commune>\n</patient>",
]

_NEGATIVE["en"] = [
    "Order ⟨~order⟩ has shipped. The total of ⟨~price⟩ will appear on your statement within "
    "⟨?two|three|five⟩ working days.",
    "Release ⟨~ver⟩ goes out on ⟨~date⟩. It fixes the export bug reported in ⟨~ticket⟩ and "
    "upgrades the parser from ⟨~ver⟩.",
    "Invoice ⟨~invoice⟩ dated ⟨~date⟩ is overdue. Amount outstanding: ⟨~price⟩. Please quote the "
    "invoice number when paying.",
    "The Quarterly Planning Review moves to Meeting Room ⟨~room⟩ on Monday at ⟨~time⟩. Bring the "
    "Risk Register and the latest Delivery Roadmap.",
    "Stock check: item ⟨~sku⟩ has ⟨~num⟩ units left; item ⟨~sku⟩ is back-ordered until ⟨~date⟩.",
    "⟨~ts⟩ INFO scheduler job=⟨~uuid⟩ finished rows=⟨~big⟩ duration_ms=⟨~num⟩ build=⟨~sha⟩",
    "Please restart the Print Spooler service and clear the queue. If error ⟨~num⟩ returns, "
    "reopen ⟨~ticket⟩ with a screenshot.",
    "The Annual Report shows revenue of ⟨~price⟩ per unit and ⟨~big⟩ transactions, up ⟨~num⟩ "
    "percent since March.",
    "Tracking reference ⟨~longref⟩ was scanned at the sorting hub at ⟨~time⟩ and is out for "
    "delivery.",
    "Section ⟨~num⟩.⟨~num⟩ of the Style Guide says headings use Title Case. Version ⟨~ver⟩ "
    "replaces the edition from ⟨~date⟩.",
    '{"sku": "⟨~sku⟩", "quantity": ⟨~num⟩, "unit_price": "⟨~price⟩", "correlation_id": "⟨~uuid⟩", '
    '"updated": "⟨~ts⟩"}',
    "Our Winter Sale starts Friday: every Desk Lamp and Office Chair is reduced, some from "
    "⟨~price⟩ to ⟨~price⟩. Quote code FROST⟨~num⟩ at checkout.",
]

_NEGATIVE["de"] = [
    "Die Bestellung ⟨~order⟩ wurde versendet. Der Betrag von ⟨~price⟩ erscheint in "
    "⟨?zwei|drei|fünf⟩ Werktagen auf der Abrechnung.",
    "Version ⟨~ver⟩ wird am ⟨~date⟩ ausgerollt. Sie behebt den Exportfehler aus ⟨~ticket⟩ und "
    "ersetzt den Parser ⟨~ver⟩.",
    "Die Rechnung ⟨~invoice⟩ vom ⟨~date⟩ ist überfällig. Offener Betrag: ⟨~price⟩. Bitte geben "
    "Sie bei der Zahlung die Rechnungsnummer an.",
    "Die Quartalsplanung findet am Montag um ⟨~time⟩ Uhr im Raum ⟨~room⟩ statt. Bitte "
    "Risikoliste und Projektplan mitbringen.",
    "Lagerprüfung: Vom Artikel ⟨~sku⟩ sind noch ⟨~num⟩ Stück da, Artikel ⟨~sku⟩ ist bis zum "
    "⟨~date⟩ nachbestellt.",
    "⟨~ts⟩ INFO scheduler auftrag=⟨~uuid⟩ beendet zeilen=⟨~big⟩ dauer_ms=⟨~num⟩ build=⟨~sha⟩",
    "Bitte den Druckdienst neu starten und die Warteschlange leeren. Falls Fehler ⟨~num⟩ erneut "
    "auftritt, das Ticket ⟨~ticket⟩ mit Bildschirmfoto wieder öffnen.",
    "Der Jahresbericht weist ⟨~big⟩ Buchungen und einen Stückpreis von ⟨~price⟩ aus, seit März "
    "ein Plus von ⟨~num⟩ Prozent.",
    "Die Sendungsnummer ⟨~longref⟩ wurde um ⟨~time⟩ Uhr im Verteilzentrum erfasst und ist in "
    "Zustellung.",
    "Abschnitt ⟨~num⟩.⟨~num⟩ der Betriebsanleitung beschreibt den Wartungsplan. Fassung ⟨~ver⟩ "
    "ersetzt die Ausgabe vom ⟨~date⟩.",
    '{"artikel": "⟨~sku⟩", "menge": ⟨~num⟩, "einzelpreis": "⟨~price⟩", "vorgang": "⟨~uuid⟩", '
    '"geaendert": "⟨~ts⟩"}',
    "Unser Winterschlussverkauf beginnt am Freitag: Schreibtischlampen und Bürostühle sind "
    "reduziert, teils von ⟨~price⟩ auf ⟨~price⟩. Code FROST⟨~num⟩ an der Kasse angeben.",
]

_NEGATIVE["fr"] = [
    "La commande ⟨~order⟩ a été expédiée. Le montant de ⟨~price⟩ apparaîtra sur votre relevé sous "
    "⟨?deux|trois|cinq⟩ jours ouvrés.",
    "La version ⟨~ver⟩ sera déployée le ⟨~date⟩. Elle corrige le bogue d'export du ticket "
    "⟨~ticket⟩ et remplace l'analyseur ⟨~ver⟩.",
    "La facture ⟨~invoice⟩ du ⟨~date⟩ est échue. Reste à payer : ⟨~price⟩. Merci de rappeler le "
    "numéro de facture lors du règlement.",
    "La Revue Trimestrielle aura lieu lundi à ⟨~time⟩ en salle ⟨~room⟩. Merci d'apporter le "
    "Registre des Risques et la Feuille de Route.",
    "Inventaire : il reste ⟨~num⟩ unités de l'article ⟨~sku⟩ ; l'article ⟨~sku⟩ est en rupture "
    "jusqu'au ⟨~date⟩.",
    "⟨~ts⟩ INFO ordonnanceur tache=⟨~uuid⟩ terminee lignes=⟨~big⟩ duree_ms=⟨~num⟩ build=⟨~sha⟩",
    "Redémarrez le Service d'Impression et videz la file d'attente. Si l'erreur ⟨~num⟩ revient, "
    "rouvrez le ticket ⟨~ticket⟩ avec une capture d'écran.",
    "Le Rapport Annuel fait état de ⟨~big⟩ transactions et d'un prix unitaire de ⟨~price⟩, soit "
    "⟨~num⟩ % de plus depuis Mars.",
    "Le numéro de suivi ⟨~longref⟩ a été enregistré au centre de tri à ⟨~time⟩ ; la livraison "
    "est en cours.",
    "Le paragraphe ⟨~num⟩.⟨~num⟩ du Guide Utilisateur décrit la maintenance. La révision ⟨~ver⟩ "
    "annule celle du ⟨~date⟩.",
    '{"article": "⟨~sku⟩", "quantite": ⟨~num⟩, "prix_unitaire": "⟨~price⟩", "operation": '
    '"⟨~uuid⟩", "modifie": "⟨~ts⟩"}',
    "Nos Soldes d'Hiver commencent vendredi : lampes de bureau et fauteuils sont remisés, "
    "certains passant de ⟨~price⟩ à ⟨~price⟩. Code FROST⟨~num⟩ en caisse.",
]

# Short lines without personal data, used to vary repeated prose templates.
_LEAD_INS = {
    "en": ["", "", "", "FYI. ", "Quick one: ", "Forwarded from the shared inbox:\n",
           "Priority: High\n"],
    "de": ["", "", "", "Zur Info:\n", "Kurze Sache:\n", "Weitergeleitet aus dem Sammelpostfach:\n",
           "Priorität: Hoch\n"],
    "fr": ["", "", "", "Pour information :\n", "Petit point rapide :\n",
           "Transféré depuis la boîte partagée :\n", "Priorité : haute\n"],
}

_SIGN_OFFS = {
    "en": ["", "", "", "\n\nSent from my phone", "\n\nPlease treat as confidential.",
           " Thanks."],
    "de": ["", "", "", "\n\nVon meinem Handy gesendet", "\n\nBitte vertraulich behandeln.",
           " Danke."],
    "fr": ["", "", "", "\n\nEnvoyé depuis mon téléphone", "\n\nÀ traiter en toute confidentialité.",
           " Merci."],
}

# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

_TYPE_NAMES = {
    "PERSON": "PERSON", "CFNAME": "PERSON", "CITY": "LOCATION", "ADDR": "LOCATION",
    "ORG": "ORGANIZATION", "EMAIL": "EMAIL_ADDRESS", "PHONE": "PHONE_NUMBER",
    "IBAN": "IBAN_CODE", "CARD": "CREDIT_CARD", "IP": "IP_ADDRESS", "DOB": "DATE_OF_BIRTH",
    "TAXID": "DE_TAX_ID", "NIR": "FR_NIR", "NINO": "UK_NINO", "DNI": "ES_DNI",
    "CF": "IT_FISCAL_CODE", "BSN": "NL_BSN", "PASS": "PASSPORT_NUMBER", "KEY": "API_KEY_LIKE",
}


class _Document:
    """State for one rendered document: identities that keys refer back to."""

    def __init__(self, rng, language):
        self.rng = rng
        self.language = language
        self.people = {}
        self.values = {}
        self.used_names = set()

    def person(self, key, gender):
        if key is not None and key in self.people:
            return self.people[key]
        rng = self.rng
        gender = gender or rng.choice("mf")
        while True:
            given = rng.choice(_GIVEN[self.language][gender])
            family = rng.choice(_FAMILY[self.language])
            # keep different people in one document clearly apart
            if given not in self.used_names and family not in self.used_names:
                break
        self.used_names.update((given, family))
        person = (given, family, gender)
        if key is not None:
            self.people[key] = person
        return person

    def italian(self, key):
        if key not in self.people:
            self.people[key] = self.rng.choice(_IT_PEOPLE)
        return self.people[key]

    def value(self, kind, key, opts):
        rng, lang = self.rng, self.language
        if kind == "PERSON":
            gender = next((o for o in opts if o in ("m", "f")), None)
            given, family, _ = self.person(key, gender)
            if "first" in opts:
                return given
            if "last" in opts:
                return family
            if "rev" in opts:
                return f"{family}, {given}"
            if "caps" in opts:
                return f"{family.upper()} {given}"
            style = rng.random()
            if style < 0.06 and "-" not in given:
                return f"{given[0]}. {family}"
            return f"{given} {family}"
        if kind == "CFNAME":
            given, family, _ = self.italian(key)
            return f"{given} {family}"
        cache = (kind, key)
        if key is not None and cache in self.values:
            return self.values[cache]
        if kind == "CITY":
            value = rng.choice(_CITIES[lang])
            while value in self.used_names:
                value = rng.choice(_CITIES[lang])
            self.used_names.add(value)
        elif kind == "ADDR":
            value = _address(rng, lang)
        elif kind == "ORG":
            root = rng.choice(_ORG_ROOTS[lang])
            while root in self.used_names:
                root = rng.choice(_ORG_ROOTS[lang])
            self.used_names.add(root)
            value = f"{root} {rng.choice(_ORG_TAILS[lang])}"
        elif kind == "EMAIL":
            value = _email(rng, lang, self.people.get(key))
        elif kind == "PHONE":
            value = _phone(rng, lang)
        elif kind == "IBAN":
            country = opts[0] if opts else rng.choice(
                {"en": ["GB", "GB", "DE", "NL", "ES"], "de": ["DE", "DE", "AT", "NL", "BE"],
                 "fr": ["FR", "FR", "BE", "ES", "DE"]}[lang])
            value = _iban(rng, country)
        elif kind == "CARD":
            value = _card(rng)
        elif kind == "IP":
            value = _ip(rng)
        elif kind == "DOB":
            value = _date(rng, lang, (1945, 2007), numeric="numeric" in opts)
        elif kind == "TAXID":
            value = _de_tax_id(rng)
        elif kind == "NIR":
            value = _fr_nir(rng)
        elif kind == "NINO":
            value = _uk_nino(rng)
        elif kind == "DNI":
            value = _es_dni(rng)
        elif kind == "CF":
            value = _it_fiscal_code(rng, *self.italian(key))
        elif kind == "BSN":
            value = _nl_bsn(rng)
        elif kind == "PASS":
            value = _passport(rng, lang)
        elif kind == "KEY":
            value = _api_key(rng)
        else:
            raise ValueError(kind)
        if key is not None:
            self.values[cache] = value
        return value


def _render(rng, language, template):
    """Fill one template; return (text, [(type, start, end, inserted value)])."""
    doc = _Document(rng, language)
    pieces, spans, length, last = [], [], 0, 0
    for match in _MARKER.finditer(template):
        literal = template[last:match.start()]
        pieces.append(literal)
        length += len(literal)
        last = match.end()
        body = match.group(1)
        if body.startswith("?"):
            value = rng.choice(body[1:].split("|"))
        elif body.startswith("~"):
            value = _lookalike(rng, language, body[1:])
        else:
            head, _, raw_opts = body.partition(":")
            kind, _, key = head.partition("#")
            value = doc.value(kind, key or None, raw_opts.split(",") if raw_opts else [])
            spans.append((_TYPE_NAMES[kind], length, length + len(value), value))
        pieces.append(value)
        length += len(value)
    pieces.append(template[last:])
    return "".join(pieces), spans


def _build_with_values(seed):
    rng = random.Random(seed)
    documents, seen = [], set()
    pools = {"prose": _PROSE, "structured": _STRUCTURED, "negative": _NEGATIVE}
    for language in ("en", "de", "fr"):
        plan = []
        for kind, count in PER_LANGUAGE.items():
            templates = list(pools[kind][language])
            rng.shuffle(templates)
            plan.extend((kind, templates[i % len(templates)]) for i in range(count))
        rng.shuffle(plan)
        for index, (kind, template) in enumerate(plan, start=1):
            while True:
                full = template
                if kind == "prose":
                    full = (rng.choice(_LEAD_INS[language]) + template
                            + rng.choice(_SIGN_OFFS[language]))
                text, spans = _render(rng, language, full)
                if text not in seen:
                    break
            seen.add(text)
            documents.append({"id": f"{NAME}-{language}-{index:03d}", "language": language,
                              "kind": kind, "text": text, "spans": spans})
    return documents


def build(seed: int = SEED) -> list[dict]:
    """Return the fixture documents with gold spans in code point offsets."""
    documents = _build_with_values(seed)
    for doc in documents:
        doc["spans"] = [{"type": t, "start": s, "end": e} for t, s, e, _ in doc["spans"]]
    return documents


def canonical_bytes(docs) -> bytes:
    """One sorted-key JSON object per line, UTF-8."""
    return "".join(json.dumps(d, ensure_ascii=False, sort_keys=True) + "\n"
                   for d in docs).encode("utf-8")


def sha256(docs) -> str:
    return hashlib.sha256(canonical_bytes(docs)).hexdigest()
