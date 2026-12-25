"""Pruebas de seguridad y sincronización para ``scripts/publicar_web.sh``."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

SCRIPT_SRC = Path(__file__).resolve().parent.parent / "scripts" / "publicar_web.sh"


DISCLAIMER = "Estimación satelital independiente, no es cifra oficial."


def _make_fake_repo(
    tmp_path: Path,
    *,
    sintetico: bool = False,
    aviso: str | None = DISCLAIMER,
) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    script_dst = repo / "scripts" / "publicar_web.sh"
    script_dst.parent.mkdir(parents=True)
    shutil.copy2(SCRIPT_SRC, script_dst)
    script_dst.chmod(0o755)

    docs = repo / "docs"
    (docs / "data").mkdir(parents=True)
    (docs / "index.html").write_text("<!doctype html><title>Atlas</title>", encoding="utf-8")
    (docs / ".nojekyll").write_text("", encoding="utf-8")
    parts = [f'"sintetico": {"true" if sintetico else "false"}']
    if aviso is not None:
        parts.append(f'"aviso": "{aviso}"')
    (docs / "data" / "manabi_impacto_meta.json").write_text(
        "{" + ", ".join(parts) + "}",
        encoding="utf-8",
    )
    (repo / "sentinel.txt").write_text("no borrar", encoding="utf-8")
    return repo, script_dst


def test_rejects_current_dir_repo_root_and_inside_repo(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)
    inside = repo / "sub"
    inside.mkdir()
    (inside / "keep.txt").write_text("conservar", encoding="utf-8")

    res_dot = subprocess.run(["bash", str(script), "."], cwd=repo, capture_output=True, text=True)
    assert res_dot.returncode != 0
    assert (repo / "sentinel.txt").exists()
    assert (inside / "keep.txt").exists()

    res_inside = subprocess.run(["bash", str(script), str(inside)], cwd=repo, capture_output=True, text=True)
    assert res_inside.returncode != 0
    assert (inside / "keep.txt").exists()
    assert (repo / "sentinel.txt").exists()


def test_rejects_ancestor_dir(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)
    parent_marker = tmp_path / "padre.txt"
    parent_marker.write_text("intacto", encoding="utf-8")

    res = subprocess.run(["bash", str(script), str(tmp_path)], cwd=repo, capture_output=True, text=True)
    assert res.returncode != 0
    assert parent_marker.exists()
    assert (repo / "sentinel.txt").exists()


def test_rejects_non_empty_non_git_or_wrong_name_dest(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)

    no_git = tmp_path / "sitio.github.io"
    no_git.mkdir()
    (no_git / "importante.txt").write_text("no borrar", encoding="utf-8")
    res_no_git = subprocess.run(["bash", str(script), str(no_git)], cwd=repo, capture_output=True, text=True)
    assert res_no_git.returncode != 0
    assert (no_git / "importante.txt").exists()

    wrong_name = tmp_path / "otro-repo"
    (wrong_name / ".git").mkdir(parents=True)
    (wrong_name / "importante.txt").write_text("no borrar", encoding="utf-8")
    res_wrong = subprocess.run(["bash", str(script), str(wrong_name)], cwd=repo, capture_output=True, text=True)
    assert res_wrong.returncode != 0
    assert (wrong_name / "importante.txt").exists()
    assert (wrong_name / ".git").exists()


def test_syncs_valid_github_io_git_repo_and_preserves_git(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)
    dest = tmp_path / "ejemplo.github.io"
    (dest / ".git").mkdir(parents=True)
    git_head = dest / ".git" / "HEAD"
    git_head.write_text("ref: refs/heads/main\n", encoding="utf-8")
    stale = dest / "viejo.txt"
    stale.write_text("obsoleto", encoding="utf-8")

    res = subprocess.run(["bash", str(script), str(dest)], cwd=repo, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert (dest / "index.html").exists()
    assert (dest / ".nojekyll").exists()
    assert (dest / "data" / "manabi_impacto_meta.json").exists()
    assert not stale.exists()
    assert git_head.read_text(encoding="utf-8") == "ref: refs/heads/main\n"


def test_aborts_on_synthetic_metadata(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path, sintetico=True)
    dest = tmp_path / "ejemplo.github.io"
    (dest / ".git").mkdir(parents=True)
    keep = dest / "previo.txt"
    keep.write_text("sin cambios", encoding="utf-8")

    res = subprocess.run(["bash", str(script), str(dest)], cwd=repo, capture_output=True, text=True)
    assert res.returncode != 0
    assert "sintetico" in res.stderr.lower()
    assert keep.exists()
    assert not (dest / "index.html").exists()


def test_default_dest_uses_atlas_web_dir_env(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)
    dest = tmp_path / "mi-org.github.io"
    (dest / ".git").mkdir(parents=True)
    env = {**os.environ, "ATLAS_WEB_DIR": str(dest)}

    res = subprocess.run(["bash", str(script)], cwd=repo, env=env, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert (dest / "index.html").exists()
    assert (dest / ".nojekyll").exists()


def test_aborts_on_synthetic_metadata_in_subprovince(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)
    guayas_dir = repo / "docs" / "data" / "guayas"
    guayas_dir.mkdir(parents=True)
    (guayas_dir / "guayas_impacto_meta.json").write_text(
        f'{{"sintetico": true, "aviso": "{DISCLAIMER}"}}',
        encoding="utf-8",
    )
    dest = tmp_path / "ejemplo.github.io"
    (dest / ".git").mkdir(parents=True)
    keep = dest / "previo.txt"
    keep.write_text("sin cambios", encoding="utf-8")

    res = subprocess.run(["bash", str(script), str(dest)], cwd=repo, capture_output=True, text=True)
    assert res.returncode != 0
    assert "guayas_impacto_meta.json" in res.stderr
    assert "sintetico" in res.stderr.lower()
    assert keep.exists()
    assert not (dest / "index.html").exists()


def test_aborts_on_missing_disclaimer_in_any_metadata(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)
    los_rios_dir = repo / "docs" / "data" / "los_rios"
    los_rios_dir.mkdir(parents=True)
    meta_path = los_rios_dir / "los_rios_impacto_meta.json"
    dest = tmp_path / "ejemplo.github.io"
    (dest / ".git").mkdir(parents=True)
    keep = dest / "previo.txt"
    keep.write_text("sin cambios", encoding="utf-8")

    # Sin clave "aviso"
    meta_path.write_text('{"sintetico": false}', encoding="utf-8")
    res_missing = subprocess.run(["bash", str(script), str(dest)], cwd=repo, capture_output=True, text=True)
    assert res_missing.returncode != 0
    assert "los_rios_impacto_meta.json" in res_missing.stderr
    assert "aviso" in res_missing.stderr.lower()
    assert keep.exists()
    assert not (dest / "index.html").exists()

    # Con texto de aviso incorrecto
    meta_path.write_text('{"sintetico": false, "aviso": "Otro texto"}', encoding="utf-8")
    res_wrong = subprocess.run(["bash", str(script), str(dest)], cwd=repo, capture_output=True, text=True)
    assert res_wrong.returncode != 0
    assert "aviso" in res_wrong.stderr.lower()
    assert keep.exists()


def test_aborts_when_no_impact_metadata_found(tmp_path: Path) -> None:
    repo, script = _make_fake_repo(tmp_path)
    (repo / "docs" / "data" / "manabi_impacto_meta.json").unlink()
    dest = tmp_path / "ejemplo.github.io"
    (dest / ".git").mkdir(parents=True)

    res = subprocess.run(["bash", str(script), str(dest)], cwd=repo, capture_output=True, text=True)
    assert res.returncode != 0
    assert "_impacto_meta.json" in res.stderr
    assert not (dest / "index.html").exists()


def test_whatsapp_audio_gallery_assets_and_markup() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    audio_dir = repo_root / "docs" / "assets" / "whatsapp" / "audio"
    expected_mp3 = (
        "01_antes.mp3",
        "02_durante.mp3",
        "03_despues.mp3",
        "04_mochila.mp3",
        "05_estafas_911.mp3",
    )
    app_js = (repo_root / "docs" / "app.js").read_text(encoding="utf-8")
    for name in expected_mp3:
        mp3_path = audio_dir / name
        assert mp3_path.exists(), name
        assert mp3_path.stat().st_size > 10_000, name
        assert f"./assets/whatsapp/audio/{name}" in app_js

    assert 'preload="none"' in app_js
    assert 'aria-label="${escapeHtml(card.audioLabel)}"' in app_js
    assert "Voz generada con inteligencia artificial" in app_js
    assert "Descargar MP3" in app_js
    assert "autoplay" not in app_js.lower()


def test_basemaps_use_esri_canvas_without_carto() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    app_js = (repo_root / "docs" / "app.js").read_text(encoding="utf-8")
    assert "basemaps.cartocdn.com" not in app_js
    assert "Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}" in app_js
    assert "Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}" in app_js
    assert "maxZoom: 16" in app_js
