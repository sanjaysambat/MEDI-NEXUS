"""Run against a real Postgres test DB (exclusion constraints need it)."""
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from modules.appointments import service

def _book(SessionLocal, patient, doctor_id, start):
    with SessionLocal() as db:
        try:
            service.book(db, patient, doctor_id, start, "CONSULTATION", None, lambda *a: None, lambda *a: None)
            return "ok"
        except HTTPException as e:
            return e.status_code

def test_double_booking_prevented(SessionLocal, doctor, patients, open_slot_start):
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda p: _book(SessionLocal, p, doctor.id, open_slot_start), patients[:8]))
    assert res.count("ok") == 1
    assert res.count(409) == 7
