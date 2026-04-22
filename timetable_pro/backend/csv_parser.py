"""csv_parser.py — Pandas-based CSV ingestion and validation for Timetable Pro."""

import pandas as pd
import io

REQUIRED_TEACHER_COLS = {'teacher_name', 'subject_name', 'type', 'year', 'hours_per_week'}
REQUIRED_ROOMS_COLS   = {'room_name', 'capacity', 'is_lab'}
VALID_TYPES  = {'Lecture', 'Lab'}
VALID_YEARS  = {'FE', 'SE', 'TE', 'BE'}


class CSVParseError(Exception):
    pass


def parse_teacher_load(file_content: bytes) -> list[dict]:
    """
    Parse teacher_load.csv.
    Expected columns: teacher_name, subject_name, type, year, section, hours_per_week
    section is optional (defaults to ALL).
    Returns list of dicts ready to insert into DB.
    """
    try:
        df = pd.read_csv(io.BytesIO(file_content))
    except Exception as e:
        raise CSVParseError(f"Cannot read CSV: {e}")

    # Normalize column names
    df.columns = [c.strip().lower().replace(' ', '_') for c in df.columns]

    missing = REQUIRED_TEACHER_COLS - set(df.columns)
    if missing:
        raise CSVParseError(f"Missing required columns: {', '.join(sorted(missing))}")

    # Optional section column
    if 'section' not in df.columns:
        df['section'] = 'ALL'

    records = []
    errors  = []

    for idx, row in df.iterrows():
        rownum = idx + 2  # 1-based, skipping header

        teacher_name = str(row['teacher_name']).strip()
        subject_name = str(row['subject_name']).strip()
        subj_type    = str(row['type']).strip().title()
        year         = str(row['year']).strip().upper()
        section      = str(row['section']).strip().upper()
        try:
            hours = int(row['hours_per_week'])
        except (ValueError, TypeError):
            errors.append(f"Row {rownum}: hours_per_week must be an integer.")
            continue

        if not teacher_name or teacher_name.lower() == 'nan':
            errors.append(f"Row {rownum}: teacher_name is empty.")
            continue
        if not subject_name or subject_name.lower() == 'nan':
            errors.append(f"Row {rownum}: subject_name is empty.")
            continue
        if subj_type not in VALID_TYPES:
            errors.append(f"Row {rownum}: type must be Lecture or Lab, got '{subj_type}'.")
            continue
        if year not in VALID_YEARS:
            errors.append(f"Row {rownum}: year must be one of {VALID_YEARS}, got '{year}'.")
            continue
        if hours < 1 or hours > 10:
            errors.append(f"Row {rownum}: hours_per_week must be 1-10, got {hours}.")
            continue

        records.append({
            'teacher_name': teacher_name,
            'subject_name': subject_name,
            'type':         subj_type,
            'year':         year,
            'section':      section if section != 'NAN' else 'ALL',
            'hours_per_week': hours,
        })

    if errors:
        raise CSVParseError("Validation errors:\n" + "\n".join(errors))

    if not records:
        raise CSVParseError("CSV file contains no valid data rows.")

    return records


def parse_rooms(file_content: bytes) -> list[dict]:
    """
    Parse rooms.csv.
    Expected columns: room_name, capacity, is_lab
    """
    try:
        df = pd.read_csv(io.BytesIO(file_content))
    except Exception as e:
        raise CSVParseError(f"Cannot read rooms CSV: {e}")

    df.columns = [c.strip().lower().replace(' ', '_') for c in df.columns]
    missing = REQUIRED_ROOMS_COLS - set(df.columns)
    if missing:
        raise CSVParseError(f"Missing required columns in rooms CSV: {', '.join(sorted(missing))}")

    records = []
    for idx, row in df.iterrows():
        rownum = idx + 2
        name = str(row['room_name']).strip()
        try:
            capacity = int(row['capacity'])
        except (ValueError, TypeError):
            capacity = 60
        is_lab = str(row['is_lab']).strip().lower() in ('true', 'yes', '1')
        if not name or name.lower() == 'nan':
            continue
        records.append({'name': name, 'capacity': capacity, 'is_lab': is_lab})

    return records


def load_csv_into_db(teacher_records: list[dict], db, models):
    """
    Insert parsed teacher/subject records into the database via SQLAlchemy models.
    Skips duplicates. Returns summary dict.
    """
    Teacher   = models.Teacher
    Subject   = models.Subject
    Assignment = models.TeacherSubjectAssignment
    Section   = models.Section

    added_teachers  = 0
    added_subjects  = 0
    added_assignments = 0
    added_sections  = 0

    # Collect all unique years and sections mentioned
    year_sections = {}
    for rec in teacher_records:
        year = rec['year']
        sec  = rec['section']
        if sec != 'ALL' and sec:
            year_sections.setdefault(year, set()).add(sec)

    # Auto-create sections
    for year, sections in year_sections.items():
        for sec_name in sections:
            existing = Section.query.filter_by(year=year, name=sec_name).first()
            if not existing:
                db.session.add(Section(year=year, name=sec_name))
                added_sections += 1

    db.session.flush()

    for rec in teacher_records:
        # Upsert Teacher
        teacher = Teacher.query.filter_by(name=rec['teacher_name']).first()
        if not teacher:
            teacher = Teacher(name=rec['teacher_name'])
            db.session.add(teacher)
            db.session.flush()
            added_teachers += 1

        # Upsert Subject
        subject = Subject.query.filter_by(
            name=rec['subject_name'], year=rec['year']
        ).first()
        if not subject:
            subject = Subject(
                name=rec['subject_name'],
                subject_type=rec['type'],
                year=rec['year'],
                hours_per_week=rec['hours_per_week'],
            )
            db.session.add(subject)
            db.session.flush()
            added_subjects += 1

        # Upsert Assignment
        asgn = Assignment.query.filter_by(
            teacher_id=teacher.id,
            subject_id=subject.id,
            section_scope=rec['section'],
        ).first()
        if not asgn:
            asgn = Assignment(
                teacher_id=teacher.id,
                subject_id=subject.id,
                section_scope=rec['section'],
                hours_per_week=rec['hours_per_week'],
            )
            db.session.add(asgn)
            added_assignments += 1

    db.session.commit()
    return {
        'teachers':    added_teachers,
        'subjects':    added_subjects,
        'assignments': added_assignments,
        'sections':    added_sections,
    }


def load_rooms_into_db(room_records: list[dict], db, models):
    """Insert rooms into DB, skip duplicates."""
    Room = models.Room
    added = 0
    for rec in room_records:
        if not Room.query.filter_by(name=rec['name']).first():
            db.session.add(Room(
                name=rec['name'],
                capacity=rec['capacity'],
                is_lab=rec['is_lab'],
            ))
            added += 1
    db.session.commit()
    return {'rooms': added}
