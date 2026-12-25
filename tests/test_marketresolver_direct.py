"""Direct-mode tests (no server): storage flow + mocked web/LLM verdicts.

Run:  pip install genlayer-test pytest && pytest tests/ -v
(from the project root, so CONTRACT resolves)

The contract's judgement prompt contains the distinctive phrase
"impartial prediction-market resolver"; the LLM mock keys on it, exactly
like TrustMiner's tests key on "impartial reviewer".
"""
import json

CONTRACT = "contracts/marketresolver.py"
SOURCE = "https://example.com/result"
COUNTER = "https://example.com/counter"


def _create(direct_vm, direct_deploy, direct_alice, deadline_days=0,
            outcomes="Yes,No"):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    market_id = contract.create_market(
        "Did the launch happen?", SOURCE, deadline_days, outcomes)
    return contract, market_id


def _mock_verdict(direct_vm, outcome, reason="Source confirms it.",
                  excerpt="The launch happened on Tuesday."):
    direct_vm.mock_llm(
        r".*impartial prediction-market resolver.*",
        json.dumps({"outcome": outcome, "reason": reason,
                    "evidence_excerpt": excerpt}))


def test_create_and_read(direct_vm, direct_deploy, direct_alice):
    contract, market_id = _create(direct_vm, direct_deploy, direct_alice)
    market = json.loads(contract.get_market(market_id))
    assert market["status"] == "open"
    assert market["outcomes"] == ["Yes", "No"]
    assert market["deadline_unix"] == market["created_unix"]  # 0 days = demo
    assert int(contract.get_market_count()) == 1
    listed = json.loads(contract.list_markets(0, 10))
    assert len(listed) == 1 and listed[0]["id"] == 0


def test_outcome_validation(direct_vm, direct_deploy, direct_alice):
    contract = direct_deploy(CONTRACT)
    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("2-8 outcomes"):
        contract.create_market("Q?", SOURCE, 0, "OnlyOne")
    with direct_vm.expect_revert("distinct"):
        contract.create_market("Q?", SOURCE, 0, "Yes,yes")
    with direct_vm.expect_revert("INVALID is reserved"):
        contract.create_market("Q?", SOURCE, 0, "Yes,INVALID")
    with direct_vm.expect_revert("url must start with"):
        contract.create_market("Q?", "ftp://example.com/x", 0, "Yes,No")


def test_resolve_before_deadline_rejected(direct_vm, direct_deploy, direct_alice):
    contract, market_id = _create(
        direct_vm, direct_deploy, direct_alice, deadline_days=7)
    with direct_vm.expect_revert("deadline not reached"):
        contract.resolve(market_id)


def test_resolve_and_finalize(direct_vm, direct_deploy, direct_alice, direct_bob):
    contract, market_id = _create(direct_vm, direct_deploy, direct_alice)
    direct_vm.sender = direct_bob  # anyone may resolve
    direct_vm.mock_web(r".*example\.com/result.*",
                       {"status": 200, "body": "The launch happened on Tuesday."})
    _mock_verdict(direct_vm, "Yes")
    assert contract.resolve(market_id) == "Yes"
    market = json.loads(contract.get_market(market_id))
    assert market["status"] == "resolved"
    assert market["outcome"] == "Yes"
    assert market["evidence_len"] == len(market["evidence_excerpt"])
    assert market["evidence_hash"].startswith("fnv1a32:")
    # cannot resolve twice
    with direct_vm.expect_revert("not open"):
        contract.resolve(market_id)
    assert contract.finalize(market_id) == "Yes"
    market = json.loads(contract.get_market(market_id))
    assert market["status"] == "final"
    assert market["final_outcome"] == "Yes"
    # a final market cannot be disputed
    with direct_vm.expect_revert("only a resolved market"):
        contract.dispute(market_id, COUNTER, "too late")


def test_resolve_invalid_when_source_does_not_settle(
        direct_vm, direct_deploy, direct_alice):
    contract, market_id = _create(direct_vm, direct_deploy, direct_alice)
    direct_vm.mock_web(r".*example\.com/result.*",
                       {"status": 200, "body": "Coming soon."})
    _mock_verdict(direct_vm, "INVALID", reason="No result yet.", excerpt="")
    assert contract.resolve(market_id) == "INVALID"
    market = json.loads(contract.get_market(market_id))
    assert market["status"] == "resolved" and market["outcome"] == "INVALID"


def test_dispute_then_resolve_dispute(
        direct_vm, direct_deploy, direct_alice, direct_bob):
    contract, market_id = _create(direct_vm, direct_deploy, direct_alice)
    direct_vm.mock_web(r".*example\.com/result.*",
                       {"status": 200, "body": "The launch happened on Tuesday."})
    _mock_verdict(direct_vm, "Yes")
    assert contract.resolve(market_id) == "Yes"

    direct_vm.sender = direct_bob  # anyone may dispute, once
    assert contract.dispute(market_id, COUNTER, "Counter source says no.") == "disputed"
    with direct_vm.expect_revert("only a resolved market"):
        contract.dispute(market_id, COUNTER, "second dispute")
    with direct_vm.expect_revert("only a resolved market can be finalized"):
        contract.finalize(market_id)

    # Re-judgement reads BOTH sources; the counter source flips the result.
    direct_vm.mock_web(r".*example\.com/counter.*",
                       {"status": 200, "body": "Correction: launch was scrubbed."})
    _mock_verdict(direct_vm, "No", reason="Counter source corrects the record.",
                  excerpt="launch was scrubbed")
    assert contract.resolve_dispute(market_id) == "No"
    market = json.loads(contract.get_market(market_id))
    assert market["status"] == "final"
    assert market["outcome"] == "Yes"        # first resolution kept on record
    assert market["final_outcome"] == "No"   # re-judgement is the final word
    assert market["counter_source_url"] == COUNTER
