"""app.py — Flask application for Timetable Pro."""

import os, json, threading
from flask import (Flask, render_template, request, redirect, url_for,
                   flash, jsonify, make_response, Response, stream_with_context)

from .models import db, Teacher, Subject, Section, Room, TimetableSlot, \
                    TeacherSubjectAssignment, GenerationRun
from . import models as _models
from .csv_parser import parse_teacher_load, parse_rooms, \
                        load_csv_into_db, load_rooms_into_db, CSVParseError
from .scheduler_service import generate_for_section, get_timetable_grid
from .validation_engine import check_slot_conflict, validate_full_timetable
from .timetable_storage import export_timetable_csv, export_timetable_pdf_html, render_pdf
from .genetic_algorithm import DAYS, SLOT_LABELS, TEACHING_SLOTS


def create_app():
    app = Flask(__name__,
                template_folder=os.path.join(os.path.dirname(__file__), '..', 'templates'),
                static_folder=os.path.join(os.path.dirname(__file__), '..', 'static'))

    app.secret_key = os.environ.get('SECRET_KEY', 'timetable-pro-secret-2024')
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(
        os.path.dirname(__file__), '..', 'timetable.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024   # 5 MB upload limit

    db.init_app(app)

    with app.app_context():
        db.create_all()
        _seed_defaults()

    # ── Pages ──────────────────────────────────────────────────────────────

    @app.route('/')
    def index():
        return redirect(url_for('dashboard'))

    @app.route('/dashboard')
    def dashboard():
        teacher_count  = Teacher.query.count()
        subject_count  = Subject.query.count()
        section_count  = Section.query.count()
        room_count     = Room.query.count()
        recent_runs    = GenerationRun.query.order_by(
            GenerationRun.created_at.desc()).limit(8).all()
        return render_template('dashboard.html',
                               teacher_count=teacher_count,
                               subject_count=subject_count,
                               section_count=section_count,
                               room_count=room_count,
                               recent_runs=recent_runs)

    @app.route('/upload-csv', methods=['GET', 'POST'])
    def upload_csv():
        if request.method == 'POST':
            file_type = request.form.get('file_type', 'teacher')
            f = request.files.get('csv_file')
            if not f or f.filename == '':
                flash('No file selected.', 'error')
                return redirect(url_for('upload_csv'))
            content = f.read()
            try:
                if file_type == 'teacher':
                    records = parse_teacher_load(content)
                    summary = load_csv_into_db(records, db, _models)
                    flash(f"Imported: {summary['teachers']} teachers, "
                          f"{summary['subjects']} subjects, "
                          f"{summary['assignments']} assignments, "
                          f"{summary['sections']} sections created.", 'success')
                else:
                    records = parse_rooms(content)
                    summary = load_rooms_into_db(records, db, _models)
                    flash(f"Imported: {summary['rooms']} rooms.", 'success')
            except CSVParseError as e:
                flash(str(e), 'error')
            return redirect(url_for('upload_csv'))

        teachers = Teacher.query.count()
        rooms    = Room.query.count()
        sections = Section.query.all()
        return render_template('upload_csv.html',
                               teacher_count=teachers,
                               room_count=rooms,
                               sections=sections)

    @app.route('/generate', methods=['GET', 'POST'])
    def generate():
        sections = Section.query.order_by(Section.year, Section.name).all()
        runs     = GenerationRun.query.order_by(GenerationRun.created_at.desc()).limit(20).all()
        return render_template('generate.html', sections=sections, runs=runs,
                               days=DAYS, slot_labels=SLOT_LABELS)

    @app.route('/timetable')
    @app.route('/timetable/<year>/<section_name>')
    def timetable(year=None, section_name=None):
        sections = Section.query.order_by(Section.year, Section.name).all()
        if not year and sections:
            year         = sections[0].year
            section_name = sections[0].name
        grid = {}
        if year and section_name:
            grid = get_timetable_grid(year, section_name, _models)
        return render_template('timetable.html',
                               sections=sections,
                               selected_year=year,
                               selected_section=section_name,
                               grid=grid,
                               days=DAYS,
                               slot_labels=SLOT_LABELS,
                               teaching_slots=TEACHING_SLOTS)

    @app.route('/data')
    def data_management():
        teachers  = Teacher.query.all()
        subjects  = Subject.query.all()
        sections  = Section.query.all()
        rooms     = Room.query.all()
        return render_template('data.html',
                               teachers=teachers,
                               subjects=subjects,
                               sections=sections,
                               rooms=rooms)

    # ── REST API ──────────────────────────────────────────────────────────

    @app.route('/api/sections')
    def api_sections():
        return jsonify([s.to_dict() for s in Section.query.all()])

    @app.route('/api/sections', methods=['POST'])
    def api_add_section():
        data = request.get_json()
        year = data.get('year', '').upper()
        name = data.get('name', '').upper()
        if not year or not name:
            return jsonify({'error': 'year and name required'}), 400
        if Section.query.filter_by(year=year, name=name).first():
            return jsonify({'error': 'Section already exists'}), 409
        s = Section(year=year, name=name,
                    max_students=int(data.get('max_students', 60)))
        db.session.add(s)
        db.session.commit()
        return jsonify(s.to_dict()), 201

    @app.route('/api/sections/<int:sid>', methods=['DELETE'])
    def api_delete_section(sid):
        s = Section.query.get_or_404(sid)
        db.session.delete(s)
        db.session.commit()
        return jsonify({'deleted': sid})

    @app.route('/api/rooms', methods=['POST'])
    def api_add_room():
        data = request.get_json()
        name = data.get('name', '').strip()
        if not name:
            return jsonify({'error': 'name required'}), 400
        if Room.query.filter_by(name=name).first():
            return jsonify({'error': 'Room already exists'}), 409
        r = Room(name=name,
                 capacity=int(data.get('capacity', 60)),
                 is_lab=bool(data.get('is_lab', False)))
        db.session.add(r)
        db.session.commit()
        return jsonify(r.to_dict()), 201

    @app.route('/api/rooms/<int:rid>', methods=['DELETE'])
    def api_delete_room(rid):
        r = Room.query.get_or_404(rid)
        db.session.delete(r)
        db.session.commit()
        return jsonify({'deleted': rid})

    @app.route('/api/teachers/<int:tid>', methods=['DELETE'])
    def api_delete_teacher(tid):
        t = Teacher.query.get_or_404(tid)
        db.session.delete(t)
        db.session.commit()
        return jsonify({'deleted': tid})

    @app.route('/api/subjects/<int:sid>', methods=['DELETE'])
    def api_delete_subject(sid):
        s = Subject.query.get_or_404(sid)
        db.session.delete(s)
        db.session.commit()
        return jsonify({'deleted': sid})

    # GA Generation — Server-Sent Events for live progress
    _gen_progress = {}  # {run_key: {gen, fitness, conflicts}}

    @app.route('/api/generate', methods=['POST'])
    def api_generate():
        data         = request.get_json()
        year         = data.get('year', '').upper()
        section_name = data.get('section', '').upper()
        max_gens     = int(data.get('max_gens', 600))
        pop_size     = int(data.get('pop_size', 60))

        if not year or not section_name:
            return jsonify({'error': 'year and section required'}), 400

        run_key = f"{year}-{section_name}"
        _gen_progress[run_key] = {'gen': 0, 'fitness': 0, 'conflicts': -1, 'done': False}

        def _progress(gen, fit, conflicts):
            _gen_progress[run_key] = {'gen': gen, 'fitness': round(fit, 4),
                                      'conflicts': conflicts, 'done': False}

        def _run():
            with app.app_context():
                result = generate_for_section(
                    year, section_name, db, _models,
                    max_gens=max_gens, pop_size=pop_size,
                    progress_callback=_progress,
                )
                _gen_progress[run_key]['done']   = True
                _gen_progress[run_key]['result'] = result

        thread = threading.Thread(target=_run, daemon=True)
        thread.start()
        return jsonify({'status': 'started', 'run_key': run_key})

    @app.route('/api/generate/progress/<run_key>')
    def api_gen_progress(run_key):
        """SSE endpoint for live generation progress."""
        def event_stream():
            import time
            while True:
                p = _gen_progress.get(run_key, {})
                yield f"data: {json.dumps(p)}\n\n"
                if p.get('done'):
                    break
                time.sleep(0.5)
        return Response(stream_with_context(event_stream()),
                        mimetype='text/event-stream',
                        headers={'Cache-Control': 'no-cache',
                                 'X-Accel-Buffering': 'no'})

    @app.route('/api/timetable/<year>/<section_name>')
    def api_get_timetable(year, section_name):
        grid = get_timetable_grid(year, section_name, _models)
        return jsonify({'year': year, 'section': section_name,
                        'days': DAYS, 'slot_labels': SLOT_LABELS,
                        'teaching_slots': TEACHING_SLOTS, 'grid': grid})

    @app.route('/api/update-slot', methods=['PUT'])
    def api_update_slot():
        data = request.get_json()
        year         = data['year']
        section      = data['section']
        from_day     = data['from_day']
        from_slot    = int(data['from_slot'])
        to_day       = data['to_day']
        to_slot      = int(data['to_slot'])

        # Get the source slot
        src = TimetableSlot.query.filter_by(
            year=year, section=section,
            day=from_day, slot_index=from_slot
        ).filter(TimetableSlot.is_lab_part2 == False).first()

        if not src:
            return jsonify({'valid': False, 'conflicts': ['Source slot not found.']}), 404

        result = check_slot_conflict(
            year=year, section=section,
            from_day=from_day, from_slot=from_slot,
            to_day=to_day, to_slot=to_slot,
            subject_id=src.subject_id,
            teacher_id=src.teacher_id,
            room_id=src.room_id,
            is_lab=src.is_lab,
            db=db, models=_models,
        )

        if not result['valid']:
            return jsonify(result), 409

        # Perform the move
        old_day, old_slot = src.day, src.slot_index
        src.day         = to_day
        src.slot_index  = to_slot

        # Move lab part2 as well
        if src.is_lab:
            part2 = TimetableSlot.query.filter_by(
                year=year, section=section,
                day=old_day, slot_index=old_slot + 1,
                is_lab_part2=True,
                subject_id=src.subject_id,
            ).first()
            if part2:
                part2.day        = to_day
                part2.slot_index = to_slot + 1

        db.session.commit()
        return jsonify({'valid': True, 'conflicts': []})

    @app.route('/api/validate/<year>/<section_name>')
    def api_validate(year, section_name):
        result = validate_full_timetable(year, section_name, db, _models)
        return jsonify(result)

    # ── Exports ───────────────────────────────────────────────────────────

    @app.route('/export/csv/<year>/<section_name>')
    def export_csv(year, section_name):
        data = export_timetable_csv(year, section_name, _models)
        resp = make_response(data)
        resp.headers['Content-Type']        = 'text/csv'
        resp.headers['Content-Disposition'] = \
            f'attachment; filename=timetable_{year}_{section_name}.csv'
        return resp

    @app.route('/export/pdf/<year>/<section_name>')
    def export_pdf(year, section_name):
        html = export_timetable_pdf_html(year, section_name, _models)
        try:
            pdf_bytes = render_pdf(html)
            resp = make_response(pdf_bytes)
            resp.headers['Content-Type']        = 'application/pdf'
            resp.headers['Content-Disposition'] = \
                f'attachment; filename=timetable_{year}_{section_name}.pdf'
            return resp
        except RuntimeError as e:
            flash(str(e), 'error')
            return redirect(url_for('timetable', year=year, section_name=section_name))

    # ── Clear timetable ───────────────────────────────────────────────────

    @app.route('/api/timetable/<year>/<section_name>', methods=['DELETE'])
    def api_clear_timetable(year, section_name):
        TimetableSlot.query.filter_by(year=year, section=section_name).delete()
        db.session.commit()
        return jsonify({'cleared': f'{year}-{section_name}'})

    return app


def _seed_defaults():
    """Seed default rooms if database is empty."""
    if Room.query.count() == 0:
        defaults = [
            Room(name='Room-101', capacity=70, is_lab=False),
            Room(name='Room-102', capacity=70, is_lab=False),
            Room(name='Room-103', capacity=60, is_lab=False),
            Room(name='Room-104', capacity=60, is_lab=False),
            Room(name='Room-105', capacity=60, is_lab=False),
            Room(name='Lab-A',    capacity=40, is_lab=True),
            Room(name='Lab-B',    capacity=40, is_lab=True),
        ]
        db.session.bulk_save_objects(defaults)
        db.session.commit()
