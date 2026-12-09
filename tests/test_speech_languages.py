import pytest
from speech_languages import detect_speech_language, normalize_language


@pytest.mark.parametrize("text, expected", [
    ("Bu belge profesyonel bir sunum için hazırlanmıştır. Lütfen açıklamaları dikkatli bir şekilde okuyunuz.", "tr"),
    ("This document provides detailed information about the project. Please read the instructions carefully.", "en"),
    ("Ce document présente les informations détaillées du projet. Veuillez lire attentivement les instructions.", "fr"),
    ("Este documento contiene información detallada sobre el proyecto. Por favor, lea las instrucciones con atención.", "es"),
    ("Este documento apresenta informações detalhadas sobre o projeto. Por favor, leia as instruções com atenção.", "pt"),
    ("本文档包含有关项目的详细信息。请仔细阅读说明。", "zh"),
    ("この文書にはプロジェクトの詳細情報が含まれています。説明をよくお読みください。", "ja"),
    ("يحتوي هذا المستند على معلومات مفصلة حول المشروع. يرجى قراءة التعليمات بعناية.", "ar"),
])
def test_supported_languages(text, expected):
    assert detect_speech_language(text) == expected


def test_ambiguous_text_and_document_language_hint():
    assert detect_speech_language("12345") is None
    assert detect_speech_language("12345", "pt-BR") == "pt"
    assert normalize_language("zh-CN") == "zh"
