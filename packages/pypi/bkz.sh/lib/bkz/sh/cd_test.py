"""`sh.cd` moves in and back, loading the directory's direnv and unloading it."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from bkz.sh import sh

PS4 = "+ \x1b[36;1m$\x1b[m "


@pytest.fixture(autouse=True)
def isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Start at / with no direnv loaded, and keep direnv's allow-list in
    tmp_path: a test must not grant trust in the owner's real one."""
    saved = dict(os.environ)
    for name in tuple(os.environ):
        if name.startswith("DIRENV_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg-config"))
    monkeypatch.chdir("/")
    monkeypatch.setenv("PWD", "/")
    # an empty .envrc stops direnv's upward search for one (such as ~/.envrc)
    _ = (tmp_path / ".envrc").write_text("")
    with sh.verbosity(1):
        yield
    os.environ.clear()
    os.environ.update(saved)


def make_project(tmp_path: Path, envrc: str) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    _ = (project / ".envrc").write_text(envrc)
    return project


class DescribeCd:
    def it_moves_in_and_back(self, tmp_path: Path):
        with sh.cd(tmp_path):
            assert Path.cwd() == tmp_path
            assert os.environ["PWD"] == str(tmp_path)
        assert Path.cwd() == Path("/")
        assert os.environ["PWD"] == "/"

    def it_traces_both_moves(self, tmp_path: Path, capfd: pytest.CaptureFixture[str]):
        with sh.cd(tmp_path):
            pass
        traces = [
            line for line in capfd.readouterr().err.splitlines() if line.startswith(PS4)
        ]
        assert traces[0] == PS4 + f"cd {tmp_path}"
        assert traces[-1] == PS4 + "cd /"

    def it_loads_the_envrc_inside_and_unloads_it_after(self, tmp_path: Path):
        project = make_project(tmp_path, "export BKZ_PROBE=1\n")
        with sh.cd(project):
            assert os.environ["BKZ_PROBE"] == "1"
        assert "BKZ_PROBE" not in os.environ

    def it_restores_the_environment_it_found(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ):
        project = make_project(tmp_path, "export BKZ_PROBE=1\n")
        monkeypatch.setenv("BKZ_SET_OUTSIDE", "1")
        before = dict(os.environ)
        with sh.cd(project):
            os.environ["BKZ_SET_INSIDE"] = "1"
            del os.environ["BKZ_SET_OUTSIDE"]
        assert dict(os.environ) == before

    def it_works_where_no_envrc_is_found(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.chdir("/usr")
        monkeypatch.setenv("PWD", "/usr")
        assert not Path("/.envrc").exists()
        with sh.cd(Path("/")):
            assert Path.cwd() == Path("/")
        assert Path.cwd() == Path("/usr")

    def it_fails_loudly_when_the_envrc_fails(self, tmp_path: Path):
        project = make_project(tmp_path, "exit 3\n")
        with pytest.raises(sh.CalledProcessError):
            with sh.cd(project):
                raise AssertionError("not reached")
        assert Path.cwd() == Path("/")

    def it_moves_back_after_an_error(self, tmp_path: Path):
        project = make_project(tmp_path, "export BKZ_PROBE=1\n")
        with pytest.raises(ZeroDivisionError):
            with sh.cd(project):
                _ = 1 / 0
        assert Path.cwd() == Path("/")
        assert "BKZ_PROBE" not in os.environ
