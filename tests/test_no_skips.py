"""The conftest rule must turn skips and xfails into failures."""

from pathlib import Path

CONFTEST = (Path(__file__).resolve().parents[1] / "conftest.py").read_text()


def test_skip_and_xfail_become_failures(pytester):
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(
        """
        import pytest

        def test_skipped():
            pytest.skip("not today")

        @pytest.mark.skip(reason="marker")
        def test_marked_skip():
            pass

        @pytest.mark.xfail(reason="known bug")
        def test_xfailed():
            assert False

        def test_ok():
            assert True
        """
    )
    result = pytester.runpytest()
    outcomes = result.parseoutcomes()
    # A skip during setup is reported as an error, during the call as a failure.
    # Either way: nothing skipped or xfailed, only test_ok passes, and the run fails.
    assert outcomes.get("skipped", 0) == 0
    assert outcomes.get("xfailed", 0) == 0
    assert outcomes.get("passed", 0) == 1
    assert outcomes.get("failed", 0) + outcomes.get("errors", 0) == 3
    assert result.ret != 0


def test_module_level_skips_become_failures(pytester):
    pytester.makeconftest(CONFTEST)
    pytester.makepyfile(
        test_importorskip="""
        import pytest

        pytest.importorskip("nonexistent_pkg_xyz")

        def test_never_runs():
            pass
        """,
        test_modskip="""
        import pytest

        pytest.skip("whole module", allow_module_level=True)

        def test_never_runs():
            pass
        """,
        test_fine="""
        def test_ok():
            assert True
        """,
    )
    result = pytester.runpytest()
    outcomes = result.parseoutcomes()
    assert outcomes.get("skipped", 0) == 0
    assert outcomes.get("errors", 0) == 2
    assert result.ret != 0
