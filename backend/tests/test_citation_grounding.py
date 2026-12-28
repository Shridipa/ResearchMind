from app.api.v1.routes.research_answer import _citation_source_map
from app.services.remote_answer_service import (
    validate_source_markers,
    select_synthesis_passages,
    validate_verified_payload,
)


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



def test_named_document_passages_are_not_crowded_out_by_an_unrelated_book():
    query = (
        "What are the main contributions, methods, datasets, results, and "
        "limitations in AntBox_JD_AI_Engineer_Intern?"
    )
    passages = [
        {
            "document_id": "money-game",
            "title": "_OceanofPDF.com_The_Money_Game_-_Adam_Smith",
            "page": page,
            "score": 0.95,
            "snippet": "A passage about market participants, Keynes, and stock options.",
        }
        for page in range(1, 25)
    ]
    passages.append({
        "document_id": "antbox",
        "title": "AntBox_JD_AI_Engineer_Intern",
        "page": 1,
        "score": 0.12,
        "snippet": (
            "Evals. Test cases built from real conversations, run on every change. "
            "Prompts and tools. Trace review. Classification and extraction."
        ),
    })

    selected = select_synthesis_passages(query, passages, limit=18)

    assert selected
    assert selected[0]["document_id"] == "antbox"
    assert any(item["document_id"] == "antbox" for item in selected)
    assert len(selected) <= 18


def test_synthesis_selection_uses_query_terms_when_no_document_title_is_named():
    passages = [
        {
            "document_id": "book",
            "title": "The Money Game",
            "score": 0.9,
            "snippet": "Anecdotes about markets, investors, and stock prices.",
        },
        {
            "document_id": "manual",
            "title": "Operations Manual",
            "score": 0.2,
            "snippet": "The document describes database backup recovery procedures.",
        },
    ]

    selected = select_synthesis_passages(
        "Explain database backup recovery procedures", passages, limit=1
    )

    assert selected[0]["document_id"] == "manual"



def test_verified_payload_keeps_only_traceable_claims():
    raw = (
        '{"status":"partially_verified",'
        '"verified_answer":"The role uses evals built from real conversations [S1].",'
        '"unsupported_claims":["The role reports a measured accuracy improvement."]}'
    )

    answer, unsupported, status = validate_verified_payload(raw, {1, 2})

    assert answer == "The role uses evals built from real conversations [S1]."
    assert unsupported == ["The role reports a measured accuracy improvement."]
    assert status == "partially_verified"


def test_verified_payload_rejects_fabricated_citations():
    raw = (
        '{"status":"verified",'
        '"verified_answer":"The system achieved 99% accuracy [S9].",'
        '"unsupported_claims":[]}'
    )

    answer, unsupported, status = validate_verified_payload(raw, {1, 2})

    assert answer is None
    assert unsupported == []
    assert status == "invalid_citations"


def test_verified_payload_fails_closed_on_malformed_or_rejected_output():
    assert validate_verified_payload("not json", {1}) == (None, [], "invalid_json")
    raw = '{"status":"rejected","verified_answer":"","unsupported_claims":[]}'
    assert validate_verified_payload(raw, {1}) == (None, [], "rejected")



def test_synthesis_selection_caps_context_and_prefers_distinct_pages():
    passages = [
        {
            "document_id": "book",
            "title": "The Money Game",
            "page": page,
            "score": 0.8,
            "snippet": (
                "Investor psychology and market speculation shape decisions. "
                "Crowd behaviour can amplify market movements."
                if page < 4 else
                "Pension funds and institutional investors influence the stock market."
            ),
        }
        for page in range(1, 16)
    ]

    selected = select_synthesis_passages(
        "Explain the key concepts and themes in this book", passages, limit=8
    )

    assert len(selected) == 8
    assert len({item["page"] for item in selected}) == 8
    assert any("Pension funds" in item["snippet"] for item in selected)


def test_broad_key_concepts_prompt_expands_into_thematic_retrieval():
    from app.api.v1.routes.research_answer import _build_retrieval_queries

    queries = _build_retrieval_queries(
        "Explain the key concepts covered in my documents"
    )

    assert len(queries) >= 4
    assert any("major themes" in query for query in queries)
    assert any("examples" in query for query in queries)


def test_extractive_answer_citations_match_the_actual_evidence_pages():
    from app.api.v1.routes.research_answer import _extractive_citations

    answer, sources = _extractive_citations([
        {"document_id": "book", "title": "The Money Game", "page": 201,
         "sentence": "The market is influenced by crowd psychology."},
        {"document_id": "book", "title": "The Money Game", "page": 57,
         "sentence": "Investors may participate for reasons beyond profit."},
    ])
    assert "[S1]" in answer and "[S2]" in answer
    assert [source["page"] for source in sources] == [201, 57]
    assert [source["marker"] for source in sources] == ["[S1]", "[S2]"]


def test_citation_map_renumbers_only_nonempty_excerpts():
    from app.api.v1.routes.research_answer import _citation_source_map

    sources = _citation_source_map([
        {"title": "Book", "page": 1, "snippet": "first"},
        {"title": "Book", "page": 2, "snippet": " "},
        {"title": "Book", "page": 3, "snippet": "third"},
    ])
    assert [source["marker"] for source in sources] == ["[S1]", "[S2]"]
    assert [source["page"] for source in sources] == [1, 3]
