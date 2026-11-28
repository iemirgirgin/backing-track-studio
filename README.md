# Backing Track Studio

Şarkıların vokal ve enstrüman katmanlarını (stem) **tamamen yerelde** ayıran, dahili mikser ile istediğiniz enstrümanı susturup (backing track / karaoke) ton ve tempo değiştirebileceğiniz, WAV / MP3 / FLAC olarak dışa aktarabilen Windows masaüstü uygulaması.

## Özellikler

- **Yerel Yapay Zeka Ayırma (Demucs):** Vokal, davul, bas, gitar, piyano ve diğer katmanları ayrı ayrı çıkarır.
- **Dahili Oynatıcı ve Stem Mikseri:** Her katman için ses seviyesi (`0–150%`), Sustur (`M`), Solo (`S`), Ana Ses ve tek tık ön ayarlar (*Karaoke*, *Davulsuz*, *Bassız*, *Gitarsız*, *Piyanosuz*, *Hepsi*).
- **Ton (Pitch) ve Tempo Değiştirme:** `-12` ile `+12` yarım ses aralığında transpoze ve `%50–%150` arası hız ayarı.
- **Toplu İşlem (Batch):** Birden çok dosya veya linki kuyruğa ekleyip otomatik ayırma ve backing track dışa aktarma.
- **Dışa Aktarma:** `WAV` (24-bit PCM), `MP3` (192k / 256k / 320k) ve `FLAC`.
- **Linkten Ses İndirme:** `yt-dlp` ve paket içi `ffmpeg` ile ses alma.
- **Çift Dil Desteği:** Türkçe (varsayılan) ve İngilizce (*Ayarlar* menüsünden değiştirilebilir).

## Kurulum ve Çalıştırma

Ön koşul: `uv` kurulu olmalıdır (`pyproject.toml` Python 3.12 ve PyTorch CUDA 12.4 bağımlılıklarını otomatik yönetir).

```powershell
cd c:\projects\backing_track_studio
uv sync
uv run bts
```

Veya doğrudan çift tıklayarak başlatmak için `run.bat` dosyasını kullanabilirsiniz.

## Modeller

| Model | Katman Sayısı | Açıklama |
| --- | --- | --- |
| `htdemucs_6s` *(varsayılan)* | 6 | Vokal, Davul, Bas, Gitar, Piyano, Diğer |
| `htdemucs` | 4 | Vokal, Davul, Bas, Diğer (daha hızlı) |
| `htdemucs_ft` | 4 | Vokal, Davul, Bas, Diğer (en yüksek kalite, ~4× daha yavaş) |

> İlk ayırma sırasında seçilen Demucs model ağırlıkları otomatik olarak indirilir.

## GPU / CPU Notları

- NVIDIA CUDA uyumlu GPU varsa (ör. RTX 3050 Laptop 4 GB) uygulama varsayılan `Otomatik` modda GPU'yu kullanır.
- GPU belleği (VRAM) dolarsa (`OutOfMemoryError`) uygulama otomatik olarak belleği temizleyip CPU üzerinden devam eder.
- *Ayarlar* penceresinden işlem aygıtını (`Otomatik`, `CUDA`, `CPU`) manuel seçebilirsiniz.
- Sisteminizde `ffmpeg` kurulu olması gerekmez; `imageio-ffmpeg` ile gelen dahili `ffmpeg` kullanılır.

## Yasal Not

URL üzerinden ses indirme özelliğini **yalnızca kullanım ve işleme hakkınız olan içerikler** için kullanın.
