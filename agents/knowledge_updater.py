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


def append_to_knowledge(filename: str, text: str):
    """Дописывает текст в конец файла базы знаний."""
    safe_name = filename.strip()
    if "/" in safe_name or "\\" in safe_name or ".." in safe_name:
        return False, "Имя файла не может содержать слэши и точки-подряд"

    if not safe_name.endswith(".txt"):
        safe_name += ".txt"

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
    safe_name = filename.strip()
    if "/" in safe_name or "\\" in safe_name or ".." in safe_name:
        return False, "Имя файла не может содержать слэши и точки-подряд"

    if not safe_name.endswith(".txt"):
        safe_name += ".txt"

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