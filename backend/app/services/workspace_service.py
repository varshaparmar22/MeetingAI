from typing import List, Any
from sqlalchemy.orm import Session
from app.infrastructure.models import Workspace, WorkspaceMember
from app.infrastructure.repositories.workspace_repo import workspace_repo
from app.infrastructure.repositories.user_repo import user_repo
from app.api.v1.schemas.workspaces import (
    WorkspaceCreate, WorkspaceUpdate, WorkspaceListResponse, MemberInvite,
)
from app.domain.enums import WorkspaceRole
from app.core.exceptions import (
    UserAlreadyExistsException, EntityNotFoundException,
    WorkspaceAccessDeniedException, MeetingMindException,
)

MANAGER_ROLES = {WorkspaceRole.OWNER, WorkspaceRole.ADMIN}


class WorkspaceService:
    # ── Internal helpers ────────────────────────────────────────────────────
    def _require_membership(self, db: Session, *, workspace_id: Any, user_id: Any) -> WorkspaceMember:
        membership = workspace_repo.get_membership(db, workspace_id=workspace_id, user_id=user_id)
        if not membership:
            raise WorkspaceAccessDeniedException("You are not a member of this workspace.")
        return membership

    def _require_manager(self, db: Session, *, workspace_id: Any, user_id: Any) -> WorkspaceMember:
        membership = self._require_membership(db, workspace_id=workspace_id, user_id=user_id)
        if membership.role not in MANAGER_ROLES:
            raise WorkspaceAccessDeniedException("This action requires admin or owner role.")
        return membership

    def _get_workspace_or_404(self, db: Session, *, workspace_id: Any) -> Workspace:
        workspace = workspace_repo.get(db, id=workspace_id)
        if not workspace:
            raise EntityNotFoundException("Workspace not found")
        return workspace

    # ── Workspace CRUD ──────────────────────────────────────────────────────
    def create_workspace(self, db: Session, *, workspace_in: WorkspaceCreate, owner_id: Any) -> Workspace:
        existing = workspace_repo.get_by_slug(db, slug=workspace_in.slug)
        if existing:
            raise UserAlreadyExistsException("A workspace with this slug already exists.")

        workspace = workspace_repo.create(db, obj_in=workspace_in.model_dump())
        workspace_repo.add_member(db, workspace_id=workspace.id, user_id=owner_id, role=WorkspaceRole.OWNER)
        return workspace

    def get_user_workspaces(self, db: Session, *, user_id: Any) -> List[WorkspaceListResponse]:
        memberships = workspace_repo.get_memberships_by_user(db, user_id=user_id)
        return [
            WorkspaceListResponse(
                id=m.workspace.id,
                name=m.workspace.name,
                slug=m.workspace.slug,
                role=m.role,
            )
            for m in memberships
        ]

    def get_workspace_by_id(self, db: Session, *, workspace_id: Any) -> Workspace:
        return self._get_workspace_or_404(db, workspace_id=workspace_id)

    def get_workspace_detail(self, db: Session, *, workspace_id: Any, user_id: Any) -> Workspace:
        self._require_membership(db, workspace_id=workspace_id, user_id=user_id)
        return self._get_workspace_or_404(db, workspace_id=workspace_id)

    def update_workspace(self, db: Session, *, workspace_id: Any, user_id: Any, workspace_in: WorkspaceUpdate) -> Workspace:
        self._require_manager(db, workspace_id=workspace_id, user_id=user_id)
        workspace = self._get_workspace_or_404(db, workspace_id=workspace_id)

        update_data = workspace_in.model_dump(exclude_unset=True, exclude_none=True)
        new_slug = update_data.get("slug")
        if new_slug and new_slug != workspace.slug:
            if workspace_repo.get_by_slug(db, slug=new_slug):
                raise UserAlreadyExistsException("A workspace with this slug already exists.")

        if not update_data:
            return workspace
        return workspace_repo.update(db, db_obj=workspace, obj_in=update_data)

    def delete_workspace(self, db: Session, *, workspace_id: Any, user_id: Any) -> None:
        membership = self._require_membership(db, workspace_id=workspace_id, user_id=user_id)
        if membership.role != WorkspaceRole.OWNER:
            raise WorkspaceAccessDeniedException("Only the owner can delete a workspace.")
        self._get_workspace_or_404(db, workspace_id=workspace_id)
        workspace_repo.soft_remove(db, id=workspace_id)

    # ── Member management ───────────────────────────────────────────────────
    def list_members(self, db: Session, *, workspace_id: Any, user_id: Any) -> List[WorkspaceMember]:
        self._require_membership(db, workspace_id=workspace_id, user_id=user_id)
        self._get_workspace_or_404(db, workspace_id=workspace_id)
        return workspace_repo.get_members(db, workspace_id=workspace_id)

    def add_member(self, db: Session, *, workspace_id: Any, user_id: Any, invite: MemberInvite) -> WorkspaceMember:
        actor = self._require_manager(db, workspace_id=workspace_id, user_id=user_id)
        self._get_workspace_or_404(db, workspace_id=workspace_id)

        if invite.role == WorkspaceRole.OWNER and actor.role != WorkspaceRole.OWNER:
            raise WorkspaceAccessDeniedException("Only an owner can grant the owner role.")

        target_user = user_repo.get_by_email(db, email=invite.email)
        if not target_user:
            raise EntityNotFoundException("No user found with that email address.")

        if workspace_repo.get_membership(db, workspace_id=workspace_id, user_id=target_user.id):
            raise MeetingMindException("This user is already a member of the workspace.")

        return workspace_repo.add_member(
            db, workspace_id=workspace_id, user_id=target_user.id, role=invite.role
        )

    def update_member_role(self, db: Session, *, workspace_id: Any, user_id: Any, target_user_id: Any, role: WorkspaceRole) -> WorkspaceMember:
        actor = self._require_manager(db, workspace_id=workspace_id, user_id=user_id)
        target = workspace_repo.get_membership(db, workspace_id=workspace_id, user_id=target_user_id)
        if not target:
            raise EntityNotFoundException("Member not found in this workspace.")

        # Admins cannot modify owners; only owners can grant/alter the owner role.
        if target.role == WorkspaceRole.OWNER and actor.role != WorkspaceRole.OWNER:
            raise WorkspaceAccessDeniedException("Only an owner can modify another owner.")
        if role == WorkspaceRole.OWNER and actor.role != WorkspaceRole.OWNER:
            raise WorkspaceAccessDeniedException("Only an owner can grant the owner role.")

        # Protect the last owner from demotion.
        if target.role == WorkspaceRole.OWNER and role != WorkspaceRole.OWNER:
            if workspace_repo.count_by_role(db, workspace_id=workspace_id, role=WorkspaceRole.OWNER) <= 1:
                raise MeetingMindException("Cannot demote the last owner. Assign another owner first.")

        return workspace_repo.update_member_role(db, member=target, role=role)

    def remove_member(self, db: Session, *, workspace_id: Any, user_id: Any, target_user_id: Any) -> None:
        actor = self._require_manager(db, workspace_id=workspace_id, user_id=user_id)
        target = workspace_repo.get_membership(db, workspace_id=workspace_id, user_id=target_user_id)
        if not target:
            raise EntityNotFoundException("Member not found in this workspace.")

        if target.role == WorkspaceRole.OWNER and actor.role != WorkspaceRole.OWNER:
            raise WorkspaceAccessDeniedException("Only an owner can remove another owner.")

        if target.role == WorkspaceRole.OWNER:
            if workspace_repo.count_by_role(db, workspace_id=workspace_id, role=WorkspaceRole.OWNER) <= 1:
                raise MeetingMindException("Cannot remove the last owner. Assign another owner first.")

        workspace_repo.remove_member(db, member=target)


workspace_service = WorkspaceService()
