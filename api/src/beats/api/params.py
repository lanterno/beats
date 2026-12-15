"""Query parameters shared by more than one router."""

from datetime import date
from typing import Annotated

from fastapi import Query
from pydantic import BeforeValidator, WithJsonSchema

from beats.domain.timesheet import MONTH, first_of_month

# The schema is the string a client sends, not the `date` it becomes. Left to
# pydantic it would come from `date` and say `format: date`: a full date, which
# `first_of_month` refuses with a 422.
MonthQuery = Annotated[
    date,
    BeforeValidator(first_of_month),
    Query(description="The month wanted, as YYYY-MM."),
    WithJsonSchema({"type": "string", "pattern": f"^{MONTH.pattern}$", "examples": ["2026-09"]}),
]
