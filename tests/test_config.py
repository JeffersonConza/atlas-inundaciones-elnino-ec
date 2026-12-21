from pathlib import Path

from atlas import config


def test_data_dir_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_DATA_DIR", str(tmp_path))
    assert config.get_data_dir() == tmp_path


def test_relative_data_dir_resolves_against_project_root(monkeypatch):
    monkeypatch.setenv("ATLAS_DATA_DIR", "otra/data")
    assert config.get_data_dir() == config.PROJECT_ROOT / "otra" / "data"


def test_default_data_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("ATLAS_DATA_DIR", raising=False)
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    assert config.get_data_dir() == tmp_path / "data"


def test_dotenv_is_read(monkeypatch, tmp_path):
    monkeypatch.delenv("ATLAS_DATA_DIR", raising=False)
    monkeypatch.setattr(config, "PROJECT_ROOT", tmp_path)
    (tmp_path / ".env").write_text('# comentario\nATLAS_DATA_DIR="/datos"\n', encoding="utf-8")
    assert config.get_data_dir() == Path("/datos")


def test_raw_and_processed_dirs_are_created(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_DATA_DIR", str(tmp_path))
    assert config.get_raw_dir("emsr").is_dir()
    assert config.get_processed_dir().is_dir()


def test_constants():
    assert config.CRS_STORAGE == "EPSG:4326"
    assert config.CRS_METRIC == "EPSG:32717"
    assert config.START_DATE.isoformat() == "2026-08-29"
