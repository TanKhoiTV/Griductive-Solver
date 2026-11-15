"""Tests for submission verification tool (tools/verify_submission.py)."""

from __future__ import annotations

import importlib.util
import zipfile
from pathlib import Path

_tool_path = Path(__file__).resolve().parent.parent / "tools" / "verify_submission.py"
_spec = importlib.util.spec_from_file_location("verify_submission", _tool_path)
_verify = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_verify)

check_naming_convention = _verify.check_naming_convention
check_pdf_video_link = _verify.check_pdf_video_link
load_trap_keywords = _verify.load_trap_keywords
verify_zip = _verify.verify_zip


def test_naming_convention_valid():
    """Valid student ID combinations must pass."""
    assert not check_naming_convention(Path("23120001"))[0]
    assert not check_naming_convention(Path("23120001_23120002.zip"))[0]
    assert not check_naming_convention(Path("21120001_21120002_21120003"))[0]


def test_naming_convention_invalid():
    """Non-conforming names must produce errors."""
    errs, _ = check_naming_convention(Path("Griductive-Solver"))
    assert len(errs) == 1
    assert "INVALID NAME" in errs[0]

    errs, _ = check_naming_convention(Path("project_final.zip"))
    assert len(errs) == 1


def test_pdf_video_link_google_drive():
    """Google Drive URLs in PDF bytes must pass."""
    pdf_sample = b"%PDF-1.4 ... /URI (https://drive.google.com/file/d/abc123xyz/view) ... %%EOF"
    errors, _ = check_pdf_video_link(pdf_sample)
    assert not errors


def test_pdf_video_link_youtube_rejected():
    """YouTube URLs without Google Drive must be rejected per §4.7."""
    pdf_sample = b"%PDF-1.4 ... /URI (https://youtube.com/watch?v=xyz123) ... %%EOF"
    errors, _ = check_pdf_video_link(pdf_sample)
    assert any("Google Drive link (not YouTube)" in err for err in errors)


def test_pdf_video_link_missing():
    """PDF with no links must report missing video link."""
    pdf_sample = b"%PDF-1.4 ... clean report text with no links ... %%EOF"
    errors, _ = check_pdf_video_link(pdf_sample)
    assert any("MISSING VIDEO LINK" in err for err in errors)


def test_load_trap_keywords(tmp_path: Path):
    """Keywords file should ignore comments and blanks."""
    trap_file = tmp_path / "traps.txt"
    trap_file.write_text("# Comment\n\nkeyword_one\n  keyword_two  \n# Another comment\n")
    keywords = load_trap_keywords(trap_file)
    assert keywords == ["keyword_one", "keyword_two"]


def test_verify_zip_complete(tmp_path: Path):
    """A clean submission zip with all deliverables must pass."""
    zip_path = tmp_path / "23120001_23120002.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("Source/main.py", "# main entry\n")
        zf.writestr("README.md", "# Griductive Solver\n")
        zf.writestr("requirements.txt", "pygame>=2.5.0\n")
        zf.writestr(
            "Report.pdf",
            b"%PDF-1.4 ... /URI (https://drive.google.com/file/d/test/view) ... %%EOF",
        )

    assert verify_zip(zip_path, trap_keywords=[])


def test_verify_zip_flags_forbidden_artifact(tmp_path: Path):
    """A zip containing .git, .venv, or __pycache__ must fail."""
    zip_path = tmp_path / "23120001_23120002.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("Source/main.py", "# main entry\n")
        zf.writestr("README.md", "# Griductive Solver\n")
        zf.writestr("requirements.txt", "pygame>=2.5.0\n")
        zf.writestr(
            "Report.pdf",
            b"%PDF-1.4 ... /URI (https://drive.google.com/file/d/test/view) ... %%EOF",
        )
        zf.writestr("Source/__pycache__/main.cpython-312.pyc", b"bytecode")

    assert not verify_zip(zip_path, trap_keywords=[])
