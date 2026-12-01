"""Exportação de tarefas em CSV, JSON, Excel, PDF e ICS."""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from server.models import Category, Project
from server.services import task_service
from server.services.task_service import TaskFilter
from shared.constants import APP_NAME, APP_VERSION, PRIORITY_LABELS, STATUS_LABELS

MAX_EXPORT = 100_000
COLUMNS = (
    ("title", "Título"),
    ("status", "Status"),
    ("priority", "Prioridade"),
    ("project", "Lista/Projeto"),
    ("category", "Categoria"),
    ("tags", "Etiquetas"),
    ("start_date", "Início"),
    ("due_date", "Vencimento"),
    ("due_time", "Horário"),
    ("completed_at", "Concluída em"),
    ("description", "Descrição"),
    ("id", "Identificador"),
)


@dataclass(frozen=True)
class ExportFile:
    filename: str
    content: bytes
    media_type: str


def _rows(session: Session, flt: TaskFilter) -> list[dict[str, Any]]:
    flt.limit = MAX_EXPORT
    tasks, _ = task_service.query_tasks(session, flt)
    projects = {p.id: p.name for p in session.scalars(select(Project))}
    categories = {c.id: c.name for c in session.scalars(select(Category))}
    tags = task_service.tags_for_tasks(session, [t.id for t in tasks])
    return [
        {
            "id": task.id,
            "title": task.title,
            "status": STATUS_LABELS.get(task.status, task.status),
            "priority": PRIORITY_LABELS.get(task.priority, task.priority),
            "project": projects.get(task.project_id or "", ""),
            "category": categories.get(task.category_id or "", ""),
            "tags": ", ".join(tag.name for tag in tags.get(task.id, [])),
            "start_date": task.start_date or "",
            "due_date": task.due_date or "",
            "due_time": task.due_time or "",
            "completed_at": task.completed_at.astimezone().strftime("%d/%m/%Y %H:%M")
            if task.completed_at
            else "",
            "description": task.description or "",
        }
        for task in tasks
    ]


def describe_filter(flt: TaskFilter) -> str:
    parts = [f"visão: {flt.view}"]
    for label, value in (
        ("pesquisa", flt.search),
        ("prioridade", flt.priority),
        ("status", flt.status),
        ("de", flt.date_from),
        ("até", flt.date_to),
    ):
        if value:
            parts.append(f"{label}: {value}")
    return "; ".join(parts)


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M")


def _safe_cell(value: Any) -> Any:
    """Neutraliza injeção de fórmulas em planilhas (CSV/Excel)."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_csv(session: Session, flt: TaskFilter) -> ExportFile:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow([label for _, label in COLUMNS])
    for row in _rows(session, flt):
        writer.writerow([_safe_cell(row[key]) for key, _ in COLUMNS])
    data = ("﻿" + buffer.getvalue()).encode("utf-8")
    return ExportFile(f"TaskOne-tarefas-{_stamp()}.csv", data, "text/csv")


def to_json(session: Session, flt: TaskFilter) -> ExportFile:
    document = {
        "application": APP_NAME,
        "version": APP_VERSION,
        "generated_at": datetime.now().astimezone().isoformat(),
        "filters": describe_filter(flt),
        "tasks": _rows(session, flt),
    }
    data = json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
    return ExportFile(f"TaskOne-tarefas-{_stamp()}.json", data, "application/json")


def to_xlsx(session: Session, flt: TaskFilter) -> ExportFile:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Tarefas"
    sheet.append([f"{APP_NAME} — Tarefas"])
    sheet["A1"].font = Font(size=14, bold=True)
    sheet.append(
        [
            f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} · Filtros: {describe_filter(flt)}"
        ]
    )
    sheet.append([])
    sheet.append([label for _, label in COLUMNS])
    header_fill = PatternFill("solid", fgColor="2563EB")
    for cell in sheet[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    for row in _rows(session, flt):
        sheet.append([_safe_cell(row[key]) for key, _ in COLUMNS])
    widths = (42, 14, 12, 22, 18, 22, 12, 12, 9, 18, 50, 38)
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[
            sheet.cell(row=4, column=index).column_letter
        ].width = width
    sheet.freeze_panes = "A5"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return ExportFile(
        f"TaskOne-tarefas-{_stamp()}.xlsx",
        buffer.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def to_pdf(
    session: Session, flt: TaskFilter, title: str = "Relatório de tarefas"
) -> ExportFile:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    rows = _rows(session, flt)
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"{APP_NAME} — {title}",
        author=APP_NAME,
    )
    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["BodyText"], fontSize=8.5, leading=11)
    primary = colors.HexColor("#2563EB")
    story = [
        Paragraph(
            f"<font color='#2563EB'><b>{APP_NAME}</b></font> · {title}", styles["Title"]
        ),
        Paragraph(
            f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} · Filtros: {describe_filter(flt)} · "
            f"{len(rows)} tarefa(s)",
            styles["Normal"],
        ),
        Spacer(1, 8 * mm),
    ]
    keys = (
        "title",
        "status",
        "priority",
        "project",
        "category",
        "due_date",
        "completed_at",
    )
    header = [label for key, label in COLUMNS if key in keys]
    body = [[Paragraph(_escape(str(row[key])), cell) for key in keys] for row in rows]
    table = Table(
        [header, *body],
        repeatRows=1,
        colWidths=[95 * mm, 26 * mm, 22 * mm, 38 * mm, 30 * mm, 24 * mm, 30 * mm],
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), primary),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.white, colors.HexColor("#F7F8FA")],
                ),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#E4E4E7")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#71717A"))
        canvas.drawString(14 * mm, 8 * mm, f"{APP_NAME} {APP_VERSION}")
        canvas.drawRightString(doc.pagesize[0] - 14 * mm, 8 * mm, f"Página {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return ExportFile(
        f"TaskOne-relatorio-{_stamp()}.pdf", buffer.getvalue(), "application/pdf"
    )


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_ics(session: Session, flt: TaskFilter) -> ExportFile:
    from icalendar import Calendar, Event

    calendar = Calendar()
    calendar.add("prodid", f"-//{APP_NAME}//{APP_VERSION}//PT-BR")
    calendar.add("version", "2.0")
    flt.limit = MAX_EXPORT
    tasks, _ = task_service.query_tasks(session, flt)
    for task in tasks:
        if not task.due_date:
            continue
        event = Event()
        event.add("uid", f"{task.id}@taskone.local")
        event.add("summary", task.title)
        if task.description:
            event.add("description", task.description)
        day = date.fromisoformat(task.due_date)
        if task.due_time:
            hour, minute = (int(x) for x in task.due_time.split(":"))
            start = datetime.combine(day, time(hour, minute)).astimezone()
            event.add("dtstart", start)
        else:
            event.add("dtstart", day)
        event.add("dtstamp", datetime.now().astimezone())
        calendar.add_component(event)
    return ExportFile(
        f"TaskOne-calendario-{_stamp()}.ics", calendar.to_ical(), "text/calendar"
    )


EXPORTERS = {
    "csv": to_csv,
    "json": to_json,
    "xlsx": to_xlsx,
    "pdf": to_pdf,
    "ics": to_ics,
}
