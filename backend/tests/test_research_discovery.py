from app.services.research_discovery import normalize_openalex_work, reconstruct_abstract


def test_reconstruct_abstract_restores_word_order():
    index = {"learning": [2], "systems": [0], "work": [1]}
    assert reconstruct_abstract(index) == "systems work learning"


def test_reconstruct_abstract_handles_missing_or_empty_index():
    assert reconstruct_abstract(None) is None
    assert reconstruct_abstract({}) is None
    assert reconstruct_abstract({"word": []}) is None


def test_normalize_openalex_work_preserves_provenance_and_open_access():
    work = {
        "id": "https://openalex.org/W123",
        "doi": "https://doi.org/10.1234/example",
        "title": "Evidence-aware retrieval",
        "publication_year": 2025,
        "publication_date": "2025-01-02",
        "authorships": [
            {"author": {"display_name": "A. Researcher"}},
            {"author": {"display_name": "B. Scientist"}},
        ],
        "cited_by_count": 42,
        "open_access": {"is_oa": True, "oa_url": "https://example.org/paper.pdf"},
        "primary_location": {
            "landing_page_url": "https://example.org/paper",
            "source": {"display_name": "Journal of Retrieval"},
        },
        "type": "article",
        "abstract_inverted_index": {"Evidence": [0], "matters": [1]},
        "topics": [{"display_name": "Information Retrieval"}],
    }

    result = normalize_openalex_work(work)

    assert result is not None
    assert result["title"] == "Evidence-aware retrieval"
    assert result["authors"] == ["A. Researcher", "B. Scientist"]
    assert result["abstract"] == "Evidence matters"
    assert result["is_open_access"] is True
    assert result["open_access_url"] == "https://example.org/paper.pdf"
    assert result["cited_by_count"] == 42
    assert result["provider"] == "OpenAlex"


def test_normalize_skips_records_without_titles():
    assert normalize_openalex_work({"title": "  "}) is None
