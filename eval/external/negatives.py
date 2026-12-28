"""Clean negative corpus: 120 texts (40 each in English, German and French) with no personal data.

Authored for this project as templates. Each text contains dates, order, invoice and reference numbers,
technical prose, product names and fictional company names, the kinds of text that a privacy gateway must
forward unchanged. Generated with a fixed seed. Every value is invented, and no names of people are used.
Usage: python eval/external/negatives.py <output-jsonl>
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

SEED = 20270202
COMPANIES = ["Northwind Logistics GmbH", "Lumen Analytics SAS", "Brightpath Labs Ltd", "Atlas Cloud Services",
             "Helix Fabrik AG", "Verdant Systems SARL", "Quorum Data Works", "Meridian Freight Co"]
PRODUCTS = ["the Ledger Sync module", "build pipeline v3", "the reporting dashboard", "the telemetry collector",
            "the invoice export job", "the batch scheduler", "the search index", "the CSV importer"]
TEMPLATES = {
    "en": [
        "Order {order} from {company} shipped on {date}. Reference {ref}.",
        "Invoice {inv} is dated {date} and covers {product}.",
        "Please review {product} before the release on {date}; ticket {ticket}.",
        "The meeting was moved to {time} on {date} in room {room}.",
        "Build {build} of {product} failed on {date} with exit code {code}.",
        "{company} reported {count} incidents in the quarter ending {date}.",
        "Use the flag --retries {count} when running {product} with batch {ref}.",
        "The release date for {product} is {date}; the freeze starts on {date2}.",
    ],
    "de": [
        "Bestellung {order} von {company} wurde am {date} versandt. Referenz {ref}.",
        "Rechnung {inv} vom {date} betrifft {product}.",
        "Bitte prüfen Sie {product} vor dem Release am {date}; Ticket {ticket}.",
        "Die Sitzung wurde auf {time} am {date} im Raum {room} verschoben.",
        "Build {build} von {product} ist am {date} mit Exitcode {code} fehlgeschlagen.",
        "{company} meldete im Quartal bis {date} {count} Vorfälle.",
        "Verwenden Sie das Flag --retries {count} für {product} mit Charge {ref}.",
        "Der Release-Termin für {product} ist der {date}; der Code-Freeze beginnt am {date2}.",
    ],
    "fr": [
        "La commande {order} de {company} a été expédiée le {date}. Référence {ref}.",
        "La facture {inv} datée du {date} concerne {product}.",
        "Merci de vérifier {product} avant la mise en production du {date} ; ticket {ticket}.",
        "La réunion a été décalée à {time} le {date} en salle {room}.",
        "Le build {build} de {product} a échoué le {date} avec le code {code}.",
        "{company} a signalé {count} incidents au trimestre clos le {date}.",
        "Utilisez l'option --retries {count} avec {product} et le lot {ref}.",
        "La date de livraison de {product} est le {date} ; le gel démarre le {date2}.",
    ],
}


def render(template: str, rng: random.Random) -> str:
    day = rng.randint(1, 28)
    month = rng.randint(1, 12)
    year = rng.choice([2024, 2025, 2026])
    values = {
        "order": f"SO-{rng.randint(10000, 99999)}",
        "inv": f"INV-{year}{month:02d}-{rng.randint(100, 999)}",
        "ref": f"REF-{rng.randint(1000, 9999)}-{rng.choice('ABCDEFGH')}",
        "ticket": f"OPS-{rng.randint(100, 999)}",
        "build": f"{rng.randint(100, 900)}",
        "code": str(rng.randint(1, 255)),
        "count": str(rng.randint(2, 40)),
        "room": f"{rng.choice('ABCDE')}{rng.randint(1, 40)}",
        "time": f"{rng.randint(8, 17)}:{rng.choice(['00', '15', '30', '45'])}",
        "date": f"{day}.{month:02d}.{year}",
        "date2": f"{day + 1 if day < 28 else day}.{month:02d}.{year}",
        "company": rng.choice(COMPANIES),
        "product": rng.choice(PRODUCTS),
    }
    return template.format(**values)


def build(path: Path) -> dict:
    rng = random.Random(SEED)
    docs = []
    for language, templates in TEMPLATES.items():
        for index in range(40):
            template = templates[index % len(templates)]
            docs.append({"uid": f"neg-{language}-{index:03d}", "language": language,
                         "text": render(template, rng), "labels": []})
    path.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in docs) + "\n", encoding="utf-8")
    return {"file": path.name, "documents": len(docs), "seed": SEED,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


if __name__ == "__main__":
    print(json.dumps(build(Path(sys.argv[1]))))
