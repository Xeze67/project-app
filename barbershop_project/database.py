import os
import re
from datetime import datetime, timedelta
import pyodbc
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "barbershop.accdb")


def get_connection():
    db_file = os.path.abspath(DB_PATH)
    if not os.path.exists(db_file):
        raise RuntimeError(f"Файл базы данных не найден: {db_file}")
    conn_str = (
        r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
        f"DBQ={db_file};"
    )
    try:
        return pyodbc.connect(conn_str)
    except pyodbc.Error as exc:
        raise RuntimeError(
            "Не удалось подключиться к базе MS Access. "
            "Убедитесь, что установлен Microsoft Access Database Engine (ODBC)."
        ) from exc


def _row_to_dict(cursor, row):
    cols = [col[0] for col in cursor.description]
    item = {}
    for col, val in zip(cols, row):
        if isinstance(val, datetime):
            item[col] = val.strftime("%Y-%m-%d %H:%M")
        elif hasattr(val, "quantize"):
            item[col] = float(val)
        else:
            item[col] = val
    return item


def get_services():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT [КодУслуги], [Название], [Категория], [Цена], [ДлительностьМин], [Описание] "
            "FROM [Услуги] ORDER BY [Категория], [Цена]"
        )
        return [_row_to_dict(cur, r) for r in cur.fetchall()]


def get_service_by_id(service_id):
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT [КодУслуги], [Название], [Категория], [Цена], [ДлительностьМин], [Описание] "
            "FROM [Услуги] WHERE [КодУслуги] = ?",
            (service_id,),
        )
        row = cur.fetchone()
        return _row_to_dict(cur, row) if row else None


def get_barbers(include_inactive=False):
    with get_connection() as conn:
        cur = conn.cursor()
        sql = (
            "SELECT [КодМастера], [ФИО], [Специализация], [СтажЛет], [Описание], [Активен] "
            "FROM [Мастера]"
        )
        if not include_inactive:
            sql += " WHERE [Активен] = True"
        sql += " ORDER BY [КодМастера]"
        cur.execute(sql)
        barbers = [_row_to_dict(cur, r) for r in cur.fetchall()]

        cur.execute(
            "SELECT [КодМастера], [ДеньНедели], [ВремяНачала], [ВремяКонца] "
            "FROM [ГрафикМастеров] WHERE [РабочийДень] = True ORDER BY [ДеньНедели]"
        )
        sched_rows = cur.fetchall()

        day_names = {1: "Пн", 2: "Вт", 3: "Ср", 4: "Чт", 5: "Пт", 6: "Сб", 7: "Вс"}
        sched_map = {}
        for mid, day, t_start, t_end in sched_rows:
            sched_map.setdefault(mid, []).append(f"{day_names.get(day, day)} ({t_start}-{t_end})")

        for b in barbers:
            b["График"] = ", ".join(sched_map.get(b["КодМастера"], []))
        return barbers


def _short_client_name(full_name):
    parts = str(full_name or "").split()
    if len(parts) >= 2:
        return f"{parts[1][0].upper()}.{parts[0]}"
    return full_name


def get_reviews():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT o.[КодОтзыва], o.[Оценка], o.[ТекстОтзыва], o.[ДатаОтзыва],
                   k.[ФИО] AS [Клиент], m.[ФИО] AS [Мастер]
            FROM ([Отзывы] o
            INNER JOIN [Клиенты] k ON o.[КодКлиента] = k.[КодКлиента])
            INNER JOIN [Мастера] m ON o.[КодМастера] = m.[КодМастера]
            ORDER BY o.[ДатаОтзыва] DESC
            """
        )
        rows = [_row_to_dict(cur, r) for r in cur.fetchall()]
        for item in rows:
            item["Клиент"] = _short_client_name(item.get("Клиент", ""))
        return rows


def authenticate_user(phone, password):
    login = phone.strip()
    digits = re.sub(r"[\s\-\(\)]", "", login)
    if re.fullmatch(r"8\d{10}", digits):
        login = "+7" + digits[1:]
    elif re.fullmatch(r"\+7\d{10}", digits):
        login = digits

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT [КодКлиента], [ФИО], [Телефон], [Email], [Роль], [Пароль] "
            "FROM [Клиенты] WHERE [Телефон] = ?",
            (login,),
        )
        row = cur.fetchone()
        if not row:
            return None
        user = _row_to_dict(cur, row)
        stored_hash = user.pop("Пароль", "")
        if not stored_hash or not check_password_hash(stored_hash, password):
            return None
        return user


def register_user(full_name, phone, email, password):
    phone_clean = phone.strip()
    email_clean = email.strip().lower()
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [КодКлиента] FROM [Клиенты] WHERE [Телефон] = ?", (phone_clean,))
        if cur.fetchone():
            return None, "Пользователь с таким телефоном уже зарегистрирован"

        cur.execute("SELECT [КодКлиента] FROM [Клиенты] WHERE LCASE([Email]) = ?", (email_clean,))
        if cur.fetchone():
            return None, "Пользователь с таким email уже зарегистрирован"

        now_str = datetime.now().strftime("%Y-%m-%d")
        password_hash = generate_password_hash(password)
        cur.execute(
            "INSERT INTO [Клиенты] ([ФИО], [Телефон], [Email], [Пароль], [Роль], [ДатаРегистрации]) "
            "VALUES (?, ?, ?, ?, 'клиент', ?)",
            (full_name.strip(), phone_clean, email_clean, password_hash, now_str),
        )
        new_id = cur.execute("SELECT @@IDENTITY").fetchone()[0]
        conn.commit()
        return {
            "КодКлиента": int(new_id),
            "ФИО": full_name.strip(),
            "Телефон": phone_clean,
            "Email": email_clean,
            "Роль": "клиент",
        }, None


def get_appointments(client_id=None):
    with get_connection() as conn:
        cur = conn.cursor()
        sql = """
            SELECT z.[КодЗаписи], z.[КодКлиента], z.[КодМастера],
                   k.[ФИО] AS [Клиент], k.[Телефон],
                   m.[ФИО] AS [Мастер],
                   z.[ДатаВизита], z.[ВремяНачала], z.[ВремяОкончания],
                   z.[Статус], z.[ИтоговаяСумма], z.[Комментарий]
            FROM ([Записи] z
            INNER JOIN [Клиенты] k ON z.[КодКлиента] = k.[КодКлиента])
            INNER JOIN [Мастера] m ON z.[КодМастера] = m.[КодМастера]
        """
        params = ()
        if client_id is not None:
            sql += " WHERE z.[КодКлиента] = ?"
            params = (client_id,)
        sql += " ORDER BY z.[ДатаВизита] DESC, z.[ВремяНачала] DESC"

        cur.execute(sql, params)
        appts = [_row_to_dict(cur, r) for r in cur.fetchall()]

        cur.execute(
            """
            SELECT uvz.[КодЗаписи], u.[Название]
            FROM [УслугиВЗаписи] uvz
            INNER JOIN [Услуги] u ON uvz.[КодУслуги] = u.[КодУслуги]
            """
        )
        svc_map = {}
        for z_id, svc_name in cur.fetchall():
            svc_map.setdefault(z_id, []).append(svc_name)

        cur.execute("SELECT [КодЗаписи] FROM [Отзывы]")
        reviewed_ids = {r[0] for r in cur.fetchall()}

        for a in appts:
            if isinstance(a["ДатаВизита"], str) and " " in a["ДатаВизита"]:
                a["ДатаВизита"] = a["ДатаВизита"].split(" ")[0]
            a["Услуги"] = ", ".join(svc_map.get(a["КодЗаписи"], []))
            a["ЕстьОтзыв"] = a["КодЗаписи"] in reviewed_ids
        return appts


def _check_barber_schedule(cur, barber_id, visit_dt, start_time, end_time):
    day_of_week = visit_dt.isoweekday()
    cur.execute(
        "SELECT [ВремяНачала], [ВремяКонца], [РабочийДень] "
        "FROM [ГрафикМастеров] WHERE [КодМастера] = ? AND [ДеньНедели] = ?",
        (barber_id, day_of_week),
    )
    sched = cur.fetchone()
    if not sched or not sched[2]:
        return "Мастер не работает в выбранный день недели"
    if start_time < sched[0] or end_time > sched[1]:
        return f"Выберите время в рамках смены мастера: с {sched[0]} до {sched[1]}"
    return None


def create_appointment(client_id, barber_id, visit_date, start_time, service_ids, comment=""):
    unique_service_ids = list(dict.fromkeys(service_ids))
    if not unique_service_ids:
        return None, "Выберите хотя бы одну услугу"
    if len(comment.strip()) > 255:
        return None, "Комментарий не должен превышать 255 символов"

    try:
        visit_dt = datetime.strptime(visit_date, "%Y-%m-%d").date()
        start_dt = datetime.strptime(f"{visit_date} {start_time}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None, "Некорректный формат даты или времени"

    if start_dt <= datetime.now():
        return None, "Нельзя записаться на прошедшую дату или время"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [Активен] FROM [Мастера] WHERE [КодМастера] = ?", (barber_id,))
        barber_row = cur.fetchone()
        if not barber_row or not barber_row[0]:
            return None, "Выбранный мастер недоступен"

        placeholders = ",".join("?" for _ in unique_service_ids)
        cur.execute(
            f"SELECT [КодУслуги], [Цена], [ДлительностьМин] FROM [Услуги] WHERE [КодУслуги] IN ({placeholders})",
            tuple(unique_service_ids),
        )
        services = cur.fetchall()
        if len(services) != len(unique_service_ids):
            return None, "Некоторые из выбранных услуг не найдены"

        total_price = sum(float(s[1]) for s in services)
        total_min = sum(int(s[2]) for s in services)

        end_dt = start_dt + timedelta(minutes=total_min)
        if end_dt.date() != visit_dt:
            return None, "Запись не может переходить на следующий день"
        end_time = end_dt.strftime("%H:%M")

        sched_err = _check_barber_schedule(cur, barber_id, visit_dt, start_time, end_time)
        if sched_err:
            return None, sched_err

        cur.execute(
            "SELECT [ВремяНачала], [ВремяОкончания] FROM [Записи] "
            "WHERE [КодМастера] = ? AND [ДатаВизита] = ? AND [Статус] IN ('ожидает', 'подтверждена')",
            (barber_id, visit_date),
        )
        for ex_start, ex_end in cur.fetchall():
            if ex_start < end_time and start_time < ex_end:
                return None, f"Время пересекается с другой записью ({ex_start}–{ex_end})"

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "INSERT INTO [Записи] ([КодКлиента], [КодМастера], [ДатаВизита], [ВремяНачала], [ВремяОкончания], [Статус], [ИтоговаяСумма], [Комментарий], [ДатаСоздания]) "
            "VALUES (?, ?, ?, ?, ?, 'ожидает', ?, ?, ?)",
            (client_id, barber_id, visit_date, start_time, end_time, total_price, comment.strip(), now_str),
        )
        appt_id = int(cur.execute("SELECT @@IDENTITY").fetchone()[0])

        for svc_id, svc_price, _ in services:
            cur.execute(
                "INSERT INTO [УслугиВЗаписи] ([КодЗаписи], [КодУслуги], [ЦенаПриЗаписи]) VALUES (?, ?, ?)",
                (appt_id, svc_id, float(svc_price)),
            )

        conn.commit()
        return appt_id, None


def update_appointment_status(appt_id, new_status, client_id=None, is_admin=False):
    allowed = {"ожидает", "подтверждена", "выполнена", "отменена"}
    if new_status not in allowed:
        return False, "Недопустимый статус"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [КодКлиента], [Статус] FROM [Записи] WHERE [КодЗаписи] = ?", (appt_id,))
        row = cur.fetchone()
        if not row:
            return False, "Запись не найдена"
        if not is_admin:
            if row[0] != client_id or new_status != "отменена":
                return False, "Недостаточно прав"
            if row[1] not in ("ожидает", "подтверждена"):
                return False, "Эту запись уже нельзя отменить"

        cur.execute("UPDATE [Записи] SET [Статус] = ? WHERE [КодЗаписи] = ?", (new_status, appt_id))
        conn.commit()
        return True, None


def update_appointment_details(appt_id, barber_id, visit_date, start_time, status, comment=""):
    allowed = {"ожидает", "подтверждена", "выполнена", "отменена"}
    if status not in allowed:
        return False, "Недопустимый статус"
    if len(comment.strip()) > 255:
        return False, "Комментарий не должен превышать 255 символов"

    try:
        visit_dt = datetime.strptime(visit_date, "%Y-%m-%d").date()
        start_dt = datetime.strptime(f"{visit_date} {start_time}", "%Y-%m-%d %H:%M")
    except ValueError:
        return False, "Некорректный формат даты или времени"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [КодЗаписи] FROM [Записи] WHERE [КодЗаписи] = ?", (appt_id,))
        if not cur.fetchone():
            return False, "Запись не найдена"

        cur.execute("SELECT [Активен] FROM [Мастера] WHERE [КодМастера] = ?", (barber_id,))
        barber_row = cur.fetchone()
        if not barber_row or not barber_row[0]:
            return False, "Выбранный мастер недоступен"

        cur.execute(
            """
            SELECT SUM(u.[ДлительностьМин])
            FROM [УслугиВЗаписи] uvz
            INNER JOIN [Услуги] u ON uvz.[КодУслуги] = u.[КодУслуги]
            WHERE uvz.[КодЗаписи] = ?
            """,
            (appt_id,),
        )
        total_min = int(cur.fetchone()[0] or 30)
        end_dt = start_dt + timedelta(minutes=total_min)
        if end_dt.date() != visit_dt:
            return False, "Запись не может переходить на следующий день"
        end_time = end_dt.strftime("%H:%M")

        if status in ("ожидает", "подтверждена"):
            sched_err = _check_barber_schedule(cur, barber_id, visit_dt, start_time, end_time)
            if sched_err:
                return False, sched_err

            cur.execute(
                "SELECT [ВремяНачала], [ВремяОкончания] FROM [Записи] "
                "WHERE [КодМастера] = ? AND [ДатаВизита] = ? AND [КодЗаписи] <> ? AND [Статус] IN ('ожидает', 'подтверждена')",
                (barber_id, visit_date, appt_id),
            )
            for ex_start, ex_end in cur.fetchall():
                if ex_start < end_time and start_time < ex_end:
                    return False, f"Время пересекается с другой записью ({ex_start}–{ex_end})"

        cur.execute(
            "UPDATE [Записи] SET [КодМастера] = ?, [ДатаВизита] = ?, [ВремяНачала] = ?, [ВремяОкончания] = ?, [Статус] = ?, [Комментарий] = ? "
            "WHERE [КодЗаписи] = ?",
            (barber_id, visit_date, start_time, end_time, status, comment.strip(), appt_id),
        )
        conn.commit()
        return True, None


def add_review(appt_id, client_id, rating, text):
    if rating < 1 or rating > 5:
        return False, "Оценка должна быть от 1 до 5"
    text_clean = text.strip()
    if len(text_clean) < 3:
        return False, "Напишите текст отзыва (минимум 3 символа)"
    if len(text_clean) > 1000:
        return False, "Текст отзыва слишком длинный"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT [КодКлиента], [КодМастера], [Статус] FROM [Записи] WHERE [КодЗаписи] = ?",
            (appt_id,),
        )
        row = cur.fetchone()
        if not row:
            return False, "Запись не найдена"
        if row[0] != client_id:
            return False, "Нельзя оставить отзыв на чужую запись"
        if row[2] != "выполнена":
            return False, "Отзыв можно оставить только после выполнения записи"

        cur.execute("SELECT [КодОтзыва] FROM [Отзывы] WHERE [КодЗаписи] = ?", (appt_id,))
        if cur.fetchone():
            return False, "Отзыв по этой записи уже оставлен"

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "INSERT INTO [Отзывы] ([КодЗаписи], [КодКлиента], [КодМастера], [Оценка], [ТекстОтзыва], [ДатаОтзыва]) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (appt_id, client_id, row[1], rating, text_clean, now_str),
        )
        conn.commit()
        return True, None


def get_admin_stats():
    with get_connection() as conn:
        cur = conn.cursor()
        total = cur.execute("SELECT COUNT(*) FROM [Записи]").fetchone()[0]
        pending = cur.execute("SELECT COUNT(*) FROM [Записи] WHERE [Статус] = 'ожидает'").fetchone()[0]
        completed = cur.execute("SELECT COUNT(*) FROM [Записи] WHERE [Статус] = 'выполнена'").fetchone()[0]
        revenue = cur.execute(
            "SELECT SUM([ИтоговаяСумма]) FROM [Записи] WHERE [Статус] = 'выполнена'"
        ).fetchone()[0]
        clients_count = cur.execute("SELECT COUNT(*) FROM [Клиенты] WHERE [Роль] = 'клиент'").fetchone()[0]
        return {
            "total_appointments": int(total or 0),
            "pending_appointments": int(pending or 0),
            "completed_appointments": int(completed or 0),
            "revenue": float(revenue or 0),
            "clients_count": int(clients_count or 0),
        }


def get_clients():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT k.[КодКлиента], k.[ФИО], k.[Телефон], k.[Email], k.[ДатаРегистрации],
                   (SELECT COUNT(*) FROM [Записи] z WHERE z.[КодКлиента] = k.[КодКлиента]) AS [Записей]
            FROM [Клиенты] k
            WHERE k.[Роль] = 'клиент'
            ORDER BY k.[КодКлиента] DESC
            """
        )
        rows = [_row_to_dict(cur, r) for r in cur.fetchall()]
        for item in rows:
            if isinstance(item.get("ДатаРегистрации"), str) and " " in item["ДатаРегистрации"]:
                item["ДатаРегистрации"] = item["ДатаРегистрации"].split(" ")[0]
        return rows


def add_barber(full_name, specialization, experience_years, bio, work_days, start_time, end_time):
    if not work_days:
        return None, "Выберите хотя бы один рабочий день"
    if start_time >= end_time:
        return None, "Время начала смены должно быть меньше времени окончания"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO [Мастера] ([ФИО], [Специализация], [СтажЛет], [Описание], [Активен]) "
            "VALUES (?, ?, ?, ?, True)",
            (full_name.strip(), specialization.strip(), experience_years, bio.strip()),
        )
        barber_id = int(cur.execute("SELECT @@IDENTITY").fetchone()[0])

        for day in sorted(set(work_days)):
            if 1 <= day <= 7:
                cur.execute(
                    "INSERT INTO [ГрафикМастеров] ([КодМастера], [ДеньНедели], [ВремяНачала], [ВремяКонца], [РабочийДень]) "
                    "VALUES (?, ?, ?, ?, True)",
                    (barber_id, day, start_time, end_time),
                )
        conn.commit()
        return barber_id, None


def toggle_barber_active(barber_id, active):
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [КодМастера] FROM [Мастера] WHERE [КодМастера] = ?", (barber_id,))
        if not cur.fetchone():
            return False, "Мастер не найден"
        cur.execute("UPDATE [Мастера] SET [Активен] = ? WHERE [КодМастера] = ?", (bool(active), barber_id))
        conn.commit()
        return True, None


def add_service(title, category, price, duration_min, description):
    if price <= 0:
        return None, "Цена должна быть больше 0"
    if duration_min < 10 or duration_min > 300:
        return None, "Длительность должна быть от 10 до 300 минут"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO [Услуги] ([Название], [Категория], [Цена], [ДлительностьМин], [Описание]) "
            "VALUES (?, ?, ?, ?, ?)",
            (title.strip(), category.strip(), float(price), int(duration_min), description.strip()),
        )
        svc_id = int(cur.execute("SELECT @@IDENTITY").fetchone()[0])
        conn.commit()
        return svc_id, None


def update_service_price(service_id, new_price):
    if new_price <= 0:
        return False, "Цена должна быть больше 0"
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [КодУслуги] FROM [Услуги] WHERE [КодУслуги] = ?", (service_id,))
        if not cur.fetchone():
            return False, "Услуга не найдена"
        cur.execute("UPDATE [Услуги] SET [Цена] = ? WHERE [КодУслуги] = ?", (float(new_price), service_id))
        conn.commit()
        return True, None
