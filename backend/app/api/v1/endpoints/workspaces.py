import uuid
from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.schemas.workspaces import (
    WorkspaceCreate, WorkspaceUpdate, WorkspaceResponse, WorkspaceListResponse,
    WorkspaceMemberResponse, MemberInvite, MemberRoleUpdate,
)
from app.infrastructure.models import User
from app.services.workspace_service import workspace_service

router = APIRouter()


@router.post("/", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    workspace_in: WorkspaceCreate,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    return workspace_service.create_workspace(db, workspace_in=workspace_in, owner_id=current_user.id)


@router.get("/", response_model=List[WorkspaceListResponse])
def list_workspaces(
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    return workspace_service.get_user_workspaces(db, user_id=current_user.id)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(
    workspace_id: uuid.UUID,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    return workspace_service.get_workspace_detail(db, workspace_id=workspace_id, user_id=current_user.id)


@router.put("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    workspace_id: uuid.UUID,
    workspace_in: WorkspaceUpdate,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    return workspace_service.update_workspace(
        db, workspace_id=workspace_id, user_id=current_user.id, workspace_in=workspace_in
    )


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: uuid.UUID,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    workspace_service.delete_workspace(db, workspace_id=workspace_id, user_id=current_user.id)
    return None


# ── Members ─────────────────────────────────────────────────────────────────
def _to_member_response(member) -> WorkspaceMemberResponse:
    return WorkspaceMemberResponse(
        user_id=member.user_id,
        email=member.user.email,
        first_name=member.user.first_name,
        last_name=member.user.last_name,
        role=member.role,
        created_at=member.created_at,
    )


@router.get("/{workspace_id}/members", response_model=List[WorkspaceMemberResponse])
def list_members(
    workspace_id: uuid.UUID,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    members = workspace_service.list_members(db, workspace_id=workspace_id, user_id=current_user.id)
    return [_to_member_response(m) for m in members]


@router.post("/{workspace_id}/members", response_model=WorkspaceMemberResponse, status_code=status.HTTP_201_CREATED)
def add_member(
    workspace_id: uuid.UUID,
    invite: MemberInvite,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    member = workspace_service.add_member(
        db, workspace_id=workspace_id, user_id=current_user.id, invite=invite
    )
    db.refresh(member)
    return _to_member_response(member)


@router.put("/{workspace_id}/members/{target_user_id}", response_model=WorkspaceMemberResponse)
def update_member_role(
    workspace_id: uuid.UUID,
    target_user_id: uuid.UUID,
    body: MemberRoleUpdate,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    member = workspace_service.update_member_role(
        db, workspace_id=workspace_id, user_id=current_user.id,
        target_user_id=target_user_id, role=body.role,
    )
    return _to_member_response(member)


@router.delete("/{workspace_id}/members/{target_user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    workspace_id: uuid.UUID,
    target_user_id: uuid.UUID,
    current_user: User = Depends(deps.get_current_user),
    db: Session = Depends(deps.get_db),
):
    workspace_service.remove_member(
        db, workspace_id=workspace_id, user_id=current_user.id, target_user_id=target_user_id
    )
    return None
