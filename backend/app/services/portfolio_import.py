"""Importación de carteras desde un archivo (.xlsx / .csv) o desde celdas pegadas.

Formato (el de la plantilla de ``build_template``): hasta 5 bloques de 2 columnas
seguidos, uno por cartera::

    | Cartera 1             |       | Cartera 2             |       |
    | Fondo (ISIN o nombre) | Peso% | Fondo (ISIN o nombre) | Peso% |   <- opcional
    | IE00B03HD191          | 70    | IE00B03HD191          | 40    |
    | ES0148019005          | 30    | Cobas Internacional FI C | 60 |

- La primera fila con datos tiene los nombres de las carteras; la tabla puede
  empezar en cualquier celda. Solo se lee la primera hoja.
- Fondo: ISIN (también vale "Nombre - ISIN", como lo muestra la web) o nombre
  exacto sin distinguir mayúsculas ni tildes.
- Peso en %: ``30``, ``30,5``, ``30 %`` o celda con formato de porcentaje. Si
  todos los pesos de una cartera suman 1 se interpretan como fracciones.

Lo que no se puede leer se devuelve vacío (``None``) junto con un aviso: la web
rellena lo demás y el usuario completa a mano lo que falte.
"""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from dataclasses import dataclass, field

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.schemas.funds import Fund
from app.schemas.portfolio_import import (
    ImportedHolding,
    ImportedPortfolio,
    ImportIssue,
    PortfolioImportResponse,
)

MAX_PORTFOLIOS = 5  # = carteras de la pestaña "Comparar carteras"
MAX_BYTES = 1_000_000
MAX_ROWS = 1000
MAX_COLS = 40
WEIGHT_TOLERANCE = 0.01  # misma tolerancia que el frontend para "suma 100 %"

# Mismos colores que las carteras del frontend (ComparePortfoliosTab).
PORTFOLIO_COLORS = ["4878B8", "3D7A5A", "A07838", "944040", "685098"]

_ISIN = re.compile(r"\b[A-Z]{2}[A-Z0-9]{9}[0-9]\b")
_FILLER = re.compile(r"^[\s.\-_*…–—]*$")  # "...", "-": filas de relleno


class ImportFileError(ValueError):
    """El archivo no se puede leer (formato no soportado, dañado...)."""


@dataclass(frozen=True)
class Cell:
    value: str | float | None = None
    percent: bool = False  # número con formato de porcentaje (0,3 => 30 %)


_EMPTY = Cell()
Grid = list[list[Cell]]


# --- Lectura del archivo a una rejilla de celdas ---


def read_grid(data: bytes) -> Grid:
    """Convierte el contenido subido (.xlsx, .csv o texto pegado) en una rejilla."""
    if len(data) > MAX_BYTES:
        raise ImportFileError("El archivo es demasiado grande (máximo 1 MB).")
    if not data.strip():
        raise ImportFileError("El archivo está vacío.")
    if data.startswith(b"PK"):
        if b"application/vnd.oasis.opendocument" in data[:200]:
            raise ImportFileError("Los archivos .ods no se admiten: guárdalo como .xlsx o .csv.")
        return _read_xlsx(data)
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise ImportFileError("El formato .xls antiguo no se admite: guárdalo como .xlsx.")
    return _read_text(_decode(data))


def _read_xlsx(data: bytes) -> Grid:
    # Con defusedxml instalado, openpyxl lo usa para el XML (archivos no confiables).
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            sheet = workbook.worksheets[0]
            return [
                [_xlsx_cell(c) for c in row]
                for row in sheet.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLS)
            ]
        finally:
            workbook.close()
    except Exception as exc:
        raise ImportFileError("No se ha podido leer el archivo como Excel (.xlsx).") from exc


def _xlsx_cell(cell: object) -> Cell:
    value = getattr(cell, "value", None)
    if value is None:
        return _EMPTY
    if isinstance(value, int | float) and not isinstance(value, bool):
        number_format = getattr(cell, "number_format", None) or ""
        return Cell(float(value), "%" in number_format)
    text = str(value).strip()
    return Cell(text or None)


def _decode(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    head = text.lstrip()[:500]
    if head.startswith("{") and ("doc_id" in head or "docs.google.com" in head):
        raise ImportFileError(
            "Es un acceso directo de Google Sheets (.gsheet), no la hoja. En Sheets usa "
            "Archivo → Descargar → Microsoft Excel (.xlsx), o copia las celdas y pégalas."
        )
    return text


def _read_text(text: str) -> Grid:
    """CSV (``;`` o ``,``) o TSV, que es lo que copian Excel y Google Sheets."""
    sample = text[:5000]
    delimiter = "\t" if "\t" in sample else ";" if ";" in sample else ","
    grid: Grid = []
    try:
        for row in csv.reader(io.StringIO(text), delimiter=delimiter):
            if len(grid) >= MAX_ROWS:
                break
            grid.append([Cell(v.strip() or None) for v in row[:MAX_COLS]])
    except csv.Error as exc:
        raise ImportFileError("No se ha podido leer el texto como tabla.") from exc
    return grid


# --- Interpretación de la rejilla ---


def _norm(text: str) -> str:
    """Minúsculas, sin tildes y con espacios simples (para comparar nombres)."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(plain.lower().split())


def _fmt(number: float) -> str:
    return f"{round(number, 2):g}".replace(".", ",")


def _text(cell: Cell) -> str | None:
    if cell.value is None:
        return None
    if isinstance(cell.value, float):
        return _fmt(cell.value)
    return cell.value


class _FundIndex:
    """Búsqueda de fondos del catálogo por ISIN o nombre normalizado."""

    def __init__(self, funds: list[Fund]) -> None:
        self.by_isin = {f.isin.upper(): f for f in funds}
        self.by_name: dict[str, list[Fund]] = {}
        for fund in funds:
            self.by_name.setdefault(_norm(fund.name), []).append(fund)

    def is_unique_name(self, fund: Fund) -> bool:
        return len(self.by_name.get(_norm(fund.name), [])) == 1

    def resolve(self, text: str) -> tuple[Fund | None, str | None]:
        """Devuelve ``(fondo, None)`` o ``(None, problema)``."""
        tokens = _ISIN.findall(text.upper())
        for token in tokens:
            if token in self.by_isin:
                return self.by_isin[token], None
        matches = self.by_name.get(_norm(text), [])
        if len(matches) == 1:
            return matches[0], None
        if matches:
            isins = ", ".join(f.isin for f in matches[:4])
            return None, f"hay varios fondos llamados «{text}» ({isins}): usa el ISIN"
        if tokens:
            return None, f"el ISIN {tokens[0]} no está en los fondos disponibles"
        message = f"no se encuentra el fondo «{text}» en los fondos disponibles"
        suggestions = self._suggest(text)
        if suggestions:
            message += " (¿quizás " + "; ".join(f"{f.name} - {f.isin}" for f in suggestions) + "?)"
        return None, message

    def _suggest(self, text: str, limit: int = 3) -> list[Fund]:
        words = _norm(text).split()
        if not words:
            return []
        found = [
            f for name, funds in self.by_name.items() if all(w in name for w in words)
            for f in funds
        ]
        return found[:limit]


def _parse_weight(cell: Cell) -> tuple[float | None, str | None, bool]:
    """``(peso, problema, sin_porcentaje)``; ``sin_porcentaje`` permite leer fracciones."""
    value = cell.value
    if isinstance(value, float):
        return (value * 100, None, False) if cell.percent else (value, None, True)
    assert value is not None
    compact = value.replace(" ", "").replace(" ", "")
    has_percent = compact.endswith("%")
    compact = compact.rstrip("%")
    if "," in compact:  # coma decimal española (los pesos no llevan miles)
        compact = compact.replace(".", "").replace(",", ".")
    try:
        number = float(compact)
    except ValueError:
        number = math.nan
    if not math.isfinite(number):
        return None, f"el peso «{value}» no es un número", False
    return number, None, not has_percent


@dataclass
class _Row:
    row_no: int
    fund: Fund | None
    weight: float | None
    plain: bool
    problems: list[str] = field(default_factory=list)


def _cell(grid: Grid, i: int, j: int) -> Cell:
    row = grid[i]
    return row[j] if j < len(row) else _EMPTY


def _parse_block(
    grid: Grid, header: int, col: int, slot: int, index: _FundIndex, issues: list[ImportIssue]
) -> ImportedPortfolio:
    name = (
        _text(_cell(grid, header, col)) or _text(_cell(grid, header, col + 1))
        or f"Cartera {slot + 1}"
    )
    rows: list[_Row] = []
    seen: dict[str, int] = {}
    for i in range(header + 1, len(grid)):
        fund_cell, weight_cell = _cell(grid, i, col), _cell(grid, i, col + 1)
        fund_text = _text(fund_cell)
        if fund_text is not None and _FILLER.match(fund_text):
            fund_text = None
        if fund_text is None and weight_cell.value is None:
            continue
        if isinstance(weight_cell.value, str) and "peso" in _norm(weight_cell.value):
            continue  # fila de cabecera "Fondo | Peso %"

        row = _Row(row_no=i + 1, fund=None, weight=None, plain=False)
        if fund_text is None:
            row.problems.append("hay un peso sin fondo")
        else:
            fund, problem = index.resolve(fund_text)
            if problem:
                row.problems.append(problem)
            elif fund is not None and fund.isin in seen:
                row.problems.append(f"el fondo {fund.isin} ya aparece en la fila {seen[fund.isin]}")
            elif fund is not None:
                seen[fund.isin] = row.row_no
                row.fund = fund
        if weight_cell.value is None:
            row.problems.append("falta el peso")
        else:
            row.weight, problem, row.plain = _parse_weight(weight_cell)
            if problem:
                row.problems.append(problem)
        rows.append(row)

    weighted = [(r, r.weight) for r in rows if r.weight is not None]
    # 0,6 / 0,4 sin formato de porcentaje => fracciones: 60 / 40.
    fractions = (
        bool(weighted)
        and all(r.plain and 0 <= w <= 1 for r, w in weighted)
        and abs(sum(w for _, w in weighted) - 1) <= 1e-4
    )
    for r, w in weighted:
        weight = w * 100 if fractions else w
        if 0 <= weight <= 100:
            r.weight = round(weight, 4)
        else:
            r.problems.append(f"el peso {_fmt(weight)} % está fuera del rango 0-100")
            r.weight = None

    holdings = []
    for r in rows:
        issue = "; ".join(r.problems) or None
        if issue:
            issues.append(ImportIssue(portfolio=name, message=f"Fila {r.row_no}: {issue}."))
        holdings.append(ImportedHolding(fund=r.fund, weight=r.weight, issue=issue))

    if rows and all(r.weight is not None for r in rows):
        total = sum(r.weight or 0.0 for r in rows)
        if abs(total - 100) > WEIGHT_TOLERANCE:
            issues.append(
                ImportIssue(
                    portfolio=name,
                    message=f"Los pesos suman {_fmt(total)} % (deben sumar 100 %).",
                )
            )
    return ImportedPortfolio(name=name, holdings=holdings)


def _default_portfolio(slot: int) -> ImportedPortfolio:
    return ImportedPortfolio(name=f"Cartera {slot + 1}", holdings=[])


def parse_portfolios(grid: Grid, funds: list[Fund]) -> PortfolioImportResponse:
    """Interpreta la rejilla en formato de bloques y la cruza con el catálogo."""
    index = _FundIndex(funds)
    issues: list[ImportIssue] = []
    portfolios = [_default_portfolio(i) for i in range(MAX_PORTFOLIOS)]

    header = next((i for i, row in enumerate(grid) if any(c.value is not None for c in row)), None)
    if header is None:
        issues.append(ImportIssue(portfolio=None, message="El archivo está vacío."))
        return PortfolioImportResponse(portfolios=portfolios, issues=issues)

    used = [j for row in grid[header:] for j, c in enumerate(row) if c.value is not None]
    first_col, last_col = min(used), max(used)
    blocks = (last_col - first_col) // 2 + 1
    if blocks > MAX_PORTFOLIOS:
        issues.append(
            ImportIssue(
                portfolio=None,
                message=f"El archivo tiene {blocks} carteras: solo se cargan las "
                f"{MAX_PORTFOLIOS} primeras.",
            )
        )
    for slot in range(min(blocks, MAX_PORTFOLIOS)):
        portfolios[slot] = _parse_block(grid, header, first_col + 2 * slot, slot, index, issues)

    if not any(p.holdings for p in portfolios):
        issues.append(
            ImportIssue(
                portfolio=None,
                message="No se ha encontrado ningún fondo. Revisa que siga el formato de la "
                "plantilla: nombre de la cartera arriba y, debajo, pares fondo | peso.",
            )
        )
    return PortfolioImportResponse(portfolios=portfolios, issues=issues)


# --- Plantilla descargable ---

_INSTRUCTIONS = [
    "Cómo rellenar la plantilla",
    "",
    "• Cada cartera ocupa 2 columnas: fondo y peso. Hasta 5 carteras, una al lado de otra.",
    "• Fila 1: nombre de la cartera. Fila 2 (opcional): cabecera «Fondo | Peso %».",
    "• Fondo: ISIN (recomendado) o nombre exacto tal como aparece en «Fondos disponibles».",
    "• Peso en %: por ejemplo 30 o 30,5 (también vale una celda con formato de porcentaje).",
    "• Los pesos de cada cartera deben sumar 100 %.",
    "• Solo se lee la primera hoja. Puedes subir este archivo (.xlsx), un .csv, "
    "o copiar las celdas y pegarlas en la web.",
    "• Lo que no se pueda leer se deja vacío en la web, con un aviso para completarlo a mano.",
]


def build_template(examples: list[Fund], funds: list[Fund]) -> bytes:
    """Plantilla .xlsx con 5 carteras; las 2 primeras con fondos de ejemplo del catálogo."""
    index = _FundIndex(funds)
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.title = "Carteras"

    weights_by_count: dict[int, list[float]] = {0: [], 1: [100], 2: [70, 30], 3: [40, 30, 30]}
    first = examples[:2]
    second = examples[:1] + examples[2:4]
    first_refs = [f.isin for f in first]
    # En la segunda cartera, el segundo fondo va por nombre para mostrar que también vale.
    second_refs = [
        f.name if k == 1 and index.is_unique_name(f) else f.isin for k, f in enumerate(second)
    ]
    blocks: list[tuple[str, list[tuple[str, float]]]] = [
        ("Indexada global", list(zip(first_refs, weights_by_count[len(first)], strict=True))),
        ("Equilibrada", list(zip(second_refs, weights_by_count[len(second)], strict=True))),
    ]
    blocks += [(f"Cartera {i + 1}", []) for i in range(len(blocks), MAX_PORTFOLIOS)]

    sub_font = Font(italic=True, color="666666")
    for b, (name, holdings) in enumerate(blocks):
        col = 1 + 2 * b
        head = sheet.cell(row=1, column=col, value=name)
        head.font = Font(bold=True, color="FFFFFF")
        head.fill = PatternFill("solid", fgColor=PORTFOLIO_COLORS[b])
        head.alignment = Alignment(horizontal="center")
        sheet.merge_cells(start_row=1, start_column=col, end_row=1, end_column=col + 1)
        sheet.cell(row=2, column=col, value="Fondo (ISIN o nombre)").font = sub_font
        sheet.cell(row=2, column=col + 1, value="Peso %").font = sub_font
        for r, (fund_ref, weight) in enumerate(holdings, start=3):
            sheet.cell(row=r, column=col, value=fund_ref)
            sheet.cell(row=r, column=col + 1, value=weight)
        sheet.column_dimensions[get_column_letter(col)].width = 34
        sheet.column_dimensions[get_column_letter(col + 1)].width = 9
    sheet.freeze_panes = "A3"

    help_sheet = workbook.create_sheet("Instrucciones")
    for r, line in enumerate(_INSTRUCTIONS, start=1):
        help_sheet.cell(row=r, column=1, value=line)
    help_sheet["A1"].font = Font(bold=True, size=13)
    help_sheet.column_dimensions["A"].width = 100

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
