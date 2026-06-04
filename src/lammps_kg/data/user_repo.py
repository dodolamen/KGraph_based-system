"""User Repository - SQLite-based user management with admin support."""
import sqlite3, hashlib, secrets, os, base64
from typing import Optional, Dict, Any

from ..config.settings import get_settings


class UserRepository:
    """SQLite-backed user storage with salted password hashing."""

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            db_path = str(get_settings().project_root / "users.db")
        self._db_path = db_path
        self._init_db()

    def _get_conn(self):
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        # 创建用户表和会话表，支持用户模拟历史记录
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    email TEXT DEFAULT '',
                    institution TEXT DEFAULT '',
                    role TEXT DEFAULT 'user',
                    avatar_path TEXT DEFAULT '',
                    created_at TEXT DEFAULT (datetime('now','localtime')),
                    last_login TEXT,
                    login_count INTEGER DEFAULT 0
                )
            """)
            # Migration: add avatar_path on existing DB
            try:
                conn.execute("ALTER TABLE users ADD COLUMN avatar_path TEXT DEFAULT ''")
                conn.commit()
            except sqlite3.OperationalError:
                pass
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    token TEXT UNIQUE NOT NULL,
                    created_at TEXT DEFAULT (datetime('now','localtime')),
                    expires_at TEXT,
                    FOREIGN KEY (username) REFERENCES users(username)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_simulations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    material TEXT,
                    ensemble TEXT,
                    objective TEXT,
                    commands TEXT,
                    created_at TEXT DEFAULT (datetime('now','localtime')),
                    FOREIGN KEY (username) REFERENCES users(username)
                )
            """)
            conn.commit()
    # 密码加密，使用SHA-256和随机盐值，确保安全性
    @staticmethod
    def _hash_password(password: str, salt: str) -> str:
        return hashlib.sha256((password + salt).encode()).hexdigest()

    # ---------- Auth ----------
     # 注册和登录方法，返回统一的结果格式，方便前端处理
    def register(self, username: str, password: str, email: str = "", institution: str = "") -> tuple:
        username = username.strip().lower()
        if len(username) < 3:
            return False, "用户名至少3个字符"
        if len(password) < 6:
            return False, "密码至少6个字符"
        try:
            salt = secrets.token_hex(16)
            pw_hash = self._hash_password(password, salt)
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO users (username, password_hash, salt, email, institution) VALUES (?,?,?,?,?)",
                    (username, pw_hash, salt, email, institution)
                )
                conn.commit()
            return True, "注册成功"
        except sqlite3.IntegrityError:
            return False, "用户名已存在"

    def login(self, username: str, password: str) -> tuple:
        username = username.strip().lower()
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT password_hash, salt FROM users WHERE username = ?",
                (username,)
            ).fetchone()
            if row is None:
                return False, "用户名不存在", None
            expected = self._hash_password(password, row["salt"])
            if not secrets.compare_digest(expected, row["password_hash"]):
                return False, "密码错误", None
            conn.execute(
                "UPDATE users SET last_login = datetime('now','localtime'), login_count = login_count + 1 WHERE username = ?",
                (username,)
            )
            token = secrets.token_hex(32)
            conn.execute(
                "INSERT INTO user_sessions (username, token, expires_at) VALUES (?,?,datetime('now','+7 days'))",
                (username, token)
            )
            conn.commit()
            return True, "登录成功", token

    def validate_token(self, token: str) -> Optional[str]:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT username FROM user_sessions WHERE token = ? AND expires_at > datetime('now','localtime')",
                (token,)
            ).fetchone()
            return row["username"] if row else None

    def logout(self, token: str) -> None:
        with self._get_conn() as conn:
            conn.execute("DELETE FROM user_sessions WHERE token = ?", (token,))
            conn.commit()

    # ---------- Profile ----------

    def get_profile(self, username: str) -> Optional[Dict[str, Any]]:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT username, email, institution, role, avatar_path, created_at, last_login, login_count FROM users WHERE username = ?",
                (username,)
            ).fetchone()
            return dict(row) if row else None

    # ---------- Avatar ----------
    # 头像存储在服务器文件系统中，数据库中保存路径，支持上传和获取Base64编码的头像
    def set_avatar(self, username: str, image_bytes: bytes) -> bool:
        settings = get_settings()
        avatar_dir = settings.project_root / "data" / "avatars"
        avatar_dir.mkdir(parents=True, exist_ok=True)
        avatar_path = avatar_dir / f"{username}.png"
        try:
            avatar_path.write_bytes(image_bytes)
            with self._get_conn() as conn:
                conn.execute(
                    "UPDATE users SET avatar_path = ? WHERE username = ?",
                    (str(avatar_path), username)
                )
                conn.commit()
            return True
        except Exception:
            return False

    def get_avatar_base64(self, username: str) -> str:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT avatar_path FROM users WHERE username = ?",
                (username,)
            ).fetchone()
        if not row or not row["avatar_path"]:
            return ""
        path = row["avatar_path"]
        if not os.path.exists(path):
            return ""
        try:
            ext = os.path.splitext(path)[1].lower()
            mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                        ".gif": "image/gif", ".webp": "image/webp"}
            mime = mime_map.get(ext, "image/png")
            b64 = base64.b64encode(open(path, "rb").read()).decode()
            return f"data:{mime};base64,{b64}"
        except Exception:
            return ""

    def get_simulation_history(self, username: str, limit: int = 20) -> list:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT material, ensemble, objective, commands, created_at FROM user_simulations WHERE username = ? ORDER BY created_at DESC LIMIT ?",
                (username, limit)
            ).fetchall()
            return [dict(r) for r in rows]

    def save_simulation(self, username: str, material: str, ensemble: str, objective: str, commands: str) -> None:
        with self._get_conn() as conn:
            conn.execute(
                "INSERT INTO user_simulations (username, material, ensemble, objective, commands) VALUES (?,?,?,?,?)",
                (username, material, ensemble, objective, commands)
            )
            conn.commit()

    # ---------- Admin ----------
    # 管理员功能：确保admin用户存在，检查管理员权限，列出用户，删除用户等
    def ensure_admin(self, username: str = "admin", password: str = "admin123"):
        with self._get_conn() as conn:
            existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if existing:
                return
            salt = secrets.token_hex(16)
            pw_hash = self._hash_password(password, salt)
            conn.execute(
                "INSERT INTO users (username, password_hash, salt, email, institution, role) VALUES (?,?,?,?,?,?)",
                (username, pw_hash, salt, "admin@lammps-kg.local", "System", "admin")
            )
            conn.commit()

    def is_admin(self, username: str) -> bool:
        with self._get_conn() as conn:
            row = conn.execute("SELECT role FROM users WHERE username = ?", (username,)).fetchone()
            return row is not None and row["role"] == "admin"

    def list_users(self) -> list:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT id, username, email, institution, role, created_at, last_login, login_count FROM users ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_user(self, username: str) -> bool:
        if username == "admin":
            return False
        with self._get_conn() as conn:
            conn.execute("DELETE FROM user_sessions WHERE username = ?", (username,))
            conn.execute("DELETE FROM user_simulations WHERE username = ?", (username,))
            conn.execute("DELETE FROM users WHERE username = ?", (username,))
            conn.commit()
        return True

    def get_user_count(self) -> int:
        with self._get_conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
