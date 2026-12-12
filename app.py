
import os
import time

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, jsonify
)

from database.db import get_db_connection

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from gemini_service import generate_quiz

from quiz_database import (
    save_generated_questions,
    get_generated_questions_by_ids,
    save_ai_quiz_attempts,
    save_mistakes
)


# --------------------------------------------------
# FLASK CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)

app.secret_key = os.getenv(
    "FLASK_SECRET_KEY",
    "learnlens-development-secret-change-this"
)


# --------------------------------------------------
# HOME PAGE
# --------------------------------------------------

@app.route("/")
def home():
    return redirect(url_for("login"))


# --------------------------------------------------
# REGISTRATION
# --------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        confirm_password = request.form["confirm_password"]

        if password != confirm_password:
            flash("Passwords do not match!")
            return redirect(url_for("register"))

        hashed_password = generate_password_hash(password)

        connection = get_db_connection()
        cursor = connection.cursor()

        try:

            cursor.execute(
                """
                INSERT INTO students (name, email, password)
                VALUES (%s, %s, %s)
                """,
                (name, email, hashed_password)
            )

            connection.commit()

            flash("Registration successful! Please login.")

            return redirect(url_for("login"))

        except Exception as error:

            connection.rollback()

            print("Registration error:", error)

            flash("Email already exists or registration failed.")

        finally:

            cursor.close()
            connection.close()

    return render_template("register.html")


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        try:

            cursor.execute(
                "SELECT * FROM students WHERE email = %s",
                (email,)
            )

            student = cursor.fetchone()

            if student and check_password_hash(
                student["password"], password
            ):

                session.clear()

                session["student_id"] = student["student_id"]
                session["student_name"] = student["name"]

                return redirect(url_for("dashboard"))

            flash("Invalid email or password.")

        finally:

            cursor.close()
            connection.close()

    return render_template("login.html")


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
def dashboard():

    if "student_id" not in session:
        return redirect(url_for("login"))

    student_id = session["student_id"]

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        # ------------------------------------------
        # ORIGINAL TOPIC PERFORMANCE
        # ------------------------------------------

        cursor.execute(
            """
            SELECT
                t.topic_id,
                t.topic_name,

                COUNT(qa.question_id) AS questions_answered,

                COALESCE(
                    SUM(qa.is_correct), 0
                ) AS correct_answers,

                CASE
                    WHEN COUNT(qa.question_id) > 0
                    THEN ROUND(
                        SUM(qa.is_correct) * 100.0 /
                        COUNT(qa.question_id), 1
                    )
                    ELSE NULL
                END AS accuracy

            FROM topics t

            LEFT JOIN questions q
                ON t.topic_id = q.topic_id

            LEFT JOIN quiz_attempts qa
                ON q.question_id = qa.question_id
                AND qa.student_id = %s

            GROUP BY t.topic_id, t.topic_name

            ORDER BY t.topic_name
            """,
            (student_id,)
        )

        topic_performance = cursor.fetchall()

        # ------------------------------------------
        # ORIGINAL QUIZ TOTALS
        # ------------------------------------------

        cursor.execute(
            """
            SELECT
                COUNT(*) AS questions_answered,
                COALESCE(SUM(is_correct), 0) AS correct_answers

            FROM quiz_attempts

            WHERE student_id = %s
            """,
            (student_id,)
        )

        original_stats = cursor.fetchone()

        # ------------------------------------------
        # AI QUIZ TOTALS
        # ------------------------------------------

        cursor.execute(
            """
            SELECT
                COUNT(*) AS questions_answered,
                COALESCE(SUM(is_correct), 0) AS correct_answers

            FROM ai_quiz_attempts

            WHERE student_id = %s
            """,
            (student_id,)
        )

        ai_stats = cursor.fetchone()

        # ------------------------------------------
        # COMBINED DAILY PERFORMANCE
        # ------------------------------------------

        cursor.execute(
            """
            SELECT
                attempt_day,

                ROUND(
                    AVG(is_correct) * 100, 1
                ) AS accuracy

            FROM (

                SELECT
                    DATE(attempted_at) AS attempt_day,
                    is_correct

                FROM quiz_attempts

                WHERE student_id = %s

                UNION ALL

                SELECT
                    DATE(attempted_at) AS attempt_day,
                    is_correct

                FROM ai_quiz_attempts

                WHERE student_id = %s

            ) AS combined_attempts

            GROUP BY attempt_day

            ORDER BY attempt_day
            """,
            (student_id, student_id)
        )

        daily_performance = cursor.fetchall()

        # ------------------------------------------
        # RECENT AI QUIZ ACTIVITY
        # ------------------------------------------

        cursor.execute(
            """
            SELECT
                agq.subject,
                DATE(aqa.attempted_at) AS quiz_date,

                COUNT(*) AS questions_answered,

                SUM(aqa.is_correct) AS correct_answers,

                ROUND(
                    AVG(aqa.is_correct) * 100, 1
                ) AS accuracy

            FROM ai_quiz_attempts aqa

            JOIN ai_generated_questions agq
                ON aqa.ai_question_id = agq.id

            WHERE aqa.student_id = %s

            GROUP BY
                agq.subject,
                DATE(aqa.attempted_at)

            ORDER BY quiz_date DESC

            LIMIT 5
            """,
            (student_id,)
        )

        recent_ai_activity = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    # --------------------------------------------------
    # CALCULATE ORIGINAL QUIZ PERFORMANCE
    # --------------------------------------------------

    original_questions_answered = (
        original_stats["questions_answered"]
    )

    original_correct_answers = (
        original_stats["correct_answers"]
    )

    # --------------------------------------------------
    # CALCULATE AI QUIZ PERFORMANCE
    # --------------------------------------------------

    ai_questions_answered = (
        ai_stats["questions_answered"]
    )

    ai_correct_answers = (
        ai_stats["correct_answers"]
    )

    ai_accuracy = (
        round(
            ai_correct_answers * 100 /
            ai_questions_answered,
            1
        )
        if ai_questions_answered else 0
    )

    # --------------------------------------------------
    # COMBINED PERFORMANCE
    # --------------------------------------------------

    questions_answered = (
        original_questions_answered +
        ai_questions_answered
    )

    correct_answers = (
        original_correct_answers +
        ai_correct_answers
    )

    average_score = (
        round(
            correct_answers * 100 /
            questions_answered,
            1
        )
        if questions_answered else 0
    )

    # --------------------------------------------------
    # STRONGEST AND WEAKEST TOPICS
    # Original topic quiz data
    # --------------------------------------------------

    attempted_topics = [
        topic
        for topic in topic_performance
        if topic["questions_answered"] > 0
    ]

    strongest_topic = None
    weakest_topic = None

    if attempted_topics:

        strongest_topic = max(
            attempted_topics,
            key=lambda topic: topic["accuracy"]
        )

        weakest_topic = min(
            attempted_topics,
            key=lambda topic: topic["accuracy"]
        )

    # --------------------------------------------------
    # RECOMMENDED PRACTICE
    # --------------------------------------------------

    recommended_topics = [
        topic
        for topic in attempted_topics
        if topic["accuracy"] < 70
    ]

    if not recommended_topics and weakest_topic:
        recommended_topics = [weakest_topic]

    # --------------------------------------------------
    # GRAPH DATA
    # --------------------------------------------------

    chart_labels = [
        row["attempt_day"].strftime("%d %b")
        for row in daily_performance
    ]

    chart_accuracy = [
        float(row["accuracy"])
        for row in daily_performance
    ]

    # --------------------------------------------------
    # RENDER DASHBOARD
    # --------------------------------------------------

    return render_template(
        "dashboard.html",

        name=session["student_name"],

        questions_answered=questions_answered,
        correct_answers=correct_answers,
        average_score=average_score,

        original_questions_answered=original_questions_answered,
        original_correct_answers=original_correct_answers,

        ai_questions_answered=ai_questions_answered,
        ai_correct_answers=ai_correct_answers,
        ai_accuracy=ai_accuracy,

        topic_performance=topic_performance,

        strongest_topic=strongest_topic,
        weakest_topic=weakest_topic,

        recommended_topics=recommended_topics,

        chart_labels=chart_labels,
        chart_accuracy=chart_accuracy,

        recent_ai_activity=recent_ai_activity
    )


# --------------------------------------------------
# TOPIC SELECTION
# --------------------------------------------------

@app.route("/topics")
def topics():

    if "student_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute(
            """
            SELECT
                t.topic_id,
                t.topic_name,
                COUNT(q.question_id) AS question_count

            FROM topics t

            LEFT JOIN questions q
                ON t.topic_id = q.topic_id

            GROUP BY t.topic_id, t.topic_name

            ORDER BY t.topic_id
            """
        )

        topic_list = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    return render_template(
        "topics.html",
        topics=topic_list
    )


# --------------------------------------------------
# START ORIGINAL QUIZ
# --------------------------------------------------

@app.route("/quiz/<int:topic_id>")
def quiz(topic_id):

    if "student_id" not in session:
        return redirect(url_for("login"))

    difficulty = request.args.get("difficulty", "Easy")

    if difficulty not in ["Easy", "Medium", "Hard"]:
        difficulty = "Easy"

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute(
            "SELECT * FROM topics WHERE topic_id = %s",
            (topic_id,)
        )

        topic = cursor.fetchone()

        if not topic:

            flash("Topic not found.")

            return redirect(url_for("topics"))

        cursor.execute(
            """
            SELECT *
            FROM questions

            WHERE topic_id = %s
            AND difficulty = %s

            ORDER BY RAND()

            LIMIT 5
            """,
            (topic_id, difficulty)
        )

        questions = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    if not questions:

        flash(
            f"No {difficulty} questions available for this topic yet."
        )

        return redirect(url_for("topics"))

    session["quiz_topic_id"] = topic_id
    session["quiz_difficulty"] = difficulty

    session["quiz_question_ids"] = [
        question["question_id"]
        for question in questions
    ]

    session["quiz_start_time"] = time.time()

    return render_template(
        "quiz.html",
        questions=questions,
        topic=topic,
        difficulty=difficulty
    )


# --------------------------------------------------
# BACKWARD-COMPATIBLE START QUIZ
# --------------------------------------------------

@app.route("/start_quiz/<int:topic_id>")
def start_quiz(topic_id):

    return redirect(
        url_for(
            "quiz",
            topic_id=topic_id,
            difficulty="Easy"
        )
    )


# --------------------------------------------------
# SUBMIT ORIGINAL QUIZ
# --------------------------------------------------


# --------------------------------------------------
# SUBMIT ORIGINAL QUIZ + SAVE MISTAKES
# --------------------------------------------------

@app.route("/submit_quiz", methods=["POST"])
def submit_quiz():

    if "student_id" not in session:
        return redirect(url_for("login"))

    topic_id = session.get("quiz_topic_id")
    question_ids = session.get("quiz_question_ids")
    start_time = session.get("quiz_start_time")

    if not topic_id or not question_ids or not start_time:
        flash("Your quiz session has expired. Please start again.")
        return redirect(url_for("topics"))

    elapsed_time = max(0, time.time() - start_time)

    connection = None
    cursor = None

    score = 0
    total = 0
    results = []
    mistakes_to_save = []

    try:

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        placeholders = ",".join(
            ["%s"] * len(question_ids)
        )

        cursor.execute(
            f"""
            SELECT
                q.question_id,
                q.question_text,
                q.option_a,
                q.option_b,
                q.option_c,
                q.option_d,
                q.correct_answer,
                t.topic_name

            FROM questions q

            JOIN topics t
                ON q.topic_id = t.topic_id

            WHERE q.topic_id = %s
            AND q.question_id IN ({placeholders})

            ORDER BY q.question_id
            """,
            (topic_id, *question_ids)
        )

        questions = cursor.fetchall()

        if not questions:
            flash("No questions found. Please try again.")
            return redirect(url_for("topics"))

        total = len(questions)
        per_question_time = elapsed_time / total

        for question in questions:

            question_id = question["question_id"]

            selected = request.form.get(
                str(question_id), ""
            ).upper()

            correct_answer = (
                question["correct_answer"] or ""
            ).upper()

            correct = (
                selected == correct_answer
                and selected in ["A", "B", "C", "D"]
            )

            options = {
                "A": question["option_a"],
                "B": question["option_b"],
                "C": question["option_c"],
                "D": question["option_d"]
            }

            if correct:
                score += 1

            # ------------------------------------------
            # SAVE ORIGINAL QUIZ ATTEMPT
            # ------------------------------------------

            cursor.execute(
                """
                INSERT INTO quiz_attempts
                (
                    student_id,
                    question_id,
                    selected_answer,
                    is_correct,
                    response_time
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    session["student_id"],
                    question_id,
                    selected if selected in ["A", "B", "C", "D"] else None,
                    1 if correct else 0,
                    per_question_time
                )
            )

            # ------------------------------------------
            # COLLECT INCORRECT ANSWERS
            # ------------------------------------------

            if not correct:

                mistakes_to_save.append({

                    "source_type": "regular",

                    "source_question_id": question_id,

                    "subject": None,

                    "topic": question["topic_name"],

                    "difficulty": session.get("quiz_difficulty"),

                    "question_text": question["question_text"],

                    "option_a": question["option_a"],
                    "option_b": question["option_b"],
                    "option_c": question["option_c"],
                    "option_d": question["option_d"],

                    "selected_answer": (
                        selected if selected in options else None
                    ),

                    "selected_answer_text": (
                        options[selected] if selected in options
                        else "Not answered"
                    ),

                    "correct_answer": correct_answer,

                    "correct_answer_text": options.get(
                        correct_answer, "Unavailable"
                    ),

                    "explanation": None
                })

            # ------------------------------------------
            # RESULTS PAGE DATA
            # ------------------------------------------

            results.append({

                "question": question["question_text"],

                "selected": selected or "Not answered",

                "correct_answer": correct_answer,

                "is_correct": correct
            })

        # Save original quiz attempts first.
        connection.commit()

    except Exception as error:

        if connection:
            connection.rollback()

        app.logger.exception(
            "Regular quiz submission failed"
        )

        flash("Could not submit your quiz. Please try again.")

        return redirect(url_for("topics"))

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()

    # ------------------------------------------
    # SAVE MISTAKES TO NOTEBOOK
    # ------------------------------------------

    try:

        save_mistakes(
            session["student_id"],
            mistakes_to_save
        )

    except Exception:

        app.logger.exception(
            "Could not save regular quiz mistakes"
        )

    # ------------------------------------------
    # CLEAR QUIZ SESSION
    # ------------------------------------------

    session.pop("quiz_topic_id", None)
    session.pop("quiz_question_ids", None)
    session.pop("quiz_difficulty", None)
    session.pop("quiz_start_time", None)

    percentage = (
        round((score / total) * 100, 2)
        if total else 0
    )

    return render_template(
        "results.html",
        score=score,
        total=total,
        percentage=percentage,
        results=results
    )

# --------------------------------------------------
# LEARNING RESOURCES
# --------------------------------------------------

@app.route("/resources")
def resources():

    if "student_id" not in session:
        return redirect(url_for("login"))

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:

        cursor.execute(
            """
            SELECT
                lr.resource_id,
                lr.resource_title,
                lr.resource_url,
                lr.resource_type,
                lr.author,
                lr.description,
                lr.difficulty,
                t.topic_name

            FROM learning_resources lr

            JOIN topics t
                ON lr.topic_id = t.topic_id

            ORDER BY t.topic_name, lr.resource_type
            """
        )

        resource_list = cursor.fetchall()

    finally:

        cursor.close()
        connection.close()

    return render_template(
        "resources.html",
        resources=resource_list
    )


# --------------------------------------------------
# AI QUIZ PAGE
# --------------------------------------------------

@app.route("/ai-quiz")
def ai_quiz_page():

    if "student_id" not in session:
        return redirect(url_for("login"))

    return render_template("ai_quiz.html")


# --------------------------------------------------
# GENERATE GEMINI AI QUIZ
# --------------------------------------------------

@app.route("/generate-ai-quiz", methods=["POST"])
def generate_ai_quiz():

    if "student_id" not in session:

        return jsonify({
            "success": False,
            "message": "Please login first."
        }), 401

    data = request.get_json(silent=True) or {}

    subject = data.get("subject")
    topic = data.get("topic")
    difficulty = data.get("difficulty")

    if not all(
        isinstance(value, str) and value.strip()
        for value in (subject, topic, difficulty)
    ):

        return jsonify({
            "success": False,
            "message": "Please provide a subject, topic and difficulty."
        }), 400

    try:

        questions = generate_quiz(
            subject.strip(),
            topic.strip(),
            difficulty.strip()
        )

        question_ids = save_generated_questions(
            subject.strip(),
            difficulty.strip(),
            questions
        )

        if len(question_ids) != len(questions):
            raise RuntimeError("Not all questions were saved.")

        session["ai_quiz_question_ids"] = question_ids
        session["ai_quiz_student_id"] = session["student_id"]
        session["ai_quiz_start_time"] = time.time()

        return jsonify({
            "success": True,
            "message": "AI quiz generated successfully!",

            "questions": [
                {
                    "id": question_id,
                    "topic": question["topic"],
                    "question": question["question"],
                    "options": question["options"]
                }

                for question_id, question in zip(
                    question_ids,
                    questions
                )
            ]
        })

    except ValueError as error:

        return jsonify({
            "success": False,
            "message": str(error)
        }), 400

    except Exception:

        app.logger.exception("AI quiz generation failed")

        return jsonify({
            "success": False,
            "message": "Unable to generate quiz. Please try again."
        }), 500


# --------------------------------------------------
# SUBMIT AI QUIZ
# --------------------------------------------------


# --------------------------------------------------
# SUBMIT AI QUIZ + SAVE MISTAKES
# --------------------------------------------------

@app.route("/submit-ai-quiz", methods=["POST"])
def submit_ai_quiz():

    if "student_id" not in session:

        return jsonify({
            "success": False,
            "message": "Please login first."
        }), 401

    question_ids = session.get("ai_quiz_question_ids")

    quiz_student_id = session.get("ai_quiz_student_id")

    if (
        not question_ids
        or quiz_student_id != session["student_id"]
    ):

        return jsonify({
            "success": False,
            "message": "Your AI quiz session has expired."
        }), 400

    data = request.get_json(silent=True) or {}

    answers = data.get("answers")

    if not isinstance(answers, dict):

        return jsonify({
            "success": False,
            "message": "Invalid answer submission."
        }), 400

    try:

        questions = get_generated_questions_by_ids(question_ids)

        if len(questions) != len(question_ids):
            raise RuntimeError(
                "Some questions could not be retrieved."
            )

        results = []
        attempts_to_save = []
        mistakes_to_save = []

        score = 0

        for question in questions:

            question_id = question["id"]

            selected = answers.get(str(question_id), "")

            if not isinstance(selected, str):
                selected = ""

            selected = selected.upper()

            if selected not in ["A", "B", "C", "D"]:
                selected = ""

            correct_answer = (
                question["correct_answer"] or ""
            ).upper()

            is_correct = (
                selected == correct_answer
                and correct_answer in ["A", "B", "C", "D"]
            )

            if is_correct:
                score += 1

            # ------------------------------------------
            # QUESTION OPTIONS
            # ------------------------------------------

            options = {
                "A": question["option_a"],
                "B": question["option_b"],
                "C": question["option_c"],
                "D": question["option_d"]
            }

            selected_option = (
                f"{selected}. {options[selected]}"
                if selected else "Not answered"
            )

            correct_option = (
                f"{correct_answer}. "
                f"{options[correct_answer]}"
                if correct_answer in options
                else "Unavailable"
            )

            # ------------------------------------------
            # RESULTS PAGE DATA
            # ------------------------------------------

            results.append({

                "question": question["question"],

                "selected_option": selected_option,

                "correct_option": correct_option,

                "is_correct": is_correct,

                "explanation": question["explanation"]
            })

            # ------------------------------------------
            # COLLECT AI QUIZ ATTEMPTS
            # ------------------------------------------

            attempts_to_save.append({

                "question_id": question_id,

                "selected_answer": (
                    selected if selected else None
                ),

                "is_correct": 1 if is_correct else 0
            })

            # ------------------------------------------
            # COLLECT INCORRECT ANSWERS
            # ------------------------------------------

            if not is_correct:

                mistakes_to_save.append({

                    "source_type": "ai",

                    "source_question_id": question_id,

                    "subject": question["subject"],

                    "topic": question["topic"],

                    "difficulty": question["difficulty"],

                    "question_text": question["question"],

                    "option_a": question["option_a"],
                    "option_b": question["option_b"],
                    "option_c": question["option_c"],
                    "option_d": question["option_d"],

                    "selected_answer": (
                        selected if selected else None
                    ),

                    "selected_answer_text": (
                        options[selected] if selected
                        else "Not answered"
                    ),

                    "correct_answer": correct_answer,

                    "correct_answer_text": options.get(
                        correct_answer, "Unavailable"
                    ),

                    "explanation": question["explanation"]
                })

        # ------------------------------------------
        # SAVE AI QUIZ ATTEMPTS
        # ------------------------------------------

        save_ai_quiz_attempts(
            session["student_id"],
            attempts_to_save
        )

        # ------------------------------------------
        # SAVE MISTAKES TO NOTEBOOK
        # ------------------------------------------

        try:

            save_mistakes(
                session["student_id"],
                mistakes_to_save
            )

        except Exception:

            app.logger.exception(
                "Could not save AI quiz mistakes"
            )

        # ------------------------------------------
        # CALCULATE QUIZ SCORE
        # ------------------------------------------

        total = len(questions)

        percentage = (
            round((score / total) * 100, 2)
            if total else 0
        )

        # ------------------------------------------
        # CLEAR AI QUIZ SESSION
        # ------------------------------------------

        session.pop("ai_quiz_question_ids", None)
        session.pop("ai_quiz_student_id", None)
        session.pop("ai_quiz_start_time", None)

        # ------------------------------------------
        # DISPLAY RESULTS
        # ------------------------------------------

        return render_template(
            "ai_results.html",
            score=score,
            total=total,
            percentage=percentage,
            results=results
        )

    except Exception:

        app.logger.exception(
            "AI quiz submission failed"
        )

        return jsonify({
            "success": False,
            "message": "Unable to submit your AI quiz. Please try again."
        }), 500

# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.route("/logout")
def logout():

    session.clear()

    flash("You have logged out successfully.")

    return redirect(url_for("login"))


# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":

    app.run(debug=True)
