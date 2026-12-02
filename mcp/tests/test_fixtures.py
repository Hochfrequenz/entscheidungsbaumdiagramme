from pathlib import Path


def test_fixtures_present(fixture_data_dir: Path) -> None:
    assert (fixture_data_dir / "FV2304" / "E_0404.json").is_file()
    assert (fixture_data_dir / "FV2610" / "E_0622.json").is_file()
