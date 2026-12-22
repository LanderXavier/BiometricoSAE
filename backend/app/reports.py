"""Reporte mensual de actividades en la plantilla oficial de reporte."""
from copy import copy
from datetime import date, timedelta
from io import BytesIO
from math import ceil
from pathlib import Path

import openpyxl
from sqlalchemy import select

from app import models, services

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "Plantilla_Reporte_Mensual.xlsx"

MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
WEEKDAYS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def month_bounds(mes: str) -> tuple[date, date]:
    """Valida AAAA-MM y devuelve el primer día del mes y el del mes siguiente."""
    try:
        year, month = (int(p) for p in mes.split("-"))
        if len(mes) != 7 or not 1 <= month <= 12:
            raise ValueError
        first = date(year, month, 1)
    except (TypeError, ValueError):
        raise services.error(422, "El mes debe tener el formato AAAA-MM.")
    next_first = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return first, next_first


def weekly_groups(records: list[models.Attendance]) -> list[tuple[date, list[models.Attendance]]]:
    """Agrupa las jornadas por semana calendario (lunes a domingo)."""
    groups: dict[date, list[models.Attendance]] = {}
    for rec in records:
        monday = rec.fecha - timedelta(days=rec.fecha.weekday())
        groups.setdefault(monday, []).append(rec)
    return sorted(groups.items())


def build_report(db, user: models.User, month: str) -> bytes:
    """Llena la plantilla mensual con las actividades registradas por el empleado."""
    first, next_first = month_bounds(month)
    records = db.scalars(
        select(models.Attendance).where(
            models.Attendance.user_id == user.id,
            models.Attendance.fecha >= first,
            models.Attendance.fecha < next_first,
        ).order_by(models.Attendance.fecha)
    ).all()
    days = [rec for rec in records if rec.actividades and rec.estado != "rechazado"]

    wb = openpyxl.load_workbook(TEMPLATE)
    ws = wb.active
    month_index = first.month
    ws.title = MONTHS[month_index - 1]

    # En el pie solo quedan las firmas de "Elaborado por" y "Aprobado por"
    role_row = next(
        (row[0].row for row in ws.iter_rows(min_row=47)
         if any(str(cell.value or "").strip() in {"Responsable de UTIC", "Director Ejecutivo"} for cell in row)),
        None,
    )
    if role_row:
        for merged in list(ws.merged_cells.ranges):
            if merged.min_row == role_row:
                ws.unmerge_cells(str(merged))
        ws.delete_rows(role_row, 1)

    # Encabezado: unidad, jefe inmediato, servidor, mes y fecha de entrega
    area = user.area
    if area:
        ws["C3"] = f"UNIDAD ADMINISTRATIVA:  {area.nombre.upper()}"
        if area.responsable:
            ws["C4"] = f"{area.responsable.nombres} {area.responsable.apellidos}"
    ws["C5"] = f"{user.nombres} {user.apellidos}"
    ws["C6"] = f"{MONTHS[month_index - 1].capitalize()} {first.year}"
    ws["C7"] = services.local_now().date().strftime("%d/%m/%Y")

    # Estilos de las filas de datos de la plantilla, antes de reconstruir el cuerpo
    data_styles = {col: copy(ws.cell(row=9, column=col)._style) for col in range(1, 8)}
    base_height = ws.row_dimensions[9].height or 19.5
    # openpyxl no reubica combinaciones ni altos al borrar/insertar filas: se guardan y reponen a mano
    footer_merges = []
    for merged in list(ws.merged_cells.ranges):
        if merged.min_row >= 9 and merged.max_row <= 46:
            ws.unmerge_cells(str(merged))
        elif merged.min_row > 46:
            footer_merges.append((merged.min_row, merged.min_col, merged.max_row, merged.max_col))
            ws.unmerge_cells(str(merged))
    footer_heights = {r: d.height for r, d in ws.row_dimensions.items() if r > 46 and d.height}
    ws.delete_rows(9, 38)

    groups = weekly_groups(days)
    total_rows = sum(
        sum(max(1, len(rec.actividades)) for rec in recs)
        for _, recs in groups
    )
    if total_rows:
        ws.insert_rows(9, total_rows)

    # Las filas de datos y el pie se reconstruyen con altos limpios
    for r in list(ws.row_dimensions):
        if r >= 9:
            del ws.row_dimensions[r]
    delta = total_rows - 38

    row = 9
    for week_number, (_, recs) in enumerate(groups, start=1):
        week_start = row
        for rec in recs:
            day_start = row
            activities = rec.actividades or [None]
            for activity in activities:
                for col in range(1, 8):
                    cell = ws.cell(row=row, column=col)
                    cell._style = copy(data_styles[col])
                ws.cell(row=row, column=3).value = activity.descripcion if activity else ""
                if activity:
                    if activity.productos_entregados is not None:
                        ws.cell(row=row, column=4, value=activity.productos_entregados)
                    if activity.anexos:
                        ws.cell(row=row, column=5, value=activity.anexos)
                    hours_cell = ws.cell(row=row, column=6, value=activity.horas)
                    hours_cell.number_format = "0.00"
                height = base_height
                if activity and activity.descripcion:
                    lines = max(
                        ceil(len(activity.descripcion) / 48),
                        ceil(len(activity.anexos or "") / 20),
                    )
                    height = max(base_height, lines * 11 + 5)
                ws.row_dimensions[row].height = height
                row += 1
            day_end = row - 1
            day_cell = ws.cell(row=day_start, column=2, value=f"{WEEKDAYS[rec.fecha.weekday()]} {rec.fecha:%d/%m/%Y}")
            day_cell.alignment = copy(day_cell.alignment)
            if day_end > day_start:
                ws.merge_cells(start_row=day_start, start_column=2, end_row=day_end, end_column=2)
        week_end = row - 1
        ws.cell(row=week_start, column=1, value=f"Semana {week_number}")
        if week_end > week_start:
            ws.merge_cells(start_row=week_start, start_column=1, end_row=week_end, end_column=1)

    for r1, c1, r2, c2 in footer_merges:
        ws.merge_cells(start_row=r1 + delta, start_column=c1, end_row=r2 + delta, end_column=c2)
    for r, height in footer_heights.items():
        ws.row_dimensions[r + delta].height = height

    # Una sola columna de impresión (A:G) y encabezado repetido si ocupa varias páginas
    last_row = 15 + total_rows  # 53 originales - 38 del cuerpo + filas nuevas
    ws.print_area = f"A1:G{last_row}"
    ws.print_title_rows = "1:8"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    out = BytesIO()
    wb.save(out)
    return out.getvalue()
