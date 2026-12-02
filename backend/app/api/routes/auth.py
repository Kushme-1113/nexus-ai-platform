from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import AuthUser, enforce_rate_limit, get_current_user
from app.core.db import get_db_conn
from app.core.security import create_access_token, hash_password, verify_password
from app.models.schemas import LoginRequest, RegisterRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(enforce_rate_limit("auth_reg", 20, 60))])
def register(payload: RegisterRequest):
    email = payload.email.lower().strip()
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE email = %s", (email,))
            if cur.fetchone():
                raise HTTPException(status_code=409, detail="Email is already registered.")
            cur.execute(
                """
                INSERT INTO users (email, full_name, password_hash)
                VALUES (%s, %s, %s)
                RETURNING id, email, full_name, created_at
                """,
                (email, payload.full_name.strip(), hash_password(payload.password)),
            )
            user = dict(cur.fetchone())

            # Attach newly registered user as viewer on the public demo workspace if present
            cur.execute("SELECT id FROM workspaces WHERE is_demo = TRUE LIMIT 1")
            demo_ws = cur.fetchone()
            if demo_ws:
                cur.execute(
                    """
                    INSERT INTO workspace_memberships (workspace_id, user_id, role)
                    VALUES (%s, %s, 'viewer')
                    ON CONFLICT DO NOTHING
                    """,
                    (demo_ws["id"], user["id"]),
                )
            conn.commit()

    token = create_access_token(str(user["id"]), user["email"])
    return {"access_token": token, "token_type": "bearer", "user": user}


@router.post("/login", dependencies=[Depends(enforce_rate_limit("auth_login", 30, 60))])
def login(payload: LoginRequest):
    email = payload.email.lower().strip()
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, email, full_name, password_hash, is_active FROM users WHERE email = %s",
                (email,),
            )
            user = cur.fetchone()

    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user["is_active"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    token = create_access_token(str(user["id"]), user["email"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": str(user["id"]),
            "email": user["email"],
            "full_name": user["full_name"],
        },
    }


@router.get("/me")
def me(user: AuthUser = Depends(get_current_user)):
    with get_db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT w.id, w.slug, w.name, w.description, w.is_demo, wm.role
                FROM workspace_memberships wm
                JOIN workspaces w ON w.id = wm.workspace_id
                WHERE wm.user_id = %s
                ORDER BY w.is_demo DESC, w.created_at ASC
                """,
                (user.user_id,),
            )
            workspaces = [dict(r) for r in cur.fetchall()]
    return {
        "user": {
            "id": user.user_id,
            "email": user.email,
            "full_name": user.full_name,
        },
        "workspaces": workspaces,
    }
