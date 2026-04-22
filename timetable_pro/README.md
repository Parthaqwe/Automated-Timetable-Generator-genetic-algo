# 📅 Timetable Pro

> **Production-grade Intelligent Academic Timetable Generator**
> Powered by a Genetic Algorithm scheduler with a modern drag-and-drop web UI.

---

## ✨ Features

| Feature | Details |
|---|---|
| 🧬 Genetic Algorithm | Custom GA with elitism, tournament selection, crossover & mutation |
| 🎓 Multi-year & section | FE / SE / TE / BE × A / B / C sections supported |
| 📤 CSV import | Upload `teacher_load.csv` + `rooms.csv` for full configuration |
| ⚡ Zero-conflict guarantee | GA evolves until all hard constraints are satisfied |
| ✏️ Drag-and-drop editing | Edit generated timetable; backend validates every move |
| 🔄 Live progress (SSE) | Real-time per-section generation progress bar |
| 📄 Export | Download as CSV or PDF (WeasyPrint) |
| 🗄️ SQLite storage | All data persisted; no external DB server needed |

---

## 🗂️ Project Structure

```
timetable_pro/
├── backend/
│   ├── __init__.py
│   ├── app.py                  # Flask factory + all routes & API endpoints
│   ├── models.py               # SQLAlchemy ORM models
│   ├── genetic_algorithm.py    # Full GA engine
│   ├── scheduler_service.py    # Orchestrates GA runs per section
│   ├── csv_parser.py           # Pandas CSV parser + validation
│   ├── validation_engine.py    # Conflict checker for drag-drop edits
│   └── timetable_storage.py    # CSV/PDF export utilities
├── data/
│   ├── teacher_load.csv        # Example teacher workload CSV
│   └── rooms.csv               # Example rooms CSV
├── templates/
│   ├── base.html               # Base layout with sidebar
│   ├── dashboard.html          # Overview dashboard
│   ├── upload_csv.html         # CSV upload & section manager
│   ├── generate.html           # GA configuration + live progress
│   ├── timetable.html          # Interactive timetable grid
│   └── data.html               # Data manager (teachers/subjects/rooms)
├── static/
│   ├── css/style.css           # Complete design system (navy + teal)
│   ├── js/drag_drop.js         # Drag-and-drop editor with undo
│   └── samples/                # Sample CSV downloads
├── run.py                      # Application entry point
└── requirements.txt
```

---

## 🚀 Quick Start

### 1. Clone & Set Up

```bash
git clone https://github.com/Parthaqwe/Automated-Timetable-Generator.git
cd timetable_pro
python -m venv venv
```

**Windows:**
```powershell
venv\Scripts\activate
```
**Mac/Linux:**
```bash
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

> **Note on WeasyPrint (PDF export):** On Windows you may need GTK libraries.
> See [WeasyPrint installation docs](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html).
> PDF export is optional — CSV export always works without it.

### 3. Run the Application

```bash
python run.py
```

Open your browser at: **http://127.0.0.1:5000**

---

## 📖 Usage Guide

### Step 1 — Upload Data

Navigate to **Upload CSV** and upload:

1. `data/teacher_load.csv` — teacher-subject assignments
2. `data/rooms.csv` — classroom and lab rooms (optional, 7 defaults pre-seeded)

#### teacher_load.csv format:
```csv
teacher_name,subject_name,type,year,section,hours_per_week
Dr. Sharma,Data Structures,Lecture,SE,A,3
Prof. Patel,DBMS Lab,Lab,SE,ALL,4
```

- **type**: `Lecture` or `Lab`
- **year**: `FE`, `SE`, `TE`, or `BE`
- **section**: specific section (`A`, `B`) or `ALL` for all sections

#### rooms.csv format:
```csv
room_name,capacity,is_lab
Room-101,70,false
Lab-A,40,true
```

### Step 2 — Generate

Navigate to **Generate**, select sections, configure GA parameters, and press **Start Generation**.

- Watch live progress bars per section
- The GA guarantees zero scheduling conflicts before stopping
- Results saved automatically to the database

### Step 3 — View & Edit

Navigate to **View & Edit** and select a section tab.

- Toggle **Edit Mode** to enable drag-and-drop
- Drag any cell to a new slot — conflicts are validated instantly
- Press **Ctrl+Z** to undo the last move
- Export to CSV or PDF using the header buttons

---

## ⚙️ Genetic Algorithm Details

| Parameter | Default | Description |
|---|---|---|
| Population size | 60 | Number of chromosomes per generation |
| Max generations | 500 | Upper limit (stops early if conflicts = 0) |
| Tournament size | 5 | Candidates per selection round |
| Mutation rate | 5% | Fraction of genes randomly reassigned |
| Elitism | 2 | Top chromosomes carried forward unchanged |

### Hard Constraints (never violated in final timetable)
- Teacher cannot teach two classes simultaneously
- Room cannot host two classes simultaneously
- Section cannot have two classes at the same time
- Lab sessions occupy exactly 2 consecutive hours
- Lecture sessions occupy exactly 1 hour

### Soft Constraints (penalised in fitness)
- Minimize idle gaps between classes
- Avoid more than 3 consecutive lectures
- Even subject distribution across the week

---

## 🔌 API Reference

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/generate` | Start GA generation (returns SSE stream key) |
| `GET` | `/api/generate/progress/<key>` | SSE stream for live progress |
| `GET` | `/api/timetable/<year>/<section>` | Get timetable as JSON |
| `PUT` | `/api/update-slot` | Drag-drop move with conflict validation |
| `GET` | `/api/validate/<year>/<section>` | Full conflict scan |
| `DELETE` | `/api/timetable/<year>/<section>` | Clear a section's timetable |
| `GET` | `/export/csv/<year>/<section>` | Download CSV |
| `GET` | `/export/pdf/<year>/<section>` | Download PDF |
| `POST` | `/api/sections` | Add a new section |
| `DELETE` | `/api/sections/<id>` | Delete a section |
| `POST` | `/api/rooms` | Add a room |

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11+, Flask 3.x |
| ORM | SQLAlchemy + Flask-SQLAlchemy |
| Database | SQLite |
| Algorithm | Custom Genetic Algorithm (pure Python) |
| Data parsing | pandas |
| PDF export | WeasyPrint |
| Frontend | Vanilla HTML5 + CSS3 + JavaScript |
| Fonts | Google Fonts — Inter |
| Drag & Drop | Native HTML5 Drag & Drop API |

---

## 👤 Author

**Partha Rajendra Rane**
GitHub: [@Parthaqwe](https://github.com/Parthaqwe)

---

## 📜 License

Developed for academic and educational purposes. Free to modify and distribute.
