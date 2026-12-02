from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, Header, HTTPException, Request, status

from app.core.db import get_db_conn
from app.core.redis_client import cache_client
from app.core.security import decode_access_token, has_role_access


@dataclass(frozen=True)
class AuthUser:
    user_id: str
    email: str
    full_name: str


@dataclass(frozen=True)
class WorkspaceContext:
    user: AuthUser
    workspace_id: str
    workspace_slug: str
    workspace_name: str
    role: str


def get_current_user(authorization: str | None = Header(default=None)) -> AuthUser:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token.",
        )
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
        user_id = str(payload["sub"])
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, email, full_name, is_active FROM users WHERE id = %s",
                (user_id,),
            )
            row = cur.fetchone()
    if not row or not row["is_active"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account inactive or missing.")

    return AuthUser(user_id=str(row["id"]), email=row["email"], full_name=row["full_name"])


def require_workspace_role(min_role: str = "viewer") -> Callable:
    def dependency(
        workspace_id: str,
        user: AuthUser = Depends(get_current_user),
    ) -> WorkspaceContext:
        with get_db_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT w.id, w.slug, w.name, wm.role
                    FROM workspace_memberships wm
                    JOIN workspaces w ON w.id = wm.workspace_id
                    WHERE wm.workspace_id = %s AND wm.user_id = %s
                    """,
                    (workspace_id, user.user_id),
                )
                row = cur.fetchone()
        if not row:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: you are not a member of this workspace.",
            )
        if not has_role_access(row["role"], min_role):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions: requires '{min_role}' role.",
            )
        return WorkspaceContext(
            user=user,
            workspace_id=str(row["id"]),
            workspace_slug=row["slug"],
            workspace_name=row["name"],
            role=row["role"],
        )

    return dependency


def enforce_rate_limit(bucket: str, max_requests: int = 60, window_seconds: int = 60) -> Callable:
    def dependency(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        allowed, _ = cache_client.allow_request(
            f"rl:{bucket}:{client_ip}",
            max_requests=max_requests,
            window_seconds=window_seconds,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please retry shortly.",
            )

    return dependency
