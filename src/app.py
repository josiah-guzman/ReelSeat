import os
import re
from datetime import datetime
from functools import wraps
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "reelseat-dev-secret")

# Fallback sample data used to seed the `listings` table and used if the DB is unreachable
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

# ---------------- DATABASE HELPERS ----------------

def get_db_connection():
    return psycopg2.connect(os.getenv("DATABASE_URL"))


def init_users_table():
    """Creates the users table (and the is_admin column) if they don't exist yet."""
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
    cur.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE;"
    )
    conn.commit()
    cur.close()
    conn.close()


def init_mylist_table():
    """Creates the mylist table in PostgreSQL/Supabase if it doesn't exist yet."""
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS mylist (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                title VARCHAR(200) NOT NULL,
                item_type VARCHAR(50) NOT NULL DEFAULT 'Movie',
                added_date VARCHAR(40) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        pass


def init_listings_table():
    """Creates the listings table and seeds it from SAMPLE_LISTINGS if it's empty."""
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS listings (
                id SERIAL PRIMARY KEY,
                title VARCHAR(200) NOT NULL,
                venue VARCHAR(200) NOT NULL,
                screen VARCHAR(100),
                category VARCHAR(50) NOT NULL,
                format VARCHAR(50) NOT NULL DEFAULT 'Standard',
                genre VARCHAR(100),
                runtime VARCHAR(20),
                rt_score VARCHAR(10),
                imdb_rating VARCHAR(10),
                zip_code VARCHAR(10),
                distance_miles INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        cur.execute("SELECT COUNT(*) FROM listings;")
        if cur.fetchone()[0] == 0:
            for item in SAMPLE_LISTINGS:
                cur.execute(
                    """
                    INSERT INTO listings
                        (title, venue, screen, category, format, genre,
                         runtime, rt_score, imdb_rating, zip_code, distance_miles)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                    """,
                    (
                        item["title"], item["venue"], item["screen"],
                        item["category"], item["format"], item["genre"],
                        item["runtime"], item["rt_score"], item["imdb_rating"],
                        item["zip_code"], item["distance_miles"],
                    ),
                )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Could not initialize listings table: {e}")
        if conn:
            conn.rollback()
            conn.close()


def fetch_listings():
    """Reads listings from the database; falls back to sample data if unavailable."""
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM listings ORDER BY id;")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows if rows else SAMPLE_LISTINGS
    except Exception as e:
        print(f"fetch_listings failed, using sample data: {e}")
        return SAMPLE_LISTINGS


def fetch_mylist_items(user_id):
    """Fetches the saved MyList items belonging to this user (empty list if none)."""
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT id, user_id, title, item_type, added_date FROM mylist WHERE user_id = %s ORDER BY id DESC;",
            (user_id,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows
    except Exception as e:
        print(f"fetch_mylist_items failed: {e}")
        return []

def init_showtimes_and_seats_table():
    """Creates showtimes_and_seats and seeds sample showtimes for existing listings if empty."""
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS showtimes_and_seats (
                id SERIAL PRIMARY KEY,
                listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
                showtime TIMESTAMP NOT NULL,
                available_seats INTEGER NOT NULL DEFAULT 50,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)

        cur.execute("SELECT COUNT(*) FROM showtimes_and_seats;")
        if cur.fetchone()[0] == 0:
            cur.execute("SELECT id FROM listings ORDER BY id;")
            listing_ids = [row[0] for row in cur.fetchall()]

            # Seed 3 showtimes (today at 4:00 PM, 7:15 PM, and tomorrow at 6:30 PM) per movie
            base_day = datetime.now().replace(minute=0, second=0, microsecond=0)
            sample_slots = [
                (base_day.replace(hour=16, minute=0), 42),
                (base_day.replace(hour=19, minute=15), 28),
                ((base_day + timedelta(days=1)).replace(hour=18, minute=30), 50),
            ]

            for listing_id in listing_ids:
                for slot_time, seats in sample_slots:
                    cur.execute(
                        """
                        INSERT INTO showtimes_and_seats (listing_id, showtime, available_seats)
                        VALUES (%s, %s, %s);
                        """,
                        (listing_id, slot_time, seats),
                    )

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Could not initialize showtimes_and_seats table: {e}")
        if conn:
            conn.rollback()
            conn.close()

def fetch_listing_by_id(listing_id):
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT * FROM listings WHERE id = %s;", (listing_id,))
        movie = cur.fetchone()
        cur.close()
        conn.close()
        return movie
    except Exception as e:
        print(f"fetch_listing_by_id failed: {e}")
        return next((item for item in SAMPLE_LISTINGS if item["id"] == listing_id), None)


def fetch_showtimes_and_seats(listing_id):
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT * FROM showtimes_and_seats WHERE listing_id = %s ORDER BY showtime;",
            (listing_id,),
        )
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return rows
    except Exception as e:
        print(f"fetch_showtimes_and_seats failed: {e}")
        return []
def infer_item_type(title, category=""):
    cat_lower = (category or "").lower()
    title_lower = (title or "").lower()
    if "play" in cat_lower or "theater" in cat_lower or "hamlet" in title_lower:
        return "Play"
    return "Movie"


# ---------------- ADMIN GUARD ----------------

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("admin_login"))
        if not session.get("is_admin"):
            return "Forbidden", 403
        return view(*args, **kwargs)
    return wrapped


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


# ---------------- USE CASE 3: LOGIN & LOGOUT ----------------

@app.route("/login", methods=["POST"])
def login():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        return render_template(
            "auth.html",
            login_error="Error: Please enter both email and password.",
            login_email=email,
        )

    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT user_id, username, email, password_hash, is_admin FROM users WHERE email = %s;",
            (email,),
        )
        user = cur.fetchone()
        cur.close()
        conn.close()

        if not user or not check_password_hash(user["password_hash"], password):
            return render_template(
                "auth.html",
                login_error="Error: Invalid email or password.",
                login_email=email,
            )

        session["user_id"] = user["user_id"]
        session["username"] = user["username"]
        session["is_admin"] = bool(user["is_admin"])
        return redirect(url_for("home"))
    except Exception as e:
        if conn:
            conn.rollback()
            conn.close()
        return render_template(
            "auth.html",
            login_error=f"Database error: {e}",
            login_email=email,
        )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# ---------------- MYLIST ----------------

@app.route("/mylist")
def mylist():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("auth"))

    active_tab = request.args.get("tab", "all").strip().lower()
    message = request.args.get("msg", "").strip()

    all_items = fetch_mylist_items(user_id)
    total_count = len(all_items)

    filtered_items = all_items
    if active_tab == "movies":
        filtered_items = [item for item in filtered_items if item.get("item_type") == "Movie"]
    elif active_tab == "plays":
        filtered_items = [item for item in filtered_items if item.get("item_type") == "Play"]
    else:
        active_tab = "all"

    return render_template(
        "mylist.html",
        items=filtered_items,
        total_count=total_count,
        active_tab=active_tab,
        message=message,
    )


@app.route("/mylist/add", methods=["POST"])
def add_to_mylist():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("auth"))

    title = request.form.get("title", "").strip()
    category = request.form.get("category", "").strip()
    item_type = request.form.get("item_type") or infer_item_type(title, category)
    added_date = datetime.now().strftime("%b %d, %Y")

    if not title:
        return redirect(url_for("mylist", msg="Please enter a movie or play title to add."))

    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO mylist (user_id, title, item_type, added_date) VALUES (%s, %s, %s, %s);",
            (user_id, title, item_type, added_date),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"add_to_mylist failed: {e}")
        return redirect(url_for("mylist", msg="Could not add that item. Please try again."))

    return redirect(url_for("mylist", msg=f"Added '{title}' to MyList."))


@app.route("/mylist/remove/<int:item_id>", methods=["POST"])
def remove_from_mylist(item_id):
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("auth"))

    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            "DELETE FROM mylist WHERE id = %s AND user_id = %s;",
            (item_id, user_id),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"remove_from_mylist failed: {e}")
        return redirect(url_for("mylist", msg="Could not remove that item. Please try again."))

    return redirect(url_for("mylist", msg="Removed item from MyList."))


# ---------------- ADMIN LOGIN ----------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("is_admin"):
        return redirect(url_for("admin_listings"))

    if request.method == "GET":
        return render_template("admin_login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        return render_template(
            "admin_login.html",
            error="Please enter both email and password.",
            email=email,
        )

    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT user_id, username, password_hash, is_admin FROM users WHERE email = %s;",
            (email,),
        )
        user = cur.fetchone()
        cur.close()
        conn.close()
    except Exception as e:
        if conn:
            conn.rollback()
            conn.close()
        return render_template("admin_login.html", error=f"Database error: {e}", email=email)

    # Same message for wrong password and non-admin so the page doesn't reveal which accounts are admins
    if (
        not user
        or not check_password_hash(user["password_hash"], password)
        or not user["is_admin"]
    ):
        return render_template(
            "admin_login.html",
            error="Invalid admin credentials.",
            email=email,
        )

    session["user_id"] = user["user_id"]
    session["username"] = user["username"]
    session["is_admin"] = True
    return redirect(url_for("admin_listings"))


# ---------------- ADMIN: MANAGE LISTINGS ----------------

@app.route("/admin/listings")
@admin_required
def admin_listings():
    return render_template(
        "admin_listings.html",
        listings=fetch_listings(),
        message=request.args.get("msg", ""),
    )


@app.route("/admin/listings/add", methods=["POST"])
@admin_required
def admin_add_listing():
    f = request.form
    title = f.get("title", "").strip()
    venue = f.get("venue", "").strip()
    category = f.get("category", "").strip()

    if not title or not venue or not category:
        return redirect(url_for("admin_listings", msg="Title, venue, and category are required."))

    try:
        distance = int(f.get("distance_miles", 0) or 0)
    except ValueError:
        return redirect(url_for("admin_listings", msg="Distance must be a whole number."))

    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO listings
                (title, venue, screen, category, format, genre,
                 runtime, rt_score, imdb_rating, zip_code, distance_miles)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
            """,
            (
                title, venue, f.get("screen", "").strip(), category,
                f.get("format", "Standard").strip(), f.get("genre", "").strip(),
                f.get("runtime", "").strip(), f.get("rt_score", "").strip(),
                f.get("imdb_rating", "").strip(), f.get("zip_code", "").strip(),
                distance,
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
        msg = f"Added '{title}'."
    except Exception as e:
        if conn:
            conn.rollback()
            conn.close()
        msg = f"Database error: {e}"

    return redirect(url_for("admin_listings", msg=msg))


@app.route("/admin/listings/delete/<int:listing_id>", methods=["POST"])
@admin_required
def admin_delete_listing(listing_id):
    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM listings WHERE id = %s;", (listing_id,))
        conn.commit()
        cur.close()
        conn.close()
        msg = "Listing deleted."
    except Exception as e:
        if conn:
            conn.rollback()
            conn.close()
        msg = f"Database error: {e}"
    return redirect(url_for("admin_listings", msg=msg))


# ---------------- PROFILE & MISC ----------------

@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("auth"))

    row = None
    try:
        conn = get_db_connection()
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            "SELECT username, email, created_at FROM users WHERE user_id = %s;",
            (user_id,),
        )
        row = cur.fetchone()
        cur.close()
        conn.close()
    except Exception as e:
        print(f"profile lookup failed: {e}")

    if not row:
        session.clear()
        return redirect(url_for("auth"))

    items = fetch_mylist_items(user_id)

    user = {
        "name": row["username"],
        "username": row["username"],
        "email": row["email"],
        "profile_image": None,
        "bio": "",
        "joined": row["created_at"].strftime("%b %Y") if row["created_at"] else "",
    }
    # Only MyList is tracked so far; the rest have no tables yet
    stats = {
        "movies": str(len(items)),
        "reviews": "0",
        "followers": "0",
        "following": "0",
    }
    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        favorites=items,
        activity=items[:5],
        is_current_user=True,
    )


@app.route("/profile/edit")
def edit_profile():
    return redirect(url_for("profile"))

@app.route("/movies/<int:movie_id>/showtimes/<int:showtime_id>/book", methods=["POST"])
def book_showtime(movie_id, showtime_id):
    try:
        num_tickets = int(request.form.get("num_tickets", "1"))
    except ValueError:
        return redirect(url_for("movie_detail", movie_id=movie_id, msg="Enter a valid number of tickets."))

    if num_tickets < 1:
        return redirect(url_for("movie_detail", movie_id=movie_id, msg="You must reserve at least one seat."))

    conn = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE showtimes_and_seats
            SET available_seats = available_seats - %s
            WHERE id = %s AND listing_id = %s AND available_seats >= %s;
            """,
            (num_tickets, showtime_id, movie_id, num_tickets),
        )

        if cur.rowcount == 1:
            conn.commit()
            message = f"Reserved {num_tickets} seat(s)."
        else:
            conn.rollback()
            message = "That showtime is unavailable or does not have enough seats. Please refresh and try again."

        cur.close()
        conn.close()
        conn = None
    except psycopg2.Error as e:
        print(f"book_showtime failed: {e}")
        if conn:
            conn.rollback()
            conn.close()
        message = "Could not reserve seats. Please try again."

    return redirect(url_for("movie_detail", movie_id=movie_id, msg=message))

@app.route("/movies/<int:movie_id>")
def movie_detail(movie_id):
    movie = fetch_listing_by_id(movie_id)
    if not movie:
        return redirect(url_for("home"))

    showtimes = fetch_showtimes_and_seats(movie_id)
    return render_template(
        "movie_detail.html",
        movie=movie,
        showtimes=showtimes,
        message=request.args.get("msg", ""),
    )


if __name__ == "__main__":
    init_users_table()
    init_mylist_table()
    init_listings_table()
    init_showtimes_and_seats_table()
    app.run(debug=True)