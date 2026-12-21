import os
FIX = os.path.join(os.path.dirname(__file__), "data_gs1.xlsx")


def test_gs1_import(tmp_path):
    from sales import db, services as sv
    from sqlalchemy import select, func
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    from sales.models import Item
    with db.session() as s:
        s.add_all([Item(code="W5025220711V", name="بلاط قديم", size=""), Item(code="10311", name="", size="")]); s.commit()
    r = sv.import_gs1(FIX, apply=False)
    assert r["updated"] == 2 and r["skipped"] >= 1 and any("من غير كود صنف" in e for e in r["errors"])
    sv.import_gs1(FIX, apply=True)
    with db.session() as s:
        a = s.scalar(select(Item).where(Item.code == "W5025220711V")); b = s.scalar(select(Item).where(Item.code == "10311"))
        assert a.gs1 == "6221261000019" and a.name == "بلاط قديم"      # الاسم القديم ما اتغيرش
        assert b.gs1 == "6221261000026" and b.name and b.size == "50×25"  # الفاضي اتملا
        assert s.scalar(select(func.count(Item.id))) == 2                # مفيش أصناف جديدة
    # مرة تانية: نفس الباركود موجود = «نفسه»، مفيش تحديث
    r2 = sv.import_gs1(FIX, apply=True); assert r2["same"] == 2 and r2["updated"] == 0
