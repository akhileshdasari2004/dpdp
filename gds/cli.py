"""The `gdpr-shield` command. Everything runs locally and in process: no server, no provider, no network.

Exit codes: 0 success or gate passed, 1 gate failed (or `--fail-on` matched), 2 wrong usage or invalid input,
3 the evaluation could not be carried out. A gate that cannot be evaluated never exits 0.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from gds.config import REPO_ROOT
from gds.evalkit import fixture
from gds.policy import SUPPORTED_ENTITY_TYPES, Policy, UnknownEntityType, decide, parse_policy_yaml

EXIT_OK, EXIT_GATE_FAILED, EXIT_USAGE, EXIT_UNAVAILABLE = 0, 1, 2, 3
PROFILE_FILES = {"standard": "policy/policy.yaml", "strict": "policy/policy-strict.yaml"}


class UsageError(Exception):
    pass


def _load_policy(spec: str) -> tuple[Policy, str, str]:
    """`standard`, `strict`, or the path of a YAML policy file."""
    path = REPO_ROOT / PROFILE_FILES[spec] if spec in PROFILE_FILES else Path(spec)
    try:
        policy, sha = parse_policy_yaml(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise UsageError(f"cannot read policy file: {spec}") from exc
    except UnknownEntityType as exc:
        supported = ", ".join(sorted(SUPPORTED_ENTITY_TYPES))
        raise UsageError(f"invalid policy {spec} (UnknownEntityType); supported types: {supported}") from exc
    except Exception as exc:  # the YAML or schema error text can quote the file
        raise UsageError(f"invalid policy {spec} ({type(exc).__name__})") from exc
    return policy, sha, spec


def _engine_for(spec: str):
    from gds.evalkit.engines import GdsEngine

    policy, sha, name = _load_policy(spec)
    label = f"GDPR Shield {name}" if name in PROFILE_FILES else f"GDPR Shield with {Path(name).name}"
    engine_id = f"gds-{name}" if name in PROFILE_FILES else "gds-policy"
    return GdsEngine(engine_id, label, policy, sha)


def _write(path: str | None, text: str) -> None:
    if path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _dump(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# text commands ------------------------------------------------------------------------------------------------
def _read_text(args: argparse.Namespace) -> str:
    if args.text is not None and args.file:
        raise UsageError("give --text or --file, not both")
    if args.text is not None:
        text = args.text
    elif args.file:
        try:
            text = Path(args.file).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise UsageError(f"cannot read {args.file} as UTF-8 text") from exc
    else:
        text = sys.stdin.read()
    if not text:
        raise UsageError("no input text")
    return text


def _cmd_text(args: argparse.Namespace) -> int:
    from gds.detection import Detector, detect_language
    from gds.privacy_api import redact

    text = _read_text(args)
    policy, sha, _ = _load_policy(args.policy)
    language = detect_language(text, None if args.language == "auto" else args.language)
    detections = Detector().analyze(
        text, language, min_score=policy.min_score, allow_list=policy.normalised_allow_list(),
        strict_credentials=policy.strict_credentials, uncertain=policy.uncertain_detections,
        thresholds=policy.entity_min_scores,
    )
    decision = decide(detections, policy)
    outcome = "block" if decision.action_counts["block"] else "mask" if decision.action_counts["mask"] else "allow"
    if args.command == "redact" and not args.json:
        sys.stdout.write(redact(text, decision, args.style))
        if not text.endswith("\n"):
            sys.stdout.write("\n")
    else:
        body: dict[str, Any] = {
            "language": language, "policy_sha256": sha, "decision": outcome,
            "entity_counts": decision.entity_counts,
            "entities": [{"type": d.entity_type, "start": d.start, "end": d.end, "score": round(d.score, 3),
                          "action": action} for d, action in decision.actions],
        }
        if args.command == "redact":
            body["redacted_text"] = redact(text, decision, args.style)
        sys.stdout.write(_dump(body))
    matched = {"never": False, "block": outcome == "block", "mask": outcome != "allow"}[args.fail_on]
    return EXIT_GATE_FAILED if matched else EXIT_OK


# evaluation commands ------------------------------------------------------------------------------------------
def _cmd_compare(args: argparse.Namespace) -> int:
    from gds.evalkit.engines import BUILTIN_ENGINES
    from gds.evalkit.runner import render_markdown, run_comparison

    specs = args.engine or ["gds-standard", "gds-strict", "presidio-configured", "presidio-plain"]
    for spec in specs:
        if spec not in BUILTIN_ENGINES and ":" not in spec:
            raise UsageError(f"unknown engine {spec}; built in: {', '.join(BUILTIN_ENGINES)}")
    report = run_comparison(specs, args.dataset)
    _write(args.out, _dump(report))
    _write(args.markdown, render_markdown(report))
    sys.stdout.write(render_markdown(report) if not args.out else f"report written to {args.out}\n")
    missing = [e for e in report["engines"] if e["status"] != "ok"]
    for engine in missing:
        sys.stderr.write(f"not run: {engine['id']}: {engine['reason']}\n")
    return EXIT_UNAVAILABLE if missing else EXIT_OK


def _cmd_evaluate(args: argparse.Namespace) -> int:
    from gds.evalkit.runner import render_markdown, run_comparison

    report = run_comparison([], args.dataset, engines=[_engine_for(args.policy)])
    _write(args.out, _dump(report))
    _write(args.markdown, render_markdown(report))
    sys.stdout.write(render_markdown(report) if not args.out else f"report written to {args.out}\n")
    return EXIT_OK


def _cmd_check(args: argparse.Namespace) -> int:
    from gds.evalkit.gate import GateError, evaluate_gate, parse_criteria, render_gate
    from gds.evalkit.runner import run_comparison

    criteria_path = Path(args.criteria)
    try:
        criteria = parse_criteria(criteria_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise UsageError(f"cannot read criteria file: {args.criteria}") from exc
    except GateError as exc:
        raise UsageError(str(exc)) from exc
    engine = _engine_for(args.policy)
    dataset = criteria.dataset if criteria.dataset == fixture.NAME else criteria_path.parent / criteria.dataset
    try:
        report = run_comparison([], args.dataset or dataset, engines=[engine])
        result = evaluate_gate(criteria, report, criteria_path.parent)
    except (GateError, OSError, ValueError) as exc:
        result = {"status": "error", "reason": str(exc) if isinstance(exc, GateError) else type(exc).__name__}
        _write(args.report, _dump(result))
        sys.stderr.write(f"Privacy gate: ERROR, not evaluated: {result['reason']}\n")
        return EXIT_UNAVAILABLE
    _write(args.report, _dump(result))
    sys.stdout.write(render_gate(result) + "\n")
    return EXIT_OK if result["status"] == "pass" else EXIT_GATE_FAILED


def _cmd_policy_validate(args: argparse.Namespace) -> int:
    failed = False
    for name in args.files:
        try:
            policy, sha, _ = _load_policy(name)
        except UsageError as exc:
            sys.stderr.write(f"{exc}\n")
            failed = True
            continue
        sys.stdout.write(f"valid: {name} mode={policy.mode} default_action={policy.default_action} sha256={sha}\n")
    return EXIT_USAGE if failed else EXIT_OK


def _cmd_openapi(args: argparse.Namespace) -> int:
    from gds.openapi import build_spec

    text = _dump(build_spec())
    _write(args.out, text)
    if not args.out:
        sys.stdout.write(text)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gdpr-shield", description="Local privacy detection, redaction and quality gates.")
    commands = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (("detect", "list detected spans"), ("redact", "print the text with values replaced")):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("--text")
        sub.add_argument("--file")
        sub.add_argument("--language", choices=["auto", "en", "de", "fr"], default="auto")
        sub.add_argument("--policy", default="strict", help="standard, strict or a YAML file (default: strict)")
        sub.add_argument("--style", choices=["numbered", "label"], default="numbered")
        sub.add_argument("--json", action="store_true", help="redact only: print JSON instead of the text")
        sub.add_argument("--fail-on", choices=["never", "mask", "block"], default="never",
                         help="exit 1 when the decision is at least this strict")
        sub.set_defaults(run=_cmd_text)

    sub = commands.add_parser("check", help="run the privacy quality gate")
    sub.add_argument("--criteria", required=True, help="YAML acceptance criteria")
    sub.add_argument("--policy", default="strict")
    sub.add_argument("--dataset", help="override the dataset named in the criteria")
    sub.add_argument("--report", help="write the machine-readable result here")
    sub.set_defaults(run=_cmd_check)

    sub = commands.add_parser("evaluate", help="measure one policy")
    sub.add_argument("--policy", default="strict")
    sub.add_argument("--dataset", default=fixture.NAME)
    sub.add_argument("--out", help="JSON report; also usable as a gate baseline")
    sub.add_argument("--markdown")
    sub.set_defaults(run=_cmd_evaluate)

    sub = commands.add_parser("compare", help="measure several engines on the same data")
    sub.add_argument("--engine", action="append", help="repeatable; a built-in id or module.path:ClassName")
    sub.add_argument("--dataset", default=fixture.NAME)
    sub.add_argument("--out")
    sub.add_argument("--markdown")
    sub.set_defaults(run=_cmd_compare)

    policy = commands.add_parser("policy", help="work with policy files")
    actions = policy.add_subparsers(dest="action", required=True)
    sub = actions.add_parser("validate", help="check policy files")
    sub.add_argument("files", nargs="+")
    sub.set_defaults(run=_cmd_policy_validate)

    sub = commands.add_parser("openapi", help="print the OpenAPI description of the public API")
    sub.add_argument("--out")
    sub.set_defaults(run=_cmd_openapi)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except UsageError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return EXIT_USAGE
    except (OSError, ValueError) as exc:  # type only: the message can quote input
        sys.stderr.write(f"error: could not complete ({type(exc).__name__})\n")
        return EXIT_UNAVAILABLE


if __name__ == "__main__":
    raise SystemExit(main())
