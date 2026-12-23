#!/usr/bin/env python3
"""Tulis status terfilter status.json ke endpoint publik Supabase.

Daftar putih field saja; kredensial lewat connector custom.supabase
(helper Management API), tidak ada secret di file ini.
"""
import json, os, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))
REF = "oqrfaytvgirmzadpwivk"
ALLOWED = {"id", "name", "role", "color", "status", "activity", "teams"}
STATUSES = {"kerja", "kolaborasi", "belajar", "santai"}

def esc(v):
    return "'" + str(v).replace("'", "''") + "'"

def main():
    data = json.load(open(os.path.join(BASE, "status.json")))
    rows = data["divisions"]
    updated = data["updated_at"]
    vals = []
    for d in rows:
        extra = set(d) - ALLOWED
        if extra:
            sys.exit(f"field di luar daftar putih: {extra}")
        if d["status"] not in STATUSES:
            sys.exit(f"status tidak dikenal: {d['status']}")
        vals.append("(%s,%s,%s,%s,%s,%s,%d,%s)" % (
            esc(d["id"]), esc(d["name"]), esc(d["role"]), esc(d["color"]),
            esc(d["status"]), esc(d["activity"]), int(d["teams"]), esc(updated)))
    sql = ("insert into public.kantor_status_publik "
           "(id,name,role,color,status,activity,teams,updated_at) values "
           + ",".join(vals) +
           " on conflict (id) do update set name=excluded.name,role=excluded.role,"
           "color=excluded.color,status=excluded.status,activity=excluded.activity,"
           "teams=excluded.teams,updated_at=excluded.updated_at;")
    sql_path = "/tmp/kantor_status_upsert.sql"
    open(sql_path, "w").write(sql)
    helper = os.path.expanduser(
        "~/workspace/custom-connectors/custom.supabase/bin/supabase_mgmt.py")
    r = subprocess.run([sys.executable, helper, "query", "--ref", REF,
                        "--file", sql_path], capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    sys.exit(r.returncode)

if __name__ == "__main__":
    main()
