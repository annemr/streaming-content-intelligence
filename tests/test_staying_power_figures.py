"""The saved staying-power figures are reproducible from the saved outputs: regenerating figures 2
to 4 gives the committed files byte for byte, light (published) and dark (dashboard)."""

from pathlib import Path

import pytest

from analysis import staying_power_figures as figs

FIG_DIR = figs.FIG_DIR


@pytest.mark.parametrize("name,make", figs.DASHBOARD)
def test_light_figure_matches_the_committed_file(name, make):
    assert getattr(figs, make)() == (FIG_DIR / name).read_text(encoding="utf-8")


def test_dashboard_figures_match_the_committed_files(tmp_path: Path):
    figs.dashboard(tmp_path)
    for name, _ in figs.DASHBOARD:
        assert (tmp_path / name).read_bytes() == (FIG_DIR / "dashboard" / name).read_bytes()
    # The theme is put back: a light figure drawn after the dark ones is the light one.
    assert figs.fig_bins() == (FIG_DIR / "fig2_weeks_by_quintile.svg").read_text(encoding="utf-8")


def test_dark_and_light_differ_only_in_style():
    figs.use(figs.DARK)
    try:
        dark = figs.fig_bins()
    finally:
        figs.use(figs.LIGHT)
    light = figs.fig_bins()
    assert "Source:" in light and "Source:" not in dark
    assert "#ffffff" in light and "<rect width=" not in dark
