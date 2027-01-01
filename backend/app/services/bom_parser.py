"""Bounded, non-executing CSV and XLSX reader."""

import csv
import io
import stat
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath

from defusedxml import ElementTree as SafeET
from openpyxl import load_workbook

from app.schemas.bom import PreviewRow, RowError


MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 64 * 1024
MAX_ROWS = 2000
MAX_COLUMNS = 32
MAX_ERRORS = 100
MAX_ZIP_BYTES = 32 * 1024 * 1024
MAX_ZIP_ENTRIES = 2000
MAX_QUANTITY = Decimal("99999999999999.9999")

MIME_TYPES = {
    ".csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel", "application/octet-stream"},
    ".xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/octet-stream"},
}


class BomFileError(ValueError):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


def validate_file_metadata(filename: str | None, content_type: str | None) -> tuple[str, str]:
    if not filename or len(filename) > 255 or any(c in filename for c in ("/", "\\", "\x00")):
        raise BomFileError("Provide a filename without a path.", 400)
    suffix = PurePosixPath(filename).suffix.lower()
    if suffix not in MIME_TYPES:
        raise BomFileError("Only .csv and .xlsx files are supported.", 415)
    media_type = (content_type or "application/octet-stream").split(";", 1)[0].strip().lower()
    if media_type not in MIME_TYPES[suffix]:
        raise BomFileError("File content type does not match its extension.", 415)
    return filename, suffix


def inspect_xlsx(data: bytes) -> None:
    """Check the ZIP container before the workbook reader sees it. Never extract it."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ZIP_ENTRIES:
                raise BomFileError("Excel archive contains too many entries.")
            names = set()
            total = 0
            for entry in entries:
                name = entry.filename.replace("\\", "/")
                lower = name.lower()
                parts = PurePosixPath(name).parts
                if (
                    name.startswith("/") or ".." in parts or ":" in name or lower in names
                    or entry.flag_bits & 1 or stat.S_ISLNK(entry.external_attr >> 16)
                ):
                    raise BomFileError("Unsafe Excel archive entry.")
                names.add(lower)
                if (
                    lower.endswith(".bin") or "vbaproject" in lower or "macrosheet" in lower
                    or lower.startswith(("xl/externallinks/", "xl/embeddings/", "xl/activex/"))
                ):
                    raise BomFileError("Excel macros, embedded files and external links are not supported.")
                total += entry.file_size
                if total > MAX_ZIP_BYTES or (
                    entry.file_size > 1024 * 1024 and entry.file_size > max(1, entry.compress_size) * 250
                ):
                    raise BomFileError("Excel archive expands beyond the safety limit.", 413)
                if entry.is_dir():
                    continue
                # Read bounded chunks to verify actual size and CRC, including XML safety.
                xml = bytearray()
                size = 0
                with archive.open(entry) as stream:
                    while chunk := stream.read(65536):
                        size += len(chunk)
                        if size > entry.file_size or size > MAX_ZIP_BYTES:
                            raise BomFileError("Excel archive expands beyond the safety limit.", 413)
                        if lower.endswith((".xml", ".rels")):
                            xml.extend(chunk)
                if size != entry.file_size:
                    raise BomFileError("Invalid Excel archive size.")
                if xml:
                    lowered = bytes(xml).lower()
                    if b"<!doctype" in lowered or b"<!entity" in lowered:
                        raise BomFileError("XML declarations with entities are not supported.")
                    if lower == "[content_types].xml" and (b"macroenabled" in lowered or b"vbaproject" in lowered):
                        raise BomFileError("Excel macros are not supported.")
                    if lower.endswith(".rels"):
                        root = SafeET.fromstring(xml)
                        if any(node.attrib.get("TargetMode", "").lower() == "external" for node in root):
                            raise BomFileError("External Excel relationships are not supported.")
            if "[content_types].xml" not in names or "xl/workbook.xml" not in names:
                raise BomFileError("File is not a valid XLSX workbook.", 415)
    except BomFileError:
        raise
    except Exception as exc:
        raise BomFileError("File is not a valid or safe XLSX workbook.", 415) from exc


def csv_rows(data: bytes):
    try:
        content = data.decode("utf-8-sig")
        if "\x00" in content:
            raise BomFileError("CSV contains binary data.")
        reader = csv.reader(io.StringIO(content, newline=""), strict=True)
        for row in reader:
            yield [(value, False) for value in row]
    except (UnicodeDecodeError, csv.Error) as exc:
        raise BomFileError("CSV must be valid UTF-8 comma-separated text.") from exc


def xlsx_rows(data: bytes):
    inspect_xlsx(data)
    workbook = None
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=False, keep_links=False)
        sheets = [sheet for sheet in workbook.worksheets if sheet.sheet_state == "visible"]
        if not sheets:
            raise BomFileError("Workbook has no visible worksheet.")
        sheet = sheets[0]
        if sheet.max_column and sheet.max_column > MAX_COLUMNS:
            raise BomFileError(f"Workbooks may contain at most {MAX_COLUMNS} columns.")
        # Do not trust the worksheet's declared dimensions.
        sheet.reset_dimensions()
        for row in sheet.iter_rows(max_col=MAX_COLUMNS + 1):
            yield [(cell.value, cell.data_type == "f") for cell in row]
    except BomFileError:
        raise
    except Exception as exc:
        raise BomFileError("Could not read the XLSX workbook safely.") from exc
    finally:
        if workbook is not None:
            workbook.close()


def parse_quantity(value) -> str:
    if value is None or isinstance(value, bool):
        raise ValueError("Enter a positive quantity.")
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Enter a positive quantity.") from None
    if not number.is_finite() or number <= 0 or number > MAX_QUANTITY:
        raise ValueError("Quantity must be positive and within the supported range.")
    if number.as_tuple().exponent < -4:
        raise ValueError("Quantity can have at most four decimal places.")
    return format(number, "f")


def parse_text(value, field: str, maximum: int, default: str | None = None) -> str:
    if value is None or str(value).strip() == "":
        if default is not None:
            return default
        raise ValueError(f"{field.capitalize()} is required.")
    if not isinstance(value, str):
        raise ValueError(f"{field.capitalize()} must be text.")
    value = str(value).strip()
    if len(value) > maximum or any(ord(c) < 32 for c in value) or value[0] in "=+-@":
        raise ValueError(f"{field.capitalize()} contains unsupported characters or is too long.")
    return value


def parse_bom(data: bytes, suffix: str) -> tuple[list[PreviewRow], list[RowError], bool]:
    if not data:
        raise BomFileError("The uploaded file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise BomFileError("File exceeds the 5 MB limit.", 413)
    if suffix == ".csv" and data.startswith(b"PK\x03\x04"):
        raise BomFileError("CSV file contains an Excel or ZIP archive.", 415)
    source = csv_rows(data) if suffix == ".csv" else xlsx_rows(data)
    rows, errors = [], []
    truncated = False
    try:
        header = next(source, None)
        if not header:
            raise BomFileError("The uploaded file has no header row.")
        if len(header) > MAX_COLUMNS and (
            suffix == ".csv" or any(value is not None and str(value).strip() for value, _ in header[MAX_COLUMNS:])
        ):
            raise BomFileError(f"Files may contain at most {MAX_COLUMNS} columns.")
        if any(formula for _, formula in header):
            raise BomFileError("Formulas are not allowed in the header.")
        aliases = {"name": "name", "material name": "name", "item name": "name", "quantity": "quantity", "unit": "unit", "units": "unit"}
        columns = {}
        for index, (value, _) in enumerate(header):
            key = aliases.get(str(value or "").strip().lower())
            if key:
                if key in columns:
                    raise BomFileError(f"Duplicate column: {key}.")
                columns[key] = index
        missing = {"name", "quantity"} - columns.keys()
        if missing:
            raise BomFileError(f"Missing required columns: {', '.join(sorted(missing))}.")

        def error(row_number, field, message):
            nonlocal truncated
            if len(errors) < MAX_ERRORS:
                errors.append(RowError(row=row_number, field=field, message=message))
            else:
                truncated = True

        has_data = False
        for row_number, row in enumerate(source, start=2):
            if row_number > MAX_ROWS + 1:
                raise BomFileError(f"File exceeds the {MAX_ROWS} data-row limit.", 413)
            if not any(value is not None and str(value).strip() for value, _ in row):
                continue
            has_data = True
            if len(row) > MAX_COLUMNS and (
                suffix == ".csv" or any(value is not None and str(value).strip() for value, _ in row[MAX_COLUMNS:])
            ):
                error(row_number, "row", "Too many columns.")
                continue
            if any(formula for _, formula in row):
                error(row_number, "row", "Excel formulas are not allowed. Replace them with values.")
                continue

            def value(key):
                index = columns.get(key)
                return row[index][0] if index is not None and index < len(row) else None

            parsed = {}
            for field, convert in (
                ("name", lambda v: parse_text(v, "name", 200)),
                ("quantity", parse_quantity),
                ("unit", lambda v: parse_text(v, "unit", 30, "pcs")),
            ):
                try:
                    parsed[field] = convert(value(field))
                except ValueError as exc:
                    error(row_number, field, str(exc))
            if len(parsed) == 3:
                rows.append(PreviewRow(row=row_number, **parsed))
        if not has_data:
            raise BomFileError("The file has no material rows.")
        return rows, errors, truncated
    finally:
        source.close()
