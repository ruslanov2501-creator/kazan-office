"""RAG-агент для сайта. Отвечает на вопросы клиентов по базе знаний."""
import os
import re
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

SITE_DIR = Path(__file__).resolve().parent
BASE = SITE_DIR.parent
KNOWLEDGE_DIR = BASE / "data" / "knowledge"

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)
MODEL = "openai/gpt-oss-120b"


def load_knowledge():
    docs = {}
    if not KNOWLEDGE_DIR.exists():
        return docs
    for path in sorted(KNOWLEDGE_DIR.glob("*.txt")):
        try:
            docs[path.name] = path.read_text(encoding="utf-8")
        except Exception as e:
            print(f"[rag] не смог прочитать {path}: {e}")
    return docs


def find_relevant_chunks(question: str, docs: dict, max_chunks: int = 5):
    words = set(
        w.lower() for w in re.findall(r"[\w]+", question, re.UNICODE)
        if len(w) > 3
    )
    if not words:
        return []

    chunks = []
    for name, text in docs.items():
        paragraphs = re.split(r"\n\s*\n", text)
        for para in paragraphs:
            para_low = para.lower()
            matches = sum(1 for w in words if w in para_low)
            if matches > 0:
                chunks.append((matches, name, para.strip()))

    chunks.sort(reverse=True, key=lambda x: x[0])
    return chunks[:max_chunks]


app = FastAPI(title="Казань Недвижимость — ИИ-помощник")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Question(BaseModel):
    q: str


class Lead(BaseModel):
    name: str
    phone: str
    comment: str = ""


def send_lead_to_telegram(name: str, phone: str, comment: str) -> bool:
    """Отправляет заявку в Telegram хозяину."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    admin_id = os.environ.get("TELEGRAM_ADMIN_ID")
    if not token or not admin_id:
        print("[lead] нет TELEGRAM_BOT_TOKEN или TELEGRAM_ADMIN_ID")
        return False

    text = (
        f"🔥 НОВАЯ ЗАЯВКА С САЙТА\n\n"
        f"👤 Имя: {name}\n"
        f"📞 Телефон: {phone}\n"
        f"💬 Комментарий: {comment or '—'}"
    )

    try:
        r = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": int(admin_id), "text": text},
            timeout=15,
        )
        return r.status_code == 200
    except Exception as e:
        print(f"[lead] ошибка отправки: {e}")
        return False


@app.get("/")
def index():
    return FileResponse(SITE_DIR / "index.html")


@app.post("/ask")
def ask(body: Question):
    question = (body.q or "").strip()
    if not question:
        return {"a": "Пожалуйста, задайте вопрос."}

    docs = load_knowledge()
    if not docs:
        return {"a": "База знаний пуста. Сообщите администратору."}

    chunks = find_relevant_chunks(question, docs, max_chunks=5)

    if not chunks:
        return {"a": (
            "Извините, я не нашёл ответа в базе знаний. "
            "Задайте вопрос иначе или напишите нам: @rt_888_rt"
        )}

    context_parts = []
    for matches, name, para in chunks:
        context_parts.append(f"[{name}]\n{para}")
    context = "\n\n---\n\n".join(context_parts)

    system_prompt = (
        "Ты — вежливый помощник агентства недвижимости «Новоселье» в Казани.\n"
        "Отвечай ТОЛЬКО по предоставленному контексту.\n"
        "Если ответа в контексте нет — скажи: «Не могу ответить точно, "
        "напишите нам: @rt_888_rt или позвоните +7 960 048-27-18».\n"
        "Не выдумывай факты, цифры, названия.\n"
        "Отвечай кратко, по-русски, дружелюбно."
    )

    user_prompt = (
        f"КОНТЕКСТ:\n{context}\n\n"
        f"ВОПРОС: {question}\n\n"
        f"Ответь на вопрос по контексту."
    )

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
        )
        answer = response.choices[0].message.content.strip()
    except Exception as e:
        answer = f"Ошибка при обработке вопроса: {str(e)[:200]}"

    return {"a": answer}


@app.post("/lead")
def lead(body: Lead):
    name = (body.name or "").strip()
    phone = (body.phone or "").strip()
    comment = (body.comment or "").strip()

    if not name or not phone:
        return {"ok": False, "msg": "Укажите имя и телефон."}

    sent = send_lead_to_telegram(name, phone, comment)
    if sent:
        return {"ok": True, "msg": "Заявка принята. Мы свяжемся с вами в ближайшее время."}
    return {"ok": False, "msg": "Не удалось отправить. Позвоните: +7 960 048-27-18"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8001))
    uvicorn.run(app, host="0.0.0.0", port=port)