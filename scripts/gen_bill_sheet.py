# /// script
# requires-python = ">=3.12"
# dependencies = ["openpyxl==3.1.5"]
# ///
"""Writes docs/files/month-to-bill.xlsx: an organisation's month as lines for a bill.

    uv run scripts/gen_bill_sheet.py

The person pastes the file "Record CSV" gives (`record_csv` in
api/src/beats/domain/organisation_record.py) into one sheet and types a rate per project
into another; a third has a line per project and person. The rates stay in the
file: the product has nowhere to send them. Plain formulas, so that it opens in
any Excel and in LibreOffice, and no macro.

The record comes sorted by project and person, so a new line is where either
changes; two months pasted one under the other give each its own lines. A day
off comes after its person's entries, with `day_off` filled in, and is on no
line.
"""

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

OUT = Path(__file__).resolve().parent.parent / "docs" / "files" / "month-to-bill.xlsx"

COLUMNS = ["project", "member", "day", "start", "end", "hours", "note", "day_off", "days"]
ENTRIES = 5000  # rows of the record the formulas read
LINES = 200
RATES = 100

BOLD = Font(bold=True)
TITLE = Font(bold=True, size=14)
TYPED = PatternFill("solid", fgColor="FFF4CC")

READ_ME = [
    ("A month as lines for a bill", TITLE),
    ("", None),
    ("1. On your organisation's record page, choose the month and press Record CSV.", None),
    (
        "2. Bring that file in as the next paragraph says, and copy all of it, with its first row, "
        "into the sheet Record, starting at A1.",
        None,
    ),
    (
        "3. In the sheet Rates, write each project's name as it is in the record, and its rate for "
        "an hour. The yellow cells are yours to fill in.",
        None,
    ),
    (
        "4. The sheet Bill has a line for each project and person, with hours and amount. Look at the "
        "checks at its top before you use it.",
        None,
    ),
    ("", None),
    ("Do not open the file with a double click if your Excel is German", BOLD),
    (
        "The file has commas between its columns and points in its hours. An Excel set to German, "
        "or to any language that writes 7,50, puts everything into one column or turns 3.05 into "
        "the 3rd of May. Open an empty workbook and choose Data, From Text/CSV (Daten, Aus Text/CSV). "
        "Set the delimiter to comma (Trennzeichen: Komma) and data type detection to none "
        "(Datentyperkennung: Datentypen nicht ermitteln), and load it. The hours then arrive as "
        "text, which this file reads. LibreOffice asks the same when it opens the file: separator "
        "comma, and the column hours as text.",
        None,
    ),
    ("", None),
    ("Good to know", BOLD),
    ("The rates are in this file and nowhere else. Nothing here is sent anywhere.", None),
    (
        "The hours are those of the record page: each entry is rounded to a hundredth of an hour, "
        "and a line adds them up. An amount is rounded once, on its line.",
        None,
    ),
    (
        f"It reads {ENTRIES} entries and gives up to {LINES} lines. The checks say so if there "
        "are more.",
        None,
    ),
    (
        "Days off are in the record and on no line. The sheet Record says who was off and why, so "
        "send a client the lines and not this file.",
        None,
    ),
    ("It is not an invoice. It has no number, no address and no tax.", None),
]


def widths(sheet: Worksheet, *sizes: int) -> None:
    for column, size in zip("ABCDEFGHI", sizes, strict=False):
        sheet.column_dimensions[column].width = size


def main() -> None:
    book = Workbook()

    first = book.active
    first.title = "Read me first"
    widths(first, 100)
    for row, (text, font) in enumerate(READ_ME, start=1):
        cell = first.cell(row, 1, text)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if font is not None:
            cell.font = font

    record = book.create_sheet("Record")
    widths(record, 24, 24, 12, 28, 28, 10, 40, 12, 8)
    for column, name in enumerate(COLUMNS, start=1):
        record.cell(1, column, name).font = BOLD

    rates = book.create_sheet("Rates")
    widths(rates, 32, 14, 4, 12, 12)
    rates["A1"], rates["B1"], rates["D1"], rates["E1"] = (
        "Project",
        "Rate per hour",
        "Currency",
        "EUR",
    )
    for cell in ("A1", "B1", "D1"):
        rates[cell].font = BOLD
    rates["E1"].fill = TYPED
    for row in range(2, RATES + 2):
        rates.cell(row, 1).fill = TYPED
        rates.cell(row, 2).fill = TYPED
        rates.cell(row, 2).number_format = "#,##0.00"

    # A: the hours as a number, however they arrived. B: which line of the bill.
    # C: 1 for a row whose hours could not be read. E: the line again, on the
    # rows that are entries and not days off.
    working = book.create_sheet("Working")
    working.sheet_state = "hidden"
    working["B1"] = 0
    # What this Excel writes between 0 and 5 of a half: the file always has a point.
    working["D1"] = '=MID(1/2&"",2,1)'
    for r in range(2, ENTRIES + 2):
        hours = f"Record!F{r}"
        working[f"A{r}"] = (
            f'=IF({hours}="",0,IF(ISNUMBER({hours}),{hours},'
            f'IFERROR(VALUE(SUBSTITUTE({hours},".",D$1)),0)))'
        )
        off = f'Record!H{r}<>""'
        new = f"OR(ROW()=2,Record!A{r}<>Record!A{r - 1},Record!B{r}<>Record!B{r - 1})"
        working[f"B{r}"] = f'=IF(OR(Record!A{r}="",{off}),B{r - 1},IF({new},B{r - 1}+1,B{r - 1}))'
        working[f"C{r}"] = (
            f'=IF(Record!A{r}="",0,IF(ISNUMBER({hours}),0,'
            f'IF(ISERROR(VALUE(SUBSTITUTE({hours},".",D$1))),1,IF({hours}="",1,0))))'
        )
        working[f"E{r}"] = f'=IF(OR(Record!A{r}="",{off}),"",B{r})'
    end = ENTRIES + 1

    bill = book.create_sheet("Bill")
    widths(bill, 28, 28, 13, 13, 10, 12, 14)
    bill["A1"], bill["A1"].font = "Lines for a bill", TITLE
    top = 8
    last = top + LINES
    checks = [
        ("Hours in the record", f"=ROUND(SUM(Working!A2:A{end}),2)", "0.00"),
        ("Hours on these lines", f"=ROUND(SUM(E{top + 1}:E{last}),2)", "0.00"),
        (
            "Is anything missing?",
            f'=IF(Record!A2="","Paste the record first.",'
            f'IF(Record!A{end + 1}<>"","The record is longer than this file reads.",'
            f"IF(SUM(Working!C2:C{end})>0,"
            f'SUM(Working!C2:C{end})&" rows have hours it cannot read: see sheet one.",'
            f'IF(ABS(B3-B4)>0.005,"There are more lines than fit here.",'
            f'IF(COUNTIF(F{top + 1}:F{last},"no rate")>0,"A project has no rate yet.","No.")))))',
            "General",
        ),
        ("Total", f"=ROUND(SUM(G{top + 1}:G{last}),2)", "#,##0.00"),
    ]
    for row, (label, formula, shape) in enumerate(checks, start=3):
        bill.cell(row, 1, label).font = BOLD
        bill.cell(row, 2, formula).number_format = shape
        bill.cell(row, 2).alignment = Alignment(horizontal="left")
    bill["C6"] = "=Rates!E1"
    names = ["Project", "Person", "First day", "Last day", "Hours", "Rate", "Amount"]
    for column, name in enumerate(names, start=1):
        bill.cell(top, column, name).font = BOLD
    for n in range(1, LINES + 1):
        r = top + n
        shown = f"{n}>MAX(Working!B$2:B${end})"
        at = f"MATCH({n},Working!B$2:B${end},0)"
        # Days off and empty rows carry a line's number on, so its entries are counted in E.
        until = f"{at}+COUNTIF(Working!E$2:E${end},{n})-1"
        rate = f"INDEX(Rates!B$2:B${RATES + 1},MATCH(A{r},Rates!A$2:A${RATES + 1},0))"
        bill[f"A{r}"] = f'=IF({shown},"",INDEX(Record!A$2:A${end},{at}))'
        bill[f"B{r}"] = f'=IF({shown},"",INDEX(Record!B$2:B${end},{at}))'
        bill[f"C{r}"] = f'=IF({shown},"",INDEX(Record!C$2:C${end},{at}))'
        bill[f"D{r}"] = f'=IF({shown},"",INDEX(Record!C$2:C${end},{until}))'
        bill[f"E{r}"] = (
            f'=IF({shown},"",ROUND(SUMIFS(Working!A$2:A${end},Working!B$2:B${end},{n}),2))'
        )
        bill[f"F{r}"] = f'=IF({shown},"",IFERROR(IF({rate}="","no rate",{rate}),"no rate"))'
        bill[f"G{r}"] = f'=IF({shown},"",IF(ISNUMBER(F{r}),ROUND(E{r}*F{r},2),""))'
        bill[f"C{r}"].number_format = bill[f"D{r}"].number_format = "yyyy-mm-dd"
        bill[f"E{r}"].number_format = "0.00"
        bill[f"F{r}"].number_format = bill[f"G{r}"].number_format = "#,##0.00"
    bill.freeze_panes = f"A{top + 1}"

    # The sheets in the order they are used, the hidden one last.
    book.move_sheet("Working", offset=1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    book.save(OUT)
    print(f"wrote {OUT.relative_to(OUT.parent.parent.parent)}")


if __name__ == "__main__":
    main()
