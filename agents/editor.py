import os
import sys
import re
import io
from pathlib import Path
from datetime import datetime

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# Фикс кодировки Windows-консоли: чтобы не падать на спецсимволах (узкий пробел и т.п.)
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent.parent
PROMPTS = BASE / "prompts"
OUTPUT = BASE / "output"
DATA = BASE / "data"
OUTPUT.mkdir(exist_ok=True)

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)
MODEL = "openai/gpt-oss-120b"

PRICES_MAX_AGE_DAYS = 30


def load_prices():
    """Возвращает (текст справочника, возраст_в_днях или None)."""
    prices_path = DATA / "prices.txt"
    if not prices_path.exists():
        return "", None
    text = prices_path.read_text(encoding="utf-8")

    m = re.search(r"Обновлено:\s*(\d{4}-\d{2}-\d{2})", text)
    if not m:
        return text, None

    try:
        updated = datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        return text, None

    age = (datetime.now() - updated).days
    return text, age


def check_prices_freshness():
    """Возвращает предупреждение, если справочник устарел."""
    _, age = load_prices()
    if age is None:
        return None
    if age > PRICES_MAX_AGE_DAYS:
        return (
            f"Справочник цен устарел: обновлён {age} дней назад "
            f"(> {PRICES_MAX_AGE_DAYS}). Обнови data/prices.txt."
        )
    return None


def generate(topic, prompt_file="editor_v1.txt"):
    prompt_path = PROMPTS / prompt_file
    if not prompt_path.exists():
        raise FileNotFoundError(f"Не найден промпт: {prompt_path}")
    system_prompt = prompt_path.read_text(encoding="utf-8")

    prices, age = load_prices()
    print(f"[DEBUG] Справочник: {len(prices)} знаков, возраст: {age} дней")

    if prices:
        if age is None:
            system_prompt += (
                "\n\n=== ВНИМАНИЕ ===\n"
                "В справочнике цен нет корректной даты. Если пост про цены — "
                "не используй цифры, пиши общими словами.\n"
            )
        elif age > PRICES_MAX_AGE_DAYS:
            system_prompt += (
                f"\n\n=== ВНИМАНИЕ ===\n"
                f"Справочник цен устарел (обновлён {age} дней назад). "
                f"Если пост про цены — не используй цифры вообще.\n"
            )
        else:
            system_prompt += (
                "\n\n=== СПРАВОЧНИК ЦЕН (используй ТОЛЬКО эти цифры) ===\n"
                + prices
                + "\n=== КОНЕЦ СПРАВОЧНИКА ===\n"
                "Если нужной цифры нет — не пиши цифру вообще."
            )

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Тема поста: {topic}"},
        ],
        temperature=0.7,
    )
    return response.choices[0].message.content


def save(text, topic):
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in topic)[:40]
    path = OUTPUT / f"{ts}_{safe}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def main():
    warning = check_prices_freshness()
    if warning:
        print(f"ВНИМАНИЕ: {warning}\n")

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