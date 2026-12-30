"""The benchmark manifest must describe the code, the policy files and the profiles that are in this tree.

Project rule: any change under gds/ breaks reproduction until a new manifest revision is written, and stored results are
never overwritten. These tests make that explicit. If one fails after an edit, write a new revision (keep the old file),
and do not edit the recorded hashes by hand.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from gds.config import PROFILES, REPO_ROOT, Settings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
import reproduce  # noqa: E402  (eval/reproduce.py: code_hash and the profile table)

MANIFEST = json.loads((ROOT / "eval" / "benchmark_manifest.json").read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_code_hash_matches_the_manifest():
    assert reproduce.code_hash() == MANIFEST["code_sha256"]


def test_detection_core_hash_matches_the_manifest():
    h = hashlib.sha256()
    for rel in MANIFEST["detection_core_files"]:
        h.update(rel.encode("utf-8"))
        h.update((ROOT / rel).read_bytes())
    assert h.hexdigest() == MANIFEST["detection_core_sha256"]


def test_standard_and_strict_policy_hashes_match_the_manifest():
    assert _sha(ROOT / "policy" / "policy.yaml") == MANIFEST["policy_sha256"]
    assert _sha(ROOT / "policy" / "policy-strict.yaml") == MANIFEST["strict_policy_sha256"]


def test_reproduce_profile_table_matches_the_manifest():
    for name, (policy_rel, key) in reproduce.PROFILES.items():
        assert _sha(ROOT / policy_rel) == MANIFEST[key], name


def test_default_profile_is_strict_in_code_and_manifest():
    assert MANIFEST["default_profile"] == "strict"
    assert Settings.from_env({"GDS_CLIENT_API_KEY": "c" * 32, "GDS_ADMIN_API_KEY": "a" * 32}).profile == "strict"


def test_configured_profiles_use_the_policy_files_the_manifest_names():
    env = {"GDS_CLIENT_API_KEY": "c" * 32, "GDS_ADMIN_API_KEY": "a" * 32}
    for profile in ("strict", "standard"):
        settings = Settings.from_env({**env, "GDS_PROFILE": profile})
        recorded = MANIFEST["profiles"][profile]["policy_file"]
        assert settings.policy_path == REPO_ROOT / recorded, profile
    assert set(PROFILES) == set(MANIFEST["profiles"]) == {"strict", "standard", "ml"}
