import os
import re
import sqlite3
import logging
from datetime import datetime, timezone
from urllib.parse import urlparse

import requests
from flask import Flask, request, abort

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("liveboost")

BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]
PUBLIC_URL = os.environ["PUBLIC_URL"].rstrip("/")
ADMIN_IDS = {int(x.strip()) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
GROUP_ID = os.getenv("GROUP_ID", "").strip()  # Optional: numeric group ID, e.g. -100123...
DB_PATH = os.getenv("DB_PATH", "/tmp/liveboost.db")
API = f"https://api.telegram.org/bot{BOT_TOKEN}"

app = Flask(__name__)

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        username TEXT,
        url TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TEXT NOT NULL
    )""")
    return con

def tg(method, payload=None):
    r = requests.post(f"{API}/{method}", json=payload or {}, timeout=20)
    r.raise_for_status()
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram API error"))
    return data["result"]

def send(chat_id, text, markup=None):
    p = {"chat_id": chat_id, "text": text, "disable_web_page_preview": False}
    if markup:
        p["reply_markup"] = markup
    return tg("sendMessage", p)

def is_admin(user_id):
    return user_id in ADMIN_IDS

def valid_youtube_url(url):
    try:
        p = urlparse(url)
        host = (p.hostname or "").lower()
        return p.scheme == "https" and (host == "youtube.com" or host.endswith(".youtube.com") or host == "youtu.be" or host.endswith(".youtu.be"))
    except Exception:
        return False

def help_text():
    return (
        "👋 Welcome to LiveBoost Community!\n\n"
        "Commands:\n"
        "/submit <YouTube Live link> — submit your public livestream for community promotion\n"
        "/rules — read community rules\n"
        "/help — show commands\n\n"
        "Approved streams are shared with real community members. Members choose whether to watch "
        "and comment honestly. No forced viewing, view bots, fake accounts, or copied/spam comments."
    )

def handle_message(m):
    chat = m.get("chat", {})
    chat_id = chat.get("id")
    user = m.get("from", {})
    user_id = user.get("id")
    text = (m.get("text") or "").strip()
    if not text or not user_id:
        return

    if text.startswith("/start") or text.startswith("/help"):
        send(chat_id, help_text())
        return
    if text.startswith("/rules"):
        send(chat_id,
             "📌 Community rules:\n"
             "1. Share only your own or authorized public YouTube livestream.\n"
             "2. No artificial views, watch-time exchange, bots, or multiple accounts.\n"
             "3. Watch only if genuinely interested; leave honest, relevant comments.\n"
             "4. No spam, misleading titles, or repeated submissions.\n"
             "5. Respect YouTube policies and other members.")
        return
    if text.startswith("/submit"):
        parts = text.split(maxsplit=1)
        if len(parts) != 2 or not valid_youtube_url(parts[1]):
            send(chat_id, "Usage: /submit https://www.youtube.com/live/VIDEO_ID\nPlease send a valid HTTPS YouTube link.")
            return
        username = user.get("username") or user.get("first_name") or "Telegram member"
        con = db()
        cur = con.execute(
            "INSERT INTO submissions(user_id, username, url, status, created_at) VALUES(?,?,?,?,?)",
            (user_id, username, parts[1], "pending", datetime.now(timezone.utc).isoformat())
        )
        sid = cur.lastrowid
        con.commit()
        con.close()
        send(chat_id, f"✅ Submission received. ID: #{sid}\nStatus: pending admin review.")
        if ADMIN_IDS:
            for aid in ADMIN_IDS:
                try:
                    send(aid, f"🆕 New LiveBoost submission #{sid}\nFrom: @{username}\n{parts[1]}\nApprove: /approve {sid}\nReject: /reject {sid}")
                except Exception:
                    log.exception("Could not notify admin")
        return
    if text.startswith("/queue"):
        if not is_admin(user_id):
            send(chat_id, "⛔ Admin only.")
            return
        con = db()
        rows = con.execute("SELECT * FROM submissions WHERE status='pending' ORDER BY id DESC LIMIT 20").fetchall()
        con.close()
        if not rows:
            send(chat_id, "Queue is empty.")
        else:
            send(chat_id, "\n\n".join(f"#{r['id']} @{r['username']}\n{r['url']}\n/approve {r['id']} | /reject {r['id']}" for r in rows))
        return
    if text.startswith("/approve") or text.startswith("/reject"):
        if not is_admin(user_id):
            send(chat_id, "⛔ Admin only.")
            return
        parts = text.split()
        if len(parts) != 2 or not parts[1].isdigit():
            send(chat_id, "Usage: /approve ID or /reject ID")
            return
        sid = int(parts[1])
        status = "approved" if parts[0] == "/approve" else "rejected"
        con = db()
        row = con.execute("SELECT * FROM submissions WHERE id=?", (sid,)).fetchone()
        if not row:
            con.close()
            send(chat_id, "Submission not found.")
            return
        con.execute("UPDATE submissions SET status=? WHERE id=?", (status, sid))
        con.commit()
        con.close()
        if status == "approved":
            target = int(GROUP_ID) if GROUP_ID else chat_id
            msg = (
                f"📣 COMMUNITY LIVE PICK — #{sid}\n\n"
                f"🎥 {row['url']}\n\n"
                "If this topic interests you, join the stream and participate naturally. "
                "Please watch only if you want to, and leave your own honest, relevant comment. "
                "No view-for-view or comment-copying."
            )
            send(target, msg)
            send(chat_id, f"✅ Submission #{sid} approved and shared.")
        else:
            send(chat_id, f"Submission #{sid} rejected.")
        return
    if text.startswith("/promote"):
        if not is_admin(user_id):
            send(chat_id, "⛔ Admin only.")
            return
        parts = text.split()
        if len(parts) != 2 or not parts[1].isdigit():
            send(chat_id, "Usage: /promote ID")
            return
        con = db()
        row = con.execute("SELECT * FROM submissions WHERE id=? AND status='approved'", (int(parts[1]),)).fetchone()
        con.close()
        if not row:
            send(chat_id, "Approved submission not found.")
            return
        target = int(GROUP_ID) if GROUP_ID else chat_id
        send(target, f"🔔 Live reminder #{row['id']}\n{row['url']}\nJoin if genuinely interested.")
        send(chat_id, "Reminder posted.")
        return
    if text.startswith("/"):
        send(chat_id, "Unknown command. Use /help.")

@app.get("/")
def health():
    return {"status": "ok", "service": "LiveBoost Community"}

@app.post("/telegram/" + "hook")
def webhook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != WEBHOOK_SECRET:
        abort(403)
    update = request.get_json(silent=True) or {}
    try:
        if "message" in update:
            handle_message(update["message"])
    except Exception:
        log.exception("Update processing failed")
    return {"ok": True}

@app.get("/setup-webhook")
def setup_webhook():
    # Protect this endpoint by requiring the secret as query parameter.
    if request.args.get("key") != WEBHOOK_SECRET:
        abort(403)
    result = tg("setWebhook", {
        "url": f"{PUBLIC_URL}/telegram/hook",
        "secret_token": WEBHOOK_SECRET,
        "allowed_updates": ["message"]
    })
    return {"webhook": result}

if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
