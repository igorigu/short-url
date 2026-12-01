from datetime import datetime
from io import BytesIO

import pandas as pd
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.models import Url
from app.stats import build_stats, enrich, humans_only

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

WEEKDAYS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
DATETIME_FMT = "dd/mm/yyyy hh:mm"
DATE_FMT = "dd/mm/yyyy"
PCT_FMT = "0.0%"

BRAND = "2563EB"
HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor=BRAND)
LABEL_FONT = Font(bold=True, color="334155")
MUTED_FONT = Font(italic=True, color="64748B", size=9)
THIN = Side(style="thin", color="E2E8F0")


def report_filename(url: Url, now: datetime) -> str:
    return f"relatorio-{url.short_code}-{now:%Y-%m-%d}.xlsx"


def _per_day(stats: dict) -> pd.DataFrame:
    df = pd.DataFrame(stats["clicksByDay"], columns=["date", "clicks", "visitors"])
    df["date"] = pd.to_datetime(df["date"])
    df.insert(1, "weekday", df["date"].dt.dayofweek.map(lambda i: WEEKDAYS[i]))
    df.columns = ["Data", "Dia da semana", "Cliques", "Pessoas"]
    return df


def _per_hour(stats: dict) -> pd.DataFrame:
    df = pd.DataFrame(stats["clicksByHour"], columns=["hour", "clicks"])
    total = df["clicks"].sum()
    return pd.DataFrame({
        "Horário": df["hour"].map(lambda h: f"{h:02d}h às {h:02d}h59"),
        "Cliques": df["clicks"],
        "% dos cliques": df["clicks"] / total if total else 0.0,
    })


def _counts_table(items: list[dict], name: str) -> pd.DataFrame:
    df = pd.DataFrame(items, columns=["name", "clicks", "percent"])
    return pd.DataFrame({
        name: df["name"],
        "Cliques": df["clicks"],
        "% dos cliques": df["percent"] / 100,
    })


def _devices(stats: dict) -> pd.DataFrame:
    parts = []
    for kind, key in [("Dispositivo", "devices"), ("Navegador", "browsers"), ("Sistema", "operatingSystems")]:
        part = _counts_table(stats[key], "Nome")
        part.insert(0, "Tipo", kind)
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def _all_clicks(enriched: pd.DataFrame | None) -> pd.DataFrame:
    columns = ["Data e hora", "Dia da semana", "Origem", "Dispositivo", "Navegador",
               "Sistema", "Pessoa", "Contado?"]
    if enriched is None or not len(enriched):
        return pd.DataFrame(columns=columns)

    df = enriched.sort_values("clicked_at")
    is_bot = df["is_bot"].astype(bool)
    order = {key: i + 1 for i, key in enumerate(df.loc[~is_bot, "visitor"].drop_duplicates())}
    person = df["visitor"].map(lambda v: f"Pessoa {order[v]}" if v in order else "—")

    return pd.DataFrame({
        "Data e hora": df["clicked_at"].dt.floor("s"),
        "Dia da semana": df["clicked_at"].dt.dayofweek.map(lambda i: WEEKDAYS[i]),
        "Origem": df["source"],
        "Dispositivo": df["device"].where(~is_bot, "Robô"),
        "Navegador": df["browser"].where(~is_bot, "—"),
        "Sistema": df["os"].where(~is_bot, "—"),
        "Pessoa": person.where(~is_bot, "—"),
        "Contado?": is_bot.map({False: "Sim", True: "Não (acesso automático)"}),
    }).reset_index(drop=True)


def _style_table(ws: Worksheet, formats: dict[str, str] | None = None) -> None:
    formats = formats or {}
    headers = [c.value for c in ws[1]]
    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 22
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions

    for idx, header in enumerate(headers, start=1):
        letter = get_column_letter(idx)
        fmt = formats.get(header)
        longest = len(str(header))
        for (cell,) in ws.iter_rows(min_row=2, min_col=idx, max_col=idx):
            cell.border = Border(bottom=THIN)
            if fmt:
                cell.number_format = fmt
            shown = 16 if fmt in (DATETIME_FMT, DATE_FMT) else len(str(cell.value or ""))
            longest = max(longest, shown)
        ws.column_dimensions[letter].width = min(max(longest + 3, 10), 60)


def _add_bar_chart(ws: Worksheet, title: str, value_cols: list[int], cat_col: int, anchor: str) -> None:
    rows = ws.max_row
    if rows < 2:
        return
    chart = BarChart()
    chart.title = title
    chart.style = 10
    chart.height = 8
    chart.width = 18
    chart.y_axis.title = "Cliques"
    chart.y_axis.majorGridlines = None
    for col in value_cols:
        chart.add_data(Reference(ws, min_col=col, min_row=1, max_row=rows), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=cat_col, min_row=2, max_row=rows))
    ws.add_chart(chart, anchor)


def _write_summary(ws: Worksheet, url: Url, short_url: str, stats: dict, enriched, now: datetime) -> None:
    humans = humans_only(enriched) if enriched is not None else None
    first = humans["clicked_at"].min().to_pydatetime() if humans is not None and len(humans) else None
    last = humans["clicked_at"].max().to_pydatetime() if humans is not None and len(humans) else None
    total, people = stats["totalClicks"], stats["uniqueVisitors"]
    peak = stats["peakHour"]

    ws["A1"] = "Relatório do link curto"
    ws["A1"].font = Font(bold=True, size=16, color=BRAND)
    ws["A2"] = f"Gerado em {now:%d/%m/%Y às %H:%M} (horário de Brasília)"
    ws["A2"].font = MUTED_FONT

    rows: list[tuple[str, object, str | None]] = [
        ("Link curto", short_url, None),
        ("Destino", url.original_url, None),
        ("Criado em", url.created_at, DATETIME_FMT),
        ("Expira em", url.expires_at, DATETIME_FMT),
        ("Situação", "Expirado" if url.is_expired(now) else "Ativo", None),
        (None, None, None),
        ("Cliques", total, "#,##0"),
        ("Pessoas diferentes (estimativa)", people, "#,##0"),
        ("Cliques por pessoa", round(total / people, 2) if people else 0, "0.0"),
        ("Média de cliques por dia", stats["averagePerDay"], "0.0"),
        ("Horário de pico", f"{peak:02d}h às {peak:02d}h59" if peak is not None else "—", None),
        ("Primeiro clique", first or "—", DATETIME_FMT if first else None),
        ("Último clique", last or "—", DATETIME_FMT if last else None),
        ("Acessos automáticos ignorados", stats["botClicks"], "#,##0"),
    ]
    start = 4
    for i, (label, value, fmt) in enumerate(rows):
        r = start + i
        if label is None:
            continue
        ws.cell(row=r, column=1, value=label).font = LABEL_FONT
        cell = ws.cell(row=r, column=2, value=value)
        cell.alignment = Alignment(horizontal="left")
        if fmt:
            cell.number_format = fmt
        if label in ("Link curto", "Destino"):
            cell.hyperlink = value
            cell.style = "Hyperlink"

    note_row = start + len(rows) + 1
    ws.cell(row=note_row, column=1, value=(
        "Como contamos: \"Cliques\" exclui robôs e pré-visualizações (WhatsApp, Telegram etc.). "
        "\"Pessoas diferentes\" conta visitantes distintos em cada dia, somados no período, "
        "sem guardar o IP de ninguém; a mesma pessoa em dias diferentes conta de novo."
    )).font = MUTED_FONT
    ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=2)
    ws.cell(row=note_row, column=1).alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[note_row].height = 48

    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 60


def build_report(url: Url, short_url: str, clicks: pd.DataFrame, now: datetime) -> bytes:
    stats = build_stats(clicks, url.created_at, url.expires_at, now)
    enriched = enrich(clicks) if len(clicks) else None

    sheets = [
        ("Por dia", _per_day(stats), {"Data": DATE_FMT}),
        ("Por horário", _per_hour(stats), {"% dos cliques": PCT_FMT}),
        ("Origem", _counts_table(stats["referrers"], "Origem"), {"% dos cliques": PCT_FMT}),
        ("Aparelhos", _devices(stats), {"% dos cliques": PCT_FMT}),
        ("Todos os cliques", _all_clicks(enriched), {"Data e hora": DATETIME_FMT}),
    ]

    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, df, formats in sheets:
            df.to_excel(writer, sheet_name=name, index=False)
            _style_table(writer.sheets[name], formats)

        _add_bar_chart(writer.sheets["Por dia"], "Cliques e pessoas por dia", [3, 4], 1, "F2")
        _add_bar_chart(writer.sheets["Por horário"], "Cliques por horário", [2], 1, "E2")

        summary = writer.book.create_sheet("Resumo", 0)
        _write_summary(summary, url, short_url, stats, enriched, now)
        writer.book.active = 0

    return buffer.getvalue()
