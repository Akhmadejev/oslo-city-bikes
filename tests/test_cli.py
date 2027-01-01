import shutil

from bysykkel import cli
from bysykkel.cli import main
from bysykkel.fetch import NotPublished


def run_pipeline(csv_path, tmp_path):
    """Run the pipeline on a file that is already in place, so nothing is downloaded."""
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True)
    shutil.copy(csv_path, raw_dir / "trips_2026-06.csv")
    return main(
        [
            "run",
            "--from", "2026-06",
            "--to", "2026-06",
            "--data-dir", str(tmp_path / "data"),
            "--report-dir", str(tmp_path / "reports"),
        ]
    )


def test_pipeline_writes_a_report_from_clean_data(clean_csv, tmp_path):
    assert run_pipeline(clean_csv, tmp_path) == 0
    assert (tmp_path / "reports" / "report.md").exists()


def test_pipeline_stops_when_a_data_check_fails(sample_csv, tmp_path, capsys):
    # One third of the sample rows are bad, far above every limit.
    assert run_pipeline(sample_csv, tmp_path) == 1
    assert not (tmp_path / "reports").exists()
    assert "No report was written" in capsys.readouterr().out


def test_a_month_without_a_published_file_is_skipped(clean_csv, tmp_path, monkeypatch, capsys):
    def fetch_june_only(month, raw_dir):
        if month != "2026-06":
            raise NotPublished(month)
        return clean_csv

    monkeypatch.setattr(cli, "fetch_month", fetch_june_only)
    args = ["--data-dir", str(tmp_path / "data"), "--report-dir", str(tmp_path / "reports")]

    assert cli.main(["run", "--from", "2026-05", "--to", "2026-06", *args]) == 0
    assert "2026-05: no file published, skipped" in capsys.readouterr().out


def test_pipeline_stops_when_nothing_is_published(tmp_path, monkeypatch, capsys):
    def nothing_published(month, raw_dir):
        raise NotPublished(month)

    monkeypatch.setattr(cli, "fetch_month", nothing_published)
    code = cli.main(
        [
            "run",
            "--from", "2026-01",
            "--to", "2026-02",
            "--data-dir", str(tmp_path / "data"),
            "--report-dir", str(tmp_path / "reports"),
        ]
    )
    assert code == 1
    assert "No trips were loaded" in capsys.readouterr().out


def test_station_prints_the_card(data_dir, capsys):
    assert main(["station", "Majorstuen", "--data-dir", str(data_dir)]) == 0
    assert capsys.readouterr().out.startswith("Majorstuen, room for 20 bikes")


def test_station_needs_the_pipeline_to_have_run(tmp_path, capsys):
    assert main(["station", "Majorstuen", "--data-dir", str(tmp_path)]) == 1
    assert "Run the pipeline first" in capsys.readouterr().out


def test_plan_writes_the_route_and_prints_what_it_saves(data_dir, tmp_path, capsys):
    args = ["--data-dir", str(data_dir), "--report-dir", str(tmp_path / "reports")]
    assert main(["plan", "--tries", "50", "--to-hour", "8", "--film-seconds", "2", *args]) == 0
    out = capsys.readouterr().out
    assert "Nobody moves any bikes" in out
    assert "Simulated quantum annealing" in out
    assert "The plan follows:" in out
    for name in ("plan.md", "plan.csv", "plan_map.png", "plan_search.png", "plan.gif"):
        assert (tmp_path / "reports" / name).exists()


def test_plan_needs_the_pipeline_to_have_run(tmp_path, capsys):
    assert main(["plan", "--data-dir", str(tmp_path)]) == 1
    assert "Run the pipeline first" in capsys.readouterr().out


def test_plan_says_so_when_the_start_cannot_be_read(data_dir, tmp_path, capsys):
    args = ["--data-dir", str(data_dir), "--report-dir", str(tmp_path / "reports")]
    assert main(["plan", "--start", "nowhere.csv", *args]) == 1
    assert "No plan was made" in capsys.readouterr().out


def test_the_guesses_about_the_van_can_be_changed(data_dir, tmp_path):
    args = ["--data-dir", str(data_dir), "--report-dir", str(tmp_path / "reports")]
    guesses = ["--speed", "18", "--stop-minutes", "5", "--from-hour", "7", "--to-hour", "9"]
    short = ["--tries", "20", "--film-seconds", "2"]
    assert main(["plan", *short, "--detour", "1.25", "--rush", "2", *guesses, *args]) == 0
    text = (tmp_path / "reports" / "plan.md").read_text(encoding="utf-8")
    assert "driving from 07:00 to 09:00" in text
    assert "It spends 5 minutes at each stop." in text
    assert "guessed, at 18 km/h on a road that is 25% longer than the straight line" in text
    assert "100% longer in the rush hours" in text


def test_the_run_fetches_the_driving_times_and_carries_on_without_them(clean_csv, tmp_path, capsys):
    assert run_pipeline(clean_csv, tmp_path) == 0
    assert "driving times: not available" in capsys.readouterr().out


def test_the_film_is_made_with_straight_lines_when_the_roads_cannot_be_fetched(
    data_dir, tmp_path, monkeypatch, capsys
):
    def no_roads(stops):
        raise OSError("no network")

    monkeypatch.setattr(cli, "fetch_roads", no_roads)
    args = ["--data-dir", str(data_dir), "--report-dir", str(tmp_path / "reports")]
    assert main(["plan", "--tries", "20", "--to-hour", "8", "--film-seconds", "2", *args]) == 0
    assert (tmp_path / "reports" / "plan.gif").exists()
