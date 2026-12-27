
import os
import sqlite3
import threading
from datetime import datetime, timezone

from flask import Flask, request, jsonify
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, ContextTypes
)

BOT_TOKEN = os.environ["BOT_TOKEN"]
INGEST_KEY = os.environ["INGEST_KEY"]
DB = "aviator_history.db"

app = Flask(__name__)

def setup_db():
    with sqlite3.connect(DB) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS rounds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                multiplier REAL NOT NULL,
                recorded_at TEXT NOT NULL
            )
        """)

def save_round(multiplier):
    with sqlite3.connect(DB) as con:
        con.execute(
            "INSERT INTO rounds (multiplier, recorded_at) VALUES (?, ?)",
            (float(multiplier), datetime.now(timezone.utc).isoformat())
        )

@app.post("/round")
def receive_round():
    if request.headers.get("X-API-Key") != INGEST_KEY:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}
    try:
        multiplier = float(data["multiplier"])
        if not 1 <= multiplier <= 100000:
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Invalid multiplier"}), 400

    save_round(multiplier)
    return jsonify({"saved": True})

@app.get("/health")
def health():
    return jsonify({"status": "online"})

def get_rounds(limit=20):
    with sqlite3.connect(DB) as con:
        return con.execute(
            "SELECT multiplier, recorded_at FROM rounds "
            "ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Aviator History Bot is online!\n"
        "/history - Last 20 rounds\n"
        "/last100 - Last 100 rounds\n"
        "/stats - Multiplier statistics"
    )

async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = get_rounds(20)
    if not rows:
        await update.message.reply_text("Abhi koi actual round data saved nahi hai.")
        return

    msg = "\n".join(
        f"{i}. {r[0]:.2f}x"
        for i, r in enumerate(rows, 1)
    )
    await update.message.reply_text(msg)

async def last100(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = get_rounds(100)
    if not rows:
        await update.message.reply_text("No rounds collected yet.")
        return

    msg = "\n".join(f"{i}. {r[0]:.2f}x" for i, r in enumerate(rows, 1))
    await update.message.reply_text(msg)

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with sqlite3.connect(DB) as con:
        total, avg, high = con.execute(
            "SELECT COUNT(*), AVG(multiplier), MAX(multiplier) FROM rounds"
        ).fetchone()

    if not total:
        await update.message.reply_text("No actual data collected yet.")
        return

    await update.message.reply_text(
        f"Total rounds: {total}\n"
        f"Average: {avg:.2f}x\n"
        f"Highest: {high:.2f}x"
    )

def run_api():
    app.run(host="0.0.0.0", port=8080, use_reloader=False)

def main():
    setup_db()
    threading.Thread(target=run_api, daemon=True).start()

    bot = Application.builder().token(BOT_TOKEN).build()
    bot.add_handler(CommandHandler("start", start))
    bot.add_handler(CommandHandler("history", history))
    bot.add_handler(CommandHandler("last100", last100))
    bot.add_handler(CommandHandler("stats", stats))
    bot.run_polling()

if __name__ == "__main__":
    main()
