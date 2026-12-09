"""Smoke test for the built wheel, run outside the repository.

Unit tests import the package from the working tree, so they never notice a packaging mistake:
a module missing from the wheel, an entry point that is not registered, a console script that
does not start. This file is run against an installed wheel in a clean virtualenv.
"""

import subprocess
import sys
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path

import httpx2


def test_removed_dependencies_are_not_installed():
    for package in (
        "aiocache",
        "yarl",
        "multidict",
        "propcache",
        "requests",
        "charset_normalizer",
        "urllib3",
    ):
        assert find_spec(package) is None, f"unexpected runtime dependency: {package}"


def _console_script() -> str:
    """Find the script belonging to this interpreter, not a different one on PATH."""
    directory = Path(sys.executable).parent
    for name in ("proxy-mock", "proxy-mock.exe", "proxy-mock.cmd"):
        candidate = directory / name
        if candidate.is_file():
            return str(candidate)
    raise AssertionError(f"the console script was not installed in {directory}")


def test_console_script_ignores_other_path_entries(monkeypatch, tmp_path):
    other = tmp_path / "proxy-mock"
    other.write_text("not the installed script")
    other.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))

    assert Path(_console_script()).parent.resolve() == Path(sys.executable).parent.resolve()


def test_console_script_reports_a_version():
    result = subprocess.run([_console_script(), "--version"], capture_output=True, text=True, check=True)

    assert result.stdout.strip() == f"proxy-mock {version('proxy_mock')}"


def test_module_entry_point_is_runnable():
    result = subprocess.run([sys.executable, "-m", "proxy_mock", "--help"], capture_output=True, text=True, check=True)

    assert "--mocks" in result.stdout


def test_shipped_fixtures_serve_a_mock(proxy_mock, proxy_mock_url):
    """Uses the fixtures from the pytest11 entry point, which only exist if the wheel ships them."""
    assert proxy_mock.get_proxy_mock()["version"] == version("proxy_mock")
    proxy_mock.configure_mock(path="/smoke", body={"installed": True})

    response = httpx2.get(f"{proxy_mock_url}/smoke", timeout=5)

    assert response.json() == {"installed": True}


def test_snapshot_round_trip(proxy_mock):
    proxy_mock.configure_mock(path="/smoke/snapshot", body={"a": 1})
    snapshot = proxy_mock.export_mocks()

    proxy_mock.clean_storage()
    proxy_mock.import_mocks(snapshot)

    assert list(proxy_mock.get_storage()["data"]) == ["/smoke/snapshot"]
