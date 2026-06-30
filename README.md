import os
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, List

from fastapi import FastAPI, Depends, HTTPException, Header, UploadFile, File, WebSocket, WebSocketDisconnect, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from database import get_db, init_db
import config

app = FastAPI(title="FrxGrum")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()


# ---------------------------------------------------------------------------
# Утилиты
# ---------------------------------------------------------------------------

def now_iso():
    return datetime.utcnow().isoformat()


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(8)
    h = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}${h}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, h = stored.split("$")
    except ValueError:
        return False
    return hashlib.sha256((salt + password).encode()).hexdigest() == h


def is_premium_row(user_row) -> bool:
    if user_row["premium_forever"]:
        return True
    if user_row["premium_until"]:
        try:
            return datetime.fromisoformat(user_row["premium_until"]) > datetime.utcnow()
        except ValueError:
            return False
    return False


def user_public(row) -> dict:
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "avatar_color": row["avatar_color"],
        "bio": row["bio"],
        "is_premium": is_premium_row(row),
        "premium_forever": bool(row["premium_forever"]),
        "premium_until": row["premium_until"],
        "is_banned": bool(row["is_banned"]),
    }


def get_current_user(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Не авторизован")
    token = authorization.split(" ", 1)[1]
    conn = get_db()
    row = conn.execute(
        "SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id WHERE token = ?",
        (token,),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(401, "Сессия недействительна")
    if row["is_banned"]:
        raise HTTPException(403, "Аккаунт заблокирован")
    return row


def require_admin(x_admin_key: Optional[str] = Header(None)):
    if not x_admin_key or x_admin_key != config.ADMIN_API_KEY:
        raise HTTPException(401, "Неверный админ-ключ")
    return True


# ---------------------------------------------------------------------------
# Pydantic модели
# ---------------------------------------------------------------------------

class RegisterIn(BaseModel):
    username: str
    password: str
    display_name: str


class LoginIn(BaseModel):
    username: str
    password: str


class GroupCreateIn(BaseModel):
    name: str
    member_ids: List[int] = []


class TextMessageIn(BaseModel):
    content: str


class PremiumGrantIn(BaseModel):
    duration: str  # "1d","3d",... or "forever"


class GiftGiveIn(BaseModel):
    gift_id: int
    comment: str = ""


# ---------------------------------------------------------------------------
# Авторизация
# ---------------------------------------------------------------------------

@app.post("/api/register")
def register(data: RegisterIn):
    conn = get_db()
    exists = conn.execute("SELECT id FROM users WHERE username = ?", (data.username,)).fetchone()
    if exists:
        conn.close()
        raise HTTPException(400, "Логин уже занят")
    cur = conn.execute(
        "INSERT INTO users (username, password_hash, display_name, created_at) VALUES (?,?,?,?)",
        (data.username, hash_password(data.password), data.display_name, now_iso()),
    )
    conn.commit()
    user_id = cur.lastrowid
    token = secrets.token_hex(24)
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at) VALUES (?,?,?)",
        (token, user_id, now_iso()),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return {"token": token, "user": user_public(row)}


@app.post("/api/login")
def login(data: LoginIn):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (data.username,)).fetchone()
    if not row or not verify_password(data.password, row["password_hash"]):
        conn.close()
        raise HTTPException(400, "Неверный логин или пароль")
    if row["is_banned"]:
        conn.close()
        raise HTTPException(403, "Аккаунт заблокирован")
    token = secrets.token_hex(24)
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at) VALUES (?,?,?)",
        (token, row["id"], now_iso()),
    )
    conn.commit()
    conn.close()
    return {"token": token, "user": user_public(row)}


@app.get("/api/me")
def me(user=Depends(get_current_user)):
    return user_public(user)


# ---------------------------------------------------------------------------
# Пользователи
# ---------------------------------------------------------------------------

@app.get("/api/users/search")
def search_users(q: str = Query(""), user=Depends(get_current_user)):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM users WHERE username LIKE ? OR display_name LIKE ? LIMIT 20",
        (f"%{q}%", f"%{q}%"),
    ).fetchall()
    conn.close()
    return [user_public(r) for r in rows if r["id"] != user["id"]]


@app.get("/api/users/{user_id}")
def get_user(user_id: int, user=Depends(get_current_user)):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Не найден")
    return user_public(row)


@app.get("/api/me/gifts")
def my_gifts(user=Depends(get_current_user)):
    return _user_gifts(user["id"])


@app.get("/api/users/{user_id}/gifts")
def user_gifts_endpoint(user_id: int, user=Depends(get_current_user)):
    return _user_gifts(user_id)


def _user_gifts(user_id: int):
    conn = get_db()
    rows = conn.execute(
        """SELECT user_gifts.id as ug_id, user_gifts.comment, user_gifts.given_at,
                  gifts_catalog.name, gifts_catalog.emoji, gifts_catalog.description
           FROM user_gifts JOIN gifts_catalog ON gifts_catalog.id = user_gifts.gift_id
           WHERE user_gifts.user_id = ? ORDER BY user_gifts.given_at DESC""",
        (user_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/api/gifts/catalog")
def gifts_catalog(user=Depends(get_current_user)):
    conn = get_db()
    rows = conn.execute("SELECT * FROM gifts_catalog").fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Чаты
# ---------------------------------------------------------------------------

@app.get("/api/chats")
def list_chats(user=Depends(get_current_user)):
    conn = get_db()
    rows = conn.execute(
        """SELECT chats.* FROM chats
           JOIN chat_members ON chat_members.chat_id = chats.id
           WHERE chat_members.user_id = ?
           ORDER BY chats.id DESC""",
        (user["id"],),
    ).fetchall()
    result = []
    for c in rows:
        item = dict(c)
        if c["type"] == "dm":
            other = conn.execute(
                """SELECT users.* FROM chat_members JOIN users ON users.id = chat_members.user_id
                   WHERE chat_members.chat_id = ? AND chat_members.user_id != ?""",
                (c["id"], user["id"]),
            ).fetchone()
            item["title"] = other["display_name"] if other else "Удалённый пользователь"
            item["other_user"] = user_public(other) if other else None
        else:
            item["title"] = c["name"]
        last = conn.execute(
            "SELECT * FROM messages WHERE chat_id = ? AND is_deleted = 0 ORDER BY id DESC LIMIT 1",
            (c["id"],),
        ).fetchone()
        item["last_message"] = dict(last) if last else None
        result.append(item)
    conn.close()
    return result


@app.post("/api/chats/dm/{other_user_id}")
def create_dm(other_user_id: int, user=Depends(get_current_user)):
    conn = get_db()
    existing = conn.execute(
        """SELECT chats.id FROM chats
           JOIN chat_members cm1 ON cm1.chat_id = chats.id AND cm1.user_id = ?
           JOIN chat_members cm2 ON cm2.chat_id = chats.id AND cm2.user_id = ?
           WHERE chats.type = 'dm'""",
        (user["id"], other_user_id),
    ).fetchone()
    if existing:
        conn.close()
        return {"chat_id": existing["id"]}
    cur = conn.execute(
        "INSERT INTO chats (type, name, created_by, created_at) VALUES ('dm', NULL, ?, ?)",
        (user["id"], now_iso()),
    )
    chat_id = cur.lastrowid
    conn.execute(
        "INSERT INTO chat_members (chat_id, user_id, role, joined_at) VALUES (?,?,?,?)",
        (chat_id, user["id"], "member", now_iso()),
    )
    conn.execute(
        "INSERT INTO chat_members (chat_id, user_id, role, joined_at) VALUES (?,?,?,?)",
        (chat_id, other_user_id, "member", now_iso()),
    )
    conn.commit()
    conn.close()
    return {"chat_id": chat_id}


@app.post("/api/chats/group")
def create_group(data: GroupCreateIn, user=Depends(get_current_user)):
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO chats (type, name, created_by, created_at) VALUES ('group', ?, ?, ?)",
        (data.name, user["id"], now_iso()),
    )
    chat_id = cur.lastrowid
    conn.execute(
        "INSERT INTO chat_members (chat_id, user_id, role, joined_at) VALUES (?,?,?,?)",
        (chat_id, user["id"], "owner", now_iso()),
    )
    for member_id in data.member_ids:
        if member_id == user["id"]:
            continue
        conn.execute(
            "INSERT OR IGNORE INTO chat_members (chat_id, user_id, role, joined_at) VALUES (?,?,?,?)",
            (chat_id, member_id, "member", now_iso()),
        )
    conn.commit()
    conn.close()
    return {"chat_id": chat_id}


@app.get("/api/chats/{chat_id}/members")
def chat_members(chat_id: int, user=Depends(get_current_user)):
    conn = get_db()
    member_check = conn.execute(
        "SELECT 1 FROM chat_members WHERE chat_id = ? AND user_id = ?", (chat_id, user["id"])
    ).fetchone()
    if not member_check:
        conn.close()
        raise HTTPException(403, "Вы не участник чата")
    rows = conn.execute(
        """SELECT users.*, chat_members.role FROM chat_members
           JOIN users ON users.id = chat_members.user_id WHERE chat_members.chat_id = ?""",
        (chat_id,),
    ).fetchall()
    conn.close()
    result = []
    for r in rows:
        d = user_public(r)
        d["role"] = r["role"]
        result.append(d)
    return result


# ---------------------------------------------------------------------------
# Сообщения
# ---------------------------------------------------------------------------

def _check_member(conn, chat_id, user_id):
    row = conn.execute(
        "SELECT 1 FROM chat_members WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
    ).fetchone()
    if not row:
        raise HTTPException(403, "Вы не участник этого чата")


@app.get("/api/chats/{chat_id}/messages")
def get_messages(chat_id: int, before_id: Optional[int] = None, limit: int = 50, user=Depends(get_current_user)):
    conn = get_db()
    _check_member(conn, chat_id, user["id"])
    if before_id:
        rows = conn.execute(
            """SELECT messages.*, users.display_name as sender_name, users.avatar_color as sender_color
               FROM messages JOIN users ON users.id = messages.sender_id
               WHERE messages.chat_id = ? AND messages.is_deleted = 0 AND messages.id < ?
               ORDER BY messages.id DESC LIMIT ?""",
            (chat_id, before_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT messages.*, users.display_name as sender_name, users.avatar_color as sender_color
               FROM messages JOIN users ON users.id = messages.sender_id
               WHERE messages.chat_id = ? AND messages.is_deleted = 0
               ORDER BY messages.id DESC LIMIT ?""",
            (chat_id, limit),
        ).fetchall()
    conn.close()
    result = [dict(r) for r in rows]
    result.reverse()
    return result


@app.post("/api/chats/{chat_id}/messages")
async def post_text_message(chat_id: int, data: TextMessageIn, user=Depends(get_current_user)):
    conn = get_db()
    _check_member(conn, chat_id, user["id"])
    cur = conn.execute(
        "INSERT INTO messages (chat_id, sender_id, msg_type, content, created_at) VALUES (?,?,?,?,?)",
        (chat_id, user["id"], "text", data.content, now_iso()),
    )
    conn.commit()
    msg_id = cur.lastrowid
    row = conn.execute(
        """SELECT messages.*, users.display_name as sender_name, users.avatar_color as sender_color
           FROM messages JOIN users ON users.id = messages.sender_id WHERE messages.id = ?""",
        (msg_id,),
    ).fetchone()
    conn.close()
    msg = dict(row)
    await manager.broadcast(chat_id, {"type": "message", "data": msg})
    return msg


@app.post("/api/chats/{chat_id}/messages/voice")
async def post_voice_message(chat_id: int, file: UploadFile = File(...), user=Depends(get_current_user)):
    conn = get_db()
    _check_member(conn, chat_id, user["id"])
    ext = os.path.splitext(file.filename or "voice.webm")[1] or ".webm"
    fname = f"{secrets.token_hex(12)}{ext}"
    fpath = os.path.join(config.UPLOAD_DIR, fname)
    with open(fpath, "wb") as f:
        f.write(await file.read())
    cur = conn.execute(
        "INSERT INTO messages (chat_id, sender_id, msg_type, file_path, created_at) VALUES (?,?,?,?,?)",
        (chat_id, user["id"], "voice", fname, now_iso()),
    )
    conn.commit()
    msg_id = cur.lastrowid
    row = conn.execute(
        """SELECT messages.*, users.display_name as sender_name, users.avatar_color as sender_color
           FROM messages JOIN users ON users.id = messages.sender_id WHERE messages.id = ?""",
        (msg_id,),
    ).fetchone()
    conn.close()
    msg = dict(row)
    await manager.broadcast(chat_id, {"type": "message", "data": msg})
    return msg


@app.get("/api/voice/{filename}")
def get_voice(filename: str):
    fpath = os.path.join(config.UPLOAD_DIR, filename)
    if not os.path.isfile(fpath):
        raise HTTPException(404)
    return FileResponse(fpath)


# ---------------------------------------------------------------------------
# WebSocket — обновления сообщений в реальном времени
# ---------------------------------------------------------------------------

class ConnectionManager:
    def __init__(self):
        self.active: dict[int, list[WebSocket]] = {}

    async def connect(self, chat_id: int, ws: WebSocket):
        await ws.accept()
        self.active.setdefault(chat_id, []).append(ws)

    def disconnect(self, chat_id: int, ws: WebSocket):
        if chat_id in self.active and ws in self.active[chat_id]:
            self.active[chat_id].remove(ws)

    async def broadcast(self, chat_id: int, payload: dict):
        for ws in self.active.get(chat_id, []):
            try:
                await ws.send_json(payload)
            except Exception:
                pass


manager = ConnectionManager()


@app.websocket("/ws/{chat_id}")
async def chat_ws(websocket: WebSocket, chat_id: int, token: str = Query(...)):
    conn = get_db()
    row = conn.execute(
        "SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id WHERE token = ?",
        (token,),
    ).fetchone()
    if not row:
        conn.close()
        await websocket.close(code=4401)
        return
    member = conn.execute(
        "SELECT 1 FROM chat_members WHERE chat_id = ? AND user_id = ?", (chat_id, row["id"])
    ).fetchone()
    conn.close()
    if not member:
        await websocket.close(code=4403)
        return
    await manager.connect(chat_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(chat_id, websocket)


# ---------------------------------------------------------------------------
# АДМИН API (вызывается локальной админ-панелью admin_panel/admin.py)
# ---------------------------------------------------------------------------

@app.get("/admin/users")
def admin_list_users(q: str = "", _=Depends(require_admin)):
    conn = get_db()
    if q:
        rows = conn.execute(
            "SELECT * FROM users WHERE username LIKE ? OR display_name LIKE ? ORDER BY id DESC",
            (f"%{q}%", f"%{q}%"),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM users ORDER BY id DESC").fetchall()
    conn.close()
    return [user_public(r) for r in rows]


@app.get("/admin/users/{user_id}")
def admin_get_user(user_id: int, _=Depends(require_admin)):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Не найден")
    return user_public(row)


@app.post("/admin/users/{user_id}/premium")
def admin_grant_premium(user_id: int, data: PremiumGrantIn, _=Depends(require_admin)):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(404, "Не найден")
    if data.duration == "forever":
        conn.execute(
            "UPDATE users SET premium_forever = 1, premium_until = NULL WHERE id = ?", (user_id,)
        )
    else:
        days = config.PREMIUM_DURATIONS.get(data.duration)
        if not days:
            conn.close()
            raise HTTPException(400, "Неверная длительность")
        base = datetime.utcnow()
        if row["premium_until"]:
            try:
                existing = datetime.fromisoformat(row["premium_until"])
                if existing > base:
                    base = existing
            except ValueError:
                pass
        new_until = base + timedelta(days=days)
        conn.execute(
            "UPDATE users SET premium_forever = 0, premium_until = ? WHERE id = ?",
            (new_until.isoformat(), user_id),
        )
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    return user_public(row)


@app.post("/admin/users/{user_id}/premium/revoke")
def admin_revoke_premium(user_id: int, _=Depends(require_admin)):
    conn = get_db()
    conn.execute(
        "UPDATE users SET premium_forever = 0, premium_until = NULL WHERE id = ?", (user_id,)
    )
    conn.commit()
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(404, "Не найден")
    return user_public(row)


@app.post("/admin/users/{user_id}/ban")
def admin_ban(user_id: int, _=Depends(require_admin)):
    conn = get_db()
    conn.execute("UPDATE users SET is_banned = 1 WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/admin/users/{user_id}/unban")
def admin_unban(user_id: int, _=Depends(require_admin)):
    conn = get_db()
    conn.execute("UPDATE users SET is_banned = 0 WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/admin/gifts/catalog")
def admin_gifts_catalog(_=Depends(require_admin)):
    conn = get_db()
    rows = conn.execute("SELECT * FROM gifts_catalog").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/admin/users/{user_id}/gifts")
def admin_user_gifts(user_id: int, _=Depends(require_admin)):
    return _user_gifts(user_id)


@app.post("/admin/users/{user_id}/gifts")
def admin_give_gift(user_id: int, data: GiftGiveIn, _=Depends(require_admin)):
    conn = get_db()
    user_row = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user_row:
        conn.close()
        raise HTTPException(404, "Пользователь не найден")
    gift_row = conn.execute("SELECT id FROM gifts_catalog WHERE id = ?", (data.gift_id,)).fetchone()
    if not gift_row:
        conn.close()
        raise HTTPException(404, "Подарок не найден")
    conn.execute(
        "INSERT INTO user_gifts (user_id, gift_id, given_by, comment, given_at) VALUES (?,?,?,?,?)",
        (user_id, data.gift_id, "admin", data.comment, now_iso()),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/admin/users/{user_id}/gifts/{user_gift_id}")
def admin_take_gift(user_id: int, user_gift_id: int, _=Depends(require_admin)):
    conn = get_db()
    conn.execute(
        "DELETE FROM user_gifts WHERE id = ? AND user_id = ?", (user_gift_id, user_id)
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/admin/chats")
def admin_list_chats(_=Depends(require_admin)):
    conn = get_db()
    rows = conn.execute("SELECT * FROM chats ORDER BY id DESC").fetchall()
    result = []
    for c in rows:
        item = dict(c)
        members = conn.execute(
            """SELECT users.display_name FROM chat_members
               JOIN users ON users.id = chat_members.user_id WHERE chat_members.chat_id = ?""",
            (c["id"],),
        ).fetchall()
        item["member_names"] = [m["display_name"] for m in members]
        result.append(item)
    conn.close()
    return result


@app.get("/admin/chats/{chat_id}/messages")
def admin_chat_messages(chat_id: int, limit: int = 200, _=Depends(require_admin)):
    conn = get_db()
    rows = conn.execute(
        """SELECT messages.*, users.display_name as sender_name FROM messages
           JOIN users ON users.id = messages.sender_id
           WHERE messages.chat_id = ? ORDER BY messages.id DESC LIMIT ?""",
        (chat_id, limit),
    ).fetchall()
    conn.close()
    result = [dict(r) for r in rows]
    result.reverse()
    return result


# ---------------------------------------------------------------------------
# Статика (веб-клиент)
# ---------------------------------------------------------------------------

app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
