# YTÜ AVESİS Takip Skill'i (`avesis-takip`)

**Antigravity**, **Claude Code** ve **Codex** ile çalışan, minimum token harcayan YTÜ AVESİS ders notu ve proje/ödev takip skill'i.

## Ne Yapar?
- Aktif dönemdeki hocaların AVESİS `Dokümanlar` sayfalarını yerel Python scripti ile tarar (tarayıcı açmaz, çok düşük token harcar).
- **Yalnızca aktif döneme ait** (`start_date` ve sonrası) güncel dosyaları indirir; eski yıllara ait dosyaları atlar ve bilgilendirme geçer.
- Şifreli AVESİS dosyalarını otomatik açar; `.zip` / `.rar` arşivlerini çıkarır.
- `.pptx`, `.docx`, `.xlsx` dosyalarını yerel **Microsoft Office** (Windows) veya **LibreOffice** (macOS/Linux) ile otomatik `.pdf`'ye çevirir.
- **Tembel klasör düzeni:** Bir derste proje/ödev gelene kadar tüm ders notları doğrudan `KOD - Ders Adı` klasöründe durur (boş alt klasör açmaz). İlk proje geldiğinde otomatik olarak `Ders Notları` ve `Projeler` klasörlerini oluşturup notları taşır.
- **Çift katmanlı tekrar koruma:** Aynı dosyayı asla tekrar yüklemez.
- Teslim tarihi belli proje/ödevleri Google Takvim'e ekleyebilir (takvim eklentisi varsa) veya durum raporunda vurgular.
- **Güvenli:** Ders şifreleri ve yapılandırma dosyaları repo içinde değil, bilgisayarında `~/.avesis-takip/` altında saklanır.

---

## Hızlı Kurulum

### 1. Repoyu İndir ve Skill'i Kur

**Windows (PowerShell):**
```powershell
git clone https://github.com/ataceltik/ytu-avesis-takip.git
cd ytu-avesis-takip
.\install.ps1            # Antigravity + Claude Code + Codex hepsine kurar
# veya tek tek:
# .\install.ps1 -Target antigravity
# .\install.ps1 -Target claude
# .\install.ps1 -Target codex
```

**macOS / Linux:**
```bash
git clone https://github.com/ataceltik/ytu-avesis-takip.git
cd ytu-avesis-takip
chmod +x install.sh
./install.sh             # Antigravity + Claude Code + Codex hepsine kurar
# veya: ./install.sh antigravity | claude | codex
```

### 2. Şablonu Doldurarak Kurulumu Tamamla

Skill kurulduktan sonra **Antigravity**, **Claude Code** veya **Codex** sohbetinde **`avesis kur`** yaz ya da aşağıdaki hazır şablonu ([DERS_SABLONU.md](./DERS_SABLONU.md)) kopyalayıp doldurarak doğrudan sohbete yapıştır:

```markdown
## Dönem Bilgisi
- Dönem Adı: 5. Dönem
- Dönem Başlangıcı: 2026-09-01
- Depolama (gdrive / yerel): gdrive
- Ana Klasör (Drive linki veya yerel yol): https://drive.google.com/drive/folders/...

## Dersler
1. Ders Kodu: END3770
   Ders Adı: Stokastik Proses
   Hoca: Bora Çekyay
   AVESİS Linki: https://avesis.yildiz.edu.tr/bora.cekyay
   Şifre: (şifresizse boş bırak)

2. Ders Kodu: 
   Ders Adı: 
   Hoca: 
   AVESİS Linki: 
   Şifre: 
```

*(İstersen terminalden `python skills/avesis-takip/scripts/setup.py` ile de kurabilirsin.)*

---

## Günlük Kullanım

- `"avesis kontrol et"` — Aktif dönemdeki yeni ders notlarını ve ödevleri tarayıp yükler.
- `"avesis skill güncelle"` — GitHub'daki en son sürümü indirip kurulu tüm ajanlardaki (Antigravity / Claude Code / Codex) skill dosyalarını otomatik günceller (`~/.avesis-takip/` içindeki dersler ve şifreler korunur).
- `"avesis yeni ders ekle"` — Yeni bir ders/hoca/şifre ekler.
- `"avesis yeni dönem başlat"` — Eski dönemi arşive alıp yeni dönemi başlatır.
- *(İsteğe bağlı — Antigravity)* `/schedule her pazar 12:00'de avesis-takip skill'ini çalıştır`

## Gereksinimler
- **Python 3.10+** (harici pip paketi gerektirmez)
- **PDF dönüştürme (opsiyonel):** Windows'ta Microsoft Office (`pywin32`) veya macOS/Linux/Windows'ta LibreOffice (`soffice`). Yoksa orijinal dosya olduğu gibi yüklenir.
- **Depolama:** **Google Drive** (Antigravity `gdrive` eklentisi veya Drive Masaüstü), **iCloud Drive** (macOS'ta dahili, Windows'ta *iCloud for Windows* — otomatik algılanır, 2FA/token gerektirmez) veya herhangi bir yerel klasör.
