"""Диагностика поиска по базе знаний."""
import sys
sys.path.insert(0, "site")

from main import load_knowledge, find_relevant_chunks, build_context

docs = load_knowledge()
print(f"Файлов загружено: {len(docs)}")
print("Файлы:", list(docs.keys()))
print()

if "kzn_official_info.txt" in docs:
    print(f"kzn_official_info.txt: {len(docs['kzn_official_info.txt'])} знаков")
if "kzn_parks.txt" in docs:
    print(f"kzn_parks.txt: {len(docs['kzn_parks.txt'])} знаков")
print()

for q in ["троллейбусы есть", "парки", "какие парки есть"]:
    print(f"=== ВОПРОС: {q} ===")
    chunks = find_relevant_chunks(q, docs, max_chunks=5)
    print(f"Найдено чанков: {len(chunks)}")
    for m, n, p in chunks:
        print(f"  [{m}] {n}: {p[:120]}")
    print()
    context = build_context(q, docs)
    print(f"Контекст: {len(context)} знаков")
    print()