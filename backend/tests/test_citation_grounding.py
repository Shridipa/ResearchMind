from app.api.v1.routes.research_answer import _citation_source_map
from app.services.remote_answer_service import validate_source_markers


def test_invalid_source_markers_are_removed_and_valid_ones_preserved():
    answer, has_valid, had_invalid = validate_source_markers(
        "The claim is supported [S1], while this fabricated reference [S9] is not.",
        {1, 2},
    )

    assert has_valid is True
    assert had_invalid is True
    assert "[S1]" in answer
    assert "[S9]" not in answer


def test_answer_without_valid_source_markers_is_not_accepted():
    answer, has_valid, had_invalid = validate_source_markers(
        "This answer cites a nonexistent passage [S4].",
        {1, 2},
    )

    assert has_valid is False
    assert had_invalid is True
    assert "[S4]" not in answer


def test_citation_source_map_matches_only_readable_excerpt_markers():
    sources = _citation_source_map([
        {"document_id": "doc-a", "title": "Book A", "page": 12, "snippet": "Readable passage"},
        {"document_id": "doc-b", "title": "Book B", "page": 8, "snippet": "   "},
        {"document_id": "doc-c", "title": "Report C", "page": 3, "snippet": "Another passage"},
    ])

    assert sources == [
        {"marker": "[S1]", "document_id": "doc-a", "title": "Book A", "page": 12},
        {"marker": "[S3]", "document_id": "doc-c", "title": "Report C", "page": 3},
    ]
