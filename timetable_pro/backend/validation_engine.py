"""validation_engine.py — Conflict checking for drag-drop slot updates."""

from .genetic_algorithm import DAYS, TEACHING_SLOTS


def check_slot_conflict(year, section, from_day, from_slot, to_day, to_slot,
                        subject_id, teacher_id, room_id, is_lab, db, models):
    """
    Validate whether moving a timetable slot causes any conflict.
    Returns dict: {valid: bool, conflicts: [str]}
    """
    TimetableSlot = models.TimetableSlot
    conflicts = []

    # --- Teacher conflict ---
    teacher_clash = TimetableSlot.query.filter(
        TimetableSlot.teacher_id == teacher_id,
        TimetableSlot.day == to_day,
        TimetableSlot.slot_index == to_slot,
        ~((TimetableSlot.year == year) & (TimetableSlot.section == section) &
          (TimetableSlot.day == from_day) & (TimetableSlot.slot_index == from_slot))
    ).first()
    if teacher_clash:
        subj_name = teacher_clash.subject.name if teacher_clash.subject else 'another class'
        conflicts.append(
            f"Teacher conflict: teacher is already assigned to '{subj_name}' "
            f"on {to_day} at slot {to_slot}."
        )

    # --- Room conflict ---
    room_clash = TimetableSlot.query.filter(
        TimetableSlot.room_id == room_id,
        TimetableSlot.day == to_day,
        TimetableSlot.slot_index == to_slot,
        ~((TimetableSlot.year == year) & (TimetableSlot.section == section) &
          (TimetableSlot.day == from_day) & (TimetableSlot.slot_index == from_slot))
    ).first()
    if room_clash:
        conflicts.append(
            f"Room conflict: room is already booked on {to_day} at slot {to_slot}."
        )

    # --- Section conflict ---
    section_clash = TimetableSlot.query.filter(
        TimetableSlot.year == year,
        TimetableSlot.section == section,
        TimetableSlot.day == to_day,
        TimetableSlot.slot_index == to_slot,
        ~((TimetableSlot.day == from_day) & (TimetableSlot.slot_index == from_slot))
    ).first()
    if section_clash:
        conflicts.append(
            f"Section conflict: {year}-{section} already has a class on {to_day} at slot {to_slot}."
        )

    # --- Lab consecutive check ---
    if is_lab:
        if to_slot not in TEACHING_SLOTS:
            conflicts.append("Invalid slot: target slot is a break period.")
        else:
            consecutive_slot = to_slot + 1
            if consecutive_slot not in TEACHING_SLOTS:
                conflicts.append(
                    "Lab conflict: no consecutive slot available after target slot for 2-hour lab."
                )
            else:
                # Check consecutive slot availability
                consec_teacher_clash = TimetableSlot.query.filter(
                    TimetableSlot.teacher_id == teacher_id,
                    TimetableSlot.day == to_day,
                    TimetableSlot.slot_index == consecutive_slot,
                ).first()
                if consec_teacher_clash:
                    conflicts.append(
                        f"Lab conflict: teacher is busy at consecutive slot {consecutive_slot} on {to_day}."
                    )
                consec_section_clash = TimetableSlot.query.filter(
                    TimetableSlot.year == year,
                    TimetableSlot.section == section,
                    TimetableSlot.day == to_day,
                    TimetableSlot.slot_index == consecutive_slot,
                ).first()
                if consec_section_clash:
                    conflicts.append(
                        f"Lab conflict: section {year}-{section} already has a class "
                        f"at consecutive slot {consecutive_slot} on {to_day}."
                    )

    return {'valid': len(conflicts) == 0, 'conflicts': conflicts}


def validate_full_timetable(year, section, db, models):
    """
    Scan entire timetable for a section and return all conflicts found.
    Returns dict: {conflict_count: int, conflicts: [str]}
    """
    TimetableSlot = models.TimetableSlot
    slots = TimetableSlot.query.filter_by(year=year, section=section).all()

    teacher_slots = {}
    room_slots    = {}
    section_slots = {}
    conflicts     = []

    for s in slots:
        # Teacher
        if s.teacher_id:
            tk = (s.teacher_id, s.day, s.slot_index)
            teacher_slots[tk] = teacher_slots.get(tk, []) + [s]
        # Room
        if s.room_id:
            rk = (s.room_id, s.day, s.slot_index)
            room_slots[rk] = room_slots.get(rk, []) + [s]
        # Section
        sk = (s.day, s.slot_index)
        section_slots[sk] = section_slots.get(sk, []) + [s]

    for (tid, day, si), items in teacher_slots.items():
        if len(items) > 1:
            names = [i.subject.name if i.subject else '?' for i in items]
            conflicts.append(
                f"Teacher {items[0].teacher.name if items[0].teacher else tid} "
                f"double-booked on {day} slot {si}: {', '.join(names)}"
            )

    for (rid, day, si), items in room_slots.items():
        if len(items) > 1:
            conflicts.append(
                f"Room {items[0].room.name if items[0].room else rid} "
                f"double-booked on {day} slot {si}"
            )

    for (day, si), items in section_slots.items():
        if len(items) > 1:
            names = [i.subject.name if i.subject else '?' for i in items]
            conflicts.append(
                f"Section {year}-{section} has {len(items)} classes on {day} slot {si}: "
                f"{', '.join(names)}"
            )

    return {'conflict_count': len(conflicts), 'conflicts': conflicts}
