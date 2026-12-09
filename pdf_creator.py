"""Multi-format local PDF creator: Markdown/Text, HTML, DOCX, and structured blank templates."""
from __future__ import annotations

from html import escape
import os
from pathlib import Path
import re
import sys
import tempfile

import fitz

from page_engineering import PAGE_SIZES_PT


def _validate_pdf_output(output: str, sources: tuple[str, ...] = ()) -> Path:
    target = Path(output).expanduser().resolve()
    if target.suffix.lower() != ".pdf":
        raise ValueError("Çıktı uzantısı .pdf olmalıdır.")
    if not target.parent.is_dir():
        raise FileNotFoundError("Hedef klasör bulunamadı.")
    for src in sources:
        if src and target == Path(src).expanduser().resolve():
            raise ValueError("Kaynak dosya üzerine yazılamaz; farklı bir PDF adı seçin.")
    return target


def _assets_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "assets"


def _font_css() -> str:
    assets = _assets_dir()
    if (assets / "DejaVuSans.ttf").is_file():
        return (
            "@font-face { font-family: 'QuantoriaSans'; src: url('DejaVuSans.ttf'); }\n"
            "body { font-family: 'QuantoriaSans', sans-serif; font-size: 10.5pt; line-height: 1.5; color: #1e293b; }\n"
        )
    return "body { font-family: sans-serif; font-size: 10.5pt; line-height: 1.5; color: #1e293b; }\n"


def _render_html_to_pdf(body_html: str, output: str, *, title: str = "", extra_dirs: list[Path] | None = None) -> Path:
    target = _validate_pdf_output(output)
    css = (
        _font_css()
        + "h1 { font-size: 18pt; color: #0f172a; margin: 14pt 0 6pt; border-bottom: 1px solid #cbd5e1; padding-bottom: 4pt; }\n"
        + "h2 { font-size: 14pt; color: #1e3a8a; margin: 12pt 0 4pt; }\n"
        + "h3 { font-size: 11.5pt; color: #334155; margin: 10pt 0 4pt; }\n"
        + "p { margin: 0 0 8pt; }\n"
        + "ul, ol { margin: 4pt 0 8pt 18pt; }\n"
        + "li { margin-bottom: 3pt; }\n"
        + "pre { background: #f1f5f9; border: 1px solid #cbd5e1; padding: 8pt; font-size: 9pt; white-space: pre-wrap; }\n"
        + "code { background: #f1f5f9; padding: 1pt 3pt; font-size: 9.5pt; }\n"
        + "table { width: 100%; border-collapse: collapse; margin: 8pt 0; }\n"
        + "th, td { border: 1px solid #cbd5e1; padding: 5pt 7pt; text-align: left; vertical-align: top; }\n"
        + "th { background: #e2e8f0; font-weight: bold; }\n"
        + "hr { border: 0; border-top: 1px solid #cbd5e1; margin: 12pt 0; }\n"
    )
    head_title = f"<title>{escape(title)}</title>" if title else ""
    full_html = (
        f"<!doctype html><html><head><meta charset='utf-8'/>{head_title}"
        f"<style>{css}</style></head><body>{body_html}</body></html>"
    )

    archive_dirs = []
    assets = _assets_dir()
    if assets.is_dir():
        archive_dirs.append(str(assets))
    for d in extra_dirs or ():
        if d.is_dir():
            archive_dirs.append(str(d))
    archive = fitz.Archive(archive_dirs) if archive_dirs else None

    mediabox = fitz.paper_rect("a4")
    where = mediabox + (42, 46, -42, -46)

    tmp: Path | None = None
    tmp2: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-create-", suffix=".pdf", dir=target.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)

        story = fitz.Story(html=full_html, archive=archive) if archive else fitz.Story(html=full_html)
        writer = fitz.DocumentWriter(str(tmp))
        more = True
        while more:
            device = writer.begin_page(mediabox)
            more, _ = story.place(where)
            story.draw(device, None)
            writer.end_page()
            del device
        writer.close()
        del writer
        del story

        if title:
            tmp2 = tmp.with_suffix(".meta.pdf")
            with fitz.open(str(tmp)) as doc:
                doc.set_metadata({"title": title, "creator": "Quantoria PDF Studio"})
                doc.save(str(tmp2), garbage=4, deflate=True)
            os.replace(tmp2, target)
        else:
            os.replace(tmp, target)
        return target
    finally:
        for p in (tmp, tmp2):
            if p is not None and p.exists():
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass


def _inline_markdown(text: str) -> str:
    s = escape(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    return s


def _markdown_to_html(md_text: str) -> str:
    lines = md_text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    in_code = False
    code_buf: list[str] = []
    list_mode: str | None = None
    para_buf: list[str] = []

    def flush_para():
        nonlocal para_buf
        if para_buf:
            joined = "<br/>".join(_inline_markdown(x) for x in para_buf)
            out.append(f"<p>{joined}</p>")
            para_buf = []

    def close_list():
        nonlocal list_mode
        if list_mode:
            out.append(f"</{list_mode}>")
            list_mode = None

    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("```"):
            flush_para()
            close_list()
            if in_code:
                out.append("<pre><code>" + escape("\n".join(code_buf)) + "</code></pre>")
                code_buf = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_buf.append(raw)
            continue
        if not stripped:
            flush_para()
            close_list()
            continue
        if stripped in {"---", "***", "___"}:
            flush_para()
            close_list()
            out.append("<hr/>")
            continue
        heading_m = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if heading_m:
            flush_para()
            close_list()
            lvl = len(heading_m.group(1))
            out.append(f"<h{lvl}>{_inline_markdown(heading_m.group(2))}</h{lvl}>")
            continue
        ul_m = re.match(r"^[-*+]\s+(.*)$", stripped)
        if ul_m:
            flush_para()
            if list_mode != "ul":
                close_list()
                out.append("<ul>")
                list_mode = "ul"
            out.append(f"<li>{_inline_markdown(ul_m.group(1))}</li>")
            continue
        ol_m = re.match(r"^\d+[.)]\s+(.*)$", stripped)
        if ol_m:
            flush_para()
            if list_mode != "ol":
                close_list()
                out.append("<ol>")
                list_mode = "ol"
            out.append(f"<li>{_inline_markdown(ol_m.group(1))}</li>")
            continue
        close_list()
        para_buf.append(raw.rstrip())

    if in_code and code_buf:
        out.append("<pre><code>" + escape("\n".join(code_buf)) + "</code></pre>")
    flush_para()
    close_list()
    return "\n".join(out) or "<p></p>"


def create_pdf_from_text(
    text: str,
    output: str,
    *,
    title: str = "",
    is_markdown: bool = False,
) -> Path:
    """Create a multi-page UTF-8 PDF from plain text or Markdown."""
    if not text or not text.strip():
        raise ValueError("PDF oluşturulacak metin boş olamaz.")
    if is_markdown:
        body = _markdown_to_html(text)
    else:
        paragraphs = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", text.strip()) if p.strip()]
        body = "\n".join(
            "<p>" + "<br/>".join(escape(line) for line in p.splitlines()) + "</p>"
            for p in paragraphs
        )
    if title.strip() and not is_markdown:
        body = f"<h1>{escape(title.strip())}</h1>\n{body}"
    return _render_html_to_pdf(body, output, title=title.strip())


def _sanitize_html_for_pdf(raw: str) -> str:
    """Strip active script/embed tags and block external/traversal resource URLs."""
    cleaned = raw
    for tag in ("script", "iframe", "object", "embed", "applet"):
        cleaned = re.sub(
            rf"<{tag}\b[^>]*>.*?</{tag}>",
            "",
            cleaned,
            flags=re.IGNORECASE | re.DOTALL,
        )
        cleaned = re.sub(rf"<{tag}\b[^>]*/?>", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<link\b[^>]*>", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(
        r"<meta\b[^>]*http-equiv\s*=\s*['\"]?refresh[^>]*>",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    # Neutralize quoted src/href attributes pointing outside safe relative children.
    cleaned = re.sub(
        r"""\b(src|href)\s*=\s*(['"])\s*(?:(?:https?|file|javascript|vbscript|data):|//|\.\.[/\\])[^'"]*\2""",
        r'\1=\2#\2',
        cleaned,
        flags=re.IGNORECASE,
    )
    # Neutralize unquoted src/href attributes too.
    cleaned = re.sub(
        r"""\b(src|href)\s*=\s*(?!['"])(?:(?:https?|file|javascript|vbscript|data):|//|\.\.[/\\])[^\s>]*""",
        r'\1="#"',
        cleaned,
        flags=re.IGNORECASE,
    )
    # Neutralize CSS url(...) references to remote/file/traversal paths.
    cleaned = re.sub(
        r"""url\(\s*(['"]?)\s*(?:(?:https?|file|javascript|vbscript|data):|//|\.\.[/\\])[^)'"]*\1\s*\)""",
        "none",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned


def create_pdf_from_html_file(html_path: str, output: str) -> Path:
    """Convert a local HTML file into a multi-page PDF without network requests."""
    src = Path(html_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError("HTML dosyası bulunamadı.")
    raw = ""
    for enc in ("utf-8", "utf-8-sig", "cp1254", "latin-1"):
        try:
            raw = src.read_text(encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    if not raw.strip():
        raise ValueError("HTML dosyası boş.")
    cleaned = _sanitize_html_for_pdf(raw)
    body_match = re.search(r"<body[^>]*>(.*)</body>", cleaned, flags=re.IGNORECASE | re.DOTALL)
    body = body_match.group(1) if body_match else cleaned
    return _render_html_to_pdf(body, output, title=src.stem, extra_dirs=[src.parent])


def create_pdf_from_docx(docx_path: str, output: str) -> Path:
    """Convert a Word (.docx) file directly to PDF locally without Microsoft Word."""
    src = Path(docx_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError("Word (.docx) dosyası bulunamadı.")
    try:
        from docx import Document
        from docx.oxml.table import CT_Tbl
        from docx.oxml.text.paragraph import CT_P
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:
        raise ValueError("DOCX dönüştürme için python-docx bileşeni gereklidir.") from exc

    doc = Document(str(src))
    parts: list[str] = []

    def render_para(p: Paragraph) -> str:
        runs_html = []
        for run in p.runs:
            txt = escape(run.text)
            if not txt:
                continue
            if run.bold:
                txt = f"<strong>{txt}</strong>"
            if run.italic:
                txt = f"<em>{txt}</em>"
            if run.underline:
                txt = f"<u>{txt}</u>"
            runs_html.append(txt)
        content = "".join(runs_html) or escape(p.text)
        if not content.strip():
            return "<p>&nbsp;</p>"
        sname = (p.style.name or "").lower() if p.style else ""
        if "heading 1" in sname or sname == "title":
            return f"<h1>{content}</h1>"
        if "heading 2" in sname:
            return f"<h2>{content}</h2>"
        if "heading 3" in sname:
            return f"<h3>{content}</h3>"
        if "list bullet" in sname:
            return f"<ul><li>{content}</li></ul>"
        if "list number" in sname:
            return f"<ol><li>{content}</li></ol>"
        return f"<p>{content}</p>"

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            parts.append(render_para(Paragraph(child, doc)))
        elif isinstance(child, CT_Tbl):
            tbl = Table(child, doc)
            rows_html = []
            for r_idx, row in enumerate(tbl.rows):
                tag = "th" if r_idx == 0 else "td"
                cells = "".join(f"<{tag}>{escape(cell.text.strip())}</{tag}>" for cell in row.cells)
                rows_html.append(f"<tr>{cells}</tr>")
            if rows_html:
                parts.append("<table>" + "".join(rows_html) + "</table>")

    body_html = "\n".join(parts) or "<p>(Boş Word belgesi)</p>"
    return _render_html_to_pdf(body_html, output, title=src.stem)


def create_blank_template_pdf(
    output: str,
    *,
    page_size: str = "A4",
    pages: int = 1,
    template: str = "blank",
) -> Path:
    """Create a fresh blank, lined, grid, or dotted notebook PDF."""
    if page_size not in PAGE_SIZES_PT:
        raise ValueError(f"Desteklenmeyen sayfa boyutu: {page_size}")
    if not (1 <= int(pages) <= 200):
        raise ValueError("Sayfa sayısı 1 ile 200 arasında olmalıdır.")
    if template not in {"blank", "lined", "grid", "dot"}:
        raise ValueError("Şablon 'blank', 'lined', 'grid' veya 'dot' olmalıdır.")

    target = _validate_pdf_output(output)
    w, h = PAGE_SIZES_PT[page_size]
    doc = fitz.open()
    tmp: Path | None = None
    try:
        margin = 36.0
        step = 24.0
        line_col = (0.80, 0.85, 0.92)
        for _ in range(int(pages)):
            page = doc.new_page(width=w, height=h)
            if template == "lined":
                shape = page.new_shape()
                y = margin + step
                while y <= h - margin:
                    shape.draw_line(fitz.Point(margin, y), fitz.Point(w - margin, y))
                    y += step
                shape.finish(color=line_col, width=0.6)
                shape.commit()
            elif template == "grid":
                shape = page.new_shape()
                x = margin
                while x <= w - margin:
                    shape.draw_line(fitz.Point(x, margin), fitz.Point(x, h - margin))
                    x += step
                y = margin
                while y <= h - margin:
                    shape.draw_line(fitz.Point(margin, y), fitz.Point(w - margin, y))
                    y += step
                shape.finish(color=line_col, width=0.5)
                shape.commit()
            elif template == "dot":
                shape = page.new_shape()
                y = margin
                while y <= h - margin:
                    x = margin
                    while x <= w - margin:
                        shape.draw_circle(fitz.Point(x, y), 0.9)
                        x += step
                    y += step
                shape.finish(color=(0.68, 0.74, 0.84), fill=(0.68, 0.74, 0.84), width=0.4)
                shape.commit()

        with tempfile.NamedTemporaryFile(
            prefix=".quantoria-tpl-", suffix=".pdf", dir=target.parent, delete=False
        ) as handle:
            tmp = Path(handle.name)
        doc.save(str(tmp), garbage=4, deflate=True)
        os.replace(tmp, target)
        return target
    finally:
        doc.close()
        if tmp is not None and tmp.exists():
            tmp.unlink(missing_ok=True)
