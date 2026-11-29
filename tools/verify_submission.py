#!/usr/bin/env python3
"""Submission Verification Tool - CSC14003 (Griductive Solver).

Performs automated pre-flight checks against assignment rubrics (§4.1, §4.7, §5):
1. Validates directory/zip structure (Source/main.py, README.md, requirements.txt, Report.pdf).
2. Validates submission naming convention (StudentID1_StudentID2_...).
3. Detects forbidden artifacts (__pycache__, .venv, .git, caches, temp files).
4. Verifies total package size is within the 20 MB cap.
5. Scans Report.pdf for valid demo video links (Google Drive, not YouTube).
6. Scans text files and PDF for watermarking trap keywords loaded from data.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

MAX_SIZE_BYTES: int = 20 * 1024 * 1024  # 20 MB cap per §5

STUDENT_ID_PATTERN: str = r"^\d{7,10}(_\d{7,10})*$"

FORBIDDEN_PATTERNS: tuple[str, ...] = (
    r"__pycache__",
    r"\.pytest_cache",
    r"\.mypy_cache",
    r"\.ruff_cache",
    r"\.venv",
    r"\bvenv\b",
    r"\.git\b",
    r"\.DS_Store",
    r"Thumbs\.db",
    r"\.pyc$",
    r"\.pyo$",
    r"\.swp$",
    r"~[^\/]*$",
)

REPO_IGNORE_NAMES: tuple[str, ...] = (
    ".git",
    ".venv",
    "venv",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
)

TEXT_EXTENSIONS: frozenset[str] = frozenset(
    {".md", ".py", ".tex", ".txt", ".json", ".html", ".toml", ".ini", ".yml", ".yaml"}
)


def load_trap_keywords(trap_file: Path | None = None) -> list[str]:
    """Loads trap keywords from an external data file.

    Starts empty if the file is absent or contains only comments/blanks.
    """
    if trap_file is None:
        trap_file = Path(__file__).resolve().parent / "trap_keywords.txt"

    if not trap_file.exists():
        return []

    keywords: list[str] = []
    try:
        content = trap_file.read_text(encoding="utf-8", errors="ignore")
        for line in content.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                keywords.append(line)
    except Exception as exc:
        print(f"  [!] Note: Could not read trap keyword file ({exc}).")
    return keywords


def check_naming_convention(target: Path, is_repo: bool = False) -> tuple[list[str], list[str]]:
    """Validates the package name format: StudentID1_StudentID2_... (§5)."""
    errors: list[str] = []
    warnings: list[str] = []

    name = target.stem if target.suffix.lower() == ".zip" or target.is_file() else target.name

    if is_repo:
        warnings.append(
            f"NOTE: Target '{name}' is a git repository working directory; "
            "skipping StudentID packaging name check in pre-flight mode."
        )
        return errors, warnings

    if not re.match(STUDENT_ID_PATTERN, name):
        errors.append(
            f"INVALID NAME: '{target.name}' does not match course naming convention "
            f"'StudentID1_StudentID2_...' (expected digits separated by underscores)."
        )

    return errors, warnings


def check_directory_structure(root_dir: Path, is_repo: bool = False) -> tuple[list[str], list[str]]:
    """Validates required files in a directory target."""
    errors: list[str] = []
    warnings: list[str] = []

    has_main = (root_dir / "Source" / "main.py").exists() or (root_dir / "main.py").exists()
    if not has_main:
        errors.append("MISSING: Entry point 'main.py' (expected in Source/main.py or main.py).")

    if not (root_dir / "README.md").exists():
        errors.append("MISSING: 'README.md' at project root.")

    if not (root_dir / "requirements.txt").exists():
        errors.append("MISSING: 'requirements.txt' at project root.")

    report_candidates = [
        root_dir / "Report.pdf",
        root_dir / "Report" / "Report.pdf",
        root_dir / "report" / "Report.pdf",
        root_dir / "report" / "main.pdf",
    ]
    has_report = any(p.exists() for p in report_candidates)

    if not has_report:
        msg = (
            "MISSING: 'Report.pdf' not found. "
            "(Compile LaTeX report to PDF in Report/ before submitting)."
        )
        if is_repo:
            warnings.append(f"WARNING: {msg}")
        else:
            errors.append(msg)

    return errors, warnings


def _is_repo_ignored(rel_str: str) -> bool:
    """Checks whether a relative path is part of local development caches/environments."""
    return (
        rel_str in REPO_IGNORE_NAMES
        or any(rel_str.startswith(name + "/") for name in REPO_IGNORE_NAMES)
        or "__pycache__" in rel_str
        or rel_str.endswith((".pyc", ".pyo"))
    )


def check_directory_forbidden_artifacts(
    root_dir: Path, is_repo: bool = False
) -> tuple[list[str], list[str]]:
    """Scans for unwanted cache and virtualenv files in a directory."""
    errors: list[str] = []
    warnings: list[str] = []

    for path in root_dir.rglob("*"):
        rel_str = str(path.relative_to(root_dir)).replace("\\", "/")

        if is_repo and _is_repo_ignored(rel_str):
            continue

        for pattern in FORBIDDEN_PATTERNS:
            if re.search(pattern, rel_str, re.IGNORECASE):
                errors.append(f"FORBIDDEN ARTIFACT: {rel_str}")
                break

    if is_repo:
        if (root_dir / ".venv").exists() or (root_dir / "venv").exists():
            warnings.append(
                "NOTE: Local virtual environment (.venv) detected; "
                "ignored in pre-flight mode. Ensure it is excluded when creating the .zip."
            )

    return errors, warnings


def check_directory_size(root_dir: Path, is_repo: bool = False) -> tuple[int, bool]:
    """Calculates directory size, excluding local development caches when in pre-flight mode."""
    total_bytes = 0
    for path in root_dir.rglob("*"):
        if not path.is_file():
            continue
        rel_str = str(path.relative_to(root_dir)).replace("\\", "/")
        if is_repo and _is_repo_ignored(rel_str):
            continue
        try:
            total_bytes += path.stat().st_size
        except OSError:
            pass
    return total_bytes, total_bytes <= MAX_SIZE_BYTES


def scan_directory_traps(
    root_dir: Path, trap_keywords: list[str], is_repo: bool = False
) -> list[str]:
    """Scans text and PDF files in a directory for trap keywords."""
    if not trap_keywords:
        return []

    traps_found: list[str] = []
    for path in root_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.name in ("verify_submission.py", "trap_keywords.txt"):
            continue

        rel_str = str(path.relative_to(root_dir)).replace("\\", "/")
        if is_repo and _is_repo_ignored(rel_str):
            continue

        ext = path.suffix.lower()
        if ext in TEXT_EXTENSIONS or ext == ".pdf":
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
                for trap in trap_keywords:
                    if re.search(trap, content, re.IGNORECASE):
                        rel_p = path.relative_to(root_dir)
                        traps_found.append(f"CRITICAL: Found trap keyword '{trap}' in {rel_p}!")
            except Exception:
                pass
    return traps_found


def extract_urls_from_bytes(data: bytes) -> list[str]:
    """Extracts URLs from raw binary or text data."""
    url_pattern = rb"https?://[a-zA-Z0-9_.\-~/:?#\[\]@!$&\'()*+,;=%]+"
    matches = re.findall(url_pattern, data)
    urls = []
    for m in matches:
        try:
            urls.append(m.decode("utf-8", errors="ignore"))
        except Exception:
            pass
    return urls


def _extract_pdf_urls(pdf_bytes: bytes) -> list[str]:
    """Extracts URLs from a PDF using raw bytes, pdftotext, and annotation URIs."""
    urls = extract_urls_from_bytes(pdf_bytes)

    # pdftotext exposes URLs that are stored as normal page text, including
    # XeLaTeX \\url output that is not visible to a raw-byte scan.
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(pdf_bytes)
            temp_path = tmp.name
        result = subprocess.run(
            ["pdftotext", "-layout", temp_path, "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if result.returncode == 0 and result.stdout:
            urls.extend(extract_urls_from_bytes(result.stdout.encode("utf-8", "ignore")))
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        pass
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass

    # Also inspect PDF annotation dictionaries for /URI entries (both raw and FlateDecode streams).
    for match in re.finditer(rb"/URI\s*\(([^)]+)\)", pdf_bytes):
        try:
            urls.append(match.group(1).decode("utf-8", "ignore"))
        except Exception:
            pass

    for stream_match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.DOTALL):
        raw_stream = stream_match.group(1)
        try:
            decompressed = zlib.decompress(raw_stream)
        except zlib.error:
            continue
        urls.extend(extract_urls_from_bytes(decompressed))
        for uri_match in re.finditer(rb"/URI\s*\(([^)]+)\)", decompressed):
            try:
                urls.append(uri_match.group(1).decode("utf-8", "ignore"))
            except Exception:
                pass

    seen: set[str] = set()
    unique: list[str] = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique


def check_pdf_video_link(pdf_bytes: bytes) -> tuple[list[str], list[str]]:
    """Checks that Report.pdf contains a valid video link per §4.7 and §5."""
    errors: list[str] = []
    warnings: list[str] = []

    urls = _extract_pdf_urls(pdf_bytes)
    if not urls:
        errors.append("MISSING VIDEO LINK: No URLs found inside Report.pdf (§4.7, §5).")
        return errors, warnings

    drive_urls = [u for u in urls if "drive.google.com" in u or "docs.google.com" in u]
    youtube_urls = [u for u in urls if "youtube.com" in u or "youtu.be" in u]

    if youtube_urls and not drive_urls:
        errors.append(
            "INVALID VIDEO LINK: Found YouTube link in Report.pdf, but §4.7 explicitly "
            "requires a Google Drive link (not YouTube)."
        )
    elif not drive_urls:
        warnings.append(
            f"CHECK VIDEO LINK: Found URLs in Report.pdf ({len(urls)} detected), but none "
            "explicitly match 'drive.google.com'. Ensure a Google Drive link is present (§4.7)."
        )

    return errors, warnings


def verify_zip(zip_path: Path, trap_keywords: list[str]) -> bool:
    """Verifies a submission zip package."""
    print("==================================================")
    print(f"[*] Verifying Submission ZIP: {zip_path.name}")
    print("==================================================")

    all_ok = True

    # 1. Package Name Format
    print("\n[1/6] Checking Package Name Format (StudentID1_StudentID2_...)...")
    name_errors, name_warnings = check_naming_convention(zip_path, is_repo=False)
    for err in name_errors:
        print(f"  [X] {err}")
        all_ok = False
    for warn in name_warnings:
        print(f"  [!] {warn}")
    if not name_errors:
        print("  [✓] Package naming convention passed.")

    # 2. Package Size Check
    print("\n[2/6] Verifying Package Size (< 20 MB)...")
    size_bytes = zip_path.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    if size_bytes <= MAX_SIZE_BYTES:
        print(f"  [✓] Total Size: {size_mb:.2f} MB (within 20 MB limit).")
    else:
        print(
            f"  [X] Total Size: {size_mb:.2f} MB "
            "(EXCEEDS 20 MB limit! Must host on Google Drive per §5)."
        )
        all_ok = False

    # Inspect zip contents
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            file_names = zf.namelist()

            prefix = ""
            first_slash = file_names[0].find("/") if file_names else -1
            if first_slash != -1:
                candidate_prefix = file_names[0][: first_slash + 1]
                if all(name.startswith(candidate_prefix) for name in file_names):
                    prefix = candidate_prefix

            rel_names = {name[len(prefix) :].rstrip("/") for name in file_names}

            # 3. Structure Check
            print("\n[3/6] Checking Required Files Structure...")
            has_main = "Source/main.py" in rel_names or "main.py" in rel_names
            has_readme = "README.md" in rel_names
            has_reqs = "requirements.txt" in rel_names
            report_name = next(
                (n for n in file_names if n.endswith("Report.pdf") or n.endswith("main.pdf")),
                None,
            )

            struct_errors = []
            if not has_main:
                struct_errors.append("MISSING: 'Source/main.py' or 'main.py' inside archive.")
            if not has_readme:
                struct_errors.append("MISSING: 'README.md' inside archive.")
            if not has_reqs:
                struct_errors.append("MISSING: 'requirements.txt' inside archive.")
            if not report_name:
                struct_errors.append("MISSING: 'Report.pdf' inside archive.")

            if struct_errors:
                for err in struct_errors:
                    print(f"  [X] {err}")
                all_ok = False
            else:
                print("  [✓] Required structure passed.")

            # 4. Forbidden Artifacts
            print(
                "\n[4/6] Scanning for Forbidden Artifacts (__pycache__, .venv, .git, temp files)..."
            )
            artifact_issues = []
            for name in file_names:
                clean_name = name[len(prefix) :]
                for pattern in FORBIDDEN_PATTERNS:
                    if re.search(pattern, clean_name, re.IGNORECASE):
                        artifact_issues.append(f"FORBIDDEN ARTIFACT: {clean_name}")
                        break

            if artifact_issues:
                for a in artifact_issues[:10]:
                    print(f"  [X] {a}")
                if len(artifact_issues) > 10:
                    print(f"  ... and {len(artifact_issues) - 10} more.")
                all_ok = False
            else:
                print("  [✓] No forbidden artifacts detected.")

            # 5. Demo Video Link in Report.pdf
            print("\n[5/6] Checking Demo Video URL in Report.pdf (§4.7, §5)...")
            if report_name:
                pdf_data = zf.read(report_name)
                video_errors, video_warnings = check_pdf_video_link(pdf_data)
                for err in video_errors:
                    print(f"  [X] {err}")
                    all_ok = False
                for warn in video_warnings:
                    print(f"  [!] {warn}")
                if not video_errors and not video_warnings:
                    print("  [✓] Demo video link verified in Report.pdf.")
            else:
                print("  [!] Skipped: Report.pdf not found in archive.")

            # 6. Prompt-Injection Trap Keywords
            print(f"\n[6/6] Scanning for Trap Keywords ({len(trap_keywords)} configured)...")
            trap_issues = []
            if trap_keywords:
                for name in file_names:
                    clean_name = name[len(prefix) :]
                    ext = Path(clean_name).suffix.lower()
                    if ext in TEXT_EXTENSIONS or ext == ".pdf":
                        try:
                            content = zf.read(name).decode("utf-8", errors="ignore")
                            for trap in trap_keywords:
                                if re.search(trap, content, re.IGNORECASE):
                                    trap_issues.append(
                                        f"CRITICAL: Found trap keyword '{trap}' in {clean_name}!"
                                    )
                        except Exception:
                            pass

            if trap_issues:
                for t in trap_issues:
                    print(f"  [X] {t}")
                all_ok = False
            else:
                print("  [✓] Clean! No trap keywords detected in archive.")

    except Exception as exc:
        print(f"  [X] ERROR reading ZIP file: {exc}")
        return False

    print("\n==================================================")
    if all_ok:
        print(">>> RESULT: ALL CHECKS PASSED. Archive is ready for submission!")
    else:
        print(">>> RESULT: FAILED CHECKS. Please resolve the above issues before submitting.")
    print("==================================================")
    return all_ok


def verify_directory(root_dir: Path, trap_keywords: list[str], strict: bool = False) -> bool:
    """Verifies a submission directory or git working copy."""
    print("==================================================")
    print(f"[*] Running Pre-Flight Verification on: {root_dir}")
    print("==================================================")

    all_ok = True
    is_git_repo = (root_dir / ".git").exists()

    # 1. Package Name Format
    print("\n[1/6] Checking Package Name Format (StudentID1_StudentID2_...)...")
    name_errors, name_warnings = check_naming_convention(
        root_dir, is_repo=is_git_repo and not strict
    )
    for err in name_errors:
        print(f"  [X] {err}")
        all_ok = False
    for warn in name_warnings:
        print(f"  [!] {warn}")
    if not name_errors and not name_warnings:
        print("  [✓] Package naming convention passed.")

    # 2. Package Size Check
    print("\n[2/6] Verifying Total Size (< 20 MB)...")
    total_bytes, size_ok = check_directory_size(root_dir, is_repo=is_git_repo and not strict)
    size_mb = total_bytes / (1024 * 1024)
    if size_ok:
        print(f"  [✓] Total Size: {size_mb:.2f} MB (within 20 MB limit).")
    else:
        print(
            f"  [X] Total Size: {size_mb:.2f} MB "
            "(EXCEEDS 20 MB limit! Must host on Google Drive per §5)."
        )
        all_ok = False

    # 3. Structure Check
    print("\n[3/6] Checking Required Files Structure...")
    struct_errors, struct_warnings = check_directory_structure(
        root_dir, is_repo=is_git_repo and not strict
    )
    for err in struct_errors:
        print(f"  [X] {err}")
        all_ok = False
    for warn in struct_warnings:
        print(f"  [!] {warn}")
    if not struct_errors and not struct_warnings:
        print("  [✓] Required structure passed.")

    # 4. Forbidden Artifacts
    print("\n[4/6] Scanning for Forbidden Artifacts (__pycache__, .venv, .git, temp files)...")
    artifact_errors, artifact_warnings = check_directory_forbidden_artifacts(
        root_dir, is_repo=is_git_repo and not strict
    )
    for err in artifact_errors:
        print(f"  [X] {err}")
        all_ok = False
    for warn in artifact_warnings:
        print(f"  [!] {warn}")
    if not artifact_errors:
        print("  [✓] No forbidden artifacts detected.")

    # 5. Demo Video Link in Report.pdf
    print("\n[5/6] Checking Demo Video URL in Report.pdf (§4.7, §5)...")
    report_candidates = [
        root_dir / "Report.pdf",
        root_dir / "Report" / "Report.pdf",
        root_dir / "report" / "Report.pdf",
        root_dir / "report" / "main.pdf",
    ]
    report_path = next((p for p in report_candidates if p.exists()), None)
    if report_path:
        pdf_data = report_path.read_bytes()
        video_errors, video_warnings = check_pdf_video_link(pdf_data)
        for err in video_errors:
            print(f"  [X] {err}")
            all_ok = False
        for warn in video_warnings:
            print(f"  [!] {warn}")
        if not video_errors and not video_warnings:
            print("  [✓] Demo video link verified in Report.pdf.")
    else:
        if is_git_repo and not strict:
            print("  [!] Skipped: Report.pdf not generated yet in development tree.")
        else:
            print("  [X] MISSING: Report.pdf not found.")
            all_ok = False

    # 6. Prompt-Injection Trap Keywords
    print(f"\n[6/6] Scanning for Trap Keywords ({len(trap_keywords)} configured)...")
    trap_issues = scan_directory_traps(root_dir, trap_keywords, is_repo=is_git_repo and not strict)
    if trap_issues:
        for t in trap_issues:
            print(f"  [X] {t}")
        all_ok = False
    else:
        print("  [✓] Clean! No trap keywords detected in project tree.")

    print("\n==================================================")
    if all_ok:
        print(">>> RESULT: ALL CHECKS PASSED. Ready for packaging!")
    else:
        print(">>> RESULT: FAILED CHECKS. Please resolve the above issues.")
    print("==================================================")
    return all_ok


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Submission verification tool for Griductive Solver (CSC14003)."
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Path to project directory or submission .zip file (default: current directory).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help=(
            "Enforce all packaging rules (including Report.pdf presence and "
            "StudentID naming) even on git repository directories."
        ),
    )
    parser.add_argument(
        "--trap-file",
        type=Path,
        default=None,
        help="Path to custom trap keywords data file (default: tools/trap_keywords.txt).",
    )

    args = parser.parse_args()
    target_path = Path(args.target).resolve()

    if not target_path.exists():
        print(f"ERROR: Target path does not exist: {target_path}")
        return 1

    trap_keywords = load_trap_keywords(args.trap_file)

    if target_path.is_file() and target_path.suffix.lower() == ".zip":
        success = verify_zip(target_path, trap_keywords)
    elif target_path.is_dir():
        success = verify_directory(target_path, trap_keywords, strict=args.strict)
    else:
        print(f"ERROR: Unsupported target type '{target_path}'. Must be a directory or .zip file.")
        return 1

    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
