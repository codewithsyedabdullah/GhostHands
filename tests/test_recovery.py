"""Unit tests for the RecoveryPolicy (Teammate 2: Verification & Recovery)."""

from verification.recovery import RecoveryPolicy


def test_decide_ask_user_for_destructive():
    policy = RecoveryPolicy()
    assert policy.decide("delete_file", 0, destructive=True) == "ask_user"


def test_decide_ask_user_for_confirmation_required():
    policy = RecoveryPolicy()
    assert policy.decide("submit_form", 0, requires_confirmation=True) == "ask_user"


def test_decide_ask_user_after_max_retries():
    policy = RecoveryPolicy(max_retries=2)
    assert policy.decide("click_button", 2) == "ask_user"


def test_decide_retry_within_limit():
    policy = RecoveryPolicy(max_retries=3)
    assert policy.decide("click_button", 0) == "retry"
    assert policy.decide("click_button", 1) == "retry"
    assert policy.decide("click_button", 2) == "retry"


def test_backoff_increases_with_attempt():
    policy = RecoveryPolicy(retry_backoff_seconds=1.0)
    assert policy.backoff_seconds(1) == 1.0
    assert policy.backoff_seconds(2) == 2.0
    assert policy.backoff_seconds(3) == 3.0


def test_retry_record_tracking():
    policy = RecoveryPolicy()
    rec = policy.record_failure("a1", "click", "element not found")
    assert rec.action_id == "a1"
    assert rec.attempts == 1
    assert rec.last_error == "element not found"

    rec2 = policy.record_failure("a1", "click", "still not found")
    assert rec2.attempts == 2
    assert rec2.last_error == "still not found"


def test_clear_retry_record():
    policy = RecoveryPolicy()
    policy.record_failure("a1", "click", "err")
    assert policy.get_retry_record("a1") is not None
    policy.clear_retry_record("a1")
    assert policy.get_retry_record("a1") is None
