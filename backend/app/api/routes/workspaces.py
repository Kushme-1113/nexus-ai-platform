import json

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import AuthUser, WorkspaceContext, get_current_user, require_workspace_role
from app.core.db import get_db_conn
from app.models.schemas import MemberUpsertRequest, WorkspaceCreateRequest

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


@router.get("")
def list_my_workspaces(user: AuthUser = Depends(get_current_user)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT w.id, w.slug, w.name, w.description, w.is_demo, wm.role, w.created_at
                FROM workspace_memberships wm
                JOIN workspaces w ON w.id = wm.workspace_id
                WHERE wm.user_id = %s
                ORDER BY w.is_demo DESC, w.created_at ASC
                """,
                (user.user_id,),
            )
            return {"workspaces": [dict(r) for r in cur.fetchall()]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreateRequest, user: AuthUser = Depends(get_current_user)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM workspaces WHERE slug = %s", (payload.slug,))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="Workspace slug already exists.")
            cur.execute(
                """
                INSERT INTO workspaces (slug, name, description, is_demo)
                VALUES (%s, %s, %s, FALSE)
                RETURNING id, slug, name, description, is_demo, created_at
                """,
                (payload.slug, payload.name.strip(), payload.description.strip()),
            )
            ws = dict(cur.fetchone())
            cur.execute(
                """
                INSERT INTO workspace_memberships (workspace_id, user_id, role)
                VALUES (%s, %s, 'admin')
                """,
                (ws["id"], user.user_id),
            )
            cur.execute(
                """
                INSERT INTO audit_logs (workspace_id, user_id, action, resource_type, resource_id, metadata)
                VALUES (%s, %s, 'workspace.create', 'workspace', %s, %s::jsonb)
                """,
                (ws["id"], user.user_id, str(ws["id"]), json.dumps({"slug": payload.slug})),
            )
            conn.commit()
    return {**ws, "role": "admin"}


@router.get("/{workspace_id}/members")
def list_members(ctx: WorkspaceContext = Depends(require_workspace_role("viewer"))):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.id, u.email, u.full_name, wm.role, wm.created_at
                FROM workspace_memberships wm
                JOIN users u ON u.id = wm.user_id
                WHERE wm.workspace_id = %s
                ORDER BY wm.created_at ASC
                """,
                (ctx.workspace_id,),
            )
            return {"members": [dict(r) for r in cur.fetchall()]}


@router.post("/{workspace_id}/members")
def upsert_member(
    payload: MemberUpsertRequest,
    ctx: WorkspaceContext = Depends(require_workspace_role("admin")),
):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, email, full_name FROM users WHERE email = %s", (payload.email.lower().strip(),))
            target = cur.fetchone()
            if not target:
                raise HTTPException(status_code=404, detail="Target user not found.")
            cur.execute(
                """
                INSERT INTO workspace_memberships (workspace_id, user_id, role)
                VALUES (%s, %s, %s)
                ON CONFLICT (workspace_id, user_id) DO UPDATE SET role = EXCLUDED.role
                """,
                (ctx.workspace_id, target["id"], payload.role),
            )
            cur.execute(
                """
                INSERT INTO audit_logs (workspace_id, user_id, action, resource_type, resource_id, metadata)
                VALUES (%s, %s, 'workspace.member_upsert', 'user', %s, %s::jsonb)
                """,
                (ctx.workspace_id, ctx.user.user_id, str(target["id"]), json.dumps({"role": payload.role})),
            )
            conn.commit()
    return {"user_id": str(target["id"]), "email": target["email"], "role": payload.role}
