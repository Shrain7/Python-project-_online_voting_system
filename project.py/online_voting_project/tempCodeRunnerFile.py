from flask import Flask, render_template, request, redirect, url_for, session, g, flash, jsonify
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "voting.db"

app = Flask(__name__)
app.secret_key = "change_this_secret_for_production"

def get_db():
    db = getattr(g, "_database", None)
    if db is None:
        db = g._database = sqlite3.connect(DB_PATH)
        db.row_factory = sqlite3.Row
    return db

def init_db():
    db = get_db()
    cur = db.cursor()
    # voters table: id (auto), voter_id (unique), name, password
    cur.execute("""
    CREATE TABLE IF NOT EXISTS voters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        voter_id TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        password TEXT NOT NULL,
        has_voted INTEGER DEFAULT 0
    )
    """)
    # candidates table
    cur.execute("""
    CREATE TABLE IF NOT EXISTS candidates (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        votes INTEGER DEFAULT 0
    )
    """)
    # admin table (single row) to store admin password (for demo)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS admin (
        id INTEGER PRIMARY KEY,
        password TEXT NOT NULL
    )
    """)
    db.commit()
    # seed candidates if empty
    cur.execute("SELECT COUNT(*) as c FROM candidates")
    if cur.fetchone()["c"] == 0:
        candidates = [("BJP",), ("CONGRESS",), ("AAP",)]
        cur.executemany("INSERT INTO candidates (name) VALUES (?)", candidates)
        db.commit()
    # seed admin password if empty
    cur.execute("SELECT COUNT(*) as c FROM admin")
    if cur.fetchone()["c"] == 0:
        cur.execute("INSERT INTO admin (password) VALUES (?)", ("admin123",))
        db.commit()

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, "_database", None)
    if db is not None:
        db.close()

@app.before_first_request
def setup():
    init_db()

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        voter_id = request.form.get("voter_id").strip()
        name = request.form.get("name").strip().title()
        password = request.form.get("password").strip()
        db = get_db()
        cur = db.cursor()
        try:
            cur.execute("INSERT INTO voters (voter_id, name, password) VALUES (?, ?, ?)", (voter_id, name, password))
            db.commit()
            flash("✅ Registration successful. Please login to vote.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("⚠️ Voter ID already registered. Use a different Voter ID.", "danger")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        voter_id = request.form.get("voter_id").strip()
        password = request.form.get("password").strip()
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT * FROM voters WHERE voter_id=? AND password=?", (voter_id, password))
        user = cur.fetchone()
        if user:
            session["voter_id"] = user["voter_id"]
            session["name"] = user["name"]
            return redirect(url_for("vote"))
        else:
            flash("❌ Invalid credentials. Register or try again.", "danger")
    return render_template("login.html")

@app.route("/vote", methods=["GET", "POST"])
def vote():
    if "voter_id" not in session:
        flash("Please login to cast your vote.", "warning")
        return redirect(url_for("login"))
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT * FROM voters WHERE voter_id=?", (session["voter_id"],))
    voter = cur.fetchone()
    if voter["has_voted"]:
        flash("⚠️ You have already voted. Thank you.", "info")
        return render_template("already_voted.html", name=voter["name"])
    if request.method == "POST":
        candidate_id = int(request.form.get("candidate"))
        cur.execute("UPDATE candidates SET votes = votes + 1 WHERE id=?", (candidate_id,))
        cur.execute("UPDATE voters SET has_voted=1 WHERE voter_id=?", (session["voter_id"],))
        db.commit()
        flash("🎉 Vote recorded successfully!", "success")
        return redirect(url_for("thankyou"))
    cur.execute("SELECT * FROM candidates")
    candidates = cur.fetchall()
    return render_template("vote.html", candidates=candidates, name=voter["name"])

@app.route("/thankyou")
def thankyou():
    return render_template("thankyou.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out.", "info")
    return redirect(url_for("index"))

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        password = request.form.get("password")
        db = get_db()
        cur = db.cursor()
        cur.execute("SELECT password FROM admin LIMIT 1")
        stored = cur.fetchone()["password"]
        if password == stored:
            cur.execute("SELECT name, votes FROM candidates")
            candidates = cur.fetchall()
            total_votes = sum([row["votes"] for row in candidates])
            return render_template("admin_dashboard.html", candidates=candidates, total_votes=total_votes)
        else:
            flash("❌ Wrong admin password.", "danger")
            return redirect(url_for("index"))
    return render_template("admin_login.html")

@app.route("/api/results")
def api_results():
    db = get_db()
    cur = db.cursor()
    cur.execute("SELECT name, votes FROM candidates")
    rows = cur.fetchall()
    data = [{"name": r["name"], "votes": r["votes"]} for r in rows]
    return jsonify(data)

if __name__ == "__main__":
    app.run(debug=True)
