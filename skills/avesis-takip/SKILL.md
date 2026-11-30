---
name: avesis-takip
description: >-
  YTÜ (ve diğer AVESİS kullanan üniversiteler) akademisyen doküman sayfalarını tarar;
  yalnız aktif dönemin yeni ders notlarını ve proje/ödevlerini indirir (.zip/.rar açar,
  Office dosyalarını yerel olarak PDF'ye çevirir), tekrar yüklemeden Google Drive'a veya
  yerel klasöre işler, proje gelene kadar ders klasörünü düz tutar ve teslim tarihi belli
  ödevleri takvime ekler. Claude Code, Codex ve Antigravity uyumludur.
  Tetik: "avesis kur", "avesis kontrol et", "avesis tara", "yeni ders notu var mı",
  "avesis ders ekle", "avesis yeni dönem", "avesis arşivle", "avesis skill güncelle",
  "avesis güncelle".
  Kullanıcı tetiklemeden kendiliğinden çalıştırma.
---

# YTÜ AVESİS Takip Skill'i

Minimum token harcayacak şekilde tasarlanmıştır: HTML çekme, şifre doğrulama, dönem tarih filtresi, `.zip`/`.rar` açma ve Office → `.pdf` dönüştürme işlerinin tamamını yerel Python scripti yapar.

- **Script yolu:** Bu skill klasöründeki `scripts/avesis_sync.py`
- **Kullanıcı verileri ve şifreler:** `~/.avesis-takip/` (varsayılan, repo/proje dışındadır; `AVESIS_DATA_DIR` ile değiştirilebilir). Şifreleri asla git deposuna veya sohbet özetine yazma.

## 0. İlk Kurulum (Soru-Cevap Akışı)

Önce kurulum durumunu kontrol et:
```bash
python scripts/avesis_sync.py status
```

Eğer `"initialized": false` ise veya kullanıcı *"ders şablonu ver"* / *"avesis ders ekle"* dediğinde bilgileri henüz yazmadıysa kullanıcıya doldurup yapıştırabileceği şu hazır şablonu ver:

```markdown
## Dönem Bilgisi (ilk kurulumda / yeni dönemde)
- Dönem Adı: 
- Dönem Başlangıcı (YYYY-AA-GG): 
- Depolama (gdrive / icloud / yerel): 
- Ana Klasör (gdrive için link, icloud için klasör adı örn. YTÜ, yerel için yol): 

## Dersler
1. Ders Kodu: 
   Ders Adı: 
   Hoca: 
   AVESİS Linki: 
   Şifre: (şifresizse boş bırak)
```

Kullanıcı şablonu doldurup gönderdikten sonra:
```bash
python scripts/avesis_sync.py init --storage-mode <gdrive|icloud|local_folder> --drive-root-id "<ID>" --drive-root-name "<KLASOR_ADI>" --local-root-dir "<YOL>" --semester "<Dönem>" --start-date "<YYYY-MM-DD>"
python scripts/avesis_sync.py add-course --semester "<Dönem>" --set-active --code "<KOD>" --name "<AD>" --professor "<HOCA>" --url "<URL>" --password "<SIFRE>" --keywords "<KOD>,<AD>"
```
*(İsteğe bağlı olarak kullanıcı terminalde `python scripts/setup.py` çalıştırarak da kurulum yapabilir.)*

## 1. Standart Kontrol Akışı

1. **Taramayı çalıştır** (`avesis.yildiz.edu.tr` internet erişimi gerekir):
   ```bash
   python scripts/avesis_sync.py sync
   ```
   - Yalnız `aktif: true` dersleri ve `start_date` sonrasındaki **güncel dönem** dosyalarını indirir.
   - Bir derste bu döneme ait dosya yoksa indirme yapmaz, `notice` ile bildirir.
   - `staged_files` boşsa doğrudan kısa rapor verip bitir.

2. **Dosyaları hedefe işle:**
   - **`icloud` veya `local_folder` modundaysa** tek komut yeterlidir (tembel klasör ayrımı + tekrar koruma + temizlik dahil; iCloud Drive macOS/Windows üzerinde otomatik buluta eşitler):
     ```bash
     python scripts/avesis_sync.py apply-local
     ```
   - **`gdrive` modundaysa:**
     - **Tembel (lazy) klasör ayrımı:** Proje gelene kadar (`split_mode: false`) alt klasör açma; ders notlarını doğrudan `KOD - Ders Adı` klasörüne yükle. İlk proje geldiğinde (`needs_split: true`) `Ders Notları` ve `Projeler` alt klasörlerini aç, mevcut notları `Ders Notları`'na taşı (`gdrive mutate mv`), ID'leri `set-folders` ile kaydet.
     - **Her proje kendi alt klasöründe + açıklama metni:** `category == "proje"` dosyalarını `Projeler/<project_folder>/` alt klasörüne yükle (yoksa `Projeler` altında `<project_folder>` klasörünü aç). AVESİS duyurusunda açıklama yazısı varsa scriptin oluşturduğu `Açıklama.txt` dosyasını da aynı proje klasörüne yükle.
     - **Tekrar koruma:** Yüklemeden önce `gdrive readonly ls <folder_id> --max 200` ile kontrol et; aynı ad varsa atla.
     - Antigravity'de toplu yükleme için komut satırını `gdrive --version; ...` ile başlat.
     - Bitince kayıt ve temizlik:
       ```bash
       python scripts/avesis_sync.py mark-staged
       python scripts/avesis_sync.py clean
       ```

3. **Proje / Ödev Takvim Kaydı:**
   - `category == "proje"` ve `deadline` doluysa ve takvim aracı (`gcalendar` vb.) varsa çakışma kontrolü yapıp teslim tarihini takvime ekle; yoksa durum raporunda teslim tarihini belirgin şekilde yaz.

4. **Kısa Durum Raporu:**
   - Ders bazında yeni yüklenen dosyaları, yeni proje/ödev ve teslim tarihlerini, eski dönem nedeniyle atlanan ders bildirimlerini özetle.

## 2. Dönem ve Ders Yönetimi

- **Yeni ders / yeni dönem ekle:** `add-course --semester "6. Dönem" --start-date "2027-02-01" --set-active ...`
- **Eski dönemi arşive al:** `archive-course --semester "5. Dönem" --all`
- **Ders listesini gör:** `list`
- **Skill'i GitHub'dan otomatik güncelle** (`"avesis skill güncelle"` / `"avesis güncelle"` — şifreler ve ders listesi korunur):
  ```bash
  python scripts/avesis_sync.py self-update
  ```
