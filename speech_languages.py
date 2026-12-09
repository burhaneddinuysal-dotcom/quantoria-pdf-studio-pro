"""Deterministic offline language detection for speech; no network requests."""
import re
from functools import lru_cache
from importlib.resources import files
from langdetect import DetectorFactory
from langdetect.lang_detect_exception import LangDetectException

@lru_cache(maxsize=1)
def speech_detector_factory():
    factory = DetectorFactory()
    factory.set_seed(0)
    # Synced folders may contain desktop.ini or other helper files.
    # Load only package language profiles, never arbitrary directory entries.
    root = files("langdetect").joinpath("profiles")
    profiles = [item.read_text(encoding="utf-8") for item in sorted(root.iterdir(), key=lambda p: p.name)
                if re.fullmatch(r"[a-z]{2,3}(?:-[a-z]{2})?", item.name) and item.is_file()]
    factory.load_json_profile(profiles)
    return factory

SUPPORTED = {
    "tr", "en", "de", "fr", "es", "it", "pt", "ru", "ar",
    "zh", "ja", "ko", "nl", "pl", "sv", "el", "hi", "uk",
}
PRIMARY_APP_SPEECH_LANGUAGES = ("tr", "en", "fr", "es", "zh", "ja", "pt", "ar")
LOCALES = {
    "tr": "tr_TR", "en": "en_US", "de": "de_DE", "fr": "fr_FR",
    "es": "es_ES", "it": "it_IT", "pt": "pt_PT", "ru": "ru_RU",
    "ar": "ar_SA", "zh": "zh_CN", "ja": "ja_JP", "ko": "ko_KR",
    "nl": "nl_NL", "pl": "pl_PL", "sv": "sv_SE", "el": "el_GR",
    "hi": "hi_IN", "uk": "uk_UA",
}
SPEECH_LANGUAGE_LABELS = {
    "tr": "Türkçe",
    "en": "English",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "ru": "Русский",
    "ar": "العربية",
    "zh": "简体中文",
    "ja": "日本語",
    "ko": "한국어",
    "nl": "Nederlands",
    "pl": "Polski",
    "sv": "Svenska",
    "el": "Ελληνικά",
    "hi": "हिन्दी",
    "uk": "Українська",
}
NEURAL_VOICES = {
    "tr": [("tr-TR-EmelNeural", "Emel (Kadın, Doğal)"), ("tr-TR-AhmetNeural", "Ahmet (Erkek, Doğal)")],
    "en": [
        ("en-US-AvaMultilingualNeural", "Ava Multilingual (Kadın)"),
        ("en-US-AndrewMultilingualNeural", "Andrew Multilingual (Erkek)"),
        ("en-US-JennyNeural", "Jenny (Kadın, US)"),
        ("en-GB-SoniaNeural", "Sonia (Kadın, UK)"),
        ("en-GB-RyanNeural", "Ryan (Erkek, UK)"),
    ],
    "de": [("de-DE-KatjaNeural", "Katja (Kadın)"), ("de-DE-ConradNeural", "Conrad (Erkek)")],
    "fr": [
        ("fr-FR-DeniseNeural", "Denise (Kadın)"),
        ("fr-FR-HenriNeural", "Henri (Erkek)"),
        ("fr-FR-VivienneMultilingualNeural", "Vivienne Multilingual (Kadın)"),
        ("fr-FR-RemyMultilingualNeural", "Remy Multilingual (Erkek)"),
    ],
    "es": [
        ("es-ES-ElviraNeural", "Elvira (Kadın)"),
        ("es-ES-AlvaroNeural", "Alvaro (Erkek)"),
        ("es-MX-DaliaNeural", "Dalia (Kadın, MX)"),
        ("es-MX-JorgeNeural", "Jorge (Erkek, MX)"),
    ],
    "it": [("it-IT-ElsaNeural", "Elsa (Kadın)"), ("it-IT-DiegoNeural", "Diego (Erkek)")],
    "pt": [
        ("pt-BR-FranciscaNeural", "Francisca (Kadın, BR)"),
        ("pt-PT-RaquelNeural", "Raquel (Kadın, PT)"),
        ("pt-PT-DuarteNeural", "Duarte (Erkek, PT)"),
        ("pt-BR-AntonioNeural", "Antonio (Erkek, BR)"),
    ],
    "ru": [("ru-RU-SvetlanaNeural", "Svetlana (Kadın)"), ("ru-RU-DmitryNeural", "Dmitry (Erkek)")],
    "ar": [
        ("ar-SA-ZariyahNeural", "Zariyah (Kadın)"),
        ("ar-SA-HamedNeural", "Hamed (Erkek)"),
        ("ar-EG-SalmaNeural", "Salma (Kadın, EG)"),
        ("ar-EG-ShakirNeural", "Shakir (Erkek, EG)"),
    ],
    "zh": [
        ("zh-CN-XiaoxiaoNeural", "Xiaoxiao (Kadın)"),
        ("zh-CN-YunxiNeural", "Yunxi (Erkek)"),
        ("zh-CN-XiaoyiNeural", "Xiaoyi (Kadın, Doğal)"),
        ("zh-CN-YunjianNeural", "Yunjian (Erkek, Haber)"),
    ],
    "ja": [
        ("ja-JP-NanamiNeural", "Nanami (Kadın)"),
        ("ja-JP-KeitaNeural", "Keita (Erkek)"),
        ("ja-JP-AoiNeural", "Aoi (Kadın)"),
    ],
    "ko": [("ko-KR-SunHiNeural", "SunHi (Kadın)"), ("ko-KR-InJoonNeural", "InJoon (Erkek)")],
    "nl": [("nl-NL-ColetteNeural", "Colette (Kadın)"), ("nl-NL-MaartenNeural", "Maarten (Erkek)")],
    "pl": [("pl-PL-ZofiaNeural", "Zofia (Kadın)"), ("pl-PL-MarekNeural", "Marek (Erkek)")],
    "sv": [("sv-SE-SofieNeural", "Sofie (Kadın)"), ("sv-SE-MattiasNeural", "Mattias (Erkek)")],
    "el": [("el-GR-AthinaNeural", "Athina (Kadın)"), ("el-GR-NestorasNeural", "Nestoras (Erkek)")],
    "hi": [("hi-IN-SwaraNeural", "Swara (Kadın)"), ("hi-IN-MadhurNeural", "Madhur (Erkek)")],
    "uk": [("uk-UA-PolinaNeural", "Polina (Kadın)"), ("uk-UA-OstapNeural", "Ostap (Erkek)")],
}
_TR_UNIQUE_CHARS = set("ğĞşŞıİ")
_UK_UNIQUE_CHARS = set("іїєґІЇЄҐ")
_RU_UNIQUE_CHARS = set("ыэъёЫЭЪЁ")


def normalize_language(value):
    return str(value or "").replace("-", "_").split("_")[0].lower()


def all_speech_language_choices():
    """Return UI selector items starting with auto-detect followed by supported languages."""
    return [("Metinden otomatik algıla", "auto")] + [
        (label, code) for code, label in SPEECH_LANGUAGE_LABELS.items()
    ]


def neural_voices_for_language(language):
    """Return curated Microsoft Neural voices ``(voice_id, display_label)`` for ``language``."""
    code = normalize_language(language)
    return list(NEURAL_VOICES.get(code, NEURAL_VOICES["en"]))


def default_neural_voice(language):
    """Return the default neural voice ID for ``language``."""
    voices = neural_voices_for_language(language)
    return voices[0][0] if voices else "en-US-AvaMultilingualNeural"


def featured_neural_voices() -> list[tuple[str, str]]:
    """Return labeled Microsoft Neural voices covering all 8 primary application languages."""
    return [
        (f"{code.upper()} • {label}", vid)
        for code in PRIMARY_APP_SPEECH_LANGUAGES
        for vid, label in neural_voices_for_language(code)
    ]


def detect_speech_language(text, hint=""):
    # Script evidence is more reliable than statistical models for non-Latin scripts.
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return normalize_language(hint) or None
    total = len(letters)
    hangul = sum("\uac00" <= c <= "\ud7af" or "\u1100" <= c <= "\u11ff" or "\u3130" <= c <= "\u318f" for c in letters)
    japanese = sum("\u3040" <= c <= "\u30ff" for c in letters)
    chinese = sum("\u3400" <= c <= "\u9fff" for c in letters)
    arabic = sum("\u0600" <= c <= "\u06ff" for c in letters)
    greek = sum("\u0370" <= c <= "\u03ff" or "\u1f00" <= c <= "\u1fff" for c in letters)
    devanagari = sum("\u0900" <= c <= "\u097f" for c in letters)
    cyrillic = sum("\u0400" <= c <= "\u04ff" for c in letters)
    if hangul >= 2 or hangul / total > 0.3:
        return "ko"
    if japanese >= 2:
        return "ja"
    if chinese / total > 0.5:
        return "zh"
    if arabic / total > 0.5:
        return "ar"
    if greek / total > 0.4:
        return "el"
    if devanagari / total > 0.4:
        return "hi"
    if cyrillic / total > 0.4:
        if any(c in _UK_UNIQUE_CHARS for c in letters):
            return "uk"
        norm_hint = normalize_language(hint)
        if norm_hint == "uk" and not any(c in _RU_UNIQUE_CHARS for c in letters):
            return "uk"
        return "ru"
    try:
        detector = speech_detector_factory().create()
        detector.append(text[:10000])
        choices = detector.get_probabilities()
        if choices and choices[0].prob >= 0.72:
            language = normalize_language(choices[0].lang)
            if language in SUPPORTED:
                return language
    except LangDetectException:
        pass
    if any(c in _TR_UNIQUE_CHARS for c in letters):
        return "tr"
    hint = normalize_language(hint)
    return hint if hint in SUPPORTED else None
