import os
from datetime import datetime, timedelta
import pyodbc


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DB = os.path.join(os.path.dirname(BASE_DIR), "barbershop.accdb")
LOCAL_DB = os.path.join(BASE_DIR, "barbershop.accdb")
DB_PATH = ROOT_DB if os.path.exists(ROOT_DB) else LOCAL_DB


def get_connection():
    conn_str = (
        r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
        f"DBQ={os.path.abspath(DB_PATH)};"
    )
    return pyodbc.connect(conn_str)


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


def get_barbers():
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT [КодМастера], [ФИО], [Специализация], [СтажЛет], [Описание], [Активен] "
            "FROM [Мастера] WHERE [Активен] = True ORDER BY [КодМастера]"
        )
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
        return [_row_to_dict(cur, r) for r in cur.fetchall()]


def authenticate_user(phone: str, password: str):
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT [КодКлиента], [ФИО], [Телефон], [Email], [Роль] "
            "FROM [Клиенты] WHERE [Телефон] = ? AND [Пароль] = ?",
            (phone.strip(), password),
        )
        row = cur.fetchone()
        return _row_to_dict(cur, row) if row else None


def register_user(full_name: str, phone: str, email: str, password: str):
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [КодКлиента] FROM [Клиенты] WHERE [Телефон] = ?", (phone.strip(),))
        if cur.fetchone():
            return None, "Пользователь с таким телефоном уже зарегистрирован"

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "INSERT INTO [Клиенты] ([ФИО], [Телефон], [Email], [Пароль], [Роль], [ДатаРегистрации]) "
            "VALUES (?, ?, ?, ?, 'клиент', ?)",
            (full_name.strip(), phone.strip(), email.strip(), password, now_str),
        )
        new_id = cur.execute("SELECT @@IDENTITY").fetchone()[0]
        conn.commit()
        return {
            "КодКлиента": int(new_id),
            "ФИО": full_name.strip(),
            "Телефон": phone.strip(),
            "Email": email.strip(),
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


def create_appointment(client_id: int, barber_id: int, visit_date: str, start_time: str, service_ids: list[int], comment: str = ""):
    if not service_ids:
        return None, "Выберите хотя бы одну услугу"

    with get_connection() as conn:
        cur = conn.cursor()
        placeholders = ",".join("?" for _ in service_ids)
        cur.execute(
            f"SELECT [КодУслуги], [Цена], [ДлительностьМин] FROM [Услуги] WHERE [КодУслуги] IN ({placeholders})",
            tuple(service_ids),
        )
        services = cur.fetchall()
        if not services:
            return None, "Услуги не найдены"

        total_price = sum(float(s[1]) for s in services)
        total_min = sum(int(s[2]) for s in services)

        start_dt = datetime.strptime(start_time, "%H:%M")
        end_time = (start_dt + timedelta(minutes=total_min)).strftime("%H:%M")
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


def update_appointment_status(appt_id: int, new_status: str, client_id=None, is_admin: bool = False):
    allowed = {"ожидает", "подтверждена", "выполнена", "отменена"}
    if new_status not in allowed:
        return False, "Недопустимый статус"

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT [КодКлиента] FROM [Записи] WHERE [КодЗаписи] = ?", (appt_id,))
        row = cur.fetchone()
        if not row:
            return False, "Запись не найдена"
        if not is_admin and (row[0] != client_id or new_status != "отменена"):
            return False, "Недостаточно прав"

        cur.execute("UPDATE [Записи] SET [Статус] = ? WHERE [КодЗаписи] = ?", (new_status, appt_id))
        conn.commit()
        return True, None


def add_review(appt_id: int, client_id: int, rating: int, text: str):
    if rating < 1 or rating > 5:
        return False, "Оценка должна быть от 1 до 5"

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
            (appt_id, client_id, row[1], rating, text.strip(), now_str),
        )
        conn.commit()
        return True, None
