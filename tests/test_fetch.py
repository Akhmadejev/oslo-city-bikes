import pytest

from bysykkel.fetch import fetch_month, month_range, url_for


def test_month_range_crosses_new_year():
    assert month_range("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]


def test_month_range_rejects_reversed_months():
    with pytest.raises(ValueError):
        month_range("2026-03", "2026-01")


def test_url_for_month():
    assert url_for("2026-06").endswith("/trips/v1/2026/06.csv")


def test_fetch_downloads_once(tmp_path):
    calls = []

    def fake_download(url, target):
        calls.append(url)
        target.write_text("header\n", encoding="utf-8")

    first = fetch_month("2026-06", tmp_path, download=fake_download)
    second = fetch_month("2026-06", tmp_path, download=fake_download)

    assert first == second == tmp_path / "trips_2026-06.csv"
    assert len(calls) == 1


def test_failed_download_leaves_no_finished_file(tmp_path):
    def broken_download(url, target):
        target.write_text("half a fi", encoding="utf-8")
        raise ConnectionError("connection lost")

    with pytest.raises(ConnectionError):
        fetch_month("2026-06", tmp_path, download=broken_download)

    assert not (tmp_path / "trips_2026-06.csv").exists()
