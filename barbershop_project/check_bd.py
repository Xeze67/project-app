import os
import pyodbc

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DB = os.path.join(os.path.dirname(BASE_DIR), "barbershop.accdb")
LOCAL_DB = os.path.join(BASE_DIR, "barbershop.accdb")
DB_PATH = ROOT_DB if os.path.exists(ROOT_DB) else LOCAL_DB


def main():
    conn_str = (
        r"DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};"
        f"DBQ={os.path.abspath(DB_PATH)};"
    )
    conn = pyodbc.connect(conn_str)
    cur = conn.cursor()
    tables = [r.table_name for r in cur.tables(tableType="TABLE").fetchall()]
    print("Таблицы:", tables)
    for t in tables:
        cnt = cur.execute(f"SELECT COUNT(*) FROM [{t}]").fetchone()[0]
        print(f"  {t}: {cnt}")
    conn.close()


if __name__ == "__main__":
    main()
