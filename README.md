# Backing Track Studio (v0.2.0)

Şarkıların vokal ve enstrüman katmanlarını (stem) **tamamen yerelde** ayıran, dalga formu ve akor şeridi üzerinde A-B döngüsü kurabilen, gerçek zamanlı ton/tempo değişimi, metronom, toplu işleme ve WAV / MP3 / FLAC dışa aktarma sunan Windows masaüstü uygulaması.

## Özellikler

- **Yerel Yapay Zeka Ayırma (Demucs + BS-RoFormer):** Vokal, enstrümantal, davul, bas, gitar, piyano ve diğer katmanları ayrı ayrı çıkarır.
- **Kalite Ön Ayarları:** *Hızlı*, *Dengeli* ve *En iyi* profilleri.
- **Dahili Oynatıcı ve Stem Mikseri:** Her katman için ses seviyesi (`0–150%`), Sustur (`M`), Solo (`S`), Ana Ses ve tek tık ön ayarlar (*Karaoke*, *Davulsuz*, *Bassız*, *Gitarsız*, *Piyanosuz*, *Hepsi*).
- **Dalga Formu, A-B Döngü ve Akor Şeridi:** Tıklayarak atlama, sürükleyerek A-B döngü seçimi, oynatıcı altında akor akışı.
- **Gerçek Zamanlı Ton ve Tempo (`Rubber Band`):** `-12` ile `+12` yarım ses aralığında transpoze ve `%50–%150` arası hız ayarı anlık olarak duyulur ve dışa aktarmada yüksek kalitede uygulanır.
- **Müzikal Analiz, Metronom ve Geri Sayım:** Otomatik BPM, vuruş noktaları, şarkı tonu ve akor tespiti; metronom ve 4 vuruş geri sayım.
- **Kullanım Kolaylığı:** Sürükle-bırak (ses dosyası, URL veya kayıtlı proje klasörü), klavye kısayolları, son projeler menüsü, anında TR/EN dil değişimi ve proje bazlı mikser durumu kaydı (`mixer.json`).
- **Performans ve Önbellek:** Memmap tabanlı `v2` proje formatı (`.npy` stem'ler) ve SHA-1 tabanlı sonuç önbelleği (`_index.json`).
- **Toplu İşlem (Batch):** Birden çok dosya/link kuyruğu, önbellekten yeniden kullanım ve toplu ton/tempo efekti.
- **Güncelleme Denetimi:** GitHub sürümlerini **yalnızca kontrol eder, asla kendisi indirmez veya kurmaz** (Ayarlar → Güncelleme Deposu).

## Kurulum ve Çalıştırma

Ön koşul: `uv` kurulu olmalıdır (`pyproject.toml` Python 3.12 ve PyTorch CUDA 12.4 bağımlılıklarını otomatik yönetir).

```powershell
cd c:\projects\backing_track_studio
uv sync --all-groups
uv run bts
```

Veya doğrudan başlatmak için `run.bat` dosyasına çift tıklayabilirsiniz.

## Modeller ve Kalite Ön Ayarları

| Model | Katman Sayısı | Açıklama |
| --- | --- | --- |
| `htdemucs_6s` *(varsayılan)* | 6 | Vokal, Davul, Bas, Gitar, Piyano, Diğer |
| `htdemucs` | 4 | Vokal, Davul, Bas, Diğer (daha hızlı) |
| `htdemucs_ft` | 4 | Vokal, Davul, Bas, Diğer (yüksek kalite, ~4× daha yavaş) |
| `roformer_2stem` | 2 | BS-RoFormer ile en temiz vokal / enstrümantal ayrımı (karaoke için ideal) |
| `hybrid_6s` | 6 | BS-RoFormer vokal + `htdemucs_6s` enstrümanlar (en yüksek toplam kalite) |

Kalite ön ayarları:
- **Hızlı:** Demucs `shifts=0, overlap=0.1` / RoFormer `overlap=2`
- **Dengeli (varsayılan):** Demucs `shifts=1, overlap=0.25` / RoFormer `overlap=4`
- **En iyi:** Demucs `shifts=2, overlap=0.5` / RoFormer `overlap=8`

> İlk ayırma sırasında seçilen model ağırlıkları otomatik olarak indirilir (`%LOCALAPPDATA%\BackingTrackStudio\models` / torch hub).

## Klavye Kısayolları

| Kısayol | İşlev |
| --- | --- |
| `Boşluk` | Oynat / Duraklat |
| `Sol` / `Sağ Ok` | 5 saniye geri / ileri sar |
| `1` – `6` | İlgili katmanı sustur / aç |
| `A` / `B` | Döngü başlangıç / bitiş noktasını koy |
| `L` | A-B döngüsünü aç / kapat |
| `M` | Metronomu aç / kapat |
| `Ctrl+O` | Ses dosyası aç |
| `Ctrl+Shift+O` | Kayıtlı proje aç |
| `Ctrl+E` | Mix'i dışa aktar |

## Kurulum Paketi (Installer) Oluşturma

PyInstaller ve Inno Setup 6 ile bağımsız Windows kurucusu oluşturmak için:

```powershell
# CUDA destekli GPU sürümü (yaklaşık 4–5 GB açılmış / ~2–3 GB kurucu)
.\packaging\build.ps1 -Variant gpu

# Yalnızca CPU sürümü (çok daha küçük boyut)
.\packaging\build.ps1 -Variant cpu
```

Çıktılar `dist\installer\BackingTrackStudio-0.2.0-GPU-Setup.exe` ve `BackingTrackStudio-0.2.0-CPU-Setup.exe` olarak üretilir.

## Güncelleme Kontrolü

Uygulama *Yardım → Güncellemeleri Denetle* menüsünden (veya ayarlandıysa başlangıçta) yalnızca GitHub API üzerinden yeni sürüm olup olmadığını kontrol eder; **hiçbir zaman otomatik olarak dosya indirmez veya kurulum yapmaz.**

## GPU / CPU, Yasal ve Lisans Notları

- NVIDIA CUDA uyumlu GPU varsa uygulama `Otomatik` modda GPU kullanır; VRAM dolarsa otomatik olarak CPU'ya geçer.
- URL indirme özelliğini **yalnızca kullanım hakkınız olan içerikler** için kullanın.
- **Lisans Notu:** Gerçek zamanlı/çevrimdışı ses işleme için kullanılan `pedalboard` (GPLv3) ve `pylibrb` / Rubber Band (GPLv2) kütüphaneleri kişisel kullanım için serbesttir; uygulamayı ikili olarak dağıtmanız durumunda ilgili GPL koşulları geçerlidir.
