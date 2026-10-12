import os
import sys
from pathlib import Path
from datetime import datetime

from openai import OpenAI
from dotenv import load_dotenv

# Подхватываем .env из корня проекта
load_dotenv()

# Пути
BASE = Path(__file__).resolve().parent.parent
PROMPTS = BASE / "prompts"
OUTPUT = BASE / "output"
OUTPUT.mkdir(exist_ok=True)

# Клиент Groq
client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)
MODEL = "openai/gpt-oss-120b"

def generate(topic: str, prompt_file: str = "editor_v1.txt") -> str:
    prompt_path = PROMPTS / prompt_file
    if not prompt_path.exists():
        raise FileNotFoundError(f"Не найден промпт: {prompt_path}")
    system_prompt = prompt_path.read_text(encoding="utf-8")

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Тема поста: {topic}"},
        ],
        temperature=0.7,
    )
    return response.choices[0].message.content

def save(text: str, topic: str) -> Path:
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in topic)[:40]
    path = OUTPUT / f"{ts}_{safe}.txt"
    path.write_text(text, encoding="utf-8")
    return path

def main():
    if len(sys.argv) > 1:
        topic = " ".join(sys.argv[1:])
    else:
        topic = input("Тема поста: ").strip()
    if not topic:
        print("Пустая тема — выходим.")
        return
    print(f"Генерирую пост по теме: {topic}")
    text = generate(topic)
    path = save(text, topic)
    print("\n--- ГОТОВЫЙ ПОСТ ---\n")
    print(text)
    print(f"\nСохранено в: {path}")

if __name__ == "__main__":
    main()