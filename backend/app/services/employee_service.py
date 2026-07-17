"""
Employee directory service — per-workspace list of people (name/email/department)
who can be assigned meeting action items. Employees are NOT platform users.
"""

import csv
import io
import logging
from typing import Any, List

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.v1.schemas.employees import EmployeeCreate
from app.core.exceptions import EntityNotFoundException, MeetingMindException
from app.infrastructure.models import Employee
from app.infrastructure.repositories.employee_repo import employee_repo
from app.services.workspace_service import workspace_service

logger = logging.getLogger(__name__)

MAX_IMPORT_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_IMPORT_ROWS = 1000
IMPORT_EXTENSIONS = {"csv", "xlsx"}


class EmployeeService:
    # ── CRUD ────────────────────────────────────────────────────────────────
    def list_employees(self, db: Session, *, workspace_id: Any) -> List[Employee]:
        return employee_repo.get_by_workspace(db, workspace_id=workspace_id)

    def create_employee(self, db: Session, *, workspace_id: Any, user_id: Any, data: EmployeeCreate) -> Employee:
        workspace_service._require_manager(db, workspace_id=workspace_id, user_id=user_id)

        email = data.email.strip().lower()
        if employee_repo.get_by_email(db, workspace_id=workspace_id, email=email):
            raise MeetingMindException("An employee with this email already exists in this workspace.")

        return employee_repo.create(db, obj_in={
            "workspace_id": workspace_id,
            "name": data.name.strip(),
            "email": email,
            "department": (data.department or "").strip() or None,
        })

    def delete_employee(self, db: Session, *, workspace_id: Any, user_id: Any, employee_id: Any) -> None:
        workspace_service._require_manager(db, workspace_id=workspace_id, user_id=user_id)

        employee = employee_repo.get_in_workspace(db, workspace_id=workspace_id, employee_id=employee_id)
        if not employee:
            raise EntityNotFoundException("Employee not found in this workspace.")
        db.delete(employee)
        db.commit()

    # ── Bulk import (CSV / Excel) ───────────────────────────────────────────
    def import_employees(self, db: Session, *, workspace_id: Any, user_id: Any,
                         filename: str, contents: bytes) -> dict:
        workspace_service._require_manager(db, workspace_id=workspace_id, user_id=user_id)

        ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
        if ext not in IMPORT_EXTENSIONS:
            raise MeetingMindException("Unsupported file format. Supported formats: csv, xlsx")
        if len(contents) > MAX_IMPORT_BYTES:
            raise MeetingMindException("Import file exceeds the 2 MB limit.")

        rows = self._read_rows(ext, contents)  # [(row_number, {name, email, department})]
        if len(rows) > MAX_IMPORT_ROWS:
            raise MeetingMindException(f"Import file exceeds the {MAX_IMPORT_ROWS}-row limit.")

        existing = {e.email for e in employee_repo.get_by_workspace(db, workspace_id=workspace_id)}
        seen: set = set()
        imported = skipped = 0
        errors: List[dict] = []

        for row_number, raw in rows:
            try:
                data = EmployeeCreate(
                    name=str(raw.get("name") or "").strip(),
                    email=str(raw.get("email") or "").strip(),
                    department=(str(raw.get("department") or "").strip() or None),
                )
            except ValidationError as e:
                first = e.errors()[0]
                errors.append({"row": row_number, "error": f"{first['loc'][0]}: {first['msg']}"})
                continue

            email = data.email.lower()
            if email in existing or email in seen:
                skipped += 1
                continue

            db.add(Employee(
                workspace_id=workspace_id,
                name=data.name,
                email=email,
                department=data.department,
            ))
            seen.add(email)
            imported += 1

        db.commit()
        logger.info("Employee import for workspace %s: %d imported, %d skipped, %d errors",
                    workspace_id, imported, skipped, len(errors))
        return {"imported": imported, "skipped": skipped, "errors": errors}

    def _read_rows(self, ext: str, contents: bytes) -> List[tuple]:
        """Parse csv/xlsx into [(row_number, {name, email, department})]. Row 1 is the header."""
        if ext == "csv":
            try:
                text = contents.decode("utf-8-sig")
            except UnicodeDecodeError:
                raise MeetingMindException("CSV file must be UTF-8 encoded.")
            reader = csv.reader(io.StringIO(text))
            raw_rows = [[(cell or "").strip() for cell in row] for row in reader]
        else:  # xlsx
            try:
                import openpyxl
                wb = openpyxl.load_workbook(io.BytesIO(contents), read_only=True, data_only=True)
                ws = wb.active
                raw_rows = [
                    ["" if cell is None else str(cell).strip() for cell in row]
                    for row in ws.iter_rows(values_only=True)
                ]
                wb.close()
            except MeetingMindException:
                raise
            except Exception:
                raise MeetingMindException("Could not read the Excel file. Is it a valid .xlsx?")

        raw_rows = [r for r in raw_rows if any(r)]  # drop fully empty rows
        if not raw_rows:
            raise MeetingMindException("The file is empty.")

        header = [h.lower() for h in raw_rows[0]]
        if "name" not in header or "email" not in header:
            raise MeetingMindException('The header row must contain "name" and "email" columns (optional: "department").')

        idx = {col: header.index(col) for col in ("name", "email", "department") if col in header}

        def cell(row, col):
            i = idx.get(col)
            return row[i] if i is not None and i < len(row) else ""

        return [
            (n, {"name": cell(row, "name"), "email": cell(row, "email"), "department": cell(row, "department")})
            for n, row in enumerate(raw_rows[1:], start=2)
        ]


employee_service = EmployeeService()
