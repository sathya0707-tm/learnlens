
from gemini_service import generate_quiz

try:
    questions = generate_quiz(
        subject="Algebra",
        topic="Linear Equations",
        difficulty="Easy"
    )

    print("\nQUIZ GENERATED SUCCESSFULLY!\n")

    for i, q in enumerate(questions, start=1):
        print(f"\nQuestion {i}: {q['question']}")

        for index, option in enumerate(q["options"]):
            letter = chr(65 + index)
            print(f"{letter}. {option}")

        print("Correct answer:", q["correct_answer"])
        print("Explanation:", q["explanation"])

except Exception as e:
    print("Quiz generation failed:", str(e))
