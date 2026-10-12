import os
import sys
import io
from pathlib import Path

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# Фикс кодировки Windows-консоли
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent.parent

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)
MODEL = "openai/gpt-oss-120b"


CRITIC_PROMPT = """Ты — корректор текста. Вычитываешь готовый пост для
телеграм-канала о недвижимости Казани и возвращаешь ИСПРАВЛЕННУЮ версию.

ЧТО ИСПРАВЛЯТЬ:
1. Опечатки и орфографические ошибки.
2. Повторяющиеся слова рядом (например, "семейный район для семейных семей").
3. Повторяющиеся мысли и абзацы (если одна и та же мысль сказана дважды — оставь одну).
4. Незакрытые или лишние скобки, кавычки.
5. Оборванные предложения.
6. Шаблонные фразы ("широкий выбор", "уютный город", "жемчужина",
   "динамично развивающийся") — перепиши живым языком.
7. Ошибки пунктуации (запятые, тире, точки).
8. Лишние пробелы, двойные пробелы, "средний +" с пробелом.
9. Если видишь выдуманные или сомнительные факты — упрости до общих слов.

ЧТО НЕ ДЕЛАТЬ:
- НЕ меняй цифры цен, названия районов, вопрос читателю, призыв к действию, хештеги.
- НЕ добавляй новых абзацев или мыслей.
- НЕ убирай заголовок, вопрос, призыв, хештеги.
- НЕ пиши никаких комментариев вроде "исправил то-то". Только чистый текст.

ФОРМАТ ОТВЕТА:
Верни ТОЛЬКО исправленный пост целиком. Никаких объяснений, никаких "вот исправленный текст"."""


def clean_post(post_text: str) -> str:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": CRITIC_PROMPT},
            {"role": "user", "content": post_text},
        ],
        temperature=0.2,
    )
    return response.choices[0].message.content.strip()


def main():
    # Получаем текст поста
    if len(sys.argv) > 1:
        file_arg = sys.argv[1]
        # Если передан путь к файлу — читаем из файла
        candidate = Path(file_arg)
        if not candidate.is_absolute():
            candidate = BASE / candidate
        if candidate.exists() and candidate.is_file():
            original = candidate.read_text(encoding="utf-8")
            print(f"[critic] Читаю файл: {candidate}", file=sys.stderr)
        else:
            # Иначе считаем, что это текст поста
            original = file_arg
            print("[critic] Получен текст поста", file=sys.stderr)
    else:
        original = sys.stdin.read()

    if not original.strip():
        print("Пустой текст — нечего править.", file=sys.stderr)
        return

    print(f"[critic] Размер оригинала: {len(original)} знаков", file=sys.stderr)

    cleaned = clean_post(original)

    print(f"[critic] Размер после правки: {len(cleaned)} знаков", file=sys.stderr)

    # Основной вывод — исправленный пост (в stdout — для бота)
    print(cleaned)


if __name__ == "__main__":
    main()