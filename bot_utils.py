"""Вспомогательные функции бота: работа с постами, БД, генерация, критик."""
import os
import sys
import re
import subprocess
from pathlib import Path
from datetime import datetime

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

BASE = Path(__file__).resolve().parent

# Подключаем БД
sys.path.insert(0, str(BASE / "agents"))
import db  # noqa: E402

from bot_config import CALL_TO_ACTION  # noqa: E402

groq_client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)
MODEL = "openai/gpt-oss-120b"


# ============ ВСПОМОГАТЕЛЬНЫЕ ============

def extract_post_from_stdout(output: str) -> str:
    marker = "--- ГОТОВЫЙ ПОСТ ---"
    if marker in output:
        post_text = output.split(marker, 1)[1]
        post_text = post_text.split("Сохранено в:")[0].strip()
    else:
        post_text = output.strip()
    if len(post_text) > 3500:
        post_text = post_text[:3500] + "\n\n[...обрезано...]"
    return post_text


def get_last_post_text():
    """Последний пост из output/ (для обратной совместимости)."""
    output_dir = BASE / "output"
    if not output_dir.exists():
        return None
    files = sorted(output_dir.glob("*.txt"), key=lambda p: p.stat().st_mtime)
    if not files:
        return None
    return files[-1].read_text(encoding="utf-8").strip()


def save_new_post(text: str, topic: str = "refined") -> Path:
    output_dir = BASE / "output"
    output_dir.mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in topic)[:40]
    path = output_dir / f"{ts}_{safe}.txt"
    path.write_text(text, encoding="utf-8")
    return path


def add_call_to_action(post_text: str) -> str:
    if CALL_TO_ACTION[:30] in post_text:
        return post_text
    lines = post_text.rstrip().split("\n")
    hashtag_idx = None
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip().startswith("#"):
            hashtag_idx = i
            break
    if hashtag_idx is not None:
        lines.insert(hashtag_idx, CALL_TO_ACTION)
        lines.insert(hashtag_idx + 1, "")
        return "\n".join(lines)
    return post_text.rstrip() + "\n\n" + CALL_TO_ACTION


# ============ КРИТИК ============

def run_critic(post_text: str) -> str:
    critic_path = BASE / "agents" / "critic.py"
    if not critic_path.exists():
        print("[bot] critic.py не найден, пропускаю проверку")
        return post_text
    try:
        result = subprocess.run(
            [sys.executable, str(critic_path), post_text],
            cwd=str(BASE),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        if result.returncode != 0:
            print(f"[bot] critic error: {result.stderr[:500]}")
            return post_text
        cleaned = result.stdout.strip()
        return cleaned or post_text
    except subprocess.TimeoutExpired:
        print("[bot] critic timeout")
        return post_text
    except Exception as e:
        print(f"[bot] critic exception: {e}")
        return post_text


# ============ ПРАВКА ПОСТА ЧЕРЕЗ ИИ ============

def refine_post_with_groq(post_text: str, instruction: str) -> str:
    system_prompt = (
        "Ты — редактор постов для телеграм-канала о недвижимости Казани.\n"
        "Тебе дан готовый пост и инструкция, что в нём изменить.\n\n"
        "ПРАВИЛА:\n"
        "1. Внеси ТОЛЬКО те правки, о которых просит инструкция.\n"
        "2. НЕ меняй остальной текст без необходимости.\n"
        "3. НЕ добавляй новых фактов, цифр, названий.\n"
        "4. Сохрани структуру: заголовок, текст, вопрос, призыв, хештеги.\n"
        "5. Верни ТОЛЬКО исправленный пост.\n"
    )
    response = groq_client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"ИСХОДНЫЙ ПОСТ:\n\n{post_text}\n\nЧТО ИЗМЕНИТЬ:\n{instruction}\n\nВерни исправленный пост."},
        ],
        temperature=0.3,
    )
    return response.choices[0].message.content.strip()


# ============ ГЕНЕРАЦИЯ ПОСТА ============

def run_editor(topic: str) -> tuple[str, str]:
    """Запускает agents/editor.py. Возвращает (текст поста, путь к файлу)."""
    editor_path = BASE / "agents" / "editor.py"
    result = subprocess.run(
        [sys.executable, str(editor_path), topic],
        cwd=str(BASE),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    if result.returncode != 0:
        error_text = (result.stderr or result.stdout or "без деталей")[-1500:]
        raise RuntimeError(error_text)
    post_text = extract_post_from_stdout(result.stdout)
    return post_text, ""


# ============ ОБНОВЛЕНИЕ ЦЕН ============

def update_prices_from_text(new_prices_text: str) -> tuple[int, str]:
    """
    Обновляет блок «ПОЛНАЯ СТОИМОСТЬ» в data/prices.txt.
    Возвращает (кол-во позиций, путь к файлу).
    """
    prices_path = BASE / "data" / "prices.txt"
    if not prices_path.exists():
        raise FileNotFoundError("Справочник не найден: data/prices.txt")

    content = prices_path.read_text(encoding="utf-8")

    # Парсим новые позиции
    parsed = {}
    for line in new_prices_text.splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key or not value:
            continue
        parsed[key] = value

    if not parsed:
        raise ValueError("Не удалось распознать ни одной позиции с ценами")

    today = datetime.now().strftime("%Y-%m-%d")
    lines = content.splitlines()

    # Обновляем дату
    date_updated = False
    for i, line in enumerate(lines):
        if line.strip().startswith("Обновлено:"):
            lines[i] = f"Обновлено: {today}"
            date_updated = True
            break
    if not date_updated:
        lines.insert(0, f"Обновлено: {today}")
        lines.insert(1, "")

    # Ищем блок «ПОЛНАЯ СТОИМОСТЬ»
    block_start = None
    block_end = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("ПОЛНАЯ СТОИМОСТЬ"):
            block_start = i
            continue
        if block_start is not None and block_end is None:
            if not stripped:
                block_end = i
                break
            if stripped.isupper() and ":" in stripped:
                block_end = i
                break

    if block_start is None:
        raise ValueError("В справочнике нет блока «ПОЛНАЯ СТОИМОСТЬ»")

    if block_end is None:
        block_end = len(lines)

    # Формируем новый блок
    new_block = [lines[block_start], ""]
    for key, value in parsed.items():
        v = value.strip()
        if not v.lower().startswith("от"):
            v = f"от {v}"
        if not v.endswith("₽"):
            v = f"{v} ₽"
        new_block.append(f"- {key}: {v}")
    new_block.append("")

    lines = lines[:block_start] + new_block + lines[block_end:]

    prices_path.write_text("\n".join(lines), encoding="utf-8")
    return len(parsed), str(prices_path)


# ============ ПРОВЕРКА ВОЗРАСТА СПРАВОЧНИКА ============

def get_prices_age() -> tuple[int | None, str | None]:
    """
    Возвращает (возраст_в_днях, дата_обновления) справочника.
    Если файла нет или даты нет — (None, None).
    """
    prices_path = BASE / "data" / "prices.txt"
    if not prices_path.exists():
        return None, None
    text = prices_path.read_text(encoding="utf-8")
    m = re.search(r"Обновлено:\s*(\d{4}-\d{2}-\d{2})", text)
    if not m:
        return None, None
    try:
        updated = datetime.strptime(m.group(1), "%Y-%m-%d")
    except ValueError:
        return None, None
    age = (datetime.now() - updated).days
    return age, m.group(1)