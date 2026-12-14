import os
from flask import Flask, jsonify, render_template, request, session
import database as db

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "barbershop-local-key-2026")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/services")
def api_services():
    return jsonify(db.get_services())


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

    data = request.get_json(silent=True) or {}
    appt_id = int(data.get("appointment_id", 0))
    rating = int(data.get("rating", 5))
    text = data.get("text", "")

    ok, err = db.add_review(appt_id, user["КодКлиента"], rating, text)
    if not ok:
        return jsonify({"error": err}), 400
    return jsonify({"ok": True})


@app.route("/api/me")
def api_me():
    return jsonify({"user": session.get("user")})


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    phone = data.get("phone", "")
    password = data.get("password", "")
    user = db.authenticate_user(phone, password)
    if not user:
        return jsonify({"error": "Неверный телефон или пароль"}), 401
    session["user"] = user
    return jsonify({"user": user})


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    full_name = data.get("full_name", "").strip()
    phone = data.get("phone", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "")

    if not full_name or not phone or not password:
        return jsonify({"error": "Заполните ФИО, телефон и пароль"}), 400

    user, err = db.register_user(full_name, phone, email, password)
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


if __name__ == "__main__":
    app.run(debug=True, port=5000)
