"""Словарь категорий, морфология и подсчёт очков."""
import json, re, math
from pathlib import Path

BASE = Path(__file__).resolve().parent
FREQUENCIES_FILE = BASE / "frequencies.json"
QUESTIONS_FILE = BASE / "questions.json"

try:
    import pymorphy3
    MORPH = pymorphy3.MorphAnalyzer()
except ImportError:
    MORPH = None

def load_json(path, fallback):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value
    except (OSError, json.JSONDecodeError):
        path.write_text(json.dumps(fallback, ensure_ascii=False, indent=2), encoding="utf-8")
        return fallback

DEFAULT_FREQUENCIES = {}
FREQUENCIES = load_json(FREQUENCIES_FILE, DEFAULT_FREQUENCIES)
DEFAULT_QUESTIONS = [{"category":"ягоды","text":"Назовите ягоду."}]
QUESTIONS = load_json(QUESTIONS_FILE, DEFAULT_QUESTIONS)
if not isinstance(QUESTIONS, list) or not QUESTIONS:
    QUESTIONS = DEFAULT_QUESTIONS

def normalize(text):
    text = str(text).casefold().replace("ё", "е").strip()
    text = re.sub(r"[\s_]+", "-", text)
    return re.sub(r"[^а-яa-z0-9-]", "", text)

def lemma(word):
    cleaned = normalize(word).replace("-", " ")
    if MORPH and cleaned and " " not in cleaned:
        parsed = MORPH.parse(cleaned)
        if parsed:
            return normalize(parsed[0].normal_form)
    return normalize(word)

def edit_distance(a, b):
    """Левенштейн + одна операция перестановки соседних букв."""
    prev2 = None
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            value = min(cur[j-1] + 1, prev[j] + 1, prev[j-1] + (ca != cb))
            if prev2 is not None and i > 1 and j > 1 and ca == b[j-2] and a[i-2] == cb:
                value = min(value, prev2[j-2] + 1)
            cur.append(value)
        prev2, prev = prev, cur
    return prev[-1]

def resolve_word(category, raw):
    """Проверяет ответ только по словарю нужной категории.
    Возвращает каноническое слово, частоту и флаг исправления.
    """
    candidate = normalize(raw)
    if len(candidate) < 2:
        return None
    category_words = FREQUENCIES.get(category, {})
    # Сначала точное совпадение и словоформы через pymorphy3.
    for word, frequency in category_words.items():
        key = normalize(word)
        if candidate == key:
            return word, float(frequency), False
        if MORPH and "-" not in key and "-" not in candidate:
            if lemma(candidate) == lemma(key):
                return word, float(frequency), candidate != key
    # Затем консервативная проверка опечатки только относительно реальных слов категории.
    best = None
    for word, frequency in category_words.items():
        key = normalize(word)
        limit = 0 if len(key) <= 3 else (1 if len(key) <= 7 else 2)
        if abs(len(candidate) - len(key)) > limit:
            continue
        distance = edit_distance(candidate, key)
        if distance <= limit and (best is None or distance < best[0]):
            best = (distance, word, float(frequency))
    if best:
        return best[1], best[2], True
    return None

def rarity_label(freq):
    if freq is None: return None
    if freq >= .2: return "обычная"
    if freq >= .08: return "редкая"
    if freq >= .02: return "эпическая"
    if freq >= .005: return "мифическая"
    if freq >= .001: return "легендарная"
    return "мастер"

def calculate_score(word, frequency):
    rarity = max(0.0, min(1.0, 1 - math.log10(frequency * 1000 + 1) / math.log10(1001)))
    letters = word.replace("-", "")
    length_bonus = min(len(letters), 16) * 1.6
    unique_bonus = len(set(letters)) * 1.35
    return max(1, int(8 + rarity * 55 + length_bonus + unique_bonus))

def record_answer(category, word):
    words = FREQUENCIES.setdefault(category, {})
    key = next((w for w in words if normalize(w) == normalize(word)), word)
    old = float(words.get(key, .0001))
    words[key] = min(.95, old + max(.00001, old * .002))
    FREQUENCIES_FILE.write_text(json.dumps(FREQUENCIES, ensure_ascii=False, indent=2), encoding="utf-8")
