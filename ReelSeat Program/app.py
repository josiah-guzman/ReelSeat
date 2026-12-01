import os
import re
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for
from werkzeug.security import generate_password_hash

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "reelseat-dev-secret")

# Fallback sample data until Josiah populates the `listings` table in Supabase
SAMPLE_LISTINGS = [
    {
        "id": 1,
        "title": "The Grand Budapest Hotel",
        "venue": "Riverview Cinema",
        "screen": "Screen 2",
        "category": "Movies",
        "format": "Standard",
        "genre": "Comedy / Drama",
        "runtime": "99 min",
        "rt_score": "92%",
        "imdb_rating": "8.1/10",
        "zip_code": "10001",
        "distance_miles": 6,
    },
    {
        "id": 2,
        "title": "Hamlet",
        "venue": "Grand Theatre",
        "screen": "Main Stage",
        "category": "Live Theater Plays",
        "format": "Standard",
        "genre": "Tragedy",
        "runtime": "180 min",
        "rt_score": "95%",
        "imdb_rating": "8.6/10",
        "zip_code": "10001",
        "distance_miles": 12,
    },
    {
        "id": 3,
        "title": "Past Lives",
        "venue": "Parkside Cinema",
        "screen": "Screen 1",
        "category": "Movies",
        "format": "IMAX",
        "genre": "Romance / Drama",
        "runtime": "106 min",
        "rt_score": "95%",
        "imdb_rating": "7.8/10",
        "zip_code": "10001",
        "distance_miles": 8,
    },
    {
        "id": 4,
        "title": "Dune: Part Two",
        "venue": "AMC Empire 25",
        "screen": "IMAX Hall",
        "category": "Movies",
        "format": "IMAX",
        "genre": "Sci-Fi / Adventure",
        "runtime": "166 min",
        "rt_score": "92%",
        "imdb_rating": "8.5/10",
        "zip_code": "10001",
        "distance_miles": 5,
    },
    {
        "id": 5,
        "title": "Stand-Up Live Night",
        "venue": "Comedy Cellar West",
        "screen": "Stage A",
        "category": "Comedies",
        "format": "Standard",
        "genre": "Stand-Up Comedy",
        "runtime": "90 min",
        "rt_score": "89%",
        "imdb_rating": "8.2/10",
        "zip_code": "10001",
        "distance_miles": 15,
    },
    {
        "id": 6,
        "title": "Twisters",
        "venue": "Regal Motion Park",
        "screen": "4DX Theater 4",
        "category": "Movies",
        "format": "4DX",
        "genre": "Action / Thriller",
        "runtime": "122 min",
        "rt_score": "75%",
        "imdb_rating": "6.6/10",
        "zip_code": "10001",
        "distance_miles": 22,
    },
]


def get_db_connection():
    return psycopg2.connect(os.getenv("DATABASE_URL"))


def init_users_table():
    """Creates the users table in Supabase if Josiah hasn't created it yet."""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id SERIAL PRIMARY KEY,
            username VARCHAR(50) NOT NULL,
            email VARCHAR(120) UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.commit()
    cur.close()
    conn.close()


def fetch_listings():
    """Reads listings from Supabase if the table exists; otherwise uses sample data."""
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM listings ORDER BY id;")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows if rows else SAMPLE_LISTINGS
    except Exception:
        return SAMPLE_LISTINGS


# ---------------- HOMEPAGE ----------------

@app.route("/")
def home():
    listings = fetch_listings()
    sections = [
        {
            "title": "Local Showings",
            "movies": listings[:4],
        },
        {
            "title": "New / Upcoming Movies",
            "movies": listings[1:5] if len(listings) >= 5 else listings[:4],
        },
        {
            "title": "Recommended Movies",
            "movies": listings[2:6] if len(listings) >= 6 else listings[:4],
        },
    ]
    return render_template("home.html", sections=sections)


# ---------------- USE CASE 1: SEARCH, FILTER & RESULTS ----------------

@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    matches = []
    searched = False

    if q:
        searched = True
        listings = fetch_listings()
        q_lower = q.lower()
        matches = [
            item for item in listings
            if q_lower in item["title"].lower()
            or q_lower in item["venue"].lower()
            or q_lower in item["category"].lower()
        ]

    return render_template("search.html", q=q, matches=matches, searched=searched)


@app.route("/filter")
def filter_menu():
    selected_categories = request.args.getlist("category")
    selected_formats = request.args.getlist("format")
    zip_code = request.args.get("zip_code", "10001")
    distance = int(request.args.get("distance", 25))

    return render_template(
        "filter.html",
        selected_categories=selected_categories,
        selected_formats=selected_formats,
        zip_code=zip_code,
        distance=distance,
    )


@app.route("/results")
def results():
    q = request.args.get("q", "").strip()
    categories = request.args.getlist("category")
    formats = request.args.getlist("format")
    zip_code = request.args.get("zip_code", "").strip()
    distance = int(request.args.get("distance", 50))

    filtered = fetch_listings()

    if q:
        q_lower = q.lower()
        filtered = [
            item for item in filtered
            if q_lower in item["title"].lower()
            or q_lower in item["venue"].lower()
            or q_lower in item["category"].lower()
        ]
    if categories:
        filtered = [item for item in filtered if item["category"] in categories]
    if formats:
        filtered = [item for item in filtered if item["format"] in formats]
    filtered = [item for item in filtered if item.get("distance_miles", 0) <= distance]

    return render_template(
        "results.html",
        results=filtered,
        q=q,
        categories=categories,
        formats=formats,
        zip_code=zip_code,
        distance=distance,
    )


# ---------------- USE CASE 2: USER ACCOUNT & REGISTRATION ----------------

@app.route("/auth")
def auth():
    return render_template("auth.html")


@app.route("/register", methods=["POST"])
def register():
    username = request.form.get("username", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    # Input validation
    if not username or not email or not password:
        return render_template(
            "auth.html",
            reg_error="Error: Required fields empty.",
            username=username,
            email=email,
        )

    if not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
        return render_template(
            "auth.html",
            reg_error="Error: Please enter a valid email address.",
            username=username,
            email=email,
        )

    if len(password) < 8:
        return render_template(
            "auth.html",
            reg_error="Error: Password does not meet rules (minimum 8 characters).",
            username=username,
            email=email,
        )

    password_hash = generate_password_hash(password)

    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s) RETURNING user_id;",
            (username, email, password_hash),
        )
        new_id = cur.fetchone()[0]
        conn.commit()
        cur.close()
        conn.close()

        return render_template(
            "auth.html",
            reg_success=f"Account created for {username} (ID: {new_id}). You can now log in!",
        )
    except psycopg2.errors.UniqueViolation:
        if conn:
            conn.rollback()
            conn.close()
        return render_template(
            "auth.html",
            email_exists=True,
            username=username,
            email=email,
        )
    except Exception as e:
        if conn:
            conn.rollback()
            conn.close()
        return render_template(
            "auth.html",
            reg_error=f"Database error: {e}",
            username=username,
            email=email,
        )


# ---------------- LOGIN ----------------

@app.route("/login", methods=["POST"])
def login():
    # TODO (Use Case 3): Verify email/password using check_password_hash() and set session
    return render_template(
        "auth.html",
        login_info="Login authentication is assigned to Use Case 3 (ready to connect).",
    )


@app.route("/profile")
def profile():
    user = {
        "name": "Alex Morgan",
        "username": "alexmorgan",
        "profile_image": None,
        "bio": "Movie lover, weekend critic, and collector of unforgettable scenes.",
    }
    stats = {
        "movies": "248",
        "reviews": "36",
        "followers": "1.2K",
        "following": "184",
    }
    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        favorites=[],
        activity=[],
        is_current_user=True,
    )


@app.route("/profile/edit")
def edit_profile():
    return redirect(url_for("profile"))


@app.route("/movies/<movie_id>")
def movie_detail(movie_id):
    return redirect(url_for("home"))


if __name__ == "__main__":
    init_users_table()
    app.run(debug=True)