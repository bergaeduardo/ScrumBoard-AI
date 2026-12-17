"""Pure domain tests for CollisionDetector — no DB required."""
from unittest.mock import MagicMock

from app.domain.collision import CollisionDetector


def _ticket(files_touched):
    t = MagicMock()
    t.files_touched = files_touched
    return t


def test_detect_returns_empty_when_no_overlap():
    detector = CollisionDetector()
    result = detector.detect(
        ["api/app/main.py"],
        [_ticket(["api/app/other.py"])],
    )
    assert result == []


def test_detect_returns_overlapping_files():
    detector = CollisionDetector()
    result = detector.detect(
        ["api/app/main.py", "api/app/other.py"],
        [_ticket(["api/app/main.py"])],
    )
    assert result == ["api/app/main.py"]


def test_detect_unions_claims_across_multiple_tickets():
    detector = CollisionDetector()
    result = detector.detect(
        ["a.py", "b.py", "c.py"],
        [_ticket(["a.py"]), _ticket(["c.py"])],
    )
    assert result == ["a.py", "c.py"]


def test_detect_ignores_tickets_with_no_files_touched():
    detector = CollisionDetector()
    result = detector.detect(
        ["a.py"],
        [_ticket(None), _ticket([])],
    )
    assert result == []


def test_detect_with_no_in_progress_tickets():
    detector = CollisionDetector()
    result = detector.detect(["a.py", "b.py"], [])
    assert result == []
