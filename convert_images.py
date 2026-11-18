import base64
import re

# Путь к файлу index.html
HTML_FILE = "site/index.html"
# Путь к папке с фото (относительно корня проекта)
PHOTO_DIR = "site/portfolio/"

# Читаем HTML
with open(HTML_FILE, "r", encoding="utf-8") as f:
    html = f.read()

# Функция для перевода картинки в base64
def img_to_base64(filepath):
    with open(filepath, "rb") as img_file:
        return base64.b64encode(img_file.read()).decode('utf-8')

# Проходимся по всем 5 фото
for i in range(1, 6):
    filename = f"work_{i}.jpg"
    filepath = PHOTO_DIR + filename
    
    try:
        # Переводим в base64
        b64_string = img_to_base64(filepath)
        # Формируем полную строку для CSS
        css_url = f"data:image/jpeg;base64,{b64_string}"
        
        # Заменяем путь в HTML на base64
        old_path = f"portfolio/{filename}"
        html = html.replace(old_path, css_url)
        print(f"✅ {filename} успешно вставлен в код!")
        
    except FileNotFoundError:
        print(f"❌ Файл {filename} не найден в папке {PHOTO_DIR}")

# Сохраняем обновленный HTML
with open(HTML_FILE, "w", encoding="utf-8") as f:
    f.write(html)

print("Готово! Теперь можно делать git push.")