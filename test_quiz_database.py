
from gemini_service import generate_quiz
from quiz_database import save_generated_questions

questions = generate_quiz(
    subject="Algebra",
    topic="Linear Equations",
    difficulty="Medium"
)

result = save_generated_questions(
    "Algebra",
    "Medium",
    questions
)

print("Database saving successful:", result)
