"""Обновление файлов базы знаний через GitHub API."""
import os
import base64
from pathlib import Path
from datetime import datetime

import httpx

BASE = Path(__file__).resolve().parent.parent
KNOWLEDGE_DIR = BASE / "data" / "knowledge"

GITHUB_OWNER = "ruslanov2501-creator"
GITHUB_REPO = "kazan-office"
GITHUB_BRANCH = "main"


def _headers():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN не задан")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }


def _gh_path(filename: str) -> str:
    return f"data/knowledge/{filename}"


def _get_sha(filename: str):
    url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{_gh_path(filename)}"
    r = httpx.get(url, headers=_headers(), params={"ref": GITHUB_BRANCH}, timeout=20)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json().get("sha")


def _push(filename: str, text: str, action: str):
    sha = _get_sha(filename)
    url = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/contents/{_gh_path(filename)}"
    content = base64.b64encode(text.encode("utf-8")).decode("ascii")
    payload = {
        "message": f"{action} {filename} через бота {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        "content": content,
        "branch": GITHUB_BRANCH,
    }
    if sha:
        payload["sha"] = sha
    r = httpx.put(url, headers=_headers(), json=payload, timeout=30)
    r.raise_for_status()
    return r.json()


def _safe_name(filename: str):
    safe = filename.strip()
    if "/" in safe or "\\" in safe or ".." in safe:
        return None
    if not safe.endswith(".txt"):
        safe += ".txt"
    return safe

from pathlib import Path

def overwrite_knowledge(filename: str, new_content: str):
    """Полностью перезаписывает файл базы знаний в папке data/knowledge."""
    file_path = Path("data") / "knowledge" / filename
    if not file_path.exists():
        return False, f"Файл {filename} не найден по пути {file_path}."
    
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        return True, f"Файл {filename} полностью перезаписан!"
    except Exception as e:
        return False, f"Ошибка при записи файла: {e}"
def append_to_knowledge(filename: str, text: str):
    """Дописывает текст в конец файла базы знаний."""
    safe_name = _safe_name(filename)
    if not safe_name:
        return False, "Имя файла не может содержать слэши и точки-подряд"

    path = KNOWLEDGE_DIR / safe_name

    try:
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        new = old.rstrip() + "\n\n" + text.strip() + "\n"
        path.write_text(new, encoding="utf-8")
    except Exception as e:
        return False, f"Локально не сохранил: {e}"

    try:
        _push(safe_name, new, "Обновление")
    except Exception as e:
        return False, f"Локально ок, но в GitHub не отправил: {e}"

    return True, f"Файл «{safe_name}» обновлён. Размер: {len(new)} знаков. Render пересоберёт сайт за 1-2 минуты."


def replace_file(filename: str, text: str):
    """Полностью заменяет файл базы знаний."""
    safe_name = _safe_name(filename)
    if not safe_name:
        return False, "Имя файла не может содержать слэши и точки-подряд"

    path = KNOWLEDGE_DIR / safe_name

    try:
        path.write_text(text.strip() + "\n", encoding="utf-8")
    except Exception as e:
        return False, f"Локально не сохранил: {e}"

    try:
        _push(safe_name, text.strip() + "\n", "Замена")
    except Exception as e:
        return False, f"Локально ок, но в GitHub не отправил: {e}"

    return True, f"Файл «{safe_name}» заменён. Render пересоберёт сайт за 1-2 минуты."


def show_file(filename: str):
    """Возвращает содержимое файла базы знаний или None."""
    safe_name = _safe_name(filename)
    if not safe_name:
        return None, "Имя файла не может содержать слэши и точки-подряд"

    path = KNOWLEDGE_DIR / safe_name
    if not path.exists():
        return None, f"Файл «{safe_name}» не найден"

    try:
        text = path.read_text(encoding="utf-8")
    except Exception as e:
        return None, f"Не смог прочитать: {e}"

    return text, f"Файл «{safe_name}»"


def delete_from_knowledge(filename: str, fragment: str):
    """Удаляет первое вхождение фрагмента из файла."""
    safe_name = _safe_name(filename)
    if not safe_name:
        return False, "Имя файла не может содержать слэши и точки-подряд"

    path = KNOWLEDGE_DIR / safe_name
    if not path.exists():
        return False, f"Файл «{safe_name}» не найден"

    try:
        old = path.read_text(encoding="utf-8")
    except Exception as e:
        return False, f"Не смог прочитать: {e}"

    fragment = fragment.strip()
    if not fragment:
        return False, "Пустой фрагмент для удаления"

    if fragment not in old:
        return False, f"Фрагмент «{fragment[:100]}» не найден в {safe_name}"

    new = old.replace(fragment, "", 1)
    # Чистим лишние пустые строки
    while "\n\n\n" in new:
        new = new.replace("\n\n\n", "\n\n")
    new = new.strip() + "\n"

    try:
        path.write_text(new, encoding="utf-8")
    except Exception as e:
        return False, f"Локально не сохранил: {e}"

    try:
        _push(safe_name, new, "Удаление из")
    except Exception as e:
        return False, f"Локально ок, но в GitHub не отправил: {e}"

    return True, f"Из «{safe_name}» удалён фрагмент. Новый размер: {len(new)} знаков. Render пересоберёт сайт."


def replace_in_knowledge(filename: str, old_fragment: str, new_fragment: str):
    """Заменяет первое вхождение фрагмента в файле."""
    safe_name = _safe_name(filename)
    if not safe_name:
        return False, "Имя файла не может содержать слэши и точки-подряд"

    path = KNOWLEDGE_DIR / safe_name
    if not path.exists():
        return False, f"Файл «{safe_name}» не найден"

    try:
        old = path.read_text(encoding="utf-8")
    except Exception as e:
        return False, f"Не смог прочитать: {e}"

    old_fragment = old_fragment.strip()
    new_fragment = new_fragment.strip()
    if not old_fragment:
        return False, "Пустой фрагмент для замены"

    if old_fragment not in old:
        return False, f"Фрагмент «{old_fragment[:80]}» не найден в {safe_name}"

    new = old.replace(old_fragment, new_fragment, 1)

    try:
        path.write_text(new, encoding="utf-8")
    except Exception as e:
        return False, f"Локально не сохранил: {e}"

    try:
        _push(safe_name, new, "Замена в")
    except Exception as e:
        return False, f"Локально ок, но в GitHub не отправил: {e}"

    return True, f"В «{safe_name}» заменён фрагмент. Render пересоберёт сайт."
