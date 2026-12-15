"""Texto de un PDF o Word subido por el docente. El archivo no se guarda: solo se lee en memoria."""
import io
import re
import textwrap
import zipfile

from .guards import ValidationError, neutralize

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_PAGES = 20
MAX_UNZIPPED_BYTES = 40 * 1024 * 1024
MIN_CHARS, MAX_CHARS = 200, 24_000
RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}\s?-\s?[\dkK]\b")


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        raise ValidationError("El PDF está protegido con contraseña.")
    if len(reader.pages) > MAX_PAGES:
        raise ValidationError(f"El archivo supera las {MAX_PAGES} páginas.")
    # El modo «layout» conserva la sangría del código; se le quita el margen común de cada página.
    return "\n".join(textwrap.dedent(page.extract_text(extraction_mode="layout") or "") for page in reader.pages)


def _docx(data: bytes) -> str:
    from docx import Document
    from docx.table import Table

    with zipfile.ZipFile(io.BytesIO(data)) as package:
        if "word/document.xml" not in package.namelist():
            raise ValidationError("El archivo no es un documento de Word (.docx).")
        if sum(item.file_size for item in package.infolist()) > MAX_UNZIPPED_BYTES:
            raise ValidationError("El documento es demasiado grande por dentro.")
    lines = []
    for block in Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            lines += [" | ".join(cell.text.strip() for cell in row.cells) for row in block.rows]
        else:
            lines.append(block.text)
    return "\n".join(lines)


def extract(data: bytes, *, min_chars: int = MIN_CHARS) -> tuple[str, bool]:
    """Devuelve (texto, se_omitió_algo). El formato se decide por el contenido, no por el nombre."""
    if not data or len(data) > MAX_FILE_BYTES:
        raise ValidationError("El archivo debe pesar como máximo 5 MB.")
    if data.startswith(b"%PDF"):
        reader = _pdf
    elif data.startswith(b"PK"):
        reader = _docx
    else:
        raise ValidationError("Solo se aceptan archivos PDF o Word (.docx).")
    try:
        text = reader(data)
    except ValidationError:
        raise
    except Exception:  # noqa: BLE001 - cualquier archivo dañado se informa igual, sin detalles internos
        raise ValidationError("No se pudo leer el archivo. Revisa que no esté dañado.") from None
    # Se juntan los espacios repetidos dentro de la línea, nunca la sangría (código).
    text = re.sub(r"(?<=\S)[ \t]{2,}", " ", text.replace("\x00", "").replace("\t", "    "))
    text = re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text).strip("\n")
    if len(text.strip()) < min_chars:
        raise ValidationError("El archivo casi no tiene texto (¿está escaneado como imagen?). Sube la versión con texto.")
    if len(text) > MAX_CHARS:
        raise ValidationError("El archivo es demasiado largo para importarlo como una sola actividad.")
    if RUT.search(text):
        raise ValidationError("El archivo contiene un RUT. Quita los datos personales antes de subirlo.")
    # Enlaces, correos o frases dirigidas a la IA se quitan línea por línea, conservando el resto.
    lines = text.split("\n")
    safe = [neutralize(line, "[omitido]") for line in lines]
    return "\n".join(safe), safe != lines
