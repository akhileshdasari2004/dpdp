"""Acquire a fixed, capped, deterministic sample of ai4privacy/pii-masking-openpii-1m (validation split).

Why this design:
- The file is 920 MB and is sorted by language in large blocks, so a random sample would need the whole file.
- The download is capped: fixed byte windows of WINDOW_BYTES at fixed offsets, pinned to one dataset commit.
- Windows for the development split and the untouched evaluation split never overlap.
- Partial lines at window edges are dropped. Rows are filtered to en, de and fr (the languages this project supports).
- Sampling inside the windows uses a fixed seed. Hashes of every output file and the selected row IDs are recorded.

The licence stated on the dataset card is CC-BY-4.0, attribution "Ai4Privacy / Ai Suisse SA". The Hugging Face
metadata tag reads "other". The card is the source used for the licence decision. Raw text is NOT committed.
Run: python eval/external/openpii_acquire.py <output-dir>            (development and first evaluation sample)
     python eval/external/openpii_acquire.py <output-dir> --final    (the final untouched sample, version 2)
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import urllib.request
from collections import Counter
from pathlib import Path

REVISION = "ecfdc547f4a0955600cfe6ab98ba2a162207fcc0"
URL = f"https://huggingface.co/datasets/ai4privacy/pii-masking-openpii-1m/resolve/{REVISION}/data/validation.jsonl"
WINDOW_BYTES = 4 * 1024 * 1024
SEED = 20270101
PER_LANGUAGE = 200
LANGUAGES = ("en", "de", "fr")
# Byte offsets are fixed. Evaluation and development windows must not overlap.
EVAL_OFFSETS = {"de": 100_000_000, "en": 300_000_000, "fr": 500_000_000}
# Chosen by probing: the blocks for these languages are at these offsets (the file is sorted by language).
DEV_OFFSETS = {"de": 120_000_000, "en": 260_000_000, "fr": 470_000_000}


def fetch_window(offset: int) -> bytes:
    request = urllib.request.Request(URL, headers={"Range": f"bytes={offset}-{offset + WINDOW_BYTES - 1}"})
    with urllib.request.urlopen(request, timeout=180) as response:
        return response.read()


def parse_rows(blob: bytes, first_window: bool) -> list[dict]:
    lines = blob.split(b"\n")
    if not first_window:
        lines = lines[1:]  # the first line may be cut in the middle
    lines = lines[:-1]  # the last line is always cut
    rows = []
    for raw in lines:
        if not raw.strip():
            continue
        try:
            rows.append(json.loads(raw))
        except json.JSONDecodeError:
            continue  # counted in the manifest as dropped
    return rows


def sample(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    if len(rows) <= n:
        return rows
    return rng.sample(rows, n)


def build(split_offsets: dict[str, int], rng: random.Random) -> tuple[list[dict], dict]:
    selected, stats = [], {}
    for language, offset in split_offsets.items():
        blob = fetch_window(offset)
        rows = parse_rows(blob, first_window=(offset == 0))
        in_language = [r for r in rows if r.get("language") == language]
        negatives = [r for r in in_language if not r.get("privacy_mask")]
        picked = sample(in_language, PER_LANGUAGE, rng)
        selected.extend(picked)
        stats[language] = {
            "offset": offset,
            "bytes_downloaded": len(blob),
            "rows_parsed": len(rows),
            "rows_in_language": len(in_language),
            "rows_without_mask_in_window": len(negatives),
            "rows_selected": len(picked),
            "language_counts_in_window": dict(Counter(r.get("language") for r in rows).most_common(5)),
        }
    return selected, stats


def to_eval_doc(row: dict) -> dict:
    return {
        "uid": row.get("uid"),
        "language": row["language"],
        "text": row["source_text"],
        "labels": [
            {"label": m["label"], "start": m["start"], "end": m["end"], "value": m["value"]}
            for m in row.get("privacy_mask", [])
        ],
    }


# Final untouched sample (version 2). Chosen by probing (language counts per window, see the manifest). Its
# windows do not overlap the development or the earlier evaluation windows. Used once, after the configuration
# was frozen on the development split.
FINAL_SEED = 20280101
FINAL_OFFSETS = {"de": 130_000_000, "en": 285_000_000, "fr": 480_000_000}


def acquire_final(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(f"{FINAL_SEED}-final")
    rows, stats = build(FINAL_OFFSETS, rng)
    docs = [to_eval_doc(r) for r in rows]
    path = out_dir / "openpii_final.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for doc in sorted(docs, key=lambda d: (d["language"], str(d["uid"]))):
            handle.write(json.dumps(doc, ensure_ascii=False) + "\n")
    final_uids = {str(d["uid"]) for d in docs}
    earlier = {}
    for name in ("openpii_dev.jsonl", "openpii_eval.jsonl"):
        earlier_path = out_dir / name
        if earlier_path.exists():
            earlier[name] = {str(json.loads(line)["uid"]) for line in earlier_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    overlaps = {name: len(final_uids & uids) for name, uids in earlier.items()}
    manifest = {
        "source": "ai4privacy/pii-masking-openpii-1m",
        "revision": REVISION,
        "licence_on_card": "CC-BY-4.0",
        "attribution": "Ai4Privacy / Ai Suisse SA",
        "seed": FINAL_SEED,
        "window_bytes": WINDOW_BYTES,
        "per_language": PER_LANGUAGE,
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "documents": len(docs),
        "windows": stats,
        "overlap_with_earlier_files": overlaps,
    }
    (out_dir / "acquisition_manifest_final.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("final", len(docs), manifest["sha256"][:16], "overlaps", overlaps)


# Holdout v4 (frozen-configuration v4). Its own seed and byte windows, chosen so that no window overlaps the
# development, evaluation or earlier final windows. Generated once, after the configuration was frozen
# (docs/frozen-configuration-v4.md). Its document overlap with every earlier file must be zero.
HOLDOUT_V4_SEED = 20290101
HOLDOUT_V4_OFFSETS = {"de": 150_000_000, "en": 275_000_000, "fr": 490_000_000}


def acquire_holdout_v4(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(f"{HOLDOUT_V4_SEED}-holdout-v4")
    rows, stats = build(HOLDOUT_V4_OFFSETS, rng)
    docs = [to_eval_doc(r) for r in rows]
    path = out_dir / "openpii_holdout_v4.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for doc in sorted(docs, key=lambda d: (d["language"], str(d["uid"]))):
            handle.write(json.dumps(doc, ensure_ascii=False) + "\n")
    holdout_uids = {str(d["uid"]) for d in docs}
    earlier = {}
    for name in ("openpii_dev.jsonl", "openpii_eval.jsonl", "openpii_final.jsonl"):
        earlier_path = out_dir / name
        if earlier_path.exists():
            earlier[name] = {str(json.loads(line)["uid"]) for line in earlier_path.read_text(encoding="utf-8").splitlines() if line.strip()}
    overlaps = {name: len(holdout_uids & uids) for name, uids in earlier.items()}
    manifest = {
        "source": "ai4privacy/pii-masking-openpii-1m",
        "revision": REVISION,
        "licence_on_card": "CC-BY-4.0",
        "attribution": "Ai4Privacy / Ai Suisse SA",
        "seed": HOLDOUT_V4_SEED,
        "offsets": HOLDOUT_V4_OFFSETS,
        "window_bytes": WINDOW_BYTES,
        "per_language": PER_LANGUAGE,
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "documents": len(docs),
        "windows": stats,
        "overlap_with_earlier_files": overlaps,
    }
    (out_dir / "acquisition_manifest_holdout_v4.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("holdout v4", len(docs), manifest["sha256"][:16], "overlaps", overlaps)


# Holdout v5 (protocol: docs/holdout-v5-protocol.md). Offsets were chosen by a language-field-only probe; no labels were
# read. The overlap check covers every earlier sample, including holdout v4.
HOLDOUT_V5_SEED = 20300101
HOLDOUT_V5_OFFSETS = {"de": 158_000_000, "en": 309_000_000, "fr": 507_000_000}


def acquire_holdout_v5(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(f"{HOLDOUT_V5_SEED}-holdout-v5")
    rows, stats = build(HOLDOUT_V5_OFFSETS, rng)
    for language, window in stats.items():
        if window["rows_selected"] < PER_LANGUAGE:
            raise SystemExit(f"{language}: only {window['rows_selected']} rows; the offset is in the wrong block")
    docs = [to_eval_doc(r) for r in rows]
    path = out_dir / "openpii_holdout_v5.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for doc in sorted(docs, key=lambda d: (d["language"], str(d["uid"]))):
            handle.write(json.dumps(doc, ensure_ascii=False) + "\n")
    holdout_uids = {str(d["uid"]) for d in docs}
    overlaps = {}
    for name in ("openpii_dev.jsonl", "openpii_eval.jsonl", "openpii_final.jsonl", "openpii_holdout_v4.jsonl"):
        earlier_path = out_dir / name
        if earlier_path.exists():
            uids = {str(json.loads(line)["uid"]) for line in earlier_path.read_text(encoding="utf-8").splitlines() if line.strip()}
            overlaps[name] = len(holdout_uids & uids)
    manifest = {
        "source": "ai4privacy/pii-masking-openpii-1m",
        "revision": REVISION,
        "licence_on_card": "CC-BY-4.0",
        "attribution": "Ai4Privacy / Ai Suisse SA",
        "seed": HOLDOUT_V5_SEED,
        "offsets": HOLDOUT_V5_OFFSETS,
        "window_bytes": WINDOW_BYTES,
        "per_language": PER_LANGUAGE,
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "documents": len(docs),
        "windows": stats,
        "overlap_with_earlier_files": overlaps,
    }
    (out_dir / "acquisition_manifest_holdout_v5.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("holdout v5", len(docs), manifest["sha256"][:16], "overlaps", overlaps)


# Holdout v6 (protocol: docs/holdout-v6-protocol.md, written before this sample was generated). Offsets were chosen by
# a language-field probe every 20 MB; no labels were read. Two checks run before anything is written: no byte window
# may overlap any earlier window (including the discarded v4 attempt), and no document id may appear in any earlier file.
HOLDOUT_V6_SEED = 20310101
HOLDOUT_V6_OFFSETS = {"de": 140_000_000, "en": 240_000_000, "fr": 445_000_000}
DISCARDED_V4_NAME = "discarded_openpii_holdout_v4_offsets_335M_525M.jsonl"
EARLIER_WINDOWS = {
    "dev": {"de": 120_000_000, "en": 260_000_000, "fr": 470_000_000},
    "eval": {"de": 100_000_000, "en": 300_000_000, "fr": 500_000_000},
    "final": {"de": 130_000_000, "en": 285_000_000, "fr": 480_000_000},
    "holdout_v4": {"de": 150_000_000, "en": 275_000_000, "fr": 490_000_000},
    "holdout_v5": {"de": 158_000_000, "en": 309_000_000, "fr": 507_000_000},
    "discarded_v4": {"de": 150_000_000, "en": 335_000_000, "fr": 525_000_000},
}


def acquire_holdout_v6(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, offsets in EARLIER_WINDOWS.items():
        for language, start in HOLDOUT_V6_OFFSETS.items():
            for other in offsets.values():
                if abs(start - other) < WINDOW_BYTES:
                    raise SystemExit(f"{language} window at {start} overlaps the {name} window at {other}")
    rng = random.Random(f"{HOLDOUT_V6_SEED}-holdout-v6")
    rows, stats = build(HOLDOUT_V6_OFFSETS, rng)
    for language, window in stats.items():
        if window["rows_selected"] < PER_LANGUAGE:
            raise SystemExit(f"{language}: only {window['rows_selected']} rows; the offset is in the wrong block")
    docs = [to_eval_doc(r) for r in rows]
    holdout_uids = {str(d["uid"]) for d in docs}
    overlaps = {}
    for name in ("openpii_dev.jsonl", "openpii_eval.jsonl", "openpii_final.jsonl", "openpii_holdout_v4.jsonl", "openpii_holdout_v5.jsonl", DISCARDED_V4_NAME):
        earlier_path = out_dir / name
        if not earlier_path.exists():
            raise SystemExit(f"cannot check overlap: {name} is missing from {out_dir}")
        uids = {str(json.loads(line)["uid"]) for line in earlier_path.read_text(encoding="utf-8").splitlines() if line.strip()}
        overlaps[name] = len(holdout_uids & uids)
    if any(overlaps.values()):
        raise SystemExit(f"document overlap with earlier files: {overlaps}; nothing written")
    path = out_dir / "openpii_holdout_v6.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for doc in sorted(docs, key=lambda d: (d["language"], str(d["uid"]))):
            handle.write(json.dumps(doc, ensure_ascii=False) + "\n")
    manifest = {
        "source": "ai4privacy/pii-masking-openpii-1m",
        "revision": REVISION,
        "licence_on_card": "CC-BY-4.0",
        "attribution": "Ai4Privacy / Ai Suisse SA",
        "seed": HOLDOUT_V6_SEED,
        "offsets": HOLDOUT_V6_OFFSETS,
        "earlier_windows_checked": EARLIER_WINDOWS,
        "window_bytes": WINDOW_BYTES,
        "per_language": PER_LANGUAGE,
        "file": path.name,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "documents": len(docs),
        "windows": stats,
        "overlap_with_earlier_files": overlaps,
    }
    (out_dir / "acquisition_manifest_holdout_v6.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("holdout v6", len(docs), manifest["sha256"][:16], "overlaps", overlaps)


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict = {
        "source": "ai4privacy/pii-masking-openpii-1m",
        "revision": REVISION,
        "url": URL,
        "licence_on_card": "CC-BY-4.0",
        "licence_tag_on_hub": "other (metadata mismatch with card; card used)",
        "attribution": "Ai4Privacy / Ai Suisse SA",
        "window_bytes": WINDOW_BYTES,
        "seed": SEED,
        "per_language": PER_LANGUAGE,
        "files": {},
    }
    for split, offsets in (("eval", EVAL_OFFSETS), ("dev", DEV_OFFSETS)):
        rng = random.Random(f"{SEED}-{split}")
        rows, stats = build(offsets, rng)
        docs = [to_eval_doc(r) for r in rows]
        path = out_dir / f"openpii_{split}.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for doc in sorted(docs, key=lambda d: (d["language"], str(d["uid"]))):
                handle.write(json.dumps(doc, ensure_ascii=False) + "\n")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest["files"][split] = {
            "file": path.name,
            "sha256": digest,
            "documents": len(docs),
            "uids": sorted(str(d["uid"]) for d in docs),
            "windows": stats,
        }
        print(split, len(docs), digest[:16])
    # Development and evaluation must not share a row.
    dev_uids = set(manifest["files"]["dev"]["uids"])
    eval_uids = set(manifest["files"]["eval"]["uids"])
    manifest["overlap_dev_eval"] = len(dev_uids & eval_uids)
    manifest["files"]["dev"].pop("uids")
    manifest["files"]["eval"].pop("uids")
    (out_dir / "acquisition_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("overlap", manifest["overlap_dev_eval"])


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[2] == "--final":
        acquire_final(Path(sys.argv[1]))
    elif len(sys.argv) > 2 and sys.argv[2] == "--holdout-v4":
        acquire_holdout_v4(Path(sys.argv[1]))
    elif len(sys.argv) > 2 and sys.argv[2] == "--holdout-v5":
        acquire_holdout_v5(Path(sys.argv[1]))
    elif len(sys.argv) > 2 and sys.argv[2] == "--holdout-v6":
        acquire_holdout_v6(Path(sys.argv[1]))
    else:
        main(Path(sys.argv[1]))
