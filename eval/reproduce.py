"""Reproduce a benchmark run from eval/benchmark_manifest.json.

Checks the SHA-256 of the dataset, the policy and the detector source before running, so a result can be
tied to exact inputs. Writes a JSON record. Does not modify the detector, the policy or any stored result.

Usage (from the repository root):
  .venv/bin/python eval/reproduce.py --benchmark synthetic_v1 --out docs/results/<name>.json
  .venv/bin/python eval/reproduce.py --benchmark synthetic_v1 --allow-list empty --out <file>

--allow-list empty runs with an empty allow list. It reproduces the historical 0.912 figure and is
NOT the configuration the gateway enforces. Use the default (policy) for enforced-policy figures.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gds.detection import Detector  # noqa: E402
from gds.evaluation import run_evaluation  # noqa: E402
from gds.policy import parse_policy_yaml  # noqa: E402

MANIFEST = ROOT / "eval" / "benchmark_manifest.json"
PACKAGES = [
    "presidio-analyzer", "presidio-anonymizer", "spacy", "en_core_web_md", "de_core_news_md",
    "fr_core_news_md", "fastapi", "pydantic", "starlette", "uvicorn", "pyyaml", "httpx",
    "phonenumbers", "numpy", "pytest",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def code_hash() -> str:
    """Hash of every detector and gateway source file in gds/ (static assets excluded)."""
    h = hashlib.sha256()
    for path in sorted((ROOT / "gds").glob("*.py")):
        h.update(path.name.encode("utf-8"))
        h.update(path.read_bytes())
    return h.hexdigest()


def package_versions() -> dict[str, str]:
    out = {}
    for name in PACKAGES:
        try:
            out[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            out[name] = "not installed"
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", required=True)
    parser.add_argument("--allow-list", choices=["policy", "empty"], default="policy")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    bench = manifest["benchmarks"][args.benchmark]
    dataset = ROOT / bench["dataset"]
    dataset_manifest = ROOT / bench["dataset_manifest"]
    policy_path = ROOT / "policy" / "policy.yaml"

    # Verify inputs before running.
    checks = {
        "dataset_sha256": (sha256_file(dataset), bench["dataset_sha256"]),
        "policy_sha256": (sha256_file(policy_path), manifest["policy_sha256"]),
        "code_sha256": (code_hash(), manifest["code_sha256"]),
    }
    mismatches = {k: {"actual": a, "expected": e} for k, (a, e) in checks.items() if a != e}
    if mismatches:
        print(json.dumps({"error": "input_hash_mismatch", "details": mismatches}, indent=2))
        return 2

    policy, policy_sha = parse_policy_yaml(policy_path.read_text(encoding="utf-8"))
    allow = policy.normalised_allow_list() if args.allow_list == "policy" else frozenset()
    detector = Detector()
    run = run_evaluation(
        detector, dataset, dataset_manifest, policy.min_score, allow, policy.entity_min_scores,
    )
    record = {
        "benchmark": args.benchmark,
        "recorded_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset_file": bench["dataset"],
        "dataset_sha256": bench["dataset_sha256"],
        "policy_file": "policy/policy.yaml",
        "policy_sha256": policy_sha,
        "allow_list": args.allow_list,
        "allow_list_size": len(allow),
        "min_score": policy.min_score,
        "entity_min_scores": policy.entity_min_scores,
        "code_sha256": code_hash(),
        "python": sys.version.split()[0],
        "packages": package_versions(),
        "command": " ".join(sys.argv),
        "metrics": run["metrics"],
        "environment": run.get("environment", {}),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    m = run["metrics"]["exact"]["micro"]
    print(f"{args.benchmark} allow={args.allow_list}: P={m['precision']:.4f} R={m['recall']:.4f} "
          f"F1={m['f1']:.4f} (gold={m['gold']}, predicted={m['predicted']}) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
