from flask import Flask, render_template, request, session, redirect
import random
import sqlite3
from datetime import date

app = Flask(__name__)
app.secret_key = "guessgame"

DATABASE = "database.db"


# =========================================================
# DATABASE CONNECTION
# =========================================================

def get_db():
    conn = sqlite3.connect(DATABASE, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


# =========================================================
# DATABASE INITIALIZATION
# =========================================================

def init_db():

    conn = get_db()
    cur = conn.cursor()

    # -----------------------------
    # Scores
    # -----------------------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS scores(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            attempts INTEGER
        )
    """)

    # -----------------------------
    # Users
    # -----------------------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            coins INTEGER DEFAULT 0,
            xp INTEGER DEFAULT 0,
            level INTEGER DEFAULT 1,
            wins INTEGER DEFAULT 0,
            highest_streak INTEGER DEFAULT 0,
            last_reward TEXT
        )
    """)

    # -----------------------------
    # Achievements
    # -----------------------------
    cur.execute("""
        CREATE TABLE IF NOT EXISTS achievements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            achievement TEXT
        )
    """)

    # =====================================================
    # DATABASE MIGRATION
    # =====================================================

    cur.execute("PRAGMA table_info(users)")

    existing_columns = {
        row["name"]
        for row in cur.fetchall()
    }

    required_columns = {
        "coins": "INTEGER DEFAULT 0",
        "xp": "INTEGER DEFAULT 0",
        "level": "INTEGER DEFAULT 1",
        "wins": "INTEGER DEFAULT 0",
        "highest_streak": "INTEGER DEFAULT 0",
        "last_reward": "TEXT"
    }

    for column, definition in required_columns.items():

        if column not in existing_columns:

            try:
                cur.execute(
                    f"ALTER TABLE users ADD COLUMN {column} {definition}"
                )
            except sqlite3.OperationalError:
                pass

    conn.commit()
    conn.close()


init_db()


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def get_coins():

    username = session.get("username")

    if not username:
        return 0

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT coins
        FROM users
        WHERE username=?
    """, (username,))

    row = cur.fetchone()

    conn.close()

    if row:
        return row["coins"]

    return 0


def get_best_score():

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT MIN(attempts)
        FROM scores
    """)

    row = cur.fetchone()

    conn.close()

    if row and row[0] is not None:
        return row[0]

    return 0


def get_difficulty_settings(difficulty):

    if difficulty == "easy":
        return 50, 5

    elif difficulty == "medium":
        return 100, 10

    else:
        return 500, 15


def save_achievement(username, achievement):

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT id
        FROM achievements
        WHERE username=? AND achievement=?
    """, (
        username,
        achievement
    ))

    existing = cur.fetchone()

    if not existing:

        cur.execute("""
            INSERT INTO achievements(
                username,
                achievement
            )
            VALUES (?, ?)
        """, (
            username,
            achievement
        ))

        conn.commit()

    conn.close()


def get_player_stats(username):

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            coins,
            xp,
            level,
            wins,
            highest_streak
        FROM users
        WHERE username=?
    """, (username,))

    row = cur.fetchone()

    conn.close()

    return row


# =========================================================
# HOME
# =========================================================

@app.route("/")
def home():

    return render_template(
        "home.html",
        coins=get_coins(),
        best_score=get_best_score(),
        best_streak=session.get("streak", 0)
    )


# =========================================================
# START GAME
# =========================================================

@app.route("/start", methods=["POST"])
def start():

    username = request.form.get(
        "username",
        ""
    ).strip()

    difficulty = request.form.get(
        "difficulty",
        "medium"
    ).lower()

    if not username:
        return redirect("/")

    # New player
    if session.get("username") != username:
        session["streak"] = 0

    session["username"] = username
    session["difficulty"] = difficulty

    max_num, max_attempts = get_difficulty_settings(
        difficulty
    )

    # Create user if not exists
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        INSERT OR IGNORE INTO users(
            username,
            coins,
            xp,
            level,
            wins,
            highest_streak,
            last_reward
        )
        VALUES (
            ?,
            0,
            0,
            1,
            0,
            0,
            ''
        )
    """, (username,))

    conn.commit()
    conn.close()

    # Clear old game
    session.pop("secret_number", None)
    session.pop("attempts", None)

    session.pop("game_over", None)
    session.pop("game_message", None)
    session.pop("game_badge", None)
    session.pop("game_on_fire", None)

    session.pop("shop_hint", None)
    session.pop("reveal_range", None)

    session.pop("timer_bonus", None)
    session.pop("timer_remaining", None)

    # New game
    session["max_num"] = max_num
    session["max_attempts"] = max_attempts
    session["base_max_attempts"] = max_attempts

    session["secret_number"] = random.randint(
        1,
        max_num
    )

    session["attempts"] = 0

    # Game timer
    session["timer_remaining"] = 60

    return redirect("/game")


# =========================================================
# GAME
# =========================================================

@app.route("/game", methods=["GET", "POST"])
def game():

    username = session.get("username")

    if not username:
        return redirect("/")

    difficulty = session.get(
        "difficulty",
        "medium"
    )

    max_num, base_attempts = get_difficulty_settings(
        difficulty
    )

    # -----------------------------------------------------
    # INITIALIZE GAME
    # -----------------------------------------------------

    if "secret_number" not in session:

        session["max_num"] = max_num
        session["base_max_attempts"] = base_attempts
        session["max_attempts"] = base_attempts

        session["secret_number"] = random.randint(
            1,
            max_num
        )

        session["attempts"] = 0

        session["timer_remaining"] = 60

        session["game_over"] = False

    # Safety
    session.setdefault(
        "attempts",
        0
    )

    session.setdefault(
        "max_attempts",
        base_attempts
    )

    session.setdefault(
        "timer_remaining",
        60
    )

    message = session.get(
        "game_message",
        ""
    )

    badge = session.get(
        "game_badge"
    )

    game_over = session.get(
        "game_over",
        False
    )

    on_fire = session.get(
        "game_on_fire",
        False
    )

    hint = None
    range_hint = None

    # -----------------------------------------------------
    # SHOP HINT
    # -----------------------------------------------------

    if session.pop(
        "shop_hint",
        False
    ):

        secret = session["secret_number"]

        if secret % 2 == 0:

            hint = "💡 Hint: Number is EVEN"

        else:

            hint = "💡 Hint: Number is ODD"

    # -----------------------------------------------------
    # REVEAL RANGE
    # -----------------------------------------------------

    if session.pop(
        "reveal_range",
        False
    ):

        secret = session["secret_number"]

        low = max(
            1,
            secret - 20
        )

        high = min(
            session["max_num"],
            secret + 20
        )

        range_hint = (
            f"🔍 Number is between "
            f"{low} and {high}"
        )

    # -----------------------------------------------------
    # NORMAL HINT MESSAGE
    # -----------------------------------------------------

    normal_hint = session.pop(
        "hint_message",
        None
    )

    if normal_hint:
        hint = normal_hint

    # -----------------------------------------------------
    # TIME OVER
    # -----------------------------------------------------

    if session.pop(
        "time_over",
        False
    ):

        if not game_over:

            message = (
                f"⏰ Time Over! "
                f"The number was "
                f"{session['secret_number']}"
            )

            game_over = True

            session["streak"] = 0

            session["game_over"] = True
            session["game_message"] = message
            session["game_badge"] = None
            session["game_on_fire"] = False

    # -----------------------------------------------------
    # POST GUESS
    # -----------------------------------------------------

    if request.method == "POST" and not game_over:

        guess_value = request.form.get(
            "guess"
        )

        try:

            guess = int(guess_value)

        except (
            TypeError,
            ValueError
        ):

            message = (
                "⚠️ Please enter a valid number."
            )

        else:

            # ---------------------------------------------
            # RANGE VALIDATION
            # ---------------------------------------------

            if (
                guess < 1
                or guess > session["max_num"]
            ):

                message = (
                    f"⚠️ Enter a number between "
                    f"1 and {session['max_num']}."
                )

            else:

                session["attempts"] += 1

                secret = session["secret_number"]

                # -----------------------------------------
                # TOO LOW
                # -----------------------------------------

                if guess < secret:

                    message = "📉 Too Low!"

                # -----------------------------------------
                # TOO HIGH
                # -----------------------------------------

                elif guess > secret:

                    message = "📈 Too High!"

                # -----------------------------------------
                # WIN
                # -----------------------------------------

                else:

                    message = (
                        f"🎉 You Won in "
                        f"{session['attempts']} "
                        f"Attempts!"
                    )

                    game_over = True

                    # ---------------------------------
                    # STREAK
                    # ---------------------------------

                    session["streak"] = (
                        session.get(
                            "streak",
                            0
                        ) + 1
                    )

                    # ---------------------------------
                    # COIN REWARD
                    # ---------------------------------

                    if difficulty == "easy":
                        reward = 10

                    elif difficulty == "medium":
                        reward = 20

                    else:
                        reward = 50

                    # ---------------------------------
                    # DATABASE
                    # ---------------------------------

                    conn = get_db()
                    cur = conn.cursor()

                    # User update
                    cur.execute("""
                        UPDATE users
                        SET
                            wins = wins + 1,
                            xp = xp + 50,
                            coins = coins + ?
                        WHERE username=?
                    """, (
                        reward,
                        username
                    ))

                    # Get XP + best streak
                    cur.execute("""
                        SELECT
                            xp,
                            highest_streak
                        FROM users
                        WHERE username=?
                    """, (
                        username,
                    ))

                    user_data = cur.fetchone()

                    if user_data:

                        xp = user_data["xp"]

                        highest_streak = (
                            user_data["highest_streak"]
                            or 0
                        )

                        # -----------------------------
                        # LEVEL
                        # -----------------------------

                        level = (
                            xp // 100
                        ) + 1

                        cur.execute("""
                            UPDATE users
                            SET level=?
                            WHERE username=?
                        """, (
                            level,
                            username
                        ))

                        # -----------------------------
                        # HIGHEST STREAK
                        # -----------------------------

                        if (
                            session["streak"]
                            > highest_streak
                        ):

                            cur.execute("""
                                UPDATE users
                                SET highest_streak=?
                                WHERE username=?
                            """, (
                                session["streak"],
                                username
                            ))

                    # ---------------------------------
                    # SCORE SAVE
                    # ---------------------------------

                    cur.execute("""
                        INSERT INTO scores(
                            username,
                            attempts
                        )
                        VALUES (?, ?)
                    """, (
                        username,
                        session["attempts"]
                    ))

                    conn.commit()
                    conn.close()

                    # ---------------------------------
                    # DIFFICULTY BADGE
                    # ---------------------------------

                    if difficulty == "easy":

                        if session["attempts"] <= 2:

                            badge = "🟢 Easy Master"
                            on_fire = True

                        else:

                            badge = "🎯 Easy Winner"
                            on_fire = False

                    elif difficulty == "medium":

                        if session["attempts"] <= 4:

                            badge = "🔵 Medium Pro"
                            on_fire = True

                        else:

                            badge = "⭐ Medium Winner"
                            on_fire = False

                    else:

                        if session["attempts"] <= 6:

                            badge = "🔴 Hard Master"
                            on_fire = True

                        else:

                            badge = "🔥 Hard Survivor"
                            on_fire = False

                    # ---------------------------------
                    # SAVE MAIN ACHIEVEMENT
                    # ---------------------------------

                    save_achievement(
                        username,
                        badge
                    )

                    # ---------------------------------
                    # TOTAL WINS
                    # ---------------------------------

                    conn = get_db()
                    cur = conn.cursor()

                    cur.execute("""
                        SELECT wins
                        FROM users
                        WHERE username=?
                    """, (
                        username,
                    ))

                    row = cur.fetchone()

                    total_wins = (
                        row["wins"]
                        if row
                        else 0
                    )

                    conn.close()

                    # ---------------------------------
                    # EXTRA ACHIEVEMENTS
                    # ---------------------------------

                    if total_wins == 1:

                        save_achievement(
                            username,
                            "🎯 First Victory"
                        )

                    if total_wins >= 10:

                        save_achievement(
                            username,
                            "🔥 10 Wins"
                        )

                    if total_wins >= 25:

                        save_achievement(
                            username,
                            "👑 25 Wins"
                        )

                    if session["streak"] >= 5:

                        save_achievement(
                            username,
                            "🔥 5 Win Streak"
                        )

                    # ---------------------------------
                    # SAVE RESULT STATE
                    # ---------------------------------

                    session["game_over"] = True
                    session["game_message"] = message
                    session["game_badge"] = badge
                    session["game_on_fire"] = on_fire

                    # Stop timer
                    session["timer_remaining"] = 0

                # -----------------------------------------
                # ATTEMPTS EXHAUSTED
                # -----------------------------------------

                if (
                    session["attempts"]
                    >= session["max_attempts"]
                    and not game_over
                ):

                    if session.pop(
                        "extra_life",
                        False
                    ):

                        # Give exactly one more attempt
                        session["max_attempts"] += 1

                        message = (
                            "❤️ Extra Life Activated! "
                            "One More Chance!"
                        )

                    else:

                        message = (
                            f"💀 Game Over! "
                            f"The number was {secret}."
                        )

                        game_over = True

                        session["streak"] = 0

                        session["game_over"] = True
                        session["game_message"] = message
                        session["game_badge"] = None
                        session["game_on_fire"] = False

    # -----------------------------------------------------
    # REMAINING
    # -----------------------------------------------------

    remaining = max(
        0,
        session["max_attempts"]
        - session["attempts"]
    )

    # -----------------------------------------------------
    # TIMER
    # -----------------------------------------------------

    timer_initial = session.get(
        "timer_remaining",
        60
    )

    # -----------------------------------------------------
    # RENDER
    # -----------------------------------------------------

    return render_template(
        "game.html",

        message=message,

        attempts=session["attempts"],

        remaining=remaining,

        game_over=game_over,

        max_num=session["max_num"],

        max_attempts=session["max_attempts"],

        best_score=get_best_score(),

        badge=badge,

        streak=session.get(
            "streak",
            0
        ),

        coins=get_coins(),

        on_fire=on_fire,

        hint=hint,

        range_hint=range_hint,

        timer_initial=timer_initial
    )


# =========================================================
# RESTART
# =========================================================

@app.route("/restart")
def restart():

    difficulty = session.get(
        "difficulty",
        "medium"
    )

    max_num, max_attempts = (
        get_difficulty_settings(
            difficulty
        )
    )

    # Clear old game
    session.pop(
        "game_over",
        None
    )

    session.pop(
        "game_message",
        None
    )

    session.pop(
        "game_badge",
        None
    )

    session.pop(
        "game_on_fire",
        None
    )

    session.pop(
        "shop_hint",
        None
    )

    session.pop(
        "reveal_range",
        None
    )

    session.pop(
        "extra_life",
        None
    )

    session.pop(
        "hint_message",
        None
    )

    session.pop(
        "time_over",
        None
    )

    # New game
    session["max_num"] = max_num
    session["base_max_attempts"] = max_attempts
    session["max_attempts"] = max_attempts

    session["secret_number"] = random.randint(
        1,
        max_num
    )

    session["attempts"] = 0

    session["timer_remaining"] = 60

    return redirect("/game")


# =========================================================
# TIME OVER
# =========================================================

@app.route("/time_over")
def time_over():

    if "secret_number" not in session:

        return redirect("/game")

    session["time_over"] = True

    return redirect("/game")


# =========================================================
# STATISTICS
# =========================================================

@app.route("/stats")
def stats():

    conn = get_db()
    cur = conn.cursor()

    # Total games
    cur.execute("""
        SELECT COUNT(*)
        FROM scores
    """)

    total_games = cur.fetchone()[0]

    # Best score
    cur.execute("""
        SELECT MIN(attempts)
        FROM scores
    """)

    best_score = cur.fetchone()[0]

    # Total players
    cur.execute("""
        SELECT COUNT(DISTINCT username)
        FROM scores
    """)

    total_players = cur.fetchone()[0]

    # Total wins
    cur.execute("""
        SELECT COALESCE(SUM(wins), 0)
        FROM users
    """)

    total_wins = cur.fetchone()[0]

    # Highest streak
    cur.execute("""
        SELECT COALESCE(MAX(highest_streak), 0)
        FROM users
    """)

    highest_streak = cur.fetchone()[0]

    conn.close()

    # Back page
    back_page = request.args.get(
        "next",
        "/"
    )

    if back_page not in ["/", "/game"]:
        back_page = "/"

    return render_template(
        "stats.html",

        total_games=total_games,

        best_score=(
            best_score
            if best_score is not None
            else 0
        ),

        total_players=total_players,

        total_wins=total_wins,

        highest_streak=highest_streak,

        back_page=back_page
    )


# =========================================================
# DAILY REWARD
# =========================================================

@app.route("/daily_reward")
def daily_reward():

    username = session.get(
        "username"
    )

    if not username:

        return redirect("/")

    today = str(
        date.today()
    )

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT
            coins,
            last_reward
        FROM users
        WHERE username=?
    """, (
        username,
    ))

    user = cur.fetchone()

    if not user:

        conn.close()

        return redirect("/")

    coins = user["coins"]
    last_reward = user["last_reward"]

    if last_reward != today:

        reward = 25

        cur.execute("""
            UPDATE users
            SET
                coins = coins + ?,
                last_reward = ?
            WHERE username=?
        """, (
            reward,
            today,
            username
        ))

        conn.commit()

        coins += reward

        message = (
            f"🎉 Daily Reward Claimed! "
            f"+{reward} 🪙"
        )

        claimed = True

    else:

        reward = 0

        message = (
            "⏰ You already claimed "
            "today's reward!"
        )

        claimed = False

    conn.close()

    return render_template(
        "daily_reward.html",

        message=message,

        coins=coins,

        reward=reward,

        claimed=claimed
    )


# =========================================================
# BUY HINT
# =========================================================

@app.route("/buy_hint")
def buy_hint():

    username = session.get(
        "username"
    )

    if not username:
        return redirect("/")

    if "secret_number" not in session:
        return redirect("/game")

    if session.get("game_over"):
        return redirect("/game")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT coins
        FROM users
        WHERE username=?
    """, (
        username,
    ))

    row = cur.fetchone()

    if row and row["coins"] >= 10:

        cur.execute("""
            UPDATE users
            SET coins = coins - 10
            WHERE username=?
        """, (
            username,
        ))

        conn.commit()

        session["shop_hint"] = True

    else:

        session["hint_message"] = (
            "❌ Not enough coins! "
            "You need 10 coins."
        )

    conn.close()

    return redirect("/game")


# =========================================================
# BUY EXTRA TIME
# =========================================================

@app.route("/buy_time")
def buy_time():

    username = session.get(
        "username"
    )

    if not username:
        return redirect("/")

    if "secret_number" not in session:
        return redirect("/game")

    if session.get("game_over"):
        return redirect("/game")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT coins
        FROM users
        WHERE username=?
    """, (
        username,
    ))

    row = cur.fetchone()

    if row and row["coins"] >= 15:

        cur.execute("""
            UPDATE users
            SET coins = coins - 15
            WHERE username=?
        """, (
            username,
        ))

        conn.commit()

        # Add ten seconds to current timer
        session["timer_bonus"] = (
            session.get(
                "timer_bonus",
                0
            ) + 10
        )

    else:

        session["hint_message"] = (
            "❌ Not enough coins! "
            "You need 15 coins."
        )

    conn.close()

    return redirect("/game")


# =========================================================
# BUY EXTRA LIFE
# =========================================================

@app.route("/buy_life")
def buy_life():

    username = session.get(
        "username"
    )

    if not username:
        return redirect("/")

    if "secret_number" not in session:
        return redirect("/game")

    if session.get("game_over"):
        return redirect("/game")

    # Don't buy multiple lives in same game
    if session.get("extra_life"):

        session["hint_message"] = (
            "❤️ Extra Life is already active."
        )

        return redirect("/game")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT coins
        FROM users
        WHERE username=?
    """, (
        username,
    ))

    row = cur.fetchone()

    if row and row["coins"] >= 25:

        cur.execute("""
            UPDATE users
            SET coins = coins - 25
            WHERE username=?
        """, (
            username,
        ))

        conn.commit()

        session["extra_life"] = True

        # Increase attempt immediately
        session["max_attempts"] = (
            session.get(
                "max_attempts",
                0
            ) + 1
        )

    else:

        session["hint_message"] = (
            "❌ Not enough coins! "
            "You need 25 coins."
        )

    conn.close()

    return redirect("/game")


# =========================================================
# BUY REVEAL RANGE
# =========================================================

@app.route("/buy_range")
def buy_range():

    username = session.get(
        "username"
    )

    if not username:
        return redirect("/")

    if "secret_number" not in session:
        return redirect("/game")

    if session.get("game_over"):
        return redirect("/game")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT coins
        FROM users
        WHERE username=?
    """, (
        username,
    ))

    row = cur.fetchone()

    if row and row["coins"] >= 30:

        cur.execute("""
            UPDATE users
            SET coins = coins - 30
            WHERE username=?
        """, (
            username,
        ))

        conn.commit()

        session["reveal_range"] = True

    else:

        session["hint_message"] = (
            "❌ Not enough coins! "
            "You need 30 coins."
        )

    conn.close()

    return redirect("/game")


# =========================================================
# SHOP
# =========================================================

@app.route("/shop")
def shop():

    username = session.get(
        "username"
    )

    if not username:
        return redirect("/")

    return render_template(
        "shop.html",
        coins=get_coins()
    )


# =========================================================
# OPTIONAL THEME PURCHASE
# =========================================================

@app.route("/buy/<item>")
def buy(item):

    username = session.get(
        "username"
    )

    if not username:
        return redirect("/")

    prices = {
        "forest": 50,
        "ocean": 50,
        "dark": 100
    }

    cost = prices.get(item)

    if cost is None:
        return redirect("/shop")

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT coins
        FROM users
        WHERE username=?
    """, (
        username,
    ))

    row = cur.fetchone()

    if row and row["coins"] >= cost:

        cur.execute("""
            UPDATE users
            SET coins = coins - ?
            WHERE username=?
        """, (
            cost,
            username
        ))

        conn.commit()

    conn.close()

    return redirect("/shop")


# =========================================================
# LEADERBOARD
# =========================================================

@app.route("/leaderboard")
def leaderboard():

    conn = get_db()
    cur = conn.cursor()

    # Top 10 players
    cur.execute("""
        SELECT
            username,
            wins,
            level,
            coins,
            highest_streak,
            xp
        FROM users
        WHERE wins > 0
        ORDER BY
            wins DESC,
            xp DESC,
            coins DESC
        LIMIT 10
    """)

    players = cur.fetchall()

    # Richest player
    cur.execute("""
        SELECT
            username,
            coins
        FROM users
        ORDER BY coins DESC
        LIMIT 1
    """)

    richest = cur.fetchone()

    # Most wins
    cur.execute("""
        SELECT
            username,
            wins
        FROM users
        ORDER BY wins DESC
        LIMIT 1
    """)

    top_player = cur.fetchone()

    # Highest streak
    cur.execute("""
        SELECT
            username,
            highest_streak
        FROM users
        ORDER BY highest_streak DESC
        LIMIT 1
    """)

    streak_player = cur.fetchone()

    conn.close()

    # Back page
    back_page = request.args.get(
        "next",
        "/"
    )
    if back_page not in ["/", "/game"]:
        back_page = "/"
    return render_template(
        "leaderboard.html",
        players=players,
        richest=richest,
        top_player=top_player,
        streak_player=streak_player,
        back_page=back_page
    )
if __name__ == "__main__":

    app.run(
        debug=True
    )