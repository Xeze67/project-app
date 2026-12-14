import os
import win32com.client
import pyodbc

DB_PATH = os.path.abspath("barbershop.accdb")
CONN_STR = (
    r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
    f"DBQ={DB_PATH};"
)


def create_empty_accdb(path: str) -> None:
    if os.path.exists(path):
        os.remove(path)
    catalog = win32com.client.Dispatch("ADOX.Catalog")
    catalog.Create(f"Provider=Microsoft.ACE.OLEDB.12.0;Data Source={path};")
    catalog = None


def create_tables(cursor) -> None:
    cursor.execute("""
        CREATE TABLE [Клиенты] (
            [КодКлиента] COUNTER PRIMARY KEY,
            [ФИО] TEXT(100) NOT NULL,
            [Телефон] TEXT(20) NOT NULL UNIQUE,
            [Email] TEXT(100),
            [Пароль] TEXT(100) NOT NULL,
            [Роль] TEXT(20) NOT NULL,
            [ДатаРегистрации] DATETIME
        )
    """)

    cursor.execute("""
        CREATE TABLE [Мастера] (
            [КодМастера] COUNTER PRIMARY KEY,
            [ФИО] TEXT(100) NOT NULL,
            [Специализация] TEXT(50) NOT NULL,
            [СтажЛет] INTEGER NOT NULL,
            [Описание] LONGTEXT,
            [Активен] YESNO NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE [Услуги] (
            [КодУслуги] COUNTER PRIMARY KEY,
            [Название] TEXT(100) NOT NULL,
            [Категория] TEXT(50) NOT NULL,
            [Цена] CURRENCY NOT NULL,
            [ДлительностьМин] INTEGER NOT NULL,
            [Описание] LONGTEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE [ГрафикМастеров] (
            [КодГрафика] COUNTER PRIMARY KEY,
            [КодМастера] LONG NOT NULL,
            [ДеньНедели] INTEGER NOT NULL,
            [ВремяНачала] TEXT(5) NOT NULL,
            [ВремяКонца] TEXT(5) NOT NULL,
            [РабочийДень] YESNO NOT NULL,
            CONSTRAINT [FK_График_Мастер] FOREIGN KEY ([КодМастера])
                REFERENCES [Мастера] ([КодМастера])
        )
    """)

    cursor.execute("""
        CREATE TABLE [Записи] (
            [КодЗаписи] COUNTER PRIMARY KEY,
            [КодКлиента] LONG NOT NULL,
            [КодМастера] LONG NOT NULL,
            [ДатаВизита] DATETIME NOT NULL,
            [ВремяНачала] TEXT(5) NOT NULL,
            [ВремяОкончания] TEXT(5) NOT NULL,
            [Статус] TEXT(30) NOT NULL,
            [ИтоговаяСумма] CURRENCY NOT NULL,
            [Комментарий] TEXT(255),
            [ДатаСоздания] DATETIME,
            CONSTRAINT [FK_Записи_Клиент] FOREIGN KEY ([КодКлиента])
                REFERENCES [Клиенты] ([КодКлиента]),
            CONSTRAINT [FK_Записи_Мастер] FOREIGN KEY ([КодМастера])
                REFERENCES [Мастера] ([КодМастера])
        )
    """)

    cursor.execute("""
        CREATE TABLE [УслугиВЗаписи] (
            [КодЗаписи] LONG NOT NULL,
            [КодУслуги] LONG NOT NULL,
            [ЦенаПриЗаписи] CURRENCY NOT NULL,
            CONSTRAINT [PK_УслугиВЗаписи] PRIMARY KEY ([КодЗаписи], [КодУслуги]),
            CONSTRAINT [FK_УВЗ_Запись] FOREIGN KEY ([КодЗаписи])
                REFERENCES [Записи] ([КодЗаписи]),
            CONSTRAINT [FK_УВЗ_Услуга] FOREIGN KEY ([КодУслуги])
                REFERENCES [Услуги] ([КодУслуги])
        )
    """)

    cursor.execute("""
        CREATE TABLE [Отзывы] (
            [КодОтзыва] COUNTER PRIMARY KEY,
            [КодЗаписи] LONG NOT NULL UNIQUE,
            [КодКлиента] LONG NOT NULL,
            [КодМастера] LONG NOT NULL,
            [Оценка] INTEGER NOT NULL,
            [ТекстОтзыва] LONGTEXT,
            [ДатаОтзыва] DATETIME,
            CONSTRAINT [FK_Отзывы_Запись] FOREIGN KEY ([КодЗаписи])
                REFERENCES [Записи] ([КодЗаписи]),
            CONSTRAINT [FK_Отзывы_Клиент] FOREIGN KEY ([КодКлиента])
                REFERENCES [Клиенты] ([КодКлиента]),
            CONSTRAINT [FK_Отзывы_Мастер] FOREIGN KEY ([КодМастера])
                REFERENCES [Мастера] ([КодМастера])
        )
    """)


def seed_data(cursor) -> None:
    clients = [
        ("Администратор", "+79000000000", "admin@barber.ru", "admin123", "админ", "2026-09-01 10:00:00"),
        ("Иванов Алексей Сергеевич", "+79161112233", "alexey@mail.ru", "123456", "клиент", "2026-10-12 14:20:00"),
        ("Петров Дмитрий Андреевич", "+79263334455", "dmitry@yandex.ru", "123456", "клиент", "2026-11-03 18:10:00"),
        ("Соколов Максим Игоревич", "+79035556677", "max@gmail.com", "123456", "клиент", "2026-11-20 11:45:00"),
        ("Козлов Артём Владимирович", "+79157778899", "artem@mail.ru", "123456", "клиент", "2026-12-01 16:05:00"),
    ]
    cursor.executemany(
        "INSERT INTO [Клиенты] ([ФИО], [Телефон], [Email], [Пароль], [Роль], [ДатаРегистрации]) VALUES (?, ?, ?, ?, ?, ?)",
        clients,
    )

    barbers = [
        ("Морозов Даниил Олегович", "Топ-барбер", 6, "Специализируется на классических стрижках и фейде.", True),
        ("Волков Егор Викторович", "Бренд-барбер", 8, "Работает с любой длиной волос, оформление бороды опасной бритвой.", True),
        ("Новиков Кирилл Романович", "Барбер", 3, "Современные мужские стрижки, быстрый фейд и укладка.", True),
    ]
    cursor.executemany(
        "INSERT INTO [Мастера] ([ФИО], [Специализация], [СтажЛет], [Описание], [Активен]) VALUES (?, ?, ?, ?, ?)",
        barbers,
    )

    services = [
        ("Мужская стрижка", "Стрижки", 1500, 60, "Стрижка машинкой и ножницами, мытьё головы и укладка."),
        ("Стрижка машинкой", "Стрижки", 900, 30, "Стрижка под 1-2 насадки с окантовкой."),
        ("Моделирование бороды", "Борода", 1100, 45, "Коррекция формы бороды, бритьё контуров и уход маслом."),
        ("Королевское бритьё", "Борода", 1300, 45, "Распаривание горячим полотенцем и бритьё опасной бритвой."),
        ("Комплекс: стрижка + борода", "Комплексы", 2300, 90, "Полный уход: мужская стрижка и оформление бороды."),
        ("Укладка и камуфляж седины", "Уход", 1000, 30, "Тонирование седины и стайлинг."),
    ]
    cursor.executemany(
        "INSERT INTO [Услуги] ([Название], [Категория], [Цена], [ДлительностьМин], [Описание]) VALUES (?, ?, ?, ?, ?)",
        services,
    )

    schedules = []
    # 1: Пн-Пт, 2: Ср-Вс, 3: Пн, Вт, Чт, Пт, Сб
    patterns = {
        1: [1, 2, 3, 4, 5],
        2: [3, 4, 5, 6, 7],
        3: [1, 2, 4, 5, 6],
    }
    for barber_id, work_days in patterns.items():
        for day in range(1, 8):
            is_work = day in work_days
            schedules.append((barber_id, day, "10:00", "21:00", is_work))
    cursor.executemany(
        "INSERT INTO [ГрафикМастеров] ([КодМастера], [ДеньНедели], [ВремяНачала], [ВремяКонца], [РабочийДень]) VALUES (?, ?, ?, ?, ?)",
        schedules,
    )

    appointments = [
        (2, 1, "2026-12-05", "12:00", "13:30", "выполнена", 2300, "Покороче по бокам", "2026-12-03 15:00:00"),
        (3, 2, "2026-12-08", "15:00", "16:00", "выполнена", 1500, "", "2026-12-06 11:30:00"),
        (4, 3, "2026-12-10", "17:00", "17:45", "отменена", 1100, "Не успеваю с работы", "2026-12-09 09:15:00"),
        (5, 1, "2026-12-15", "14:00", "15:00", "подтверждена", 1500, "", "2026-12-13 19:40:00"),
        (2, 2, "2026-12-16", "18:00", "19:15", "ожидает", 2500, "Стрижка + камуфляж", "2026-12-14 10:05:00"),
    ]
    cursor.executemany(
        "INSERT INTO [Записи] ([КодКлиента], [КодМастера], [ДатаВизита], [ВремяНачала], [ВремяОкончания], [Статус], [ИтоговаяСумма], [Комментарий], [ДатаСоздания]) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        appointments,
    )

    appointment_services = [
        (1, 5, 2300),
        (2, 1, 1500),
        (3, 3, 1100),
        (4, 1, 1500),
        (5, 1, 1500),
        (5, 6, 1000),
    ]
    cursor.executemany(
        "INSERT INTO [УслугиВЗаписи] ([КодЗаписи], [КодУслуги], [ЦенаПриЗаписи]) VALUES (?, ?, ?)",
        appointment_services,
    )

    reviews = [
        (1, 2, 1, 5, "Отличная стрижка, всё чётко по времени.", "2026-12-05 16:20:00"),
        (2, 3, 2, 5, "Егор как всегда на уровне, рекомендую.", "2026-12-08 18:00:00"),
    ]
    cursor.executemany(
        "INSERT INTO [Отзывы] ([КодЗаписи], [КодКлиента], [КодМастера], [Оценка], [ТекстОтзыва], [ДатаОтзыва]) VALUES (?, ?, ?, ?, ?, ?)",
        reviews,
    )


def main() -> None:
    create_empty_accdb(DB_PATH)
    conn = pyodbc.connect(CONN_STR)
    try:
        cursor = conn.cursor()
        create_tables(cursor)
        seed_data(cursor)
        conn.commit()
    finally:
        conn.close()
    print(f"База данных создана: {DB_PATH}")


if __name__ == "__main__":
    main()
