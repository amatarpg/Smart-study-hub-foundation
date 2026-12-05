"""Seed demo data for local trying-out: one school, admin/teacher/students,
an academic year with the current semester, two classes, and enrollments.

Idempotent: re-running exits cleanly if the demo school already exists.

Usage:
    DEMO_PASSWORD=<password> uv run python scripts/seed_demo.py
"""

import asyncio
import os
import secrets
import sys
import uuid
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from studyhub.core.config import Settings
from studyhub.core.security import password_hasher

DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)

SCHOOL_ID = uuid.uuid5(uuid.NAMESPACE_URL, "sshf-demo-school")
YEAR_ID = uuid.uuid5(uuid.NAMESPACE_URL, "sshf-demo-year-2026")
USERS = {
    name: uuid.uuid5(uuid.NAMESPACE_URL, f"sshf-demo-user-{name}")
    for name in ("admin", "teacher", "s1", "s2", "s3", "s4")
}
CLASSES = {name: uuid.uuid5(uuid.NAMESPACE_URL, f"sshf-demo-class-{name}") for name in ("7a", "8b")}
STUDENTS = ("s1", "s2", "s3", "s4")


async def main() -> None:
    settings = Settings()  # reads .env
    engine = create_async_engine(settings.database_url.get_secret_value())

    async with engine.begin() as conn:
        exists = await conn.scalar(text("select 1 from schools where id = :id"), {"id": SCHOOL_ID})
        if exists:
            print("Demo data already present; nothing to do.")
            return

        school_id = str(SCHOOL_ID)
        await conn.execute(
            text(
                "insert into schools (id, code, name, level) "
                "values (:id, 'DEMO', 'SMA Demo SSHF', 'SMA')"
            ),
            {"id": school_id},
        )

        pw_hash = password_hasher.hash(DEMO_PASSWORD)
        people = [
            ("admin", "Admin Demo", True),
            ("teacher", "Bu Sari Guru", False),
            ("s1", "Andi Pratama", False),
            ("s2", "Bella Wijaya", False),
            ("s3", "Citra Lestari", False),
            ("s4", "Dimas Saputra", False),
        ]
        for name, full_name, platform_admin in people:
            await conn.execute(
                text(
                    "insert into users (id, email, full_name, password_hash, is_active,"
                    " is_platform_admin) values (:id, :email, :full_name, :pw, true, :pa)"
                ),
                {
                    "id": str(USERS[name]),
                    "email": f"{name}@demo.sshf",
                    "full_name": full_name,
                    "pw": pw_hash,
                    "pa": platform_admin,
                },
            )
            await conn.execute(
                text(
                    "insert into memberships (school_id, user_id, role) values (:sid, :uid, :role)"
                ),
                {
                    "sid": school_id,
                    "uid": str(USERS[name]),
                    "role": "admin"
                    if name == "admin"
                    else "teacher"
                    if name == "teacher"
                    else "student",
                },
            )
            await conn.execute(
                text(
                    "insert into member_profiles (id, school_id, user_id, full_name)"
                    " values (:id, :sid, :uid, :fn)"
                ),
                {
                    "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"sshf-demo-mp-{name}")),
                    "sid": school_id,
                    "uid": str(USERS[name]),
                    "fn": full_name,
                },
            )

        await conn.execute(
            text(
                "insert into teacher_profiles (id, school_id, user_id, employee_number,"
                " employment_type, qualification, joined_on)"
                " values (:id, :sid, :uid, 'G-001', 'permanent', 'S1 Matematika', '2024-07-15')"
            ),
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "sshf-demo-tp-teacher")),
                "sid": school_id,
                "uid": str(USERS["teacher"]),
            },
        )

        year_start = date.today().year
        await conn.execute(
            text(
                "insert into academic_years (id, school_id, year_start, description)"
                " values (:id, :sid, :y, 'Tahun ajaran demo')"
            ),
            {"id": str(YEAR_ID), "sid": school_id, "y": year_start},
        )

        period_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"sshf-demo-period-{year_start}-1"))
        await conn.execute(
            text(
                "insert into academic_periods (id, school_id, year_start, semester,"
                " starts_on, ends_on) values (:id, :sid, :y, 1, :from, :to)"
            ),
            {
                "id": period_id,
                "sid": school_id,
                "y": year_start,
                "from": date(year_start, 7, 1),
                "to": date(year_start, 12, 31),
            },
        )

        for name, grade in (("7a", 10), ("8b", 11)):
            await conn.execute(
                text(
                    "insert into school_classes (id, school_id, school_level, name,"
                    " grade_level) values (:id, :sid, 'SMA', :name, :grade)"
                ),
                {"id": str(CLASSES[name]), "sid": school_id, "name": name.upper(), "grade": grade},
            )

        for i, name in enumerate(STUDENTS, start=1):
            cls = CLASSES["7a"] if i <= 2 else CLASSES["8b"]
            uid = str(USERS[name])
            profile_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"sshf-demo-sp-{name}"))
            await conn.execute(
                text(
                    "insert into student_profiles (id, school_id, user_id,"
                    " student_number, school_level, graduation_grade, status,"
                    " admitted_on) values (:id, :sid, :uid, :num, 'SMA', 12, 'active',"
                    " current_date)"
                ),
                {
                    "id": profile_id,
                    "sid": school_id,
                    "uid": uid,
                    "num": f"2026{i:03d}",
                },
            )
            await conn.execute(
                text(
                    "insert into student_enrollments (id, school_id, student_id,"
                    " period_id, class_id) values (:id, :sid, :student, :pid, :cid)"
                ),
                {
                    "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"sshf-demo-enr-{name}")),
                    "sid": school_id,
                    "student": profile_id,
                    "pid": period_id,
                    "cid": str(cls),
                },
            )

    await engine.dispose()
    print(
        "Seeded: SMA Demo SSHF, admin/teacher/4 students, year"
        f" {date.today().year}, 2 classes with enrollments."
    )
    print(
        "Password for all demo accounts is taken from DEMO_PASSWORD"
        " (or a random one was generated); login works only after"
        " email+password auth is configured."
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001
        print(f"seed failed: {exc}", file=sys.stderr)
        raise
