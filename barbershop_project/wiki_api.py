import os
import requests

WIKI_ENDPOINT = "https://ru.wikipedia.org/w/api.php"
WIKI_BASE = "https://ru.wikipedia.org/"


def _pick_topic(title, category=""):
    low = title.lower()
    if "машинк" in low:
        return "Машинка для стрижки"
    if "брить" in low:
        return "Опасная бритва"
    if "бород" in low:
        return "Борода"
    if "седин" in low or "камуфляж" in low:
        return "Окрашивание волос"
    if "кож" in low or "лиц" in low:
        return "Косметология"
    if "комплекс" in low:
        return "Барбершоп"
    if "детск" in low or "отец" in low:
        return "Парикмахер"
    if "удлин" in low:
        return "Волосы"
    if "стрижк" in low:
        return "Причёска"

    cat_low = (category or "").lower()
    if cat_low == "борода":
        return "Бритьё"
    if cat_low == "уход":
        return "Косметология"
    return f"{title} парикмахерское дело"


def fetch_service_wiki(title, category=""):
    mode = os.getenv("API_MODE", "live").strip().lower()
    if not isinstance(title, str) or not title.strip():
        return {"error": "Не указано название услуги."}

    clean_title = title.strip()
    if mode == "demo":
        return {
            "title": clean_title,
            "summary": (
                f"Демонстрационная справка для услуги «{clean_title}». "
                "В рабочем режиме здесь загружается краткое описание из Википедии."
            ),
            "source": "Википедия",
            "url": WIKI_BASE,
            "demo": True,
            "error": None,
        }

    if mode not in ("live", "offline"):
        return {"error": "Некорректное значение API_MODE (допустимы live, demo, offline)."}

    try:
        if mode == "offline":
            raise requests.Timeout()

        resp = requests.get(
            WIKI_ENDPOINT,
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": _pick_topic(clean_title, category),
                "gsrnamespace": 0,
                "gsrlimit": 1,
                "prop": "extracts",
                "exintro": 1,
                "explaintext": 1,
                "exchars": 420,
                "format": "json",
                "formatversion": 2,
            },
            headers={"User-Agent": "BarbershopCourseApp/1.0"},
            timeout=4,
        )
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, dict) or "error" in payload:
            raise ValueError("Invalid API response")

        pages = payload.get("query", {}).get("pages", [])
        if not isinstance(pages, list):
            raise ValueError("Invalid pages list")
        if not pages:
            return {
                "title": clean_title,
                "summary": "Справочная статья по данной теме не найдена.",
                "source": "Википедия",
                "url": WIKI_BASE,
                "demo": False,
                "error": None,
            }

        page = pages[0]
        page_id = page.get("pageid")
        article_title = page.get("title", "")
        if not isinstance(article_title, str) or type(page_id) is not int or page_id <= 0:
            raise ValueError("Invalid page object")

        extract = (page.get("extract") or "").strip()
        return {
            "title": article_title,
            "summary": extract or "Краткое описание отсутствует.",
            "source": "Википедия",
            "url": f"{WIKI_BASE}?curid={page_id}",
            "demo": False,
            "error": None,
        }
    except requests.Timeout:
        return {"error": "Превышено время ожидания ответа от внешнего сервиса."}
    except requests.RequestException:
        return {"error": "Не удалось подключиться к внешнему справочнику."}
    except (ValueError, KeyError, TypeError, AttributeError):
        return {"error": "Получены некорректные данные от внешнего API."}
