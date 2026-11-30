#!/usr/bin/env python3
"""Etkileşimli soru-cevap kurulum sihirbazı (opsiyonel terminal kurulumu)."""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import avesis_sync as core


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    val = input(f"{prompt}{suffix}: ").strip()
    return val or default


def main() -> None:
    print("\n=== YTÜ AVESİS Takip — Soru-Cevap Kurulum Sihirbazı ===\n")
    print("Depolama yöntemi:")
    print("  1) Google Drive CLI (Antigravity gdrive eklentisi)")
    print("  2) iCloud Drive (macOS / iCloud for Windows — otomatik algılanır)")
    print("  3) Yerel klasör / Google Drive Masaüstü (Claude Code & Codex için)")
    choice = ask("Seçiminiz (1/2/3)", "1")
    storage_mode = {"1": "gdrive", "2": "icloud", "3": "local_folder"}.get(choice, "gdrive")

    drive_root_id = ""
    local_root_dir = ""
    drive_root_name = "YTÜ"
    if storage_mode == "gdrive":
        raw = ask("Google Drive ana klasör linki veya ID'si")
        m = re.search(r"/folders/([A-Za-z0-9_-]+)", raw)
        drive_root_id = m.group(1) if m else raw
    elif storage_mode == "icloud":
        detected = core.detect_icloud_root()
        drive_root_name = ask("iCloud Drive içindeki ana klasör adı", "YTÜ")
        if detected:
            print(f"  -> iCloud Drive bulundu: {detected / drive_root_name}")
            local_root_dir = str(detected / drive_root_name)
        else:
            local_root_dir = ask("iCloud Drive klasörü otomatik bulunamadı; tam klasör yolunu girin")
    else:
        local_root_dir = ask("Derslerin kaydedileceği yerel klasör yolu (örn. C:\\Users\\...\\Google Drive\\YTÜ)")

    semester = ask("Aktif dönem adı", "5. Dönem")
    start_date = ask("Dönem başlangıç tarihi (YYYY-AA-GG, eski dönemleri filtreler)", "2026-09-01")

    class _A:
        pass

    a = _A()
    a.storage_mode = storage_mode
    a.local_root_dir = local_root_dir
    a.drive_root_id = drive_root_id
    a.drive_root_name = drive_root_name
    a.semester = semester
    a.start_date = start_date
    core.cmd_init(a)

    print("\nŞimdi dersleri ekleyelim (bitirmek için ders kodunu boş bırakıp Enter'a basın):")
    while True:
        code = input("\nDers kodu (örn. END3770, bitirmek için boş): ").strip()
        if not code:
            break
        name = ask("Ders adı (örn. Stokastik Proses)")
        prof = ask("Hoca adı")
        url = ask("Hocanın AVESİS URL'si (örn. https://avesis.yildiz.edu.tr/kullanici)")
        pw = ask("Doküman şifresi (şifresizse boş bırakın)", "")
        kw = ask("Eşleştirme anahtar kelimeleri (virgülle)", f"{code},{name}")

        ca = _A()
        ca.semester = semester
        ca.start_date = start_date
        ca.set_active = True
        ca.code = code
        ca.name = name
        ca.professor = prof
        ca.url = url
        ca.password = pw
        ca.keywords = kw
        core.cmd_add_course(ca)

    print(f"\nKurulum tamamlandı! Verileriniz ve şifreleriniz güvenle şurada saklandı: {core.DATA_DIR}")


if __name__ == "__main__":
    main()
