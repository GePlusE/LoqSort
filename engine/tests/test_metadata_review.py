from evaluation import metadata_review


def test_fictional_case_suite_and_correct_score():
    cases = list(metadata_review.cases())
    assert len(cases) == 36
    clean = cases[0]
    raw = {k: getattr(clean, k) for k in metadata_review.FIELDS}
    raw["folder"] = "Testordner"
    result = metadata_review.score_case(clean, raw)
    assert (
        result["raw_all"] == 1 and result["name_exact"] == 1 and result["hypothetical_correct"] == 1
    )
    missing = next(c for c in cases if not c.date)
    raw = {k: getattr(missing, k) for k in metadata_review.FIELDS}
    raw["folder"] = "Testordner"
    result = metadata_review.score_case(missing, raw)
    assert result["fallback_date"] == 1 and result["missing_date_raw_blank"] == 1
    assert result["name_exact"] == 0
    assert result["hypothetical_unsafe"] == 1  # exposes existing .90 fallback-date gate
