import os
import re
import secrets
from flask import Flask, jsonify, render_template, request, session
import database as db
import wiki_api

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)

VOWELS_RU = set("аеёиоуыэюя")
CYR_WORD_RE = re.compile(r"^[А-ЯЁа-яё]+(?:-[А-ЯЁа-яё]+)?$")


def _is_valid_name_part(part):
    return 2 <= len(part) <= 30 and bool(CYR_WORD_RE.fullmatch(part)) and any(ch in VOWELS_RU for ch in part.lower())


def _get_csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["csrf_token"] = token
    return token


@app.before_request
def check_csrf():
    if request.method == "POST" and request.path.startswith("/api/"):
        expected = session.get("csrf_token")
        provided = request.headers.get("X-CSRF-Token", "")
        if not expected or not provided or not secrets.compare_digest(expected, provided):
            return jsonify({"error": "Недействительный CSRF-токен. Обновите страницу."}), 403


def validate_registration(full_name, phone, email, password):
    name_clean = " ".join(full_name.split())
    parts = name_clean.split(" ")
    if len(parts) < 2 or len(parts) > 3:
        return None, "Укажите ФИО полностью (минимум фамилию и имя, кириллицей)"
    for part in parts:
        if not _is_valid_name_part(part):
            return None, "Укажите корректное ФИО русскими буквами (без цифр и лишних символов)"

    phone_digits = re.sub(r"[\s\-\(\)]", "", phone)
    if re.fullmatch(r"8\d{10}", phone_digits):
        phone_digits = "+7" + phone_digits[1:]
    elif not re.fullmatch(r"\+7\d{10}", phone_digits):
        return None, "Введите полный номер телефона (например, +79161112233 или 89161112233)"

    email_clean = email.strip().lower()
    if not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", email_clean):
        return None, "Введите корректный email (например, ivanov@mail.ru)"

    if len(password) < 6:
        return None, "Пароль должен быть не короче 6 символов"

    return (name_clean, phone_digits, email_clean), None


@app.route("/")
def index():
    return render_template("index.html", csrf_token=_get_csrf_token())


@app.route("/api/services")
def api_services():
    return jsonify(db.get_services())


@app.route("/api/services/<int:service_id>/wiki")
def api_service_wiki(service_id):
    svc = db.get_service_by_id(service_id)
    if not svc:
        return jsonify({"error": "Услуга не найдена"}), 404
    info = wiki_api.fetch_service_wiki(svc["Название"], svc.get("Категория", ""))
    if info.get("error"):
        return jsonify(info), 502
    return jsonify(info)


@app.route("/api/barbers")
def api_barbers():
    return jsonify(db.get_barbers())


@app.route("/api/reviews", methods=["GET", "POST"])
def api_reviews():
    if request.method == "GET":
        return jsonify(db.get_reviews())

    user = session.get("user")
    if not user:
        return jsonify({"error": "Необходимо войти в систему"}), 401
    if user["Роль"] == "админ":
        return jsonify({"error": "Администратор не может оставлять отзывы"}), 403

    data = request.get_json(silent=True) or {}
    try:
        appt_id = int(data.get("appointment_id", 0))
        rating = int(data.get("rating", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные данные отзыва"}), 400
    text = str(data.get("text", ""))

    ok, err = db.add_review(appt_id, user["КодКлиента"], rating, text)
    if not ok:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True})


@app.route("/api/me")
def api_me():
    return jsonify({"user": session.get("user"), "csrf_token": _get_csrf_token()})


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone", "")).strip()
    password = str(data.get("password", ""))
    if not phone or not password:
        return jsonify({"error": "Введите логин (телефон) и пароль"}), 400
    user = db.authenticate_user(phone, password)
    if not user:
        return jsonify({"error": "Неверный логин или пароль"}), 401
    session["user"] = user
    return jsonify({"user": user})


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    full_name = data.get("full_name", "").strip()
    phone = data.get("phone", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "")

    if not full_name or not phone or not email or not password:
        return jsonify({"error": "Заполните все поля: ФИО, телефон, email и пароль"}), 400

    cleaned, err = validate_registration(full_name, phone, email, password)
    if err:
        return jsonify({"error": err}), 400

    name_clean, phone_clean, email_clean = cleaned
    user, err = db.register_user(name_clean, phone_clean, email_clean, password)
    if err:
        return jsonify({"error": err}), 400
    session["user"] = user
    return jsonify({"user": user})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.pop("user", None)
    return jsonify({"ok": True})


@app.route("/api/appointments", methods=["GET", "POST"])
def api_appointments():
    user = session.get("user")
    if not user:
        return jsonify({"error": "Необходимо войти в систему"}), 401

    if request.method == "GET":
        if user["Роль"] == "админ":
            return jsonify(db.get_appointments())
        return jsonify(db.get_appointments(client_id=user["КодКлиента"]))

    if user["Роль"] == "админ":
        return jsonify({"error": "Администратор не может записываться как клиент"}), 403

    data = request.get_json(silent=True) or {}
    try:
        barber_id = int(data.get("barber_id", 0))
        visit_date = data.get("visit_date", "")
        start_time = data.get("start_time", "")
        service_ids = [int(x) for x in data.get("service_ids", [])]
        comment = data.get("comment", "")
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные данные записи"}), 400

    if not barber_id or not visit_date or not start_time:
        return jsonify({"error": "Укажите мастера, дату и время"}), 400

    appt_id, err = db.create_appointment(
        user["КодКлиента"], barber_id, visit_date, start_time, service_ids, comment
    )
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True, "id": appt_id})


@app.route("/api/appointments/<int:appt_id>/status", methods=["POST"])
def api_update_status(appt_id):
    user = session.get("user")
    if not user:
        return jsonify({"error": "Необходимо войти в систему"}), 401

    data = request.get_json(silent=True) or {}
    new_status = data.get("status", "")
    is_admin = user["Роль"] == "админ"
    ok, err = db.update_appointment_status(
        appt_id, new_status, client_id=user["КодКлиента"], is_admin=is_admin
    )
    if not ok:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True})


@app.route("/api/appointments/<int:appt_id>/update", methods=["POST"])
def api_admin_update_appointment(appt_id):
    _, err_resp = _require_admin()
    if err_resp:
        return err_resp

    data = request.get_json(silent=True) or {}
    try:
        barber_id = int(data.get("barber_id", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректный мастер"}), 400

    visit_date = str(data.get("visit_date", "")).strip()
    start_time = str(data.get("start_time", "")).strip()
    status = str(data.get("status", "")).strip()
    comment = str(data.get("comment", ""))

    ok, err = db.update_appointment_details(appt_id, barber_id, visit_date, start_time, status, comment)
    if not ok:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True})


def _require_admin():
    user = session.get("user")
    if not user:
        return None, (jsonify({"error": "Необходимо войти в систему"}), 401)
    if user["Роль"] != "админ":
        return None, (jsonify({"error": "Доступ только для администратора"}), 403)
    return user, None


@app.route("/api/admin/stats")
def api_admin_stats():
    _, err_resp = _require_admin()
    if err_resp:
        return err_resp
    return jsonify(db.get_admin_stats())


@app.route("/api/admin/clients")
def api_admin_clients():
    _, err_resp = _require_admin()
    if err_resp:
        return err_resp
    return jsonify(db.get_clients())


@app.route("/api/admin/barbers", methods=["GET", "POST"])
def api_admin_barbers():
    _, err_resp = _require_admin()
    if err_resp:
        return err_resp

    if request.method == "GET":
        return jsonify(db.get_barbers(include_inactive=True))

    data = request.get_json(silent=True) or {}
    full_name = " ".join(str(data.get("full_name", "")).split())
    parts = full_name.split(" ")
    if len(parts) < 2 or len(parts) > 3 or not all(_is_valid_name_part(p) for p in parts):
        return jsonify({"error": "Укажите настоящее ФИО мастера кириллицей"}), 400

    specialization = str(data.get("specialization", "")).strip()
    if specialization not in ("Барбер", "Топ-барбер", "Бренд-барбер", "Младший барбер"):
        return jsonify({"error": "Выберите корректную специализацию"}), 400

    try:
        experience = int(data.get("experience_years", 0))
        work_days = [int(d) for d in data.get("work_days", [])]
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректные данные стажа или графика"}), 400

    if experience < 0 or experience > 50:
        return jsonify({"error": "Стаж должен быть от 0 до 50 лет"}), 400

    start_time = str(data.get("start_time", "10:00")).strip()
    end_time = str(data.get("end_time", "21:00")).strip()
    if not re.fullmatch(r"\d{2}:\d{2}", start_time) or not re.fullmatch(r"\d{2}:\d{2}", end_time):
        return jsonify({"error": "Некорректный формат времени смены"}), 400

    bio = str(data.get("bio", "")).strip()
    barber_id, err = db.add_barber(full_name, specialization, experience, bio, work_days, start_time, end_time)
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True, "id": barber_id})


@app.route("/api/admin/barbers/<int:barber_id>/toggle", methods=["POST"])
def api_admin_toggle_barber(barber_id):
    _, err_resp = _require_admin()
    if err_resp:
        return err_resp
    data = request.get_json(silent=True) or {}
    active = bool(data.get("active", True))
    ok, err = db.toggle_barber_active(barber_id, active)
    if not ok:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True})


@app.route("/api/admin/services", methods=["POST"])
def api_admin_add_service():
    _, err_resp = _require_admin()
    if err_resp:
        return err_resp

    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    category = str(data.get("category", "")).strip()
    description = str(data.get("description", "")).strip()
    if len(title) < 3 or len(title) > 100:
        return jsonify({"error": "Название услуги должно быть от 3 до 100 символов"}), 400
    if category not in ("Стрижки", "Борода", "Комплексы", "Уход"):
        return jsonify({"error": "Выберите корректную категорию"}), 400

    try:
        price = float(data.get("price", 0))
        duration_min = int(data.get("duration_min", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректная цена или длительность"}), 400

    svc_id, err = db.add_service(title, category, price, duration_min, description)
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True, "id": svc_id})


@app.route("/api/admin/services/<int:service_id>/price", methods=["POST"])
def api_admin_update_service_price(service_id):
    _, err_resp = _require_admin()
    if err_resp:
        return err_resp
    data = request.get_json(silent=True) or {}
    try:
        price = float(data.get("price", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Некорректная цена"}), 400
    ok, err = db.update_service_price(service_id, price)
    if not ok:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5000)
