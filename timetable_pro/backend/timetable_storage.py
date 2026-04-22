"""timetable_storage.py — CSV and PDF export utilities."""

import io
import csv
from .genetic_algorithm import DAYS, SLOT_LABELS, TEACHING_SLOTS


def export_timetable_csv(year, section, models) -> bytes:
    """
    Export a section's timetable as CSV bytes.
    Columns: Day, Time Slot, Subject, Teacher, Room, Type
    """
    TimetableSlot = models.TimetableSlot
    slots = TimetableSlot.query.filter_by(year=year, section=section).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Day', 'Time Slot', 'Subject', 'Teacher', 'Room', 'Type'])

    # Build ordered grid
    grid = {d: {si: None for si in TEACHING_SLOTS} for d in DAYS}
    for s in slots:
        if s.day in grid and s.slot_index in grid[s.day]:
            grid[s.day][s.slot_index] = s

    for day in DAYS:
        for si in TEACHING_SLOTS:
            s = grid[day][si]
            label = SLOT_LABELS[si] if si < len(SLOT_LABELS) else str(si)
            if s:
                writer.writerow([
                    day, label,
                    s.subject.name if s.subject else '',
                    s.teacher.name if s.teacher else '',
                    s.room.name if s.room else '',
                    s.subject.subject_type if s.subject else '',
                ])
            else:
                writer.writerow([day, label, '—', '—', '—', '—'])

    return output.getvalue().encode('utf-8')


def export_timetable_pdf_html(year, section, models) -> str:
    """
    Generate a clean HTML string for PDF rendering via WeasyPrint.
    """
    TimetableSlot = models.TimetableSlot
    slots = TimetableSlot.query.filter_by(year=year, section=section).all()

    grid = {d: {si: None for si in TEACHING_SLOTS} for d in DAYS}
    for s in slots:
        if s.day in grid and s.slot_index in grid[s.day]:
            grid[s.day][s.slot_index] = s

    slot_headers = [SLOT_LABELS[si] for si in TEACHING_SLOTS]

    rows_html = ''
    for day in DAYS:
        cells = ''
        for si in TEACHING_SLOTS:
            s = grid[day][si]
            if s and not s.is_lab_part2:
                colspan = ' colspan="2"' if s.is_lab else ''
                type_badge = (
                    '<span class="badge lab">Lab</span>'
                    if s.is_lab else
                    '<span class="badge lec">Lec</span>'
                )
                cells += (
                    f'<td{colspan}>'
                    f'<strong>{s.subject.name if s.subject else "—"}</strong>'
                    f'<br><small>{s.teacher.name if s.teacher else "—"}</small>'
                    f'<br><small>{s.room.name if s.room else "—"}</small>'
                    f'{type_badge}</td>'
                )
            elif s and s.is_lab_part2:
                pass   # already covered by colspan
            else:
                cells += '<td class="empty">—</td>'
        rows_html += f'<tr><td class="day-label">{day}</td>{cells}</tr>'

    header_cells = ''.join(f'<th>{h}</th>' for h in slot_headers)

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>Timetable {year}-{section}</title>
<style>
  body {{ font-family: Arial, sans-serif; padding: 20px; font-size: 12px; }}
  h1   {{ color: #1a2744; margin-bottom: 4px; }}
  table{{ border-collapse: collapse; width: 100%; }}
  th,td{{ border: 1px solid #ccc; padding: 6px 8px; text-align: center; vertical-align: top; }}
  th   {{ background: #1a2744; color: white; }}
  .day-label {{ font-weight: bold; background: #e8edf5; text-align: left; }}
  .empty {{ color: #aaa; }}
  .badge {{ display: inline-block; padding: 1px 4px; border-radius: 3px;
             font-size: 10px; margin-top: 2px; }}
  .badge.lab {{ background: #00c9b1; color: white; }}
  .badge.lec {{ background: #3b82f6; color: white; }}
</style>
</head>
<body>
<h1>Timetable: {year}-{section}</h1>
<table>
  <thead><tr><th>Day / Time</th>{header_cells}</tr></thead>
  <tbody>{rows_html}</tbody>
</table>
</body>
</html>"""
    return html


def render_pdf(html: str) -> bytes:
    """Render HTML to PDF bytes using WeasyPrint."""
    try:
        from weasyprint import HTML
        return HTML(string=html).write_pdf()
    except ImportError:
        raise RuntimeError(
            "WeasyPrint is not installed. Run: pip install weasyprint"
        )
