from app.api.v1.routes.research_answer import (
    _build_retrieval_queries,
    _is_generic_prompt,
)


def test_exact_suggestion_prompt_requires_clarification():
    assert _is_generic_prompt("Summarise the key points about this topic.")


def test_specific_investor_psychology_question_is_not_generic():
    assert not _is_generic_prompt(
        "Summarise the book's discussion of investor psychology."
    )


def test_specific_question_with_this_topic_reference_is_not_generic():
    assert not _is_generic_prompt(
        "How does this topic affect investor psychology and financial decisions?"
    )


def test_empty_or_specific_query_is_not_classified_as_generic():
    assert not _is_generic_prompt("What is the efficient market hypothesis?")


def test_broad_book_analysis_uses_document_neutral_retrieval_facets():
    queries = _build_retrieval_queries(
        "What are the main contributions, methods, datasets, results and limitations in my book?"
    )
    assert len(queries) == 5
    assert any("central argument" in query for query in queries)
    assert any("recurring ideas" in query for query in queries)
    assert not any("datasets experiments" in query for query in queries)


def test_focused_question_keeps_single_retrieval_query():
    assert _build_retrieval_queries("What is investor psychology?") == [
        "What is investor psychology?"
    ]
