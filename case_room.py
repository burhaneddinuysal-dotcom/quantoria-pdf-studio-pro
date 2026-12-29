"""Multi-PDF Case & Research Room: cross-document offline Q&A, risk matrix, and divergence analysis."""
from __future__ import annotations

from collections import Counter
import math
import os
from pathlib import Path
import tempfile

from ai_assistant import (
    _best_verbatim_quote,
    _expand_query_tokens,
    _extract_pages,
    _token_match_weight,
    _tokenize,
    analyze_contract_risks,
    describe_ai_processing,
    summarize_document_offline,
)


_MAX_CASE_DOCS = 30


def _resolve_paths(paths: list[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for raw in paths or ():
        if not raw:
            continue
        p = Path(raw).expanduser().resolve()
        key = str(p).casefold()
        if p.is_file() and p.suffix.lower() == ".pdf" and key not in seen:
            seen.add(key)
            unique.append(str(p))
            if len(unique) >= _MAX_CASE_DOCS:
                break
    if not unique:
        raise ValueError("Analiz edilecek en az bir PDF seçin.")
    return unique


def analyze_case_room(paths: list[str], passwords: dict[str, str] | None = None) -> dict:
    """Analyze up to 30 PDFs together for summaries, contract risk matrix, shared keywords, and divergences."""
    resolved = _resolve_paths(paths)
    pw_map = passwords or {}
    documents: list[dict] = []
    risk_matrix: dict[str, list[dict]] = {}
    doc_kw_counter: Counter[str] = Counter()
    total_pages = 0

    for p in resolved:
        pw = pw_map.get(p)
        name = Path(p).name
        try:
            summary = summarize_document_offline(p, max_sentences=4, password=pw)
        except ValueError:
            pages = _extract_pages(p, pw)
            summary = {
                "pages": len(pages),
                "summary": [],
                "keywords": [],
                "amounts": [],
                "dates": [],
                "clauses": [],
            }
        risk = analyze_contract_risks(p, password=pw)
        pages_n = int(summary.get("pages") or risk.get("pages") or 0)
        total_pages += pages_n

        for kw in set(summary.get("keywords", [])):
            doc_kw_counter[kw] += 1

        for finding in risk.get("findings", []):
            cat = finding["category"]
            risk_matrix.setdefault(cat, []).append({
                "file": name,
                "path": p,
                "page": int(finding["page"]),
                "severity": finding["severity"],
                "excerpt": finding["excerpt"],
            })

        documents.append({
            "path": p,
            "name": name,
            "pages": pages_n,
            "risk_score": int(risk.get("risk_score", 0)),
            "counts": dict(risk.get("counts", {})),
            "amounts": list(summary.get("amounts", [])),
            "dates": list(summary.get("dates", [])),
            "keywords": list(summary.get("keywords", [])),
            "summary": list(summary.get("summary", [])),
        })

    shared_keywords = [kw for kw, cnt in doc_kw_counter.most_common(25) if cnt >= 2][:15]

    divergences: list[str] = []
    if len(documents) >= 2:
        scores = [(d["risk_score"], d["name"]) for d in documents]
        hi_score, hi_name = max(scores)
        lo_score, lo_name = min(scores)
        if hi_score - lo_score >= 20:
            divergences.append(
                f"Risk skoru farkı yüksek ({hi_name}: {hi_score}/100 vs {lo_name}: {lo_score}/100)."
            )
        docs_with_amounts = [d for d in documents if d["amounts"]]
        if len(docs_with_amounts) >= 2:
            amt_sets = [set(d["amounts"][:3]) for d in docs_with_amounts]
            if len({frozenset(s) for s in amt_sets}) > 1:
                parts = [f"{d['name']}: {', '.join(d['amounts'][:2])}" for d in docs_with_amounts[:4]]
                divergences.append("Belgeler arasında farklı parasal tutarlar tespit edildi (" + " | ".join(parts) + ").")

        for cat, items in risk_matrix.items():
            present_files = {it["file"] for it in items}
            if 0 < len(present_files) < len(documents):
                missing = [d["name"] for d in documents if d["name"] not in present_files]
                divergences.append(
                    f"'{cat}' maddesi {len(present_files)}/{len(documents)} belgede var (eksik: {', '.join(missing[:3])})."
                )
                if len(divergences) >= 6:
                    break

    return {
        "document_count": len(documents),
        "total_pages": total_pages,
        "documents": documents,
        "shared_keywords": shared_keywords,
        "risk_matrix": risk_matrix,
        "divergences": divergences,
        "processing": describe_ai_processing("local_offline"),
    }


def ask_case_room(
    paths: list[str],
    question: str,
    *,
    top_k: int = 8,
    passwords: dict[str, str] | None = None,
) -> list[dict]:
    """Cross-document BM25/TF-IDF passage search returning ranked evidence with file and page citations."""
    q_tokens = list(dict.fromkeys(_tokenize(question)))
    if not q_tokens:
        raise ValueError("Lütfen anlamlı bir soru veya anahtar kelime girin.")
    weighted_terms = _expand_query_tokens(q_tokens)
    resolved = _resolve_paths(paths)
    pw_map = passwords or {}

    import re
    passages: list[tuple[str, str, int, str, list[str]]] = []
    for p in resolved:
        fname = Path(p).name
        for page_num, ptext in _extract_pages(p, pw_map.get(p)):
            blocks = [b for b in re.split(r"\n\s*\n+", ptext) if len(" ".join(b.split())) >= 15]
            if not blocks and ptext.strip():
                blocks = [ptext]
            for para in blocks:
                cleaned = " ".join(para.split())
                toks = _tokenize(cleaned)
                if toks:
                    passages.append((p, fname, page_num, cleaned, toks))

    if not passages:
        return []

    n_docs = len(passages)
    avg_dl = sum(len(p[4]) for p in passages) / max(1, n_docs)
    df = {
        qt: sum(1 for *_, toks in passages if any(_token_match_weight(qt, pt) > 0 for pt in toks))
        for qt, _ in weighted_terms
    }

    k1, b = 1.4, 0.6
    hits: list[dict] = []
    for path_str, fname, page_num, cleaned, toks in passages:
        dl = len(toks)
        score = 0.0
        matched_q = 0
        for qt, term_weight in weighted_terms:
            tf = sum(_token_match_weight(qt, pt) for pt in toks) * term_weight
            if tf <= 0:
                continue
            if term_weight >= 1.0:
                matched_q += 1
            idf = math.log(1.0 + (n_docs - df[qt] + 0.5) / (df[qt] + 0.5))
            norm_tf = (tf * (k1 + 1.0)) / (tf + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl))))
            score += idf * norm_tf
        if score > 0:
            if matched_q == 0:
                matched_q = 1
            coverage = matched_q / len(q_tokens)
            final_score = score * (0.6 + 0.4 * min(1.0, coverage))
            hits.append({
                "file": fname,
                "path": path_str,
                "page": page_num,
                "score": round(final_score, 3),
                "excerpt": cleaned[:420],
                "quote": _best_verbatim_quote(cleaned, weighted_terms),
                "processing_mode": "local_offline",
            })

    hits.sort(key=lambda h: h["score"], reverse=True)
    return hits[:top_k]


def export_case_room_markdown(analysis: dict, dst_path: str) -> str:
    """Atomically write a comparative Markdown report for the multi-PDF Case Room."""
    dst = Path(dst_path).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Quantoria Vaka / Araştırma Odası Raporu",
        "",
        f"- **Belge Sayısı:** {analysis.get('document_count', 0)}",
        f"- **Toplam Sayfa:** {analysis.get('total_pages', 0)}",
        "",
        "## Belgeler Karşılaştırması",
        "| Belge | Sayfa | Risk Skoru | Tutarlar |",
        "|---|---:|---:|---|",
    ]
    for d in analysis.get("documents", []):
        amts = ", ".join(d.get("amounts", [])[:3]) or "—"
        lines.append(f"| {d['name']} | {d['pages']} | {d['risk_score']}/100 | {amts} |")

    shared = analysis.get("shared_keywords", [])
    if shared:
        lines.extend(["", "## Ortak Kavramlar", ", ".join(shared)])

    divs = analysis.get("divergences", [])
    if divs:
        lines.extend(["", "## Farklılık ve Ayrışmalar"])
        lines.extend(f"- {d}" for d in divs)

    matrix = analysis.get("risk_matrix", {})
    if matrix:
        lines.extend(["", "## Risk Matrisi"])
        for cat, items in matrix.items():
            lines.append(f"### {cat}")
            for it in items[:10]:
                lines.append(f"- **{it['file']} (S.{it['page']}, {it['severity'].upper()}):** {it['excerpt']}")

    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".md", prefix=".quantoria-case-", dir=dst.parent, delete=False
    ) as handle:
        tmp = Path(handle.name)
        handle.write("\n".join(lines) + "\n")
    os.replace(tmp, dst)
    return str(dst)
