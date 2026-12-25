import sqlite3
import os
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", "."))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB = DATA_DIR / "tickets.sqlite3"

def conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c

def init_db():
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS settings(
          guild_id INTEGER PRIMARY KEY, log_channel INTEGER, panel_channel INTEGER,
          panel_title TEXT DEFAULT 'مركز الدعم', panel_description TEXT DEFAULT 'اختر نوع التذكرة من القائمة أدناه.',
          panel_color INTEGER DEFAULT 3092790, panel_image TEXT, show_image INTEGER DEFAULT 0,
          idle_minutes INTEGER DEFAULT 60, rating_enabled INTEGER DEFAULT 1,
          owner_call_enabled INTEGER DEFAULT 1, admin_call_enabled INTEGER DEFAULT 1,
          senior_role_id INTEGER DEFAULT 1572127892496973855,
          staff_role_id INTEGER DEFAULT 1569283993671573524
        );
        CREATE TABLE IF NOT EXISTS ticket_types(
          id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL,
          name TEXT NOT NULL, description TEXT DEFAULT '', emoji TEXT DEFAULT '🎫',
          category_id INTEGER, staff_role_id INTEGER, points INTEGER DEFAULT 1,
          enabled INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS tickets(
          channel_id INTEGER PRIMARY KEY, guild_id INTEGER NOT NULL, opener_id INTEGER NOT NULL,
          type_id INTEGER NOT NULL, claimant_id INTEGER, status TEXT DEFAULT 'open',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP, closed_by INTEGER
        );
        CREATE TABLE IF NOT EXISTS transcript(
          id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER, message_id INTEGER,
          author_id INTEGER, author_name TEXT, content TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          deleted INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS points(
          guild_id INTEGER, user_id INTEGER, points INTEGER DEFAULT 0,
          PRIMARY KEY(guild_id,user_id)
        );
        CREATE TABLE IF NOT EXISTS ticket_events(
          id INTEGER PRIMARY KEY AUTOINCREMENT, channel_id INTEGER NOT NULL,
          event_type TEXT NOT NULL, actor_id INTEGER, details TEXT DEFAULT '',
          created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS ticket_ratings(
          channel_id INTEGER PRIMARY KEY, score INTEGER NOT NULL,
          user_id INTEGER NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """)
        # Safe migrations for databases created by earlier bot versions.
        cols={r[1] for r in c.execute("PRAGMA table_info(settings)").fetchall()}
        for name, decl in {
            "senior_role_id":"INTEGER DEFAULT 1572127892496973855",
            "staff_role_id":"INTEGER DEFAULT 1569283993671573524"
        }.items():
            if name not in cols:
                c.execute(f"ALTER TABLE settings ADD COLUMN {name} {decl}")
        c.commit()

def add_event(channel_id,event_type,actor_id=None,details=""):
    with conn() as c:
        c.execute("INSERT INTO ticket_events(channel_id,event_type,actor_id,details) VALUES(?,?,?,?)",
                  (channel_id,event_type,actor_id,details)); c.commit()

def get_events(channel_id):
    with conn() as c:
        return c.execute("SELECT * FROM ticket_events WHERE channel_id=? ORDER BY id",(channel_id,)).fetchall()

def save_rating(channel_id,user_id,score):
    with conn() as c:
        c.execute("INSERT OR REPLACE INTO ticket_ratings(channel_id,user_id,score) VALUES(?,?,?)",
                  (channel_id,user_id,score)); c.commit()

def get_rating(channel_id):
    with conn() as c:
        return c.execute("SELECT * FROM ticket_ratings WHERE channel_id=?",(channel_id,)).fetchone()

def get_setting(guild_id, key, default=None):
    with conn() as c:
        row=c.execute("SELECT * FROM settings WHERE guild_id=?", (guild_id,)).fetchone()
        return row[key] if row and key in row.keys() else default

def set_settings(guild_id, **kwargs):
    allowed={"log_channel","panel_channel","panel_title","panel_description","panel_color","panel_image",
             "show_image","idle_minutes","rating_enabled","owner_call_enabled","admin_call_enabled",
             "senior_role_id","staff_role_id"}
    data={k:v for k,v in kwargs.items() if k in allowed}
    with conn() as c:
        c.execute("INSERT OR IGNORE INTO settings(guild_id) VALUES(?)",(guild_id,))
        if data:
            sql=", ".join(f"{k}=?" for k in data)
            c.execute(f"UPDATE settings SET {sql} WHERE guild_id=?",(*data.values(),guild_id))
        c.commit()

def add_type(guild_id,name,description,emoji,category_id,staff_role_id,points=1):
    with conn() as c:
        cur=c.execute("""INSERT INTO ticket_types(guild_id,name,description,emoji,category_id,staff_role_id,points)
                         VALUES(?,?,?,?,?,?,?)""",
                      (guild_id,name,description,emoji,category_id,staff_role_id,points))
        c.commit(); return cur.lastrowid

def list_types(guild_id, enabled_only=False):
    with conn() as c:
        q="SELECT * FROM ticket_types WHERE guild_id=?"
        if enabled_only: q+=" AND enabled=1"
        return c.execute(q+" ORDER BY id",(guild_id,)).fetchall()

def get_type(type_id):
    with conn() as c:
        return c.execute("SELECT * FROM ticket_types WHERE id=?",(type_id,)).fetchone()

def update_type(type_id, **kwargs):
    allowed={"name","description","emoji","category_id","staff_role_id","points","enabled"}
    d={k:v for k,v in kwargs.items() if k in allowed}
    if not d:return
    with conn() as c:
        c.execute("UPDATE ticket_types SET "+", ".join(f"{k}=?" for k in d)+" WHERE id=?",(*d.values(),type_id))
        c.commit()

def create_ticket(channel_id,guild_id,opener_id,type_id):
    with conn() as c:
        c.execute("INSERT INTO tickets(channel_id,guild_id,opener_id,type_id) VALUES(?,?,?,?)",
                  (channel_id,guild_id,opener_id,type_id)); c.commit()

def get_ticket(channel_id):
    with conn() as c:
        return c.execute("SELECT * FROM tickets WHERE channel_id=?",(channel_id,)).fetchone()

def set_ticket(channel_id, **kwargs):
    allowed={"claimant_id","status","closed_by"}
    d={k:v for k,v in kwargs.items() if k in allowed}
    if d:
        with conn() as c:
            c.execute("UPDATE tickets SET "+", ".join(f"{k}=?" for k in d)+" WHERE channel_id=?",(*d.values(),channel_id))
            c.commit()

def open_tickets(guild_id):
    with conn() as c:
        return c.execute("SELECT * FROM tickets WHERE guild_id=? AND status='open'",(guild_id,)).fetchall()

def log_message(channel_id,message,deleted=False):
    content=message.content or ""
    if message.attachments:
        content += " " + " ".join(a.url for a in message.attachments)
    with conn() as c:
        c.execute("""INSERT OR REPLACE INTO transcript(channel_id,message_id,author_id,author_name,content,deleted)
                     VALUES(?,?,?,?,?,?)""",
                  (channel_id,message.id,message.author.id,str(message.author),content,int(deleted)))
        c.execute("UPDATE tickets SET created_at=created_at WHERE channel_id=?",(channel_id,))
        c.commit()

def transcript_rows(channel_id):
    with conn() as c:
        return c.execute("SELECT * FROM transcript WHERE channel_id=? ORDER BY id",(channel_id,)).fetchall()

def award_points(guild_id,user_id,amount):
    with conn() as c:
        c.execute("""INSERT INTO points(guild_id,user_id,points) VALUES(?,?,?)
                     ON CONFLICT(guild_id,user_id) DO UPDATE SET points=points+excluded.points""",
                  (guild_id,user_id,amount)); c.commit()
        return c.execute("SELECT points FROM points WHERE guild_id=? AND user_id=?",
                         (guild_id,user_id)).fetchone()["points"]
