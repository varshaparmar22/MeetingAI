import uuid
from typing import List

from fastapi import APIRouter, Depends, File, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.schemas.employees import EmployeeCreate, EmployeeResponse, ImportResult
from app.core.limiter import limiter
from app.infrastructure.models import User, Workspace
from app.services.employee_service import employee_service

router = APIRouter()


@router.get("/", response_model=List[EmployeeResponse])
def list_employees(
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """List the workspace's employee directory (any member)."""
    return employee_service.list_employees(db, workspace_id=active_workspace.id)


@router.post("/", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
def create_employee(
    body: EmployeeCreate,
    current_user: User = Depends(deps.get_current_user),
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """Add a single employee to the directory (owner/admin only)."""
    return employee_service.create_employee(
        db, workspace_id=active_workspace.id, user_id=current_user.id, data=body
    )


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_employee(
    employee_id: uuid.UUID,
    current_user: User = Depends(deps.get_current_user),
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """Remove an employee from the directory (owner/admin only)."""
    employee_service.delete_employee(
        db, workspace_id=active_workspace.id, user_id=current_user.id, employee_id=employee_id
    )
    return None


@router.post("/import", response_model=ImportResult)
@limiter.limit("10/hour")
async def import_employees(
    request: Request,
    file: UploadFile = File(...),
    current_user: User = Depends(deps.get_current_user),
    active_workspace: Workspace = Depends(deps.get_active_workspace),
    db: Session = Depends(deps.get_db),
):
    """Bulk-import employees from a CSV or Excel (.xlsx) file (owner/admin only).

    The header row must contain "name" and "email" columns ("department" optional).
    Rows with invalid data are reported in errors[]; duplicates are skipped.
    """
    contents = await file.read()
    return employee_service.import_employees(
        db,
        workspace_id=active_workspace.id,
        user_id=current_user.id,
        filename=file.filename or "",
        contents=contents,
    )
