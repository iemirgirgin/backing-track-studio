"""Internationalization support (Turkish & English)."""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "tr": {
        "app_title": "Backing Track Studio",
        "tab_studio": "Stüdyo",
        "tab_batch": "Toplu İşlem",
        "menu_file": "Dosya",
        "menu_recent": "Son Projeler",
        "menu_recent_empty": "(Yok)",
        "menu_settings": "Ayarlar...",
        "menu_open_output": "Proje Klasörünü Aç",
        "menu_open_project": "Kayıtlı Proje Aç...",
        "menu_help": "Yardım",
        "menu_shortcuts": "Kısayollar",
        "menu_check_updates": "Güncellemeleri Denetle",
        "menu_about": "Hakkında",
        "shortcuts_title": "Klavye Kısayolları",
        "shortcuts_body": (
            "Boşluk: Oynat / Duraklat\n"
            "Sol / Sağ Ok: ±5 saniye sar\n"
            "1–6: İlgili katmanı sustur / aç\n"
            "A / B: Döngü başlangıç / bitiş noktasını koy\n"
            "L: A-B döngüsünü aç / kapat\n"
            "M: Metronomu aç / kapat\n"
            "Ctrl+O: Ses dosyası aç\n"
            "Ctrl+Shift+O: Kayıtlı proje aç\n"
            "Ctrl+E: Mix'i dışa aktar"
        ),
        "about_title": "Backing Track Studio Hakkında",
        "about_body": (
            "Backing Track Studio v{version}\n\n"
            "Demucs ve RoFormer ile şarkıların vokal ve enstrüman katmanlarını yerelde ayırın, "
            "mikser ile istediğiniz enstrümanı susturun, ton ve tempo değiştirip "
            "WAV, MP3 veya FLAC olarak dışa aktarın."
        ),
        # Source & separation
        "source_group": "Kaynak",
        "btn_open_file": "Dosya Seç...",
        "no_file_selected": "Dosya seçilmedi",
        "url_placeholder": "Ses / video linki yapıştırın...",
        "btn_download": "İndir",
        "url_legal_note": "Yalnızca kullanım hakkınız olan içerik için kullanın.",
        "label_model": "Model:",
        "btn_separate": "Ayır",
        "btn_cancel": "İptal",
        "status_ready": "Hazır",
        "status_downloading": "İndiriliyor...",
        "status_decoding": "Ses çözümleniyor...",
        "status_loading_model": "Model indiriliyor / yükleniyor (ilk seferde biraz sürebilir)...",
        "status_separating": "Katmanlar ayrılıyor...",
        "status_saving": "Proje kaydediliyor...",
        "status_done": "Tamamlandı",
        "status_cancelled": "İptal edildi",
        "status_oom_cpu_fallback": "GPU belleği doldu; CPU ile devam ediliyor...",
        "status_applying_effects": "Ton ve tempo uygulanıyor...",
        "status_exporting": "Dışa aktarılıyor...",
        # Models & Quality
        "label_quality": "Kalite:",
        "quality_fast": "Hızlı",
        "quality_balanced": "Dengeli",
        "quality_best": "En iyi",
        "model_htdemucs_6s": "htdemucs_6s (6 katman: vokal, davul, bas, gitar, piyano, diğer)",
        "model_htdemucs": "htdemucs (4 katman, daha hızlı)",
        "model_htdemucs_ft": "htdemucs_ft (4 katman, en yüksek kalite, ~4× yavaş)",
        "model_roformer_2stem": "roformer_2stem (2 katman: en temiz vokal / karaoke)",
        "model_hybrid_6s": "hybrid_6s (En yüksek kalite: RoFormer vokal + 6 katman)",
        "vram_warning": "Bu model GPU belleğini zorlayabilir; gerekirse otomatik olarak CPU'ya geçilir.",
        # Stems
        "stem_vocals": "Vokal",
        "stem_instrumental": "Enstrümantal",
        "stem_drums": "Davul",
        "stem_bass": "Bas",
        "stem_guitar": "Gitar",
        "stem_piano": "Piyano",
        "stem_other": "Diğer",
        # Mixer
        "mixer_group": "Stem Mikseri",
        "master_volume": "Ana Ses",
        "btn_mute": "M",
        "btn_solo": "S",
        "ch_stereo": "Stereo",
        "ch_left": "Sol (L)",
        "ch_right": "Sağ (R)",
        "ch_mid": "Orta (Mid)",
        "ch_side": "Yanlar (Side)",
        "preset_karaoke": "Karaoke (Vokalsiz)",
        "preset_no_drums": "Davulsuz",
        "preset_no_bass": "Bassız",
        "preset_no_guitar": "Gitarsız",
        "preset_no_piano": "Piyanosuz",
        "preset_all": "Hepsi",
        "no_stems_loaded": "Henüz bir şarkı ayrılmadı veya proje yüklenmedi.",
        # Transport & Effects
        "transport_group": "Oynatıcı ve Efektler",
        "btn_play": "Oynat",
        "btn_pause": "Duraklat",
        "btn_stop": "Durdur",
        "label_pitch": "Ton (yarım ses):",
        "label_tempo": "Tempo (%):",
        "btn_reset_effects": "Sıfırla",
        "btn_loop_a": "A",
        "btn_loop_b": "B",
        "btn_loop_toggle": "Döngü",
        "btn_loop_clear": "Temizle",
        "cb_metronome": "Metronom",
        "cb_count_in": "Geri sayım (4 vuruş)",
        "lang_deferred": "Dil değişikliği işlem bitince uygulanabilir.",
        "mode_major": "majör",
        "mode_minor": "minör",
        "label_bpm": "BPM: {bpm:.1f} (×tempo → {eff:.1f})",
        "label_bpm_none": "BPM: —",
        "label_key": "Ton: {key}",
        "label_chords": "Akor: {curr} → {nxt}",
        "label_chords_none": "Akor: —",
        # Export
        "export_group": "Dışa Aktar",
        "label_format": "Biçim:",
        "btn_export_mix": "Mix'i Dışa Aktar",
        "btn_export_stems": "Stem'leri Dışa Aktar",
        "export_done": "Dışa aktarıldı: {path}",
        "export_stems_done": "Stem'ler dışa aktarıldı: {path}",
        # Batch
        "batch_files_group": "İşlem Kuyruğu",
        "btn_batch_add_files": "Dosya Ekle...",
        "btn_batch_add_url": "Link Ekle",
        "btn_batch_remove": "Seçiliyi Çıkar",
        "btn_batch_clear": "Temizle",
        "batch_url_prompt_title": "Link Ekle",
        "batch_url_prompt_label": "Ses / video linki (yalnızca kullanım hakkınız olan içerik):",
        "batch_options_group": "Toplu İşlem Ayarları",
        "batch_remove_stems": "Backing track için susturulacak katmanlar:",
        "batch_export_mix": "Backing track mix'ini dışa aktar",
        "batch_export_stems": "Ayrı stem dosyalarını da dışa aktar",
        "btn_batch_start": "Toplu İşlemi Başlat",
        "batch_status_waiting": "Bekliyor",
        "batch_status_running": "İşleniyor ({pct}%)",
        "batch_status_done": "Tamamlandı",
        "batch_status_cached": "Önbellekten",
        "batch_status_error": "Hata: {err}",
        "batch_status_cancelled": "İptal edildi",
        "batch_finished": "Toplu işlem tamamlandı: {ok}/{total} başarılı.",
        "cache_hit_title": "Kayıtlı Proje Bulundu",
        "cache_hit_body": "Bu şarkı daha önce aynı model ve kalite ile ayrılmış.\nKayıtlı proje açılsın mı?",
        "cache_btn_open": "Kayıtlı projeyi aç",
        "cache_btn_reseparate": "Yeniden ayır",
        # Settings dialog
        "settings_title": "Ayarlar",
        "settings_language": "Arayüz Dili:",
        "settings_output_dir": "Çıktı Klasörü:",
        "btn_browse": "Gözat...",
        "settings_device": "İşlem Aygıtı:",
        "device_auto": "Otomatik (GPU varsa CUDA)",
        "device_cuda": "CUDA (NVIDIA GPU)",
        "device_cpu": "CPU",
        "settings_default_model": "Varsayılan Model:",
        "settings_default_format": "Varsayılan Dışa Aktarma Biçimi:",
        "settings_mp3_bitrate": "MP3 Bit Hızı:",
        "settings_update_repo": "Güncelleme Deposu:",
        "settings_update_repo_placeholder": "sahip/depo (isteğe bağlı)",
        "settings_check_updates_start": "Başlangıçta güncellemeleri denetle",
        "update_no_repo": "Güncelleme kaynağı ayarlanmamış (Ayarlar → Güncelleme Deposu).",
        "update_up_to_date": "Güncelsiniz.",
        "update_available_title": "Yeni Sürüm Mevcut",
        "update_available_body": "Yeni sürüm bulundu: v{version}\n\n{body}",
        "update_btn_open": "Sürüm sayfasını aç",
        "update_btn_close": "Kapat",
        "btn_save": "Kaydet",
        # Dialogs & Errors
        "error_title": "Hata",
        "warning_title": "Uyarı",
        "info_title": "Bilgi",
        "err_no_source": "Lütfen önce bir ses dosyası seçin veya geçerli bir link girin.",
        "err_empty_url": "Lütfen bir link girin.",
        "err_no_stems": "Dışa aktarılacak veya işlenecek stem bulunamadı.",
        "err_audio_device": "Ses çıkış aygıtı bulunamadı veya açılamadı: {err}",
        "err_batch_empty": "Lütfen kuyruğa en az bir dosya veya link ekleyin.",
        "err_batch_no_output": "En az bir dışa aktarma seçeneği işaretleyin.",
        "err_invalid_project": "Seçilen klasörde geçerli bir proje (project.json) bulunamadı.",
        "file_filter_audio": "Ses / Video Dosyaları (*.mp3 *.wav *.flac *.m4a *.ogg *.aac *.wma *.mp4);;Tüm Dosyalar (*.*)",
        "save_mix_title": "Mix'i Kaydet",
        "select_export_folder": "Stem'lerin Kaydedileceği Klasörü Seçin",
        "select_project_folder": "Proje Klasörünü Seçin",
        "select_output_folder": "Çıktı Klasörünü Seçin",
        "open_project_loaded": "Proje yüklendi: {name}",
    },
    "en": {
        "app_title": "Backing Track Studio",
        "tab_studio": "Studio",
        "tab_batch": "Batch",
        "menu_file": "File",
        "menu_recent": "Recent Projects",
        "menu_recent_empty": "(None)",
        "menu_settings": "Settings...",
        "menu_open_output": "Open Output Folder",
        "menu_open_project": "Open Saved Project...",
        "menu_help": "Help",
        "menu_shortcuts": "Shortcuts",
        "menu_check_updates": "Check for Updates",
        "menu_about": "About",
        "shortcuts_title": "Keyboard Shortcuts",
        "shortcuts_body": (
            "Space: Play / Pause\n"
            "Left / Right Arrow: Seek ±5 s\n"
            "1–6: Toggle mute on stem 1–6\n"
            "A / B: Set loop start / end\n"
            "L: Toggle A-B loop\n"
            "M: Toggle metronome\n"
            "Ctrl+O: Open audio file\n"
            "Ctrl+Shift+O: Open saved project\n"
            "Ctrl+E: Export mix"
        ),
        "about_title": "About Backing Track Studio",
        "about_body": (
            "Backing Track Studio v{version}\n\n"
            "Separate songs locally into vocal and instrument stems using Demucs & RoFormer, "
            "mute or solo instruments in the mixer, adjust pitch and tempo, "
            "and export as WAV, MP3, or FLAC."
        ),
        # Source & separation
        "source_group": "Source",
        "btn_open_file": "Choose File...",
        "no_file_selected": "No file selected",
        "url_placeholder": "Paste audio / video URL...",
        "btn_download": "Download",
        "url_legal_note": "Only use for content you have the right to use.",
        "label_model": "Model:",
        "btn_separate": "Separate",
        "btn_cancel": "Cancel",
        "status_ready": "Ready",
        "status_downloading": "Downloading...",
        "status_decoding": "Decoding audio...",
        "status_loading_model": "Downloading / loading model (first time may take a bit)...",
        "status_separating": "Separating stems...",
        "status_saving": "Saving project...",
        "status_done": "Done",
        "status_cancelled": "Cancelled",
        "status_oom_cpu_fallback": "GPU memory full; retrying on CPU...",
        "status_applying_effects": "Applying pitch & tempo...",
        "status_exporting": "Exporting...",
        # Models & Quality
        "label_quality": "Quality:",
        "quality_fast": "Fast",
        "quality_balanced": "Balanced",
        "quality_best": "Best",
        "model_htdemucs_6s": "htdemucs_6s (6 stems: vocals, drums, bass, guitar, piano, other)",
        "model_htdemucs": "htdemucs (4 stems, faster)",
        "model_htdemucs_ft": "htdemucs_ft (4 stems, highest quality, ~4× slower)",
        "model_roformer_2stem": "roformer_2stem (2 stems: cleanest vocals / karaoke)",
        "model_hybrid_6s": "hybrid_6s (Best quality: RoFormer vocals + 6 stems)",
        "vram_warning": "This model may strain GPU memory; it will fall back to CPU automatically if needed.",
        # Stems
        "stem_vocals": "Vocals",
        "stem_instrumental": "Instrumental",
        "stem_drums": "Drums",
        "stem_bass": "Bass",
        "stem_guitar": "Guitar",
        "stem_piano": "Piano",
        "stem_other": "Other",
        # Mixer
        "mixer_group": "Stem Mixer",
        "master_volume": "Master",
        "btn_mute": "M",
        "btn_solo": "S",
        "ch_stereo": "Stereo",
        "ch_left": "Left (L)",
        "ch_right": "Right (R)",
        "ch_mid": "Mid",
        "ch_side": "Side",
        "preset_karaoke": "Karaoke (No Vocals)",
        "preset_no_drums": "No Drums",
        "preset_no_bass": "No Bass",
        "preset_no_guitar": "No Guitar",
        "preset_no_piano": "No Piano",
        "preset_all": "All",
        "no_stems_loaded": "No song separated or project loaded yet.",
        # Transport & Effects
        "transport_group": "Player & Effects",
        "btn_play": "Play",
        "btn_pause": "Pause",
        "btn_stop": "Stop",
        "label_pitch": "Pitch (semitones):",
        "label_tempo": "Tempo (%):",
        "btn_reset_effects": "Reset",
        "btn_loop_a": "A",
        "btn_loop_b": "B",
        "btn_loop_toggle": "Loop",
        "btn_loop_clear": "Clear",
        "cb_metronome": "Metronome",
        "cb_count_in": "Count-in (4 beats)",
        "lang_deferred": "Language change can be applied once the current task finishes.",
        "mode_major": "major",
        "mode_minor": "minor",
        "label_bpm": "BPM: {bpm:.1f} (×tempo → {eff:.1f})",
        "label_bpm_none": "BPM: —",
        "label_key": "Key: {key}",
        "label_chords": "Chord: {curr} → {nxt}",
        "label_chords_none": "Chord: —",
        # Export
        "export_group": "Export",
        "label_format": "Format:",
        "btn_export_mix": "Export Mix",
        "btn_export_stems": "Export Stems",
        "export_done": "Exported: {path}",
        "export_stems_done": "Stems exported: {path}",
        # Batch
        "batch_files_group": "Queue",
        "btn_batch_add_files": "Add Files...",
        "btn_batch_add_url": "Add URL",
        "btn_batch_remove": "Remove Selected",
        "btn_batch_clear": "Clear",
        "batch_url_prompt_title": "Add URL",
        "batch_url_prompt_label": "Audio / video URL (only for content you have the right to use):",
        "batch_options_group": "Batch Options",
        "batch_remove_stems": "Stems to mute for backing track:",
        "batch_export_mix": "Export backing track mix",
        "batch_export_stems": "Also export individual stem files",
        "btn_batch_start": "Start Batch",
        "batch_status_waiting": "Waiting",
        "batch_status_running": "Processing ({pct}%)",
        "batch_status_done": "Done",
        "batch_status_cached": "From cache",
        "batch_status_error": "Error: {err}",
        "batch_status_cancelled": "Cancelled",
        "batch_finished": "Batch finished: {ok}/{total} succeeded.",
        "cache_hit_title": "Saved Project Found",
        "cache_hit_body": "This song was already separated with the same model and quality.\nOpen the saved project?",
        "cache_btn_open": "Open saved project",
        "cache_btn_reseparate": "Separate again",
        # Settings dialog
        "settings_title": "Settings",
        "settings_language": "UI Language:",
        "settings_output_dir": "Output Folder:",
        "btn_browse": "Browse...",
        "settings_device": "Compute Device:",
        "device_auto": "Auto (CUDA if GPU available)",
        "device_cuda": "CUDA (NVIDIA GPU)",
        "device_cpu": "CPU",
        "settings_default_model": "Default Model:",
        "settings_default_format": "Default Export Format:",
        "settings_mp3_bitrate": "MP3 Bitrate:",
        "settings_update_repo": "Update Repository:",
        "settings_update_repo_placeholder": "owner/repo (optional)",
        "settings_check_updates_start": "Check for updates on startup",
        "update_no_repo": "No update repository configured (Settings → Update Repository).",
        "update_up_to_date": "You are up to date.",
        "update_available_title": "Update Available",
        "update_available_body": "New version available: v{version}\n\n{body}",
        "update_btn_open": "Open release page",
        "update_btn_close": "Close",
        "btn_save": "Save",
        # Dialogs & Errors
        "error_title": "Error",
        "warning_title": "Warning",
        "info_title": "Info",
        "err_no_source": "Please choose an audio file or enter a valid URL first.",
        "err_empty_url": "Please enter a URL.",
        "err_no_stems": "No stems loaded to process or export.",
        "err_audio_device": "No audio output device found or failed to open: {err}",
        "err_batch_empty": "Please add at least one file or URL to the queue.",
        "err_batch_no_output": "Please check at least one export option.",
        "err_invalid_project": "No valid project (project.json) found in the selected folder.",
        "file_filter_audio": "Audio / Video Files (*.mp3 *.wav *.flac *.m4a *.ogg *.aac *.wma *.mp4);;All Files (*.*)",
        "save_mix_title": "Save Mix",
        "select_export_folder": "Select Folder to Save Stems",
        "select_project_folder": "Select Project Folder",
        "select_output_folder": "Select Output Folder",
        "open_project_loaded": "Project loaded: {name}",
    },
}

_CURRENT_LANG = "tr"


def set_language(lang: str) -> None:
    """Set active UI language ('tr' or 'en')."""
    global _CURRENT_LANG
    _CURRENT_LANG = lang if lang in STRINGS else "tr"


def get_language() -> str:
    """Return active UI language code."""
    return _CURRENT_LANG


def tr(key: str, /, **fmt: object) -> str:
    """Translate a key using the active language and optional format kwargs."""
    table = STRINGS.get(_CURRENT_LANG, STRINGS["tr"])
    text = table.get(key, STRINGS["tr"].get(key, key))
    if fmt:
        return text.format(**fmt)
    return text


def stem_display_name(stem: str) -> str:
    """Return localized display name for a stem key."""
    key = f"stem_{stem}"
    if key in STRINGS["tr"]:
        return tr(key)
    return stem.capitalize()
