"""scheduler_service.py — Orchestrates GA runs per section and persists results."""

from .genetic_algorithm import evolve, DAYS, SLOT_LABELS, TEACHING_SLOTS


def _get_assignments_for_section(year, section_name, models):
    """
    Build the assignment list for GA from DB.
    Each item: {teacher_id, hours_per_week, subject: {id, name, type}}
    """
    Assignment = models.TeacherSubjectAssignment
    Subject    = models.Subject

    assignments_raw = Assignment.query.join(Subject).filter(
        Subject.year == year
    ).all()

    result = []
    for asgn in assignments_raw:
        # Section scope: ALL means every section gets this, else only matching section
        scope = asgn.section_scope.strip().upper()
        if scope != 'ALL' and scope != section_name.upper():
            continue
        result.append({
            'teacher_id': asgn.teacher_id,
            'hours_per_week': asgn.hours_per_week,
            'subject': {
                'id':   asgn.subject.id,
                'name': asgn.subject.name,
                'type': asgn.subject.subject_type,
            }
        })
    return result


def _get_rooms(models):
    """Return list of room dicts."""
    return [{'id': r.id, 'name': r.name, 'is_lab': r.is_lab}
            for r in models.Room.query.all()]


def _save_chromosome(chromosome, year, section, generation_run_id, db, models):
    """Persist a chromosome (list of gene dicts) as TimetableSlot rows."""
    TimetableSlot = models.TimetableSlot

    # Clear existing slots for this section
    TimetableSlot.query.filter_by(year=year, section=section).delete()

    for gene in chromosome:
        slot = TimetableSlot(
            year=year,
            section=section,
            day=gene['day'],
            slot_index=gene['slot_index'],
            subject_id=gene['subject_id'],
            teacher_id=gene['teacher_id'],
            room_id=gene['room_id'],
            is_lab=gene['is_lab'],
            is_lab_part2=gene['is_lab_part2'],
            generation_id=generation_run_id,
        )
        db.session.add(slot)
    db.session.commit()


def generate_for_section(year, section_name, db, models,
                          max_gens=600, pop_size=60,
                          progress_callback=None):
    """
    Run the GA for one (year, section) and save results.
    Returns GenerationRun dict.
    """
    GenerationRun = models.GenerationRun

    # Create a run record
    run = GenerationRun(year=year, section=section_name, status='running')
    db.session.add(run)
    db.session.commit()

    assignments = _get_assignments_for_section(year, section_name, models)
    rooms       = _get_rooms(models)

    if not assignments:
        run.status = 'failed'
        run.conflict_score = -1
        db.session.commit()
        return run.to_dict()

    # Add default rooms if none exist
    if not rooms:
        for i in range(1, 6):
            db.session.add(models.Room(name=f'Room-10{i}', capacity=60, is_lab=False))
        for i in range(1, 3):
            db.session.add(models.Room(name=f'Lab-{i}', capacity=40, is_lab=True))
        db.session.commit()
        rooms = _get_rooms(models)

    best_chr, best_fit, best_conflicts, gen_used = evolve(
        assignments, rooms,
        max_gens=max_gens,
        pop_size=pop_size,
        progress_callback=progress_callback,
    )

    # Save
    _save_chromosome(best_chr, year, section_name, run.id, db, models)

    run.generations_used = gen_used
    run.final_fitness    = best_fit
    run.conflict_score   = best_conflicts
    run.status           = 'done' if best_conflicts == 0 else 'partial'
    db.session.commit()

    return run.to_dict()


def generate_all_sections(db, models, max_gens=600, pop_size=60,
                           progress_callback=None):
    """
    Generate timetables for ALL sections in the DB.
    Returns list of GenerationRun dicts.
    """
    sections = models.Section.query.all()
    results  = []

    for section in sections:
        def _cb(gen, fit, conflicts, yr=section.year, sc=section.name):
            if progress_callback:
                progress_callback(yr, sc, gen, fit, conflicts)

        result = generate_for_section(
            section.year, section.name, db, models,
            max_gens=max_gens, pop_size=pop_size,
            progress_callback=_cb,
        )
        results.append(result)

    return results


def get_timetable_grid(year, section, models):
    """
    Return a structured grid dict:
    grid[day][slot_index] = {subject, teacher, room, is_lab, is_lab_part2} | None
    """
    TimetableSlot = models.TimetableSlot
    slots = TimetableSlot.query.filter_by(year=year, section=section).all()

    grid = {d: {si: None for si in TEACHING_SLOTS} for d in DAYS}
    for s in slots:
        if s.day in grid and s.slot_index in grid[s.day]:
            grid[s.day][s.slot_index] = s.to_dict()

    return grid
