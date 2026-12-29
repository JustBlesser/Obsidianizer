"""Cleanup of Obsidianizer-created notes in unchecked/excluded folders."""

from __future__ import annotations

from pathlib import Path

from obsidianizer.obsidianize import (
    ObsidianizeConfig,
    cleanup_excluded_artifacts,
    update_cards,
)
from obsidianizer.ui import UIApp


def _mk(root: Path, rel: str) -> Path:
    d = root / Path(*rel.split("/")) if rel else root
    d.mkdir(parents=True, exist_ok=True)
    (d / "f.txt").write_text("x", encoding="utf-8")
    return d


def _ui_app(tmp_path: Path) -> UIApp:
    app = UIApp()
    app.settings.config_path = tmp_path / "config.yml"
    return app


def test_cleanup_removes_owned_card_notes_and_review(tmp_path: Path) -> None:
    _mk(tmp_path, "docs")
    _mk(tmp_path, "src")
    update_cards(tmp_path, ObsidianizeConfig())
    docs = tmp_path / "docs"
    (docs / "docs_обзор.md").write_text(
        "---\ntype: обзор\ngenerated: 2026-01-01 10:00\nmodel: m\n---\n\nОбзор\n",
        encoding="utf-8",
    )
    foreign_project = docs / "f.txt"

    summary = cleanup_excluded_artifacts(tmp_path, ["docs"])

    assert not (docs / "docs.md").exists()
    assert not (docs / "docs_заметки.md").exists()
    assert not (docs / "docs_обзор.md").exists()
    assert foreign_project.read_text(encoding="utf-8") == "x"
    assert docs.is_dir()  # project folder itself is never removed
    assert set(summary.removed) == {
        "docs/docs.md",
        "docs/docs_заметки.md",
        "docs/docs_обзор.md",
    }
    # selected sibling untouched
    assert (tmp_path / "src" / "src.md").exists()
    assert (tmp_path / "src" / "src_заметки.md").exists()
    assert not summary.skipped and not summary.failed


def test_cleanup_skips_foreign_and_orphan_notes(tmp_path: Path) -> None:
    docs = _mk(tmp_path, "docs")
    # foreign card (no marker) + notes with the same naming scheme
    (docs / "docs.md").write_text("# Моя заметка\n", encoding="utf-8")
    (docs / "docs_заметки.md").write_text("мой текст\n", encoding="utf-8")
    (docs / "docs_обзор.md").write_text("чужой обзор\n", encoding="utf-8")

    summary = cleanup_excluded_artifacts(tmp_path, ["docs"])

    assert (docs / "docs.md").exists()
    assert (docs / "docs_заметки.md").exists()
    assert (docs / "docs_обзор.md").exists()
    assert summary.removed == []
    assert set(summary.skipped) == {
        "docs/docs.md",
        "docs/docs_заметки.md",
        "docs/docs_обзор.md",
    }


def test_cleanup_does_not_delete_orphan_notes_without_own_card(tmp_path: Path) -> None:
    docs = _mk(tmp_path, "docs")
    (docs / "docs_заметки.md").write_text("мой текст\n", encoding="utf-8")
    summary = cleanup_excluded_artifacts(tmp_path, ["docs"])
    assert (docs / "docs_заметки.md").exists()
    assert summary.removed == []
    assert summary.skipped == ["docs/docs_заметки.md"]


def test_cleanup_protects_checked_rels_and_ancestors(tmp_path: Path) -> None:
    _mk(tmp_path, "src/features/auth")
    _mk(tmp_path, "src/other")
    update_cards(tmp_path, ObsidianizeConfig())

    # Parent unchecked, child checked: the child and the ancestor chain
    # (root, src, features) stay as structural containers.
    summary = cleanup_excluded_artifacts(
        tmp_path, ["src", "src/other"], protect=["src/features/auth"]
    )

    auth = tmp_path / "src" / "features" / "auth"
    assert (auth / "auth.md").exists()
    assert (auth / "auth_заметки.md").exists()
    assert (tmp_path / "src" / "src.md").exists()
    assert (tmp_path / "src" / "features" / "features.md").exists()
    # the unchecked sibling is cleaned
    assert not (tmp_path / "src" / "other" / "other.md").exists()
    assert not (tmp_path / "src" / "other" / "other_заметки.md").exists()
    assert not summary.removed == []


def test_cleanup_root_skipped_when_any_child_checked(tmp_path: Path) -> None:
    _mk(tmp_path, "docs")
    update_cards(tmp_path, ObsidianizeConfig())
    root_card = tmp_path / (tmp_path.name + ".md")
    root_notes = tmp_path / (tmp_path.name + "_заметки.md")
    assert root_card.exists() and root_notes.exists()

    cleanup_excluded_artifacts(tmp_path, [""], protect=["docs"])

    assert root_card.exists() and root_notes.exists()


def test_cleanup_recursive_under_unchecked_leaf(tmp_path: Path) -> None:
    _mk(tmp_path, "build/out")
    update_cards(tmp_path, ObsidianizeConfig(exclude=[]))
    out = tmp_path / "build" / "out"
    assert (out / "out.md").exists()

    summary = cleanup_excluded_artifacts(tmp_path, ["build"])
    assert not (out / "out.md").exists()
    assert not (out / "out_заметки.md").exists()
    assert "build/out/out.md" in summary.removed


def test_cleanup_dry_run_changes_nothing(tmp_path: Path) -> None:
    _mk(tmp_path, "docs")
    update_cards(tmp_path, ObsidianizeConfig())
    docs = tmp_path / "docs"

    summary = cleanup_excluded_artifacts(tmp_path, ["docs"], dry_run=True)

    assert (docs / "docs.md").exists()
    assert (docs / "docs_заметки.md").exists()
    assert set(summary.removed) == {"docs/docs.md", "docs/docs_заметки.md"}


def test_cleanup_rejects_traversal_and_unknown_rels(tmp_path: Path) -> None:
    outside = _mk(tmp_path.parent, tmp_path.name + "_outside")
    update_cards(outside, ObsidianizeConfig())
    _mk(tmp_path, "docs")
    update_cards(tmp_path, ObsidianizeConfig())

    summary = cleanup_excluded_artifacts(tmp_path, ["../" + outside.name, "missing", ""])
    # traversal/missing ignored; root cleaned only
    assert ("../" + outside.name) not in " ".join(summary.removed)
    assert (outside / (outside.name + ".md")).exists()
    assert not (tmp_path / (tmp_path.name + ".md")).exists()


def test_obs_scan_reports_notes_count(tmp_path: Path) -> None:
    _mk(tmp_path, "docs")
    _mk(tmp_path, "foreign")
    update_cards(tmp_path, ObsidianizeConfig())
    docs = tmp_path / "docs"
    (docs / "docs_обзор.md").write_text(
        "---\ntype: обзор\ngenerated: 2026-01-01 10:00\nmodel: m\n---\n\nОбзор\n",
        encoding="utf-8",
    )
    # foreign card is not ours: must not be counted as deletable notes
    foreign_dir = tmp_path / "foreign"
    (foreign_dir / "foreign.md").write_text("# чужая заметка\n", encoding="utf-8")
    (foreign_dir / "foreign_заметки.md").unlink()
    app = _ui_app(tmp_path)

    r = app.obs_scan(str(tmp_path))
    by_rel = {f["rel"]: f for f in r["folders"]}
    assert by_rel["docs"]["notes_count"] == 3  # card + notes + review
    assert by_rel["foreign"]["notes_count"] == 0
    assert by_rel[""]["notes_count"] == 2  # root card + root notes


def test_cleanup_ui_bridge(tmp_path: Path) -> None:
    _mk(tmp_path, "docs")
    update_cards(tmp_path, ObsidianizeConfig())
    app = _ui_app(tmp_path)
    docs = tmp_path / "docs"

    dry = app.obs_cleanup_excluded(
        {"path": str(tmp_path), "rels": ["docs"], "protect": [], "dry_run": True}
    )
    assert dry["ok"] is True and dry["count"] == 2
    assert (docs / "docs.md").exists()

    res = app.obs_cleanup_excluded({"path": str(tmp_path), "rels": ["docs"]})
    assert res["ok"] is True and res["count"] == 2
    assert not (docs / "docs.md").exists()
    assert not (docs / "docs_заметки.md").exists()

    bad = app.obs_cleanup_excluded({"path": str(tmp_path / "absent"), "rels": ["docs"]})
    assert bad["ok"] is False


def test_cleanup_ui_and_i18n_contract() -> None:
    root = Path(__file__).parent.parent
    web = root / "src" / "obsidianizer" / "web"
    html = (web / "app.html").read_text(encoding="utf-8")
    js = (web / "app.js").read_text(encoding="utf-8")
    i18n = (web / "i18n.js").read_text(encoding="utf-8")
    assert 'id="btnObsCleanup"' in html
    assert "function runObsCleanup" in js
    assert "obs_cleanup_excluded" in js
    assert 'btnObsCleanup' in js
    # unchecking a folder with notes asks once (single or batch)
    assert "function obsConfirmUncheck" in js
    assert "obsNotesCount" in js
    assert "obs.uncheck_confirm_one" in js
    assert "obs.uncheck_confirm_many" in js
    # the cleanup button shows a short summary, not a per-file list
    assert "r.removed || []).slice(0, 12)" not in js
    for key in (
        "obs.cleanup",
        "obs.cleanup_title",
        "obs.cleanup_none",
        "obs.cleanup_rescan",
        "obs.cleanup_nothing",
        "obs.cleanup_confirm",
        "obs.cleanup_done",
        "obs.cleanup_skipped",
        "obs.cleanup_failed",
        "obs.uncheck_confirm_one",
        "obs.uncheck_confirm_many",
    ):
        assert i18n.count(f'"{key}"') >= 2, key
