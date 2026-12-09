"""Audio Executive Briefing: concise spoken document summary + risk briefing for live playback or MP3/WAV export."""
from __future__ import annotations

from pathlib import Path
import re

from ai_assistant import analyze_contract_risks, summarize_document_offline
from neural_speech import export_audiobook
from speech_languages import detect_speech_language, normalize_language


def _clean_for_speech(text: str) -> str:
    text = re.sub(r"[`*_#]+", "", str(text or ""))
    return " ".join(text.split())


_BRIEFING_TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "intro": "Audio briefing for {title}. Total pages: {pages}.",
        "highlights": "Key highlights.",
        "amounts": "Key amounts mentioned: {items}.",
        "dates": "Key dates mentioned: {items}.",
        "risk_score": "Risk summary: overall score {score} out of 100.",
        "finding_line": "Page {page}, {category}: {excerpt}",
        "no_risks": "No major contract risk clauses were flagged.",
        "outro": "Audio executive briefing complete.",
    },
    "tr": {
        "intro": "Belge sesli özeti: {title}. Toplam {pages} sayfa.",
        "highlights": "Öne çıkan başlıklar ve bulgular.",
        "amounts": "Belgede geçen başlıca tutarlar: {items}.",
        "dates": "Belgede geçen başlıca tarihler: {items}.",
        "risk_score": "Risk değerlendirmesi: 100 üzerinden {score} risk puanı tespit edildi.",
        "finding_line": "Sayfa {page}, {category}: {excerpt}",
        "no_risks": "Belirgin sözleşme risk maddesi saptanmadı.",
        "outro": "Sesli özet brifingi tamamlandı.",
    },
    "fr": {
        "intro": "Synthèse audio pour {title}. Nombre total de pages : {pages}.",
        "highlights": "Points clés du document.",
        "amounts": "Principaux montants mentionnés : {items}.",
        "dates": "Principales dates mentionnées : {items}.",
        "risk_score": "Analyse des risques : score global de {score} sur 100.",
        "finding_line": "Page {page}, {category} : {excerpt}",
        "no_risks": "Aucune clause de risque contractuel majeure n'a été détectée.",
        "outro": "La synthèse audio est terminée.",
    },
    "es": {
        "intro": "Resumen de audio para {title}. Total de páginas: {pages}.",
        "highlights": "Aspectos destacados.",
        "amounts": "Importes principales mencionados: {items}.",
        "dates": "Fechas principales mencionadas: {items}.",
        "risk_score": "Resumen de riesgos: puntuación general de {score} sobre 100.",
        "finding_line": "Página {page}, {category}: {excerpt}",
        "no_risks": "No se detectaron cláusulas de riesgo contractual importantes.",
        "outro": "Resumen ejecutivo de audio completado.",
    },
    "zh": {
        "intro": "{title} 的语音摘要简报。共 {pages} 页。",
        "highlights": "核心要点。",
        "amounts": "提及的主要金额：{items}。",
        "dates": "提及的主要日期：{items}。",
        "risk_score": "风险摘要：综合风险评分为 {score} 分（满分 100 分）。",
        "finding_line": "第 {page} 页，{category}：{excerpt}",
        "no_risks": "未发现重大合同风险条款。",
        "outro": "语音执行简报播报完毕。",
    },
    "ja": {
        "intro": "{title} の音声要約ブリーフィングです。全 {pages} ページです。",
        "highlights": "主なハイライト。",
        "amounts": "記載された主な金額：{items}。",
        "dates": "記載された主な日付：{items}。",
        "risk_score": "リスク概要：総合スコアは 100 点満点中 {score} 点です。",
        "finding_line": "{page} ページ、{category}：{excerpt}",
        "no_risks": "重大な契約リスク条項は検出されませんでした。",
        "outro": "音声エグゼクティブブリーフィングを終了します。",
    },
    "pt": {
        "intro": "Resumo em áudio de {title}. Total de páginas: {pages}.",
        "highlights": "Principais destaques.",
        "amounts": "Principais valores mencionados: {items}.",
        "dates": "Principais datas mencionadas: {items}.",
        "risk_score": "Resumo de riscos: pontuação geral de {score} de 100.",
        "finding_line": "Página {page}, {category}: {excerpt}",
        "no_risks": "Nenhuma cláusula de risco contratual relevante foi sinalizada.",
        "outro": "Resumo executivo em áudio concluído.",
    },
    "ar": {
        "intro": "ملخص صوتي للمستند {title}. إجمالي الصفحات: {pages}.",
        "highlights": "أبرز النقاط الرئيسية.",
        "amounts": "أبرز المبالغ المذكورة: {items}.",
        "dates": "أبرز التواريخ المذكورة: {items}.",
        "risk_score": "ملخص المخاطر: الدرجة الإجمالية {score} من 100.",
        "finding_line": "صفحة {page}، {category}: {excerpt}",
        "no_risks": "لم يتم رصد بنود مخاطر تعاقدية رئيسية.",
        "outro": "اكتمل الملخص التنفيذي الصوتي.",
    },
}


def build_audio_briefing(
    path: str,
    *,
    password: str | None = None,
    max_points: int = 8,
    include_risks: bool = True,
    language: str = "auto",
) -> dict:
    """Generate a natural spoken executive briefing script from a PDF with estimated duration."""
    src = Path(path).expanduser().resolve()
    summary = summarize_document_offline(str(src), max_sentences=max(1, int(max_points)), password=password)
    points = [_clean_for_speech(item["text"]) for item in summary.get("summary", []) if _clean_for_speech(item.get("text", ""))]
    sample = " ".join(points[:4]) or src.stem
    lang = normalize_language(language) if language and language != "auto" else (detect_speech_language(sample, "") or "tr")

    risk = analyze_contract_risks(str(src), password=password) if include_risks else {"risk_score": 0, "findings": []}
    findings = risk.get("findings", [])

    tpl = _BRIEFING_TEMPLATES.get(lang, _BRIEFING_TEMPLATES["en"])
    sections: list[str] = [tpl["intro"].format(title=src.stem, pages=summary["pages"])]
    if points:
        sections.append(tpl["highlights"])
        sections.extend(points)
    if summary.get("amounts"):
        sections.append(tpl["amounts"].format(items=", ".join(summary["amounts"][:4])))
    if summary.get("dates"):
        sections.append(tpl["dates"].format(items=", ".join(summary["dates"][:4])))
    if include_risks:
        if findings:
            sections.append(tpl["risk_score"].format(score=risk["risk_score"]))
            for f in findings[:3]:
                sections.append(
                    tpl["finding_line"].format(
                        page=f["page"],
                        category=f["category"],
                        excerpt=_clean_for_speech(f["excerpt"]),
                    )
                )
        else:
            sections.append(tpl["no_risks"])
    sections.append(tpl["outro"])

    script = "\n\n".join(s for s in sections if s.strip())
    word_count = len(script.split())
    estimated_seconds = max(10, round(word_count / 2.4))
    return {
        "title": src.name,
        "pages": int(summary["pages"]),
        "language": lang,
        "script": script,
        "word_count": word_count,
        "estimated_seconds": estimated_seconds,
        "points_count": len(points),
        "risk_count": len(findings),
    }


def export_audio_briefing(
    path: str,
    out_path: str | Path,
    *,
    mode: str = "neural_mp3",
    language: str = "auto",
    voice: str = "",
    rate: float = 0.0,
    max_points: int = 8,
    include_risks: bool = True,
    password: str | None = None,
    synthesizer=None,
    progress_cb=None,
    cancel_check=None,
) -> dict:
    """Build an executive briefing script and render it directly as MP3/WAV audio."""
    briefing = build_audio_briefing(
        path,
        password=password,
        max_points=max_points,
        include_risks=include_risks,
        language=language,
    )
    produced = export_audiobook(
        [briefing["script"]],
        out_path,
        language=briefing["language"],
        voice=voice,
        rate=rate,
        mode=mode,
        synthesizer=synthesizer,
        progress_cb=progress_cb,
        cancel_check=cancel_check,
    )
    return {
        **briefing,
        "output": str(produced),
        "mode": mode,
    }
