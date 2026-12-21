import aiosqlite


class Database:
    def __init__(self, path):
        self.path = path

    async def init(self):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT DEFAULT '',
                    joined_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS referrals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    inviter_id INTEGER NOT NULL,
                    invited_id INTEGER UNIQUE NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER,
                    message_id INTEGER,
                    status TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS scheduled (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER,
                    run_at TEXT NOT NULL,
                    body TEXT NOT NULL,
                    status TEXT DEFAULT 'pending'
                )
            """)
            await db.commit()

    async def add_user(self, user_id, username):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO users(user_id, username) VALUES (?, ?)",
                (user_id, username)
            )
            await db.commit()

    async def add_referral(self, inviter_id, invited_id):
        if inviter_id == invited_id:
            return
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO referrals(inviter_id, invited_id) VALUES (?, ?)",
                (inviter_id, invited_id)
            )
            await db.commit()

    async def log_post(self, admin_id, message_id, status):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "INSERT INTO posts(admin_id, message_id, status) VALUES (?, ?, ?)",
                (admin_id, message_id, status)
            )
            await db.commit()

    async def add_scheduled(self, admin_id, run_at, body):
        async with aiosqlite.connect(self.path) as db:
            cur = await db.execute(
                "INSERT INTO scheduled(admin_id, run_at, body) VALUES (?, ?, ?)",
                (admin_id, run_at, body)
            )
            await db.commit()
            return cur.lastrowid

    async def list_scheduled(self):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT id, run_at, body FROM scheduled WHERE status='pending' ORDER BY run_at"
            )
            return await cur.fetchall()

    async def get_due_scheduled(self, now_iso):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT id, body FROM scheduled WHERE status='pending' AND run_at <= ?",
                (now_iso,)
            )
            return await cur.fetchall()

    async def mark_scheduled(self, post_id, status):
        async with aiosqlite.connect(self.path) as db:
            await db.execute(
                "UPDATE scheduled SET status=? WHERE id=?", (status, post_id)
            )
            await db.commit()

    async def get_stats(self):
        async with aiosqlite.connect(self.path) as db:
            users = (await (await db.execute("SELECT COUNT(*) FROM users")).fetchone())[0]
            referrals = (await (await db.execute("SELECT COUNT(*) FROM referrals")).fetchone())[0]
            posts = (await (await db.execute(
                "SELECT COUNT(*) FROM posts WHERE status='published'"
            )).fetchone())[0]
            return users, referrals, posts
