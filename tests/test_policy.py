import pytest

from gds.detection import Detection
from gds.policy import Policy, decide, parse_policy_yaml


def _det(entity, score=0.9, start=0):
    return Detection(entity_type=entity, start=start, end=start + 5, score=score, value="x" * 5, language="en")


def test_block_entity_blocks_in_enforce_mode():
    policy = Policy(entities={"CREDIT_CARD": "block"})
    decision = decide([_det("CREDIT_CARD"), _det("EMAIL_ADDRESS")], policy)
    assert decision.blocked
    assert decision.entity_counts == {"CREDIT_CARD": 1, "EMAIL_ADDRESS": 1}
    assert decision.action_counts["block"] == 1


def test_monitor_mode_records_but_does_not_block():
    policy = Policy(mode="monitor", entities={"CREDIT_CARD": "block"})
    decision = decide([_det("CREDIT_CARD")], policy)
    assert not decision.blocked
    assert decision.action_counts["block"] == 1


def test_unknown_entity_uses_default_action():
    policy = Policy(default_action="mask")
    decision = decide([_det("SOMETHING_NEW")], policy)
    assert decision.actions[0][1] == "mask"


def test_policy_yaml_rejects_unknown_fields_and_ignores_version():
    policy, sha = parse_policy_yaml("version: 99\nmode: enforce\n")
    assert policy.mode == "enforce" and len(sha) == 64
    with pytest.raises(Exception):
        parse_policy_yaml("mode: enforce\nunexpected: true\n")


def test_policy_yaml_is_safe_load_only():
    with pytest.raises(Exception):
        parse_policy_yaml("!!python/object/apply:os.system ['echo hi']")
