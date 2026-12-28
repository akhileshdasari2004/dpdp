"""Checksum-valid identifier helpers for tests (public check-digit rules only).

Copied verbatim from the dataset generator's helper functions. Values are produced at test time and are not stored.
No dataset is generated or published by this module.
"""

from __future__ import annotations

import random

from gds.recognizers import de_tax_id_valid, fr_nir_valid, luhn_valid  # noqa: F401


def _with_check(prefix: str, validator) -> str:  # noqa: ANN001
    for digit in "0123456789":
        candidate = prefix + digit
        if validator(candidate):
            return candidate
    raise RuntimeError("no check digit found")


def _de_tax(rng: random.Random) -> str:
    prefix = str(rng.randint(1, 9)) + "".join(rng.choice("0123456789") for _ in range(9))
    value = _with_check(prefix, de_tax_id_valid)
    return f"{value[:2]} {value[2:5]} {value[5:8]} {value[8:11]}"


def _nir(rng: random.Random) -> str:
    sex = rng.choice("12")
    year = f"{rng.randint(50, 99)}"
    month = f"{rng.randint(1, 12):02d}"
    dept = f"{rng.randint(1, 95):02d}"
    commune = f"{rng.randint(1, 999):03d}"
    order = f"{rng.randint(1, 999):03d}"
    body = sex + year + month + dept + commune + order
    numeric = body.replace("2A", "19").replace("2B", "18")
    key = 97 - (int(numeric) % 97)
    value = f"{body}{key:02d}"
    assert fr_nir_valid(value)
    return f"{value[0]} {value[1:3]} {value[3:5]} {value[5:7]} {value[7:10]} {value[10:13]} {value[13:]}"


def _siret(rng: random.Random) -> str:
    siren_prefix = "".join(rng.choice("0123456789") for _ in range(8))
    siren = _with_check(siren_prefix, luhn_valid)
    nic_prefix = siren + "".join(rng.choice("0123456789") for _ in range(4))
    siret = _with_check(nic_prefix, luhn_valid)
    return f"{siret[:3]} {siret[3:6]} {siret[6:9]} {siret[9:14]}"


def _siren(rng: random.Random) -> str:
    prefix = "".join(rng.choice("0123456789") for _ in range(8))
    siren = _with_check(prefix, luhn_valid)
    return f"{siren[:3]} {siren[3:6]} {siren[6:]}"


def _card(rng: random.Random) -> str:
    head = rng.choice(["4", "51", "52", "53", "54", "55"])  # Visa and Mastercard ranges
    prefix = head + "".join(rng.choice("0123456789") for _ in range(15 - len(head)))
    value = _with_check(prefix, luhn_valid)
    return " ".join(value[i : i + 4] for i in range(0, 16, 4))
