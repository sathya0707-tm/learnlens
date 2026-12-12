
from database.db import get_db_connection


# --------------------------------------------------
# SAVE GEMINI-GENERATED QUESTIONS
# --------------------------------------------------

def save_generated_questions(subject, difficulty, questions):

    connection = None
    cursor = None
    saved_ids = []

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        query = """
            INSERT INTO ai_generated_questions
            (
                subject,
                topic,
                difficulty,
                question,
                option_a,
                option_b,
                option_c,
                option_d,
                correct_answer,
                explanation
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """

        for q in questions:

            options = q["options"]

            cursor.execute(
                query,
                (
                    subject,
                    q["topic"],
                    difficulty,
                    q["question"],
                    options[0],
                    options[1],
                    options[2],
                    options[3],
                    q["correct_answer"],
                    q["explanation"]
                )
            )

            saved_ids.append(cursor.lastrowid)

        connection.commit()

        print("AI questions saved successfully.")

        return saved_ids

    except Exception as error:

        if connection:
            connection.rollback()

        print("Question saving error:", error)

        raise

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


# --------------------------------------------------
# GET QUESTIONS USING THEIR IDS
# --------------------------------------------------

def get_generated_questions_by_ids(question_ids):

    if not question_ids:
        return []

    connection = None
    cursor = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        placeholders = ",".join(
            ["%s"] * len(question_ids)
        )

        query = f"""
            SELECT
                id,
                subject,
                topic,
                difficulty,
                question,
                option_a,
                option_b,
                option_c,
                option_d,
                correct_answer,
                explanation

            FROM ai_generated_questions

            WHERE id IN ({placeholders})
        """

        cursor.execute(query, tuple(question_ids))

        rows = cursor.fetchall()

        # Preserve the original quiz question order.
        question_map = {
            row["id"]: row
            for row in rows
        }

        return [
            question_map[qid]
            for qid in question_ids
            if qid in question_map
        ]

    except Exception as error:

        print("Question retrieval error:", error)

        raise

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


# --------------------------------------------------
# SAVE AI QUIZ ATTEMPTS
# --------------------------------------------------

def save_ai_quiz_attempts(student_id, results):

    connection = None
    cursor = None

    try:

        connection = get_db_connection()
        cursor = connection.cursor()

        query = """
            INSERT INTO ai_quiz_attempts
            (
                student_id,
                ai_question_id,
                selected_answer,
                is_correct
            )
            VALUES (%s, %s, %s, %s)
        """

        for result in results:

            cursor.execute(
                query,
                (
                    student_id,
                    result["question_id"],
                    result["selected_answer"],
                    result["is_correct"]
                )
            )

        connection.commit()

        return True

    except Exception as error:

        if connection:
            connection.rollback()

        print("AI attempt saving error:", error)

        raise

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()


# --------------------------------------------------
# SAVE INCORRECT ANSWERS TO MISTAKE NOTEBOOK
# --------------------------------------------------

def save_mistakes(student_id, mistakes):

    if not mistakes:
        return True

    connection = None
    cursor = None

    try:
        connection = get_db_connection()
        cursor = connection.cursor()

        query = """
            INSERT INTO mistake_notebook
            (
                student_id,
                source_type,
                source_question_id,
                subject,
                topic,
                difficulty,
                question_text,
                option_a,
                option_b,
                option_c,
                option_d,
                selected_answer,
                selected_answer_text,
                correct_answer,
                correct_answer_text,
                explanation
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s
            )

            ON DUPLICATE KEY UPDATE

                selected_answer = VALUES(selected_answer),
                selected_answer_text = VALUES(selected_answer_text),
                correct_answer = VALUES(correct_answer),
                correct_answer_text = VALUES(correct_answer_text),
                explanation = VALUES(explanation),

                mistake_count = mistake_count + 1,

                review_status = 'Pending'
        """

        for mistake in mistakes:

            cursor.execute(
                query,
                (
                    student_id,
                    mistake["source_type"],
                    mistake["source_question_id"],
                    mistake.get("subject"),
                    mistake.get("topic"),
                    mistake.get("difficulty"),
                    mistake["question_text"],
                    mistake.get("option_a"),
                    mistake.get("option_b"),
                    mistake.get("option_c"),
                    mistake.get("option_d"),
                    mistake.get("selected_answer"),
                    mistake.get("selected_answer_text"),
                    mistake["correct_answer"],
                    mistake.get("correct_answer_text"),
                    mistake.get("explanation")
                )
            )

        connection.commit()

        return True

    except Exception as error:

        if connection:
            connection.rollback()

        print("Mistake saving error:", error)

        raise

    finally:

        if cursor:
            cursor.close()

        if connection:
            connection.close()
