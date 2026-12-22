"""PDF del permiso con el formato oficial F DATH08 R06.

Se llena la hoja ELECTRONICO de la plantilla y se convierte a PDF con LibreOffice Calc.
Las firmas se hacen fuera de la app: el solicitante y quien autoriza descargan el PDF,
lo firman con su propio programa y suben el archivo firmado.
"""
from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import threading
from io import BytesIO
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font

from app import models, services

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "Plantilla_Formato_Permiso_F_DATH08_R06.xlsx"

TIPO_PERMISO_CELDAS = {
    "citas_medicas": "C11",
    "reposos_medicos": "F11",
    "calamidad_domestica": "I11",
    "asuntos_oficiales": "L11",
    "vacaciones_planificadas": "O11",
    "anticipo_vacaciones": "S11",
    "permiso_personal": "W11",
}

MAX_PDF = 10 * 1024 * 1024
_CONVERT_LOCK = threading.Lock()


def read_pdf(file) -> bytes:
    """Valida el PDF firmado que suben quien solicita o quien autoriza."""
    content = file.file.read(MAX_PDF + 1)
    if len(content) > MAX_PDF:
        raise services.error(422, "El PDF firmado pesa más de 10 MB.")
    if not content or content.find(b"%PDF-", 0, 1024) < 0:
        raise services.error(422, "El archivo debe ser un PDF firmado válido.")
    return content


def _fill_and_convert(permission) -> bytes:
    wb = openpyxl.load_workbook(TEMPLATE)
    # Solo se imprime la hoja ELECTRONICO: la nómina y el ejemplo manual no salen en el PDF
    for name in list(wb.sheetnames):
        if name != "ELECTRONICO":
            del wb[name]
    ws = wb["ELECTRONICO"]

    user = permission.user
    nombre = f"{user.nombres} {user.apellidos}".strip()
    cargo = permission.cargo or (user.rol.role_name if user.rol else "")
    direccion = permission.direccion or (user.area.nombre if user.area else "")

    ws["F3"] = permission.cedula or ""
    ws["F3"].number_format = "@"
    ws["P3"] = nombre
    ws["D4"] = cargo
    ws["P4"] = direccion
    ws["G5"] = permission.fecha
    ws["S5"] = permission.fecha_fin or permission.fecha
    if permission.hora_desde:
        ws["G6"] = permission.hora_desde
    if permission.hora_hasta:
        ws["S6"] = permission.hora_hasta

    for coord in TIPO_PERMISO_CELDAS.values():
        ws[coord].value = None
    checkbox = TIPO_PERMISO_CELDAS.get(permission.tipo_permiso or "")
    if checkbox:
        ws[checkbox] = "X"
        ws[checkbox].font = Font(name=ws[checkbox].font.name, size=ws[checkbox].font.sz, bold=True)
        ws[checkbox].alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    descripcion = permission.motivo or ""
    ws["B14"] = descripcion
    ws["B14"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    if descripcion:
        lines = max(1, math.ceil(len(descripcion) / 105))
        ws.row_dimensions[14].height = max(ws.row_dimensions[14].height or 14.25, lines * 13 + 4)

    observaciones = permission.observaciones or ""
    ws["B18"] = observaciones
    ws["B18"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    if observaciones:
        lines = max(1, math.ceil(len(observaciones) / 105))
        ws.row_dimensions[18].height = max(ws.row_dimensions[18].height or 27, lines * 13 + 5)

    ws["D22"] = nombre
    # El nombre y la firma de quien autoriza los completa quien firma externamente el PDF
    ws["P22"] = None

    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _convert_to_pdf(xlsx: bytes) -> bytes:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise services.error(500, "El servidor no tiene LibreOffice para generar el PDF del permiso.")
    with tempfile.TemporaryDirectory(prefix="permiso-pdf-") as tmp:
        folder = Path(tmp)
        source = folder / "permiso.xlsx"
        source.write_bytes(xlsx)
        profile = (folder / "lo-profile").as_uri()
        command = [
            soffice, f"-env:UserInstallation={profile}", "--headless", "--norestore",
            "--convert-to", "pdf:calc_pdf_Export", "--outdir", str(folder), str(source),
        ]
        # Un solo perfil de LibreOffice a la vez evita choques entre peticiones simultáneas
        with _CONVERT_LOCK:
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            except subprocess.TimeoutExpired:
                raise services.error(500, "LibreOffice tardó demasiado al generar el PDF del permiso.")
        pdf = source.with_suffix(".pdf")
        if result.returncode != 0 or not pdf.exists():
            detail = (result.stderr or result.stdout or "").strip()
            raise services.error(500, f"No se pudo generar el PDF del permiso. {detail}"[:300])
        content = pdf.read_bytes()
        if not content.startswith(b"%PDF-"):
            raise services.error(500, "LibreOffice no devolvió un PDF válido para el permiso.")
        return content


def build_permission_pdf(permission: models.Permission) -> bytes:
    """Genera el PDF del formato oficial con los datos del permiso, sin firmas."""
    xlsx = _fill_and_convert(permission)
    return _convert_to_pdf(xlsx)


def file_name(permission: models.Permission, kind: str = "generado") -> str:
    suffix = {"generado": "", "firmado_solicitante": "_firmado_solicitante", "firmado": "_firmado"}[kind]
    return f"permiso_{permission.fecha.isoformat()}_{permission.user.username}{suffix}.pdf"[:200]
