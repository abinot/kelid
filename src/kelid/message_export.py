"""Self-contained documents carrying a copyable encrypted message."""

from pathlib import Path

from kelid.container import ContainerError, decode_container
from kelid.text_codec import BEGIN_MARKER, END_MARKER, decode_text_armor

TEXT_FORMATS = ("txt", "md", "html", "pdf")
_HTML = '<!doctype html><html lang="fa"><meta charset="utf-8"><title>اَبینوت کلید</title>'
_PRE = '<pre dir="auto" style="white-space:pre-wrap;overflow-wrap:anywhere;unicode-bidi:plaintext;font:16px/2 Hack,monospace">'
_FENCE = "```text\n"


def render_message(armor: str, extension: str) -> bytes:
    """Only emit canonical text armor, never user markup or unencrypted notes."""
    if extension not in TEXT_FORMATS or not armor.startswith(BEGIN_MARKER) or not armor.endswith(END_MARKER):
        raise ValueError("نوشتهٔ رمزشده یا پسوند برون‌داد درست نیست.")
    decode_container(decode_text_armor(armor), views=True)
    if extension == "md":
        return f"{_FENCE}{armor}\n```\n".encode()
    if extension == "html":
        # The validated alphabets and fixed markers contain no HTML metacharacters.
        return f"{_HTML}{_PRE}{armor}</pre></html>".encode()
    if extension == "pdf":
        return _pdf(armor)
    return armor.encode()


def _pdf(armor: str) -> bytes:
    from fpdf import FPDF

    if len(armor) > 128 * 1024:
        raise ValueError("برای نوشتهٔ بلندتر، پسوند دیگری برگزینید.")
    pdf = FPDF()
    pdf.add_font("Kelid", fname=Path(__file__).parent / "fonts" / "DejaVuSans-Kelid.ttf")
    pdf.add_page()
    pdf.set_font("Kelid", size=11)
    pdf.set_text_shaping(True, direction="rtl")
    pdf.cell(0, 10, BEGIN_MARKER, align="C", new_x="LMARGIN", new_y="NEXT")
    body = armor[len(BEGIN_MARKER):-len(END_MARKER)].strip()
    if body.isascii():
        pdf.set_text_shaping(False)
        pdf.set_font("Courier", size=10)
        pdf.multi_cell(0, 6, body, new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.multi_cell(0, 7, body, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Kelid", size=11)
    pdf.set_text_shaping(True, direction="rtl")
    pdf.cell(0, 10, END_MARKER, align="C")
    pdf.embed_file(bytes=armor.encode(), basename="message.txt", compress=False)
    return bytes(pdf.output())


def read_document(raw: bytes) -> bytes:
    """Read only our bounded text wrappers; never execute HTML or parse a PDF."""
    if raw.startswith(b"%PDF-"):
        start = raw.find(BEGIN_MARKER.encode())
        end = raw.find(END_MARKER.encode())
        if (start < 0 or end < start or end - start > 256 * 1024 or not raw.rstrip().endswith(b"%%EOF")
                or raw.count(BEGIN_MARKER.encode()) != 1 or raw.count(END_MARKER.encode()) != 1):
            raise ContainerError("پیوست نوشتهٔ رمزشده پیدا نشد.")
        raw = raw[start:end + len(END_MARKER.encode())]
    elif raw.startswith((_FENCE.encode(), _HTML.encode())):
        head, tail = ((_FENCE, "\n```") if raw.startswith(b"```") else (_HTML + _PRE, "</pre></html>"))
        raw = raw.rstrip()
        if not raw.startswith(head.encode()) or not raw.endswith(tail.encode()):
            raise ContainerError("قاب نوشتهٔ رمزشده ناتمام است.")
        raw = raw[len(head.encode()):-len(tail.encode())]
    if raw.lstrip().startswith(b"-----"):
        return decode_text_armor(raw.decode("utf-8"))
    return raw
