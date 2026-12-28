"""Dump schema + light tables of the official lightlayer DB (read-only).
Usage: python -I db_dump.py <copy-of-lightlayer_v1.data>"""
import sqlite3, sys

con = sqlite3.connect("file:%s?mode=ro" % sys.argv[1].replace("\\", "/"), uri=True)
cur = con.cursor()
print("== schema")
for name, sql in cur.execute("select name, sql from sqlite_master order by name"):
    print(sql)
print("\n== row counts")
for (name,) in cur.execute("select name from sqlite_master where type='table'").fetchall():
    print("  %-28s %d" % (name, cur.execute("select count(*) from [%s]" % name).fetchone()[0]))
for t in ("t_light_data", "t_profile_data", "t_musiclayer_data", "t_configdata", "t_config_data"):
    try:
        rows = cur.execute("select * from [%s]" % t).fetchmany(80)
    except Exception as e:
        print("\n==", t, "ERR", e)
        continue
    print("\n==", t)
    for r in rows:
        print("  ", r)
cols = [r[1] for r in cur.execute("pragma table_info(t_key_light_data)")]
print("\n== t_key_light_data columns:", cols)
n = cur.execute("select count(distinct light_id) from t_key_light_data").fetchone()
print("distinct light_id:", n)
for r in cur.execute("select * from t_key_light_data order by rowid limit 12"):
    print("  ", r)
