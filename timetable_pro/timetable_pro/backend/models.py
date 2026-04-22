"""models.py — SQLAlchemy ORM models for Timetable Pro."""
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class Section(db.Model):
    __tablename__ = 'sections'
    id           = db.Column(db.Integer, primary_key=True)
    year         = db.Column(db.String(10), nullable=False)
    name         = db.Column(db.String(10), nullable=False)
    max_students = db.Column(db.Integer, default=60)
    __table_args__ = (db.UniqueConstraint('year', 'name', name='uq_year_section'),)

    @property
    def label(self):
        return f"{self.year}-{self.name}"

    def to_dict(self):
        return {'id': self.id, 'year': self.year, 'section': self.name,
                'label': self.label, 'max_students': self.max_students}


class Teacher(db.Model):
    __tablename__ = 'teachers'
    id                 = db.Column(db.Integer, primary_key=True)
    name               = db.Column(db.String(100), nullable=False, unique=True)
    department         = db.Column(db.String(100), default='')
    max_hours_per_week = db.Column(db.Integer, default=20)
    assignments = db.relationship('TeacherSubjectAssignment', back_populates='teacher',
                                  cascade='all, delete-orphan')

    def to_dict(self):
        return {'id': self.id, 'name': self.name,
                'department': self.department,
                'max_hours_per_week': self.max_hours_per_week}


class Subject(db.Model):
    __tablename__ = 'subjects'
    id             = db.Column(db.Integer, primary_key=True)
    name           = db.Column(db.String(100), nullable=False)
    subject_type   = db.Column(db.String(10), nullable=False, default='Lecture')
    year           = db.Column(db.String(10), nullable=False)
    hours_per_week = db.Column(db.Integer, default=3)
    __table_args__ = (db.UniqueConstraint('name', 'year', name='uq_subject_year'),)

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'type': self.subject_type,
                'year': self.year, 'hours_per_week': self.hours_per_week}


class TeacherSubjectAssignment(db.Model):
    __tablename__ = 'teacher_subject_assignments'
    id             = db.Column(db.Integer, primary_key=True)
    teacher_id     = db.Column(db.Integer, db.ForeignKey('teachers.id'), nullable=False)
    subject_id     = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=False)
    section_scope  = db.Column(db.String(20), default='ALL')
    hours_per_week = db.Column(db.Integer, default=3)
    teacher = db.relationship('Teacher', back_populates='assignments')
    subject = db.relationship('Subject')

    def to_dict(self):
        return {
            'id': self.id,
            'teacher_id': self.teacher_id,
            'teacher_name': self.teacher.name if self.teacher else '',
            'subject_id': self.subject_id,
            'subject_name': self.subject.name if self.subject else '',
            'subject_type': self.subject.subject_type if self.subject else '',
            'section_scope': self.section_scope,
            'hours_per_week': self.hours_per_week,
        }


class Room(db.Model):
    __tablename__ = 'rooms'
    id       = db.Column(db.Integer, primary_key=True)
    name     = db.Column(db.String(50), nullable=False, unique=True)
    capacity = db.Column(db.Integer, default=60)
    is_lab   = db.Column(db.Boolean, default=False)

    def to_dict(self):
        return {'id': self.id, 'name': self.name,
                'capacity': self.capacity, 'is_lab': self.is_lab}


class TimetableSlot(db.Model):
    __tablename__ = 'timetable_slots'
    id            = db.Column(db.Integer, primary_key=True)
    year          = db.Column(db.String(10), nullable=False)
    section       = db.Column(db.String(10), nullable=False)
    day           = db.Column(db.String(15), nullable=False)
    slot_index    = db.Column(db.Integer, nullable=False)
    subject_id    = db.Column(db.Integer, db.ForeignKey('subjects.id'), nullable=True)
    teacher_id    = db.Column(db.Integer, db.ForeignKey('teachers.id'), nullable=True)
    room_id       = db.Column(db.Integer, db.ForeignKey('rooms.id'), nullable=True)
    is_lab        = db.Column(db.Boolean, default=False)
    is_lab_part2  = db.Column(db.Boolean, default=False)
    generation_id = db.Column(db.Integer, db.ForeignKey('generation_runs.id'), nullable=True)
    subject = db.relationship('Subject')
    teacher = db.relationship('Teacher')
    room    = db.relationship('Room')

    def to_dict(self):
        return {
            'id': self.id, 'year': self.year, 'section': self.section,
            'day': self.day, 'slot_index': self.slot_index,
            'subject_id': self.subject_id,
            'subject_name': self.subject.name if self.subject else None,
            'subject_type': self.subject.subject_type if self.subject else None,
            'teacher_id': self.teacher_id,
            'teacher_name': self.teacher.name if self.teacher else None,
            'room_id': self.room_id,
            'room_name': self.room.name if self.room else None,
            'is_lab': self.is_lab,
            'is_lab_part2': self.is_lab_part2,
        }


class GenerationRun(db.Model):
    __tablename__ = 'generation_runs'
    id               = db.Column(db.Integer, primary_key=True)
    year             = db.Column(db.String(10), nullable=False)
    section          = db.Column(db.String(10), nullable=False)
    generations_used = db.Column(db.Integer, default=0)
    final_fitness    = db.Column(db.Float, default=0.0)
    conflict_score   = db.Column(db.Integer, default=-1)
    status           = db.Column(db.String(20), default='pending')
    created_at       = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'year': self.year, 'section': self.section,
            'label': f"{self.year}-{self.section}",
            'generations_used': self.generations_used,
            'final_fitness': round(self.final_fitness, 4),
            'conflict_score': self.conflict_score,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
        }
