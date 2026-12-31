"""Google Sheets API client using least-privilege Service Account auth."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from google.oauth2.service_account import Credentials
import gspread

# Least-privilege scope: open_by_key() needs only Sheets access, not full Drive write.
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def _serialize_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


class SheetsClient:
    def __init__(self, service_account_path: Path, spreadsheet_id: str) -> None:
        creds = Credentials.from_service_account_file(
            str(service_account_path), scopes=SCOPES
        )
        gc = gspread.authorize(creds)
        self.spreadsheet = gc.open_by_key(spreadsheet_id)

    def read_tab_records(self, tab_name: str) -> list[dict[str, Any]]:
        """Read all rows from a tab as header-keyed dictionaries."""
        ws = self.spreadsheet.worksheet(tab_name)
        return ws.get_all_records(default_blank="")

    def overwrite_tab(
        self, tab_name: str, headers: list[str], rows: list[tuple[Any, ...]]
    ) -> None:
        """Replace an Auto_* tab cleanly with fresh headers and MySQL view data."""
        ws = self.spreadsheet.worksheet(tab_name)
        payload = [headers] + [
            [_serialize_cell(cell) for cell in row] for row in rows
        ]
        ws.clear()
        ws.update(
            values=payload,
            range_name="A1",
            value_input_option="USER_ENTERED",
        )
