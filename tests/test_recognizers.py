import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _checksum_helpers import _de_tax, _nir, _siren, _siret, _card  # noqa: E402
from gds.recognizers import (  # noqa: E402
    de_tax_id_valid,
    fr_nir_valid,
    fr_siren_valid,
    fr_siret_valid,
    luhn_valid,
)
import random  # noqa: E402


def test_luhn_known_vectors():
    assert luhn_valid("4111111111111111")
    assert not luhn_valid("4111111111111112")


@pytest.mark.parametrize("seed", range(25))
def test_generated_identifiers_validate(seed):
    rng = random.Random(seed)
    assert de_tax_id_valid(_de_tax(rng))
    assert fr_nir_valid(_nir(rng))
    assert fr_siren_valid(_siren(rng))
    assert fr_siret_valid(_siret(rng))
    assert luhn_valid(_card(rng).replace(" ", ""))


def test_altered_check_digit_is_rejected():
    rng = random.Random(1)
    nir = _nir(rng).replace(" ", "")
    wrong = nir[:-1] + str((int(nir[-1]) + 1) % 10)
    assert not fr_nir_valid(wrong)
    tax = _de_tax(rng).replace(" ", "")
    assert not de_tax_id_valid(tax[:-1] + str((int(tax[-1]) + 1) % 10))


def test_tax_id_rejects_leading_zero_and_wrong_length():
    assert not de_tax_id_valid("01234567890")
    assert not de_tax_id_valid("1234567890")


def test_corsica_nir_uses_2a_replacement():
    # Build a valid Corsican NIR: body with 2A department, key computed the same way the validator does.
    body = "1" + "85" + "05" + "2A" + "006" + "084"
    numeric = body.replace("2A", "19")
    key = 97 - (int(numeric) % 97)
    value = f"{body}{key:02d}"
    assert fr_nir_valid(value)
