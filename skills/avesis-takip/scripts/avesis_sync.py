#!/usr/bin/env python3
"""
YTÜ AVESİS Doküman & Ödev Takip Aracı (avesis-takip)
- Claude Code, Codex ve Antigravity ile uyumlu, sıfır zorunlu dış bağımlılıklı yerel CLI.
- Kullanıcı verileri ve şifreler varsayılan olarak ~/.avesis-takip/ altında tutulur
  (AVESIS_DATA_DIR ortam değişkeni ile özelleştirilebilir).
"""

from __future__ import annotations

import argparse
import html as html_lib
import http.cookiejar
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(os.environ.get("AVESIS_DATA_DIR") or (Path.home() / ".avesis-takip")).expanduser()
CONFIG_PATH = DATA_DIR / "dersler.json"
SECRETS_PATH = DATA_DIR / "secrets.json"
STATE_PATH = DATA_DIR / "durum.json"
DOWNLOADS_DIR = DATA_DIR / "downloads"

PROJECT_KEYWORDS = (
    "ödev", "odev", "homework", "assignment",
    "proje ödevi", "proje odevi", "proje konusu", "proje yönerge", "proje yonerge",
    "proje rapor", "dönem projesi", "donem projesi", "term project", "term paper",
    "project assignment", "project description", "project report", "project guideline",
    "project topic", "case study", "vaka",
    "hw1", "hw2", "hw3", "hw4", "hw5", "hw_", "hw-", " hw ",
)

OFFICE_WORD_EXTS = {".doc", ".docx", ".rtf"}
OFFICE_PPT_EXTS = {".ppt", ".pptx"}
OFFICE_EXCEL_EXTS = {".xls", ".xlsx"}
ARCHIVE_EXTS = {".zip", ".rar", ".7z"}

TR_MONTHS = {
    "ocak": 1, "şubat": 2, "subat": 2, "mart": 3, "nisan": 4,
    "mayıs": 5, "mayis": 5, "haziran": 6, "temmuz": 7, "ağustos": 8,
    "agustos": 8, "eylül": 9, "eylul": 9, "ekim": 10, "kasım": 11,
    "kasim": 11, "aralık": 12, "aralik": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalize_avesis_url(url: str) -> str:
    url = url.strip()
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.rstrip("/")
    # Strip trailing tab segments (/documents, /dokumanlar, /yayinlar, etc. — even if repeated)
    tab_re = re.compile(
        r"/(dokumanlar|documents|duyurular|announcements|yayinlar|publications|egitim|education|dersler|courses|projeler|projects|iletisim|contact)$",
        re.I,
    )
    while tab_re.search(path):
        path = tab_re.sub("", path).rstrip("/")
    normalized_path = f"{path}/dokumanlar"
    return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, normalized_path, "", "", ""))


def make_opener() -> urllib.request.OpenerDirector:
    cj = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64)")]
    return opener


def strip_tags(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def sanitize_filename(name: str) -> str:
    name = html_lib.unescape(name).strip()
    name = re.sub(r'[<>:"/\\|?*]', "_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name or "dosya"


def parse_dokumanlar(page_html: str, base_url: str) -> list[dict]:
    items = []
    parts = page_html.split('<div class="item-head">')[1:]
    for p in parts:
        head, _, rest = p.partition('<div class="item-body">')
        body = rest.split('<div class="item-head">')[0].split('id="passwordModal"')[0]

        title_m = re.search(r'<i class="icon oi-plus"></i><span>(.*?)</span>', head, re.S)
        badge_m = re.search(r'class="badge[^"]*">(.*?)</span>', head, re.S)
        date_m = re.findall(r"<span>(\d{1,2}\.\d{1,2}\.\d{4})</span>", head)

        title = strip_tags(title_m.group(1)) if title_m else ""
        badge = strip_tags(badge_m.group(1)) if badge_m else ""
        pub_date = date_m[0] if date_m else ""
        body_no_files = re.sub(r'<div class="pad-1">.*?</div>', "", body, flags=re.S | re.I)
        description = strip_tags(body_no_files)[:4000]
        body_text = strip_tags(body)[:1200]

        files = []
        for a_match in re.finditer(
            r'<a\b([^>]*href="([^"]*downloadfile[^"]*)"[^>]*)>(.*?)</a>', body, re.S | re.I
        ):
            attrs, href, inner = a_match.group(1), html_lib.unescape(a_match.group(2)), a_match.group(3)
            dc_m = re.search(r'data-content="([^"]+)"', inner)
            fname = strip_tags(dc_m.group(1)) if dc_m else strip_tags(inner)
            if not fname:
                continue
            full_url = urllib.parse.urljoin(base_url, href)
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(full_url).query)
            file_key = qs.get("key", [full_url])[0]
            ann_id = qs.get("announcementId", [""])[0]
            locked = ("fa-lock" in inner) or ("asyncmodal" in attrs.lower())
            files.append({
                "key": file_key,
                "announcement_id": ann_id,
                "filename": fname,
                "url": full_url,
                "locked": locked,
            })

        items.append({
            "title": title,
            "badge": badge,
            "date": pub_date,
            "description": description,
            "body_text": body_text,
            "files": files,
        })
    return items


def matches_course(item: dict, keywords: list[str]) -> bool:
    if not keywords:
        return True
    haystack = " ".join([
        item.get("title", ""),
        item.get("body_text", ""),
        " ".join(f["filename"] for f in item.get("files", [])),
    ]).lower()
    return any(kw.lower() in haystack for kw in keywords)


def classify_item(item: dict, filename: str, course_name: str = "") -> str:
    badge = item.get("badge", "").lower()
    if any(k in badge for k in ("ödev", "odev", "proje", "homework", "assignment")):
        return "proje"
    text = f"{item.get('title', '')} {filename}".lower()
    for strip_phrase in (course_name.lower(), "project management", "proje yönetimi", "proje yonetimi"):
        if strip_phrase:
            text = text.replace(strip_phrase, " ")
    if any(k in text for k in PROJECT_KEYWORDS):
        return "proje"
    if not any(ln in text for ln in ("lecture note", "ders not", "chapter", "week", "slayt", "slide")):
        if re.search(r"\b(proje|project)\b", text):
            return "proje"
    return "ders_notu"


def make_project_folder_name(title: str, course_code: str, course_name: str) -> str:
    """Proje/ödev başlığından temiz bir alt klasör adı üretir (ders kodu/adı önekini temizler)."""
    cleaned = title.strip()
    for pat in (
        re.escape(course_code),
        re.escape(course_code[:3] + " " + course_code[3:]) if len(course_code) > 3 else "",
        re.escape(course_name),
        r"\bIIE\b",
    ):
        if pat:
            cleaned = re.sub(pat, "", cleaned, flags=re.I)
    cleaned = re.sub(r"^[\s\-–—:|/]+|[\s\-–—:|/]+$", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return sanitize_filename(cleaned or title or "Proje")[:80]


def has_meaningful_description(item: dict) -> bool:
    desc = (item.get("description") or "").strip()
    if len(desc) < 15:
        return False
    title_norm = re.sub(r"\W+", "", (item.get("title") or "").lower())
    desc_norm = re.sub(r"\W+", "", desc.lower())
    return desc_norm != title_norm


def extract_deadline(item: dict) -> str | None:
    text = f"{item.get('title', '')} {item.get('description', '')} {item.get('body_text', '')}"
    lower = text.lower()
    if not any(k in lower for k in ("teslim", "deadline", "son tarih", "due", "submit", "bitiş", "bitis")):
        return None
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](20\d{2})", text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    m2 = re.search(r"(\d{1,2})\s+([A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(20\d{2})", text)
    if m2:
        d = int(m2.group(1))
        mo = TR_MONTHS.get(m2.group(2).lower())
        y = int(m2.group(3))
        if mo and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    # English format: December 4, 2026
    m3 = re.search(r"([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})", text)
    if m3:
        mo = TR_MONTHS.get(m3.group(1).lower())
        d = int(m3.group(2))
        y = int(m3.group(3))
        if mo and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return None


def download_avesis_file(opener: urllib.request.OpenerDirector, file_info: dict, password: str | None, dest_dir: Path) -> tuple[Path | None, str]:
    url = file_info["url"]
    dest_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(file_info["filename"])
    dest_path = dest_dir / safe_name

    try:
        resp = opener.open(url, timeout=30)
        ctype = (resp.headers.get("Content-Type") or "").lower()
        raw = resp.read()

        if "text/html" not in ctype and "application/json" not in ctype and len(raw) > 0:
            dest_path.write_bytes(raw)
            return dest_path, "ok"

        body = raw.decode("utf-8", "replace")
        token_m = re.search(r'name="__RequestVerificationToken"[^>]*value="([^"]+)"', body)
        if not token_m:
            return None, "error:no_csrf_token"
        if not password:
            return None, "wrong_password"

        post_data = urllib.parse.urlencode({
            "__RequestVerificationToken": token_m.group(1),
            "Password": password,
        }).encode("utf-8")
        req = urllib.request.Request(url, data=post_data, method="POST")
        resp2 = opener.open(req, timeout=30)
        ctype2 = (resp2.headers.get("Content-Type") or "").lower()
        raw2 = resp2.read()

        if "application/json" in ctype2:
            payload = json.loads(raw2.decode("utf-8", "replace"))
            if not payload.get("success") or not payload.get("redirectUrl"):
                return None, "wrong_password"
            resp3 = opener.open(payload["redirectUrl"], timeout=60)
            dest_path.write_bytes(resp3.read())
            return dest_path, "ok"

        if "text/html" not in ctype2 and len(raw2) > 0:
            dest_path.write_bytes(raw2)
            return dest_path, "ok"

        return None, "wrong_password"
    except Exception as e:
        return None, f"error:{e}"


def extract_archive(archive_path: Path, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = archive_path.suffix.lower()
    if ext == ".zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(out_dir)
    else:
        extracted_ok = False
        last_err = ""
        for cmd in (
            ["tar", "-xf", str(archive_path), "-C", str(out_dir)],
            ["7z", "x", "-y", f"-o{out_dir}", str(archive_path)],
            ["unrar", "x", "-y", str(archive_path), str(out_dir) + os.sep],
        ):
            if not shutil.which(cmd[0]):
                continue
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if res.returncode == 0:
                extracted_ok = True
                break
            last_err = res.stderr.strip() or res.stdout.strip()
        if not extracted_ok:
            raise RuntimeError(f"archive extract failed: {last_err or 'no extractor (tar/7z/unrar)'}")
    return [p for p in out_dir.rglob("*") if p.is_file() and not p.name.startswith("~$") and "__MACOSX" not in p.parts]


def convert_office_to_pdf(src_path: Path) -> tuple[Path, bool, str | None]:
    ext = src_path.suffix.lower()
    if ext not in (OFFICE_WORD_EXTS | OFFICE_PPT_EXTS | OFFICE_EXCEL_EXTS):
        return src_path, False, None

    pdf_path = src_path.with_suffix(".pdf")
    if pdf_path.exists():
        return pdf_path, True, None

    # 1. Windows native MS Office COM
    if sys.platform == "win32":
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                abs_src = str(src_path.resolve())
                abs_pdf = str(pdf_path.resolve())
                if ext in OFFICE_WORD_EXTS:
                    app = win32com.client.DispatchEx("Word.Application")
                    app.Visible = False
                    app.DisplayAlerts = 0
                    try:
                        doc = app.Documents.Open(abs_src, ReadOnly=True)
                        doc.SaveAs(abs_pdf, FileFormat=17)
                        doc.Close(False)
                    finally:
                        app.Quit()
                elif ext in OFFICE_PPT_EXTS:
                    app = win32com.client.DispatchEx("PowerPoint.Application")
                    try:
                        pres = app.Presentations.Open(abs_src, ReadOnly=True, Untitled=False, WithWindow=False)
                        pres.SaveAs(abs_pdf, 32)
                        pres.Close()
                    finally:
                        app.Quit()
                elif ext in OFFICE_EXCEL_EXTS:
                    app = win32com.client.DispatchEx("Excel.Application")
                    app.Visible = False
                    app.DisplayAlerts = False
                    try:
                        wb = app.Workbooks.Open(abs_src, ReadOnly=True)
                        wb.ExportAsFixedFormat(0, abs_pdf)
                        wb.Close(False)
                    finally:
                        app.Quit()
            finally:
                pythoncom.CoUninitialize()
            if pdf_path.exists() and pdf_path.stat().st_size > 0:
                return pdf_path, True, None
        except Exception:
            pass

    # 2. Cross-platform LibreOffice fallback
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            res = subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(src_path.parent), str(src_path)],
                capture_output=True, text=True, timeout=120
            )
            if res.returncode == 0 and pdf_path.exists() and pdf_path.stat().st_size > 0:
                return pdf_path, True, None
        except Exception as e:
            return src_path, False, str(e)

    return src_path, False, "no_pdf_converter_installed"


def detect_icloud_root() -> Path | None:
    """macOS ve Windows (iCloud for Windows) için yerel iCloud Drive kök klasörünü bulur."""
    candidates = [
        Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs",  # macOS
        Path.home() / "iCloudDrive",                                           # Windows (iCloud for Windows)
        Path.home() / "iCloud Drive",                                          # Alternatif adlandırma
    ]
    for p in candidates:
        if p.exists() and p.is_dir():
            return p
    return None


def cmd_status(args) -> None:
    cfg = load_json(CONFIG_PATH, None)
    icloud = detect_icloud_root()
    print(json.dumps({
        "initialized": cfg is not None,
        "data_dir": str(DATA_DIR),
        "config_path": str(CONFIG_PATH),
        "storage_mode": cfg.get("storage_mode") if cfg else None,
        "active_semester": cfg.get("active_semester") if cfg else None,
        "icloud_detected": str(icloud) if icloud else None,
    }, ensure_ascii=False, indent=2))


def cmd_init(args) -> None:
    cfg = load_json(CONFIG_PATH, {})
    cfg["storage_mode"] = args.storage_mode
    local_root = args.local_root_dir or cfg.get("local_root_dir", "")
    if args.storage_mode == "icloud" and not local_root:
        detected = detect_icloud_root()
        if not detected:
            print(json.dumps({
                "error": "icloud_not_found",
                "message": "iCloud Drive klasörü otomatik bulunamadı (macOS: ~/Library/Mobile Documents/com~apple~CloudDocs, Windows: ~/iCloudDrive). iCloud kuruluysa --local-root-dir ile yolu verebilirsin.",
            }, ensure_ascii=False))
            sys.exit(1)
        root_name = args.drive_root_name or "YTÜ"
        local_root = str(detected / root_name)
    cfg["local_root_dir"] = local_root
    cfg["drive_root_id"] = args.drive_root_id or cfg.get("drive_root_id", "")
    cfg["drive_root_name"] = args.drive_root_name or cfg.get("drive_root_name", "YTÜ")
    cfg.setdefault("subfolder_names", {"ders_notu": "Ders Notları", "proje": "Projeler"})
    sem_name = args.semester or cfg.get("active_semester", "1. Dönem")
    cfg["active_semester"] = sem_name
    sems = cfg.setdefault("semesters", {})
    sem = sems.setdefault(sem_name, {"start_date": args.start_date, "drive_folder_id": "", "courses": []})
    if args.start_date:
        sem["start_date"] = args.start_date
    save_json(CONFIG_PATH, cfg)
    if not SECRETS_PATH.exists():
        save_json(SECRETS_PATH, {})
    print(json.dumps({
        "ok": True,
        "data_dir": str(DATA_DIR),
        "storage_mode": args.storage_mode,
        "local_root_dir": local_root,
        "semester": sem_name,
    }, ensure_ascii=False))


def cmd_sync(args) -> None:
    cfg = load_json(CONFIG_PATH, None)
    if not cfg:
        print(json.dumps({"error": "not_initialized", "message": "Önce kurulum yapılmalı (init / add-course)."}, ensure_ascii=False))
        sys.exit(1)

    secrets = load_json(SECRETS_PATH, {})
    state = load_json(STATE_PATH, {"processed": {}})
    processed: dict = state.setdefault("processed", {})

    semester_name = args.semester or cfg.get("active_semester")
    sem = cfg.get("semesters", {}).get(semester_name)
    if not sem:
        print(json.dumps({"error": f"Semester not found: {semester_name}"}, ensure_ascii=False))
        sys.exit(1)

    sem_start_str = sem.get("start_date", "")
    sem_start = datetime.strptime(sem_start_str, "%Y-%m-%d").date() if sem_start_str else None

    opener = make_opener()
    report = {
        "semester": semester_name,
        "storage_mode": cfg.get("storage_mode", "gdrive"),
        "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "dry_run": args.dry_run,
        "courses": [],
        "staged_files": [],
        "errors": [],
    }

    for course in sem.get("courses", []):
        if not course.get("aktif", True):
            continue
        code = course["code"]
        if args.course and code.lower() != args.course.lower():
            continue

        url = normalize_avesis_url(course["avesis_url"])
        password = secrets.get(f"{semester_name}:{code}") or secrets.get(code)
        allow_older = bool(course.get("allow_older_notes", False))

        course_summary = {
            "code": code,
            "name": course["name"],
            "new_count": 0,
            "current_term_items": 0,
            "skipped_seen": 0,
            "skipped_old_term": 0,
            "skipped_wrong_pw": 0,
            "notice": None,
        }

        try:
            page_html = opener.open(url, timeout=25).read().decode("utf-8", "replace")
            items = parse_dokumanlar(page_html, url)
        except Exception as e:
            report["errors"].append({"course": code, "error": str(e)})
            report["courses"].append(course_summary)
            continue

        seen_filenames_in_course: set[str] = set()
        passed_cutoff = False
        for item in items:
            if not matches_course(item, course.get("keywords", [])):
                continue
            item_date = None
            if item.get("date"):
                try:
                    d_p, m_p, y_p = (int(x) for x in item["date"].split("."))
                    item_date = datetime(y_p, m_p, d_p).date()
                except Exception:
                    item_date = None
            if sem_start and not allow_older:
                if item_date is not None and item_date < sem_start:
                    passed_cutoff = True
                    course_summary["skipped_old_term"] += len(item["files"])
                    continue
                if item_date is None and passed_cutoff:
                    course_summary["skipped_old_term"] += len(item["files"])
                    continue

            course_summary["current_term_items"] += len(item["files"])
            desc_staged_for_item = False
            for f in item["files"]:
                state_id = f"{code}:{f['key']}"
                if state_id in processed:
                    course_summary["skipped_seen"] += 1
                    continue
                fname_lower = f["filename"].strip().lower()
                if fname_lower in seen_filenames_in_course:
                    course_summary["skipped_seen"] += 1
                    continue
                seen_filenames_in_course.add(fname_lower)

                category = classify_item(item, f["filename"], course["name"])
                deadline = extract_deadline(item) if category == "proje" else None
                project_folder = make_project_folder_name(item["title"], code, course["name"]) if category == "proje" else None
                is_split = bool(course.get("split_mode", False))
                needs_split = (category == "proje") and (not is_split)
                target_folder_id = (
                    (course.get("projeler_folder_id") if category == "proje" else course.get("ders_notlari_folder_id"))
                    if is_split else (course.get("drive_folder_id") if category != "proje" else "")
                )

                if args.mark_seen:
                    processed[state_id] = {
                        "course": code, "filename": f["filename"], "category": category,
                        "status": "marked_seen", "at": datetime.now().isoformat(timespec="seconds"),
                    }
                    course_summary["skipped_seen"] += 1
                    continue

                if args.dry_run:
                    course_summary["new_count"] += 1
                    report["staged_files"].append({
                        "state_id": state_id, "course": code, "course_name": course["name"],
                        "title": item["title"], "date": item["date"], "category": category,
                        "project_folder": project_folder,
                        "deadline": deadline, "filename": f["filename"],
                        "course_folder_id": course.get("drive_folder_id", ""),
                        "needs_split": needs_split, "target_folder_id": target_folder_id, "local_path": None,
                    })
                    continue

                dl_dir = DOWNLOADS_DIR / code / f["key"][:8]
                dl_path, status = download_avesis_file(opener, f, password, dl_dir)
                if status == "wrong_password":
                    course_summary["skipped_wrong_pw"] += 1
                    continue
                if status != "ok" or not dl_path:
                    report["errors"].append({"course": code, "file": f["filename"], "error": status})
                    continue

                ready_files: list[Path] = []
                if dl_path.suffix.lower() in ARCHIVE_EXTS:
                    try:
                        ready_files.extend(extract_archive(dl_path, dl_dir / "extracted"))
                    except Exception as e:
                        report["errors"].append({"course": code, "file": f["filename"], "error": f"extract:{e}"})
                        ready_files.append(dl_path)
                else:
                    ready_files.append(dl_path)

                for rf in ready_files:
                    final_path, converted, conv_err = convert_office_to_pdf(rf)
                    if conv_err:
                        report["errors"].append({"course": code, "file": rf.name, "error": f"pdf_convert:{conv_err}"})
                    sub_cat = classify_item(item, final_path.name, course["name"])
                    sub_proj_folder = make_project_folder_name(item["title"], code, course["name"]) if sub_cat == "proje" else None
                    sub_needs_split = (sub_cat == "proje") and (not is_split)
                    sub_folder_id = (
                        (course.get("projeler_folder_id") if sub_cat == "proje" else course.get("ders_notlari_folder_id"))
                        if is_split else (course.get("drive_folder_id") if sub_cat != "proje" else "")
                    )
                    course_summary["new_count"] += 1
                    report["staged_files"].append({
                        "state_id": state_id, "course": code, "course_name": course["name"],
                        "title": item["title"], "date": item["date"], "category": sub_cat,
                        "project_folder": sub_proj_folder,
                        "deadline": deadline, "filename": final_path.name,
                        "converted_from": rf.name if converted else None,
                        "course_folder_id": course.get("drive_folder_id", ""),
                        "needs_split": sub_needs_split, "target_folder_id": sub_folder_id,
                        "local_path": str(final_path),
                    })
                    if sub_cat == "proje" and not desc_staged_for_item and has_meaningful_description(item):
                        desc_path = dl_dir / "Açıklama.txt"
                        lines = [item["title"]]
                        if item.get("date"):
                            lines.append(f"Tarih: {item['date']}")
                        if deadline:
                            lines.append(f"Teslim Tarihi: {deadline}")
                        lines.extend(["", item["description"]])
                        desc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                        report["staged_files"].append({
                            "state_id": state_id, "course": code, "course_name": course["name"],
                            "title": item["title"], "date": item["date"], "category": "proje",
                            "project_folder": sub_proj_folder,
                            "deadline": deadline, "filename": "Açıklama.txt",
                            "converted_from": None,
                            "course_folder_id": course.get("drive_folder_id", ""),
                            "needs_split": sub_needs_split, "target_folder_id": sub_folder_id,
                            "local_path": str(desc_path),
                        })
                        desc_staged_for_item = True

        if course_summary["current_term_items"] == 0 and course_summary["skipped_old_term"] > 0:
            course_summary["notice"] = "Bu döneme ait doküman yok (yalnızca eski dönem kayıtları var, indirilmedi)."
        report["courses"].append(course_summary)

    if args.mark_seen:
        save_json(STATE_PATH, state)
    elif not args.dry_run:
        DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        save_json(DOWNLOADS_DIR / "staged.json", report)

    print(json.dumps(report, ensure_ascii=False, indent=2))


def cmd_apply_local(args) -> None:
    """local_folder modunda staged dosyaları (tembel ayrım + tekrar koruma ile) yerel klasöre kopyalar."""
    cfg = load_json(CONFIG_PATH, {})
    local_root = Path(cfg.get("local_root_dir", "")).expanduser()
    if not local_root or not str(local_root).strip():
        print(json.dumps({"error": "local_root_dir_not_set"}, ensure_ascii=False))
        sys.exit(1)

    staged_path = DOWNLOADS_DIR / "staged.json"
    if not staged_path.exists():
        print(json.dumps({"ok": True, "copied": [], "skipped_existing": [], "projects": []}))
        return

    report = load_json(staged_path, {})
    sem_name = report["semester"]
    sem = cfg["semesters"][sem_name]
    course_map = {c["code"]: c for c in sem["courses"]}
    sub_names = cfg.get("subfolder_names", {"ders_notu": "Ders Notları", "proje": "Projeler"})

    copied, skipped, projects = [], [], []
    for item in report.get("staged_files", []):
        src = Path(item["local_path"])
        if not src.exists():
            continue
        c = course_map[item["course"]]
        c_dir = local_root / sem_name / f"{c['code']} - {c['name']}"
        c_dir.mkdir(parents=True, exist_ok=True)

        # Lazy split on first project
        if item["category"] == "proje" and not c.get("split_mode", False):
            dn_dir = c_dir / sub_names["ders_notu"]
            pr_dir = c_dir / sub_names["proje"]
            dn_dir.mkdir(parents=True, exist_ok=True)
            pr_dir.mkdir(parents=True, exist_ok=True)
            for existing in list(c_dir.iterdir()):
                if existing.is_file():
                    shutil.move(str(existing), str(dn_dir / existing.name))
            c["split_mode"] = True

        if c.get("split_mode", False):
            if item["category"] == "proje":
                proj_sub = item.get("project_folder") or ""
                dest_dir = (c_dir / sub_names["proje"] / proj_sub) if proj_sub else (c_dir / sub_names["proje"])
            else:
                dest_dir = c_dir / sub_names["ders_notu"]
            dest_dir.mkdir(parents=True, exist_ok=True)
        else:
            dest_dir = c_dir

        dest_file = dest_dir / src.name
        if dest_file.exists():
            skipped.append({"course": c["code"], "filename": src.name})
            continue
        shutil.copy2(src, dest_file)
        rec = {"course": c["code"], "filename": src.name, "category": item["category"], "deadline": item.get("deadline"), "dest": str(dest_file)}
        copied.append(rec)
        if item["category"] == "proje":
            projects.append(rec)

    save_json(CONFIG_PATH, cfg)
    cmd_mark_staged(args)
    cmd_clean(args)
    print(json.dumps({"ok": True, "copied": copied, "skipped_existing": skipped, "projects": projects}, ensure_ascii=False, indent=2))


def cmd_mark_staged(args) -> None:
    staged_path = DOWNLOADS_DIR / "staged.json"
    if not staged_path.exists():
        return
    report = load_json(staged_path, {})
    state = load_json(STATE_PATH, {"processed": {}})
    processed = state.setdefault("processed", {})
    now_iso = datetime.now().isoformat(timespec="seconds")
    for item in report.get("staged_files", []):
        sid = item["state_id"]
        entry = processed.setdefault(sid, {"course": item["course"], "files": [], "category": item["category"], "status": "uploaded", "at": now_iso})
        if item["filename"] not in entry["files"]:
            entry["files"].append(item["filename"])
    save_json(STATE_PATH, state)


def cmd_clean(args) -> None:
    if DOWNLOADS_DIR.exists():
        shutil.rmtree(DOWNLOADS_DIR, ignore_errors=True)


def cmd_set_folders(args) -> None:
    cfg = load_json(CONFIG_PATH, {})
    sem = cfg["semesters"][args.semester]
    if args.semester_folder_id:
        sem["drive_folder_id"] = args.semester_folder_id
    if args.course:
        for c in sem["courses"]:
            if c["code"].lower() == args.course.lower():
                if args.course_folder_id:
                    c["drive_folder_id"] = args.course_folder_id
                if args.ders_notlari_id:
                    c["ders_notlari_folder_id"] = args.ders_notlari_id
                if args.projeler_id:
                    c["projeler_folder_id"] = args.projeler_id
                if args.ders_notlari_id and args.projeler_id:
                    c["split_mode"] = True
    save_json(CONFIG_PATH, cfg)
    print(json.dumps({"ok": True}, ensure_ascii=False))


def cmd_add_course(args) -> None:
    cfg = load_json(CONFIG_PATH, {})
    secrets = load_json(SECRETS_PATH, {})
    sem_name = args.semester or cfg.get("active_semester", "1. Dönem")
    sems = cfg.setdefault("semesters", {})
    if sem_name not in sems:
        sems[sem_name] = {"start_date": args.start_date or datetime.now().strftime("%Y-09-01"), "drive_folder_id": "", "courses": []}
    if args.set_active:
        cfg["active_semester"] = sem_name

    courses = sems[sem_name]["courses"]
    keywords = [k.strip() for k in args.keywords.split(",") if k.strip()] if args.keywords else [args.code, args.name]
    entry = {
        "code": args.code,
        "name": args.name,
        "professor": args.professor,
        "avesis_url": normalize_avesis_url(args.url),
        "keywords": keywords,
        "aktif": True,
        "split_mode": False,
        "drive_folder_id": "",
        "ders_notlari_folder_id": "",
        "projeler_folder_id": "",
    }
    for i, c in enumerate(courses):
        if c["code"].lower() == args.code.lower():
            for k in ("split_mode", "drive_folder_id", "ders_notlari_folder_id", "projeler_folder_id"):
                entry[k] = c.get(k, entry[k])
            courses[i] = entry
            break
    else:
        courses.append(entry)

    if args.password is not None:
        secrets[f"{sem_name}:{args.code}"] = args.password
        save_json(SECRETS_PATH, secrets)

    save_json(CONFIG_PATH, cfg)
    print(json.dumps({"ok": True, "semester": sem_name, "course": args.code}, ensure_ascii=False))


def cmd_archive_course(args) -> None:
    cfg = load_json(CONFIG_PATH, {})
    sem_name = args.semester or cfg.get("active_semester")
    sem = cfg.get("semesters", {}).get(sem_name)
    if not sem:
        print(json.dumps({"error": "semester_not_found"}))
        sys.exit(1)
    for c in sem["courses"]:
        if args.all or c["code"].lower() == (args.course or "").lower():
            c["aktif"] = False
    save_json(CONFIG_PATH, cfg)
    print(json.dumps({"ok": True}, ensure_ascii=False))


def cmd_list(args) -> None:
    cfg = load_json(CONFIG_PATH, {})
    print(json.dumps({
        "data_dir": str(DATA_DIR),
        "storage_mode": cfg.get("storage_mode"),
        "active_semester": cfg.get("active_semester"),
        "semesters": {
            sn: {
                "start_date": sd.get("start_date", ""),
                "courses": [{"code": c["code"], "name": c["name"], "professor": c["professor"], "aktif": c.get("aktif", True), "split_mode": c.get("split_mode", False)} for c in sd.get("courses", [])]
            }
            for sn, sd in cfg.get("semesters", {}).items()
        },
    }, ensure_ascii=False, indent=2))


REPO_SLUG = "ataceltik/ytu-avesis-takip"
REPO_ZIP_URL = f"https://github.com/{REPO_SLUG}/archive/refs/heads/main.zip"
REPO_COMMIT_API = f"https://api.github.com/repos/{REPO_SLUG}/commits/main"


def cmd_self_update(args) -> None:
    """GitHub reposundan (main) en son skill dosyalarını indirip kurulu klasörleri günceller.
    ~/.avesis-takip/ içindeki dersler, şifreler ve durum.json dosyalarına DOKUNMAZ."""
    import tempfile

    opener = make_opener()
    latest_sha = ""
    latest_msg = ""
    try:
        meta = json.loads(opener.open(REPO_COMMIT_API, timeout=15).read().decode("utf-8", "replace"))
        latest_sha = (meta.get("sha") or "")[:7]
        latest_msg = (meta.get("commit", {}).get("message") or "").splitlines()[0]
    except Exception:
        pass

    tmp_dir = Path(tempfile.mkdtemp(prefix="avesis_update_"))
    try:
        zip_path = tmp_dir / "main.zip"
        try:
            zip_path.write_bytes(opener.open(REPO_ZIP_URL, timeout=30).read())
        except Exception:
            curl = shutil.which("curl") or shutil.which("curl.exe")
            if not curl:
                raise
            res = subprocess.run([curl, "-fsSL", "-o", str(zip_path), REPO_ZIP_URL], capture_output=True, text=True, timeout=60)
            if res.returncode != 0:
                raise RuntimeError(f"curl download failed: {res.stderr.strip()}")
        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(tmp_dir / "src")

        extracted_roots = [p for p in (tmp_dir / "src").iterdir() if p.is_dir()]
        if not extracted_roots:
            print(json.dumps({"ok": False, "error": "empty_archive"}, ensure_ascii=False))
            sys.exit(1)
        new_skill_dir = extracted_roots[0] / "skills" / "avesis-takip"
        if not new_skill_dir.exists():
            print(json.dumps({"ok": False, "error": "skill_dir_missing_in_archive"}, ensure_ascii=False))
            sys.exit(1)

        # Update current skill dir + any other already-installed agent skill dirs
        current_skill_dir = Path(__file__).resolve().parent.parent
        candidates = [
            current_skill_dir,
            Path.home() / ".gemini" / "config" / "skills" / "avesis-takip",
            Path.home() / ".claude" / "skills" / "avesis-takip",
            Path.home() / ".codex" / "skills" / "avesis-takip",
        ]
        updated_dirs = []
        seen_resolved: set[Path] = set()
        for target in candidates:
            if not target.exists():
                continue
            res_t = target.resolve()
            if res_t in seen_resolved:
                continue
            seen_resolved.add(res_t)
            for src_file in new_skill_dir.rglob("*"):
                if src_file.is_dir() or "__pycache__" in src_file.parts:
                    continue
                rel = src_file.relative_to(new_skill_dir)
                dest_file = res_t / rel
                dest_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dest_file)
            updated_dirs.append(str(res_t))

        print(json.dumps({
            "ok": True,
            "repo": f"https://github.com/{REPO_SLUG}",
            "commit": latest_sha or "main",
            "message": latest_msg,
            "updated_dirs": updated_dirs,
            "user_data_preserved": str(DATA_DIR),
        }, ensure_ascii=False, indent=2))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="YTÜ AVESİS Takip CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status").set_defaults(func=cmd_status)

    p_init = sub.add_parser("init")
    p_init.add_argument("--storage-mode", choices=["gdrive", "icloud", "local_folder"], required=True)
    p_init.add_argument("--local-root-dir", default="")
    p_init.add_argument("--drive-root-id", default="")
    p_init.add_argument("--drive-root-name", default="YTÜ")
    p_init.add_argument("--semester", default="1. Dönem")
    p_init.add_argument("--start-date", required=True)
    p_init.set_defaults(func=cmd_init)

    p_sync = sub.add_parser("sync")
    p_sync.add_argument("--semester")
    p_sync.add_argument("--course")
    p_sync.add_argument("--dry-run", action="store_true")
    p_sync.add_argument("--mark-seen", action="store_true")
    p_sync.set_defaults(func=cmd_sync)

    sub.add_parser("apply-local").set_defaults(func=cmd_apply_local)
    sub.add_parser("mark-staged").set_defaults(func=cmd_mark_staged)
    sub.add_parser("clean").set_defaults(func=cmd_clean)

    p_sf = sub.add_parser("set-folders")
    p_sf.add_argument("--semester", required=True)
    p_sf.add_argument("--semester-folder-id")
    p_sf.add_argument("--course")
    p_sf.add_argument("--course-folder-id")
    p_sf.add_argument("--ders-notlari-id")
    p_sf.add_argument("--projeler-id")
    p_sf.set_defaults(func=cmd_set_folders)

    p_add = sub.add_parser("add-course")
    p_add.add_argument("--semester")
    p_add.add_argument("--start-date")
    p_add.add_argument("--set-active", action="store_true")
    p_add.add_argument("--code", required=True)
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--professor", required=True)
    p_add.add_argument("--url", required=True)
    p_add.add_argument("--password")
    p_add.add_argument("--keywords")
    p_add.set_defaults(func=cmd_add_course)

    p_arc = sub.add_parser("archive-course")
    p_arc.add_argument("--semester")
    p_arc.add_argument("--course")
    p_arc.add_argument("--all", action="store_true")
    p_arc.set_defaults(func=cmd_archive_course)

    sub.add_parser("list").set_defaults(func=cmd_list)
    sub.add_parser("self-update").set_defaults(func=cmd_self_update)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
