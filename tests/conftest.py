"""Shared pytest fixtures for Rootless Fake Book."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from rfb.config import RFBConfig, load_config


@pytest.fixture(scope="session")
def rfb_root() -> Path:
    return Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def public_library_dir(tmp_path_factory: pytest.TempPathFactory, rfb_root: Path) -> Path:
    """Copy ONLY public, redistributable library assets so tests prove fresh-clone compatibility."""
    src_lib = rfb_root / "library"
    if not (src_lib / "examples").is_dir():
        pytest.fail("rfb/library/examples/ is missing")

    pub_lib = tmp_path_factory.mktemp("public_library")
    shutil.copytree(src_lib / "examples", pub_lib / "examples")
    shutil.copytree(src_lib / "style", pub_lib / "style")

    (pub_lib / "songs").mkdir(exist_ok=True)
    for tmpl in ("_template.ily", "_voicing_page_template.ily"):
        src = src_lib / "songs" / tmpl
        if src.is_file():
            shutil.copy2(src, pub_lib / "songs" / tmpl)

    (pub_lib / "annotations").mkdir(exist_ok=True)
    ann_tmpl = src_lib / "annotations" / "_template.tex"
    if ann_tmpl.is_file():
        shutil.copy2(ann_tmpl, pub_lib / "annotations" / "_template.tex")

    return pub_lib


@pytest.fixture(scope="session")
def library_dir(public_library_dir: Path) -> Path:
    return public_library_dir


@pytest.fixture()
def isolated_config(tmp_path: Path, public_library_dir: Path, rfb_root: Path) -> RFBConfig:
    """Return an RFBConfig pointing at the public demo library and an isolated tmp cache."""
    cfg = load_config(rfb_root)
    cfg_copy = cfg.model_copy(deep=True)
    cfg_copy.library.root = str(public_library_dir)
    cfg_copy.library.cache_dir = str(tmp_path / "cache")
    cfg_copy.config_path = tmp_path / "rfb.toml"
    shutil.copy2(rfb_root / "rfb.toml", cfg_copy.config_path)
    return cfg_copy
