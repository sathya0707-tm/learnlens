
import os
import json
import random
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types


# --------------------------------------------------
# LOAD ENVIRONMENT VARIABLES
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent

# Local .env values are loaded only when the variable
# is not already available in the environment.
# Render environment variables therefore take priority.
load_dotenv(BASE_DIR / ".env", override=False)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

if not GEMINI_API_KEY or not GEMINI_API_KEY.strip():
    raise ValueError(
        "GEMINI_API_KEY is missing. "
        "Check your Render Environment settings or local .env file."
    )

# Initialize Gemini client
client = genai.Client(api_key=GEMINI_API_KEY.strip())


# --------------------------------------------------
# ALLOWED SUBJECTS AND DIFFICULTIES
# --------------------------------------------------

ALLOWED_SUBJECTS = [
    "Algebra",
    "Geometry",
    "Trigonometry",
    "Statistics",
    "Python Basics",
    "Computer Networks",
    "Database Management"
]

ALLOWED_DIFFICULTIES = [
    "Easy",
    "Medium",
    "Hard"
]


# --------------------------------------------------
# JSON RESPONSE SCHEMA
# --------------------------------------------------

QUIZ_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "questions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "topic": {
                        "type": "STRING"
                    },
                    "question": {
                        "type": "STRING"
                    },
                    "options": {
                        "type": "ARRAY",
                        "items": {
                            "type": "STRING"
                        }
                    },
                    "correct_answer": {
                        "type": "STRING",
                        "enum": ["A", "B", "C", "D"]
                    },
                    "explanation": {
                        "type": "STRING"
                    }
                },
                "required": [
                    "topic",
                    "question",
                    "options",
                    "correct_answer",
                    "explanation"
                ]
            }
        }
    },
    "required": ["questions"]
}


# --------------------------------------------------
# GENERATE AI QUIZ
# --------------------------------------------------

def generate_quiz(subject, topic, difficulty):

    # Validate subject
    if subject not in ALLOWED_SUBJECTS:
        raise ValueError("Invalid subject selected.")

    # Validate difficulty
    if difficulty not in ALLOWED_DIFFICULTIES:
        raise ValueError("Invalid difficulty selected.")

    # Validate topic
    if not isinstance(topic, str) or not topic.strip():
        raise ValueError("Please enter a valid topic.")

    topic = topic.strip()

    # Random seed for prompt variation
    variation_seed = random.randint(1000, 999999)

    # Different question styles
    question_styles = [
        "conceptual understanding",
        "real-world application",
        "problem solving",
        "logical reasoning",
        "scenario-based questions",
        "analytical thinking",
        "application-based examples"
    ]

    selected_styles = random.sample(
        question_styles,
        k=5
    )

    # Difficulty instructions
    difficulty_instructions = {
        "Easy": (
            "Create beginner-friendly questions that test "
            "basic concepts and understanding."
        ),

        "Medium": (
            "Create intermediate questions requiring "
            "application of concepts and multiple reasoning steps."
        ),

        "Hard": (
            "Create challenging but fair questions requiring "
            "deeper reasoning, analysis and problem solving."
        )
    }

    # --------------------------------------------------
    # AI PROMPT
    # --------------------------------------------------

    prompt = f"""
You are an expert educational quiz creator for LearnLens,
a student learning platform.

Generate exactly FIVE original multiple-choice questions.

QUIZ DETAILS:

Subject: {subject}
Topic: {topic}
Difficulty: {difficulty}

QUESTION GENERATION RULES:

1. Generate exactly five different questions.
2. Every question must be relevant to the selected topic.
3. Do not repeat the same question in different wording.
4. Avoid generic questions.
5. Use different examples, situations and numbers.
6. Make each question educational and meaningful.
7. Use the following question styles:

{json.dumps(selected_styles, indent=2)}

DIFFICULTY:

{difficulty_instructions[difficulty]}

OPTIONS:

1. Every question must have exactly four options.
2. Options must be labelled through their array positions:
   First option = A
   Second option = B
   Third option = C
   Fourth option = D
3. Only one option must be correct.
4. Incorrect options should be realistic and educationally useful.
5. Avoid obviously silly incorrect options.

ANSWERS AND EXPLANATIONS:

1. Provide the correct answer as A, B, C or D.
2. Provide a clear explanation for every answer.
3. Explain why the correct answer is correct.
4. Keep explanations understandable for students.

VARIATION:

Use this variation identifier: {variation_seed}

Use different numbers, examples, scenarios and question structures
from typical introductory textbook questions.

Return valid JSON matching the required response schema.
Do not include Markdown or additional text.
"""

    try:

        # --------------------------------------------------
        # CALL GEMINI API
        # --------------------------------------------------

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=QUIZ_SCHEMA,
                temperature=0.9
            )
        )

        if not response.text:
            raise RuntimeError(
                "Gemini returned an empty response."
            )

        # --------------------------------------------------
        # PARSE JSON
        # --------------------------------------------------

        result = json.loads(response.text)

        questions = result.get("questions", [])

        if len(questions) != 5:
            raise ValueError(
                "Gemini did not generate exactly five questions."
            )

        # --------------------------------------------------
        # VALIDATE QUESTIONS
        # --------------------------------------------------

        validated_questions = []

        for question in questions:

            question_topic = question.get("topic", "").strip()
            question_text = question.get("question", "").strip()

            options = question.get("options", [])

            correct_answer = question.get(
                "correct_answer", ""
            ).strip().upper()

            explanation = question.get(
                "explanation", ""
            ).strip()

            if not question_topic or not question_text:
                raise ValueError(
                    "Generated question is missing its topic or text."
                )

            if not isinstance(options, list) or len(options) != 4:
                raise ValueError(
                    "Each question must have exactly four options."
                )

            if not all(
                isinstance(option, str) and option.strip()
                for option in options
            ):
                raise ValueError(
                    "Question options must all be non-empty strings."
                )

            if correct_answer not in ["A", "B", "C", "D"]:
                raise ValueError(
                    "Invalid correct answer generated."
                )

            if not explanation:
                raise ValueError(
                    "Question explanation is missing."
                )

            validated_questions.append({
                "topic": question_topic,
                "question": question_text,
                "options": [
                    option.strip() for option in options
                ],
                "correct_answer": correct_answer,
                "explanation": explanation
            })

        print(
            f"Gemini successfully generated "
            f"{len(validated_questions)} questions."
        )

        return validated_questions

    except json.JSONDecodeError as error:

        print("Gemini JSON parsing error:", error)

        raise RuntimeError(
            "Unable to read the generated quiz."
        ) from error

    except Exception as error:

        print("Gemini quiz generation error:", error)

        raise
