from bysykkel.checks import CheckResult, has_failures, run_checks
from bysykkel.db import connect
from bysykkel.load import load_month


def test_each_seeded_problem_is_found_once(con):
    found = {result.name: result.bad_rows for result in run_checks(con)}
    assert found == {
        "missing_values": 1,
        "unreadable_values": 1,
        "too_short_or_reversed": 1,
        "duration_mismatch": 1,
        "position_outside_oslo": 1,
        "duplicate_trips": 1,
    }


def test_clean_data_passes_every_check(clean_csv):
    con = connect()
    load_month(con, clean_csv, "2026-06")
    results = run_checks(con)
    assert all(result.status == "ok" for result in results)
    assert not has_failures(results)


def test_status_depends_on_the_share_of_bad_rows():
    def result(bad_rows):
        return CheckResult("check", "", bad_rows, total_rows=1000, max_share=0.01)

    assert result(0).status == "ok"
    assert result(10).status == "warn"  # exactly at the limit
    assert result(11).status == "fail"


def test_empty_table_does_not_fail():
    results = run_checks(connect())
    assert not has_failures(results)
