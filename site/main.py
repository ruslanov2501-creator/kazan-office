"""RAG-агент: база знаний + Tavily для погоды/новостей."""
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

MAX_CONTEXT_CHARS = 7500

WEB_KEYWORDS = {
    "погод", "новост", "курс доллара", "курс евро",
    "афиш", "праздник", "температур", "дожд", "снег", "ветер",
}

STOP_WORDS = {
    "есть", "был", "была", "было", "были", "будет", "буду", "будешь",
    "как", "что", "где", "когда", "какой", "какая", "какие", "какое",
    "зачем", "почему", "сколько", "это", "тот", "та", "те", "для",
    "без", "про", "над", "под", "при", "мне", "вам", "нам", "вас",
    "нас", "мой", "моя", "моё", "мои", "твой", "твоя", "ваш", "ваша",
    "можно", "надо", "нужно", "хочу", "хочешь", "хотите", "дай", "дайте",
    "скажи", "скажите", "расскажи", "расскажите", "покажи", "покажите",
}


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


def find_relevant_chunks(question: str, docs: dict, max_chunks: int = 3):
    """Поиск по префиксам слов (4 буквы), учёт стоп-слов."""
    words = set()
    for w in re.findall(r"[\w]+", question, re.UNICODE):
        w = w.lower()
        if len(w) > 3 and w not in STOP_WORDS:
            words.add(w[:4])

    if not words:
        return []

    chunks = []
    for name, text in docs.items():
        paragraphs = re.split(r"\n\s*\n", text)
        for para in paragraphs:
            para_low = para.lower()
            matches = sum(1 for w in words if w in para_low)
            if matches > 0:
                is_header = para.strip().startswith("==") or para.strip().isupper()
                chunks.append((matches + (1 if is_header else 0), name, para.strip()))

    chunks.sort(reverse=True, key=lambda x: x[0])
    return chunks[:max_chunks]


def build_context(question: str, docs: dict) -> str:
    """Начало каждого файла + релевантные абзацы. Лимит по знакам."""
    parts = []
    total = 0

    # 1. Первые 600 знаков каждого файла (там «ИТОГО», «ВСЕГО», «О НАС»)
    for name, text in docs.items():
        head = text[:600].strip()
        piece = f"[{name} — начало]\n{head}"
        if total + len(piece) > MAX_CONTEXT_CHARS:
            break
        parts.append(piece)
        total += len(piece)

    # 2. Релевантные абзацы (по смыслу вопроса)
    chunks = find_relevant_chunks(question, docs, max_chunks=3)
    for matches, name, para in chunks:
        piece = f"[{name}]\n{para[:1200]}"
        if total + len(piece) > MAX_CONTEXT_CHARS:
            break
        parts.append(piece)
        total += len(piece)

    return "\n\n---\n\n".join(parts)


def needs_web_search(question: str) -> bool:
    low = question.lower()
    return any(kw in low for kw in WEB_KEYWORDS)


def search_web(question: str) -> str:
    api_key = os.environ.get("TAVILY_API_KEY")
    if not api_key:
        return ""
    try:
        r = httpx.post(
            "https://api.tavily.com/search",
            json={
                "api_key": api_key,
                "query": question,
                "search_depth": "basic",
                "include_answer": True,
                "max_results": 3,
            },
            timeout=20,
        )
        if r.status_code != 200:
            print(f"[tavily] {r.status_code}: {r.text[:200]}")
            return ""
        data = r.json()
        ans = data.get("answer", "")
        if ans:
            return ans
        return "\n\n".join(item.get("content", "")[:500] for item in data.get("results", [])[:2])
    except Exception as e:
        print(f"[tavily] ошибка: {e}")
        return ""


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
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    admin_id = os.environ.get("TELEGRAM_ADMIN_ID")
    if not token or not admin_id:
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
        print(f"[lead] {e}")
        return False

@app.get("/market")
def market():
    import json
    path = BASE / "data" / "market.json"
    if not path.exists():
        return {"error": "market.json not found"}
    return json.loads(path.read_text(encoding="utf-8"))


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
        return {"a": "База знаний пуста."}

    # Погода/новости → Tavily
    if needs_web_search(question):
        print(f"[ask] Tavily: {question[:80]}")
        web = search_web(question)
        if web:
            try:
                r = client.chat.completions.create(
                    model=MODEL,
                    messages=[
                        {"role": "system", "content":
                            "Ты Дмитрий, эксперт по недвижимости Казани. "
                            "Отвечай на вопрос как живой человек, кратко, по-русски. "
                            "Без markdown. В конце добавь: помощь с недвижимостью — @rt_888_rt."},
                        {"role": "user", "content": f"ИНФОРМАЦИЯ:\n{web[:2000]}\n\nВОПРОС: {question}"},
                    ],
                    temperature=0.3,
                )
                return {"a": r.choices[0].message.content.strip()}
            except Exception as e:
                return {"a": f"Ошибка: {str(e)[:200]}"}

    # База знаний
    context = build_context(question, docs)
    print(f"[ask] Контекст: {len(context)} знаков")

    system_prompt = (
        "Ты — Дмитрий, эксперт по недвижимости Казани из агентства «Новоселье».\n"
        "\n"
        "КРИТИЧЕСКИ ВАЖНО — используй ТОЛЬКО информацию из блока КОНТЕКСТ.\n"
        "НЕ используй свои знания о Казани. Если факта нет в КОНТЕКСТЕ — не говори его.\n"
        "\n"
        "ПРАВИЛА:\n"
        "1. Названия парков, улиц, районов, маршрутов пиши ТОЧНО как в КОНТЕКСТЕ.\n"
        "   Например: «парк Горького» (не «Горький»), «парк Чёрное озеро».\n"
        "2. Цены бери только из КОНТЕКСТА. Если в КОНТЕКСТЕ есть цифры — используй их.\n"
        "3. НЕ перечисляй парки, которых нет в КОНТЕКСТЕ.\n"
                "3.5. Если ответ содержит ЦЕНЫ (квартир, кв.м, ипотеки) — "
        "в конце обязательно добавь фразу: «Окончательную цену лучше "
        "уточнять у наших специалистов — мы рады Вам помочь!»\n"
        "4. НЕ добавляй концовок про @rt_888_rt — просто ответь на вопрос.\n"
        "5. Если в КОНТЕКСТЕ нет ответа — ответь ровно: "
        "«Не могу ответить точно. Напишите: @rt_888_rt».\n"
        "6. Отвечай как живой человек, дружелюбно, без markdown.\n"
        "   Если вопрос «какие» — перечисли 5-7 названий из КОНТЕКСТА.\n"
        "   Не пиши односложно. Минимум 2-3 предложения.\n"
        "7. НИКОГДА не пиши фразы: «в приведённом списке», «в списке», "
        "«в описании», «в описаниях», «согласно данным», «в информации», "
        "«контекст», «источник», «предоставленный».\n"
        "8. ВАЖНО: то, что ты видишь в КОНТЕКСТЕ — это ТОЛЬКО ФРАГМЕНТЫ. "
        "НЕ пиши «в списке упомянуто», «в приведённых данных». "
        "Это НЕ полный список.\n"
        "9. Если вопрос начинается со слова «сколько» — найди в начале файла "
        "строку «ИТОГО», «ВСЕГО» или «Всего» и используй её. "
        "Например: «ИТОГО: в Казани 170 парков» → отвечай «170 парков».\n"
        "10. Если вопрос «какие» — перечисли 5-7 названий и добавь: "
        "«расскажу подробнее о любом».\n"
    )

    try:
        r = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"КОНТЕКСТ:\n{context}\n\nВОПРОС: {question}"},
            ],
            temperature=0.3,
            max_tokens=800,
        )
        return {"a": r.choices[0].message.content.strip()}
    except Exception as e:
        return {"a": f"Ошибка: {str(e)[:200]}"}


@app.post("/lead")
def lead(body: Lead):
    name = (body.name or "").strip()
    phone = (body.phone or "").strip()
    comment = (body.comment or "").strip()
    if not name or not phone:
        return {"ok": False, "msg": "Укажите имя и телефон."}
    if send_lead_to_telegram(name, phone, comment):
        return {"ok": True, "msg": "Заявка принята. Мы свяжемся с вами в ближайшее время."}
    return {"ok": False, "msg": "Не удалось. Позвоните: +7 960 048-27-18"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8001))
    uvicorn.run(app, host="0.0.0.0", port=port)