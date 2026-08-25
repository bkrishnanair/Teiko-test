"""
Loblaw Bio - Clinical Trial Data Management Module
Loads cell-count.csv into a normalized SQLite database.

Requirements met:
- Named load_data.py in the root directory.
- Directly executable via `python load_data.py`.
- Generates clinical_trial.db in the repository root.
"""

import csv
import os
import sqlite3
import sys

DB_FILENAME = "clinical_trial.db"
CSV_FILENAME = "cell-count.csv"

CELL_POPULATIONS = ["b_cell", "cd8_t_cell", "cd4_t_cell", "nk_cell", "monocyte"]


def create_schema(conn: sqlite3.Connection):
    """Creates the normalized relational schema and supporting indexes/views."""
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")

    # Drop existing tables if re-initializing
    cursor.executescript("""
        DROP VIEW IF EXISTS sample_cell_frequencies;
        DROP VIEW IF EXISTS sample_metadata_view;
        DROP TABLE IF EXISTS cell_counts;
        DROP TABLE IF EXISTS samples;
        DROP TABLE IF EXISTS subjects;
        DROP TABLE IF EXISTS projects;

        -- 1. Projects Table
        CREATE TABLE projects (
            project_id TEXT PRIMARY KEY
        );

        -- 2. Subjects Table (Patient level demographics & clinical metadata)
        CREATE TABLE subjects (
            subject_id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            condition TEXT NOT NULL,
            age INTEGER,
            sex TEXT,
            treatment TEXT,
            response TEXT,
            FOREIGN KEY (project_id) REFERENCES projects(project_id) ON DELETE CASCADE
        );

        -- 3. Samples Table (Individual biospecimens per timepoint)
        CREATE TABLE samples (
            sample_id TEXT PRIMARY KEY,
            subject_id TEXT NOT NULL,
            sample_type TEXT NOT NULL,
            time_from_treatment_start INTEGER NOT NULL,
            FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
        );

        -- 4. Cell Counts Table (Normalized immune cell populations per sample)
        CREATE TABLE cell_counts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sample_id TEXT NOT NULL,
            population TEXT NOT NULL,
            count INTEGER NOT NULL,
            FOREIGN KEY (sample_id) REFERENCES samples(sample_id) ON DELETE CASCADE,
            UNIQUE (sample_id, population)
        );

        -- Indexes for high-performance filtering and joins
        CREATE INDEX idx_subjects_project ON subjects(project_id);
        CREATE INDEX idx_subjects_cohort ON subjects(condition, treatment, response);
        CREATE INDEX idx_samples_subject ON samples(subject_id);
        CREATE INDEX idx_samples_type_time ON samples(sample_type, time_from_treatment_start);
        CREATE INDEX idx_cell_counts_sample_pop ON cell_counts(sample_id, population);

        -- Analytical View: Part 2 Relative Frequencies
        CREATE VIEW sample_cell_frequencies AS
        SELECT 
            sample_id AS sample,
            SUM(count) OVER (PARTITION BY sample_id) AS total_count,
            population,
            count,
            ROUND((CAST(count AS REAL) / SUM(count) OVER (PARTITION BY sample_id)) * 100.0, 6) AS percentage
        FROM cell_counts;

        -- Flattened Metadata View for Multi-parameter Analytics
        CREATE VIEW sample_metadata_view AS
        SELECT 
            s.sample_id AS sample,
            sub.project_id AS project,
            sub.subject_id AS subject,
            sub.condition AS condition,
            sub.age AS age,
            sub.sex AS sex,
            sub.treatment AS treatment,
            sub.response AS response,
            s.sample_type AS sample_type,
            s.time_from_treatment_start AS time_from_treatment_start,
            SUM(cc.count) OVER (PARTITION BY s.sample_id) AS total_count,
            cc.population AS population,
            cc.count AS count,
            ROUND((CAST(cc.count AS REAL) / SUM(cc.count) OVER (PARTITION BY s.sample_id)) * 100.0, 6) AS percentage
        FROM samples s
        JOIN subjects sub ON s.subject_id = sub.subject_id
        JOIN cell_counts cc ON s.sample_id = cc.sample_id;
    """)
    conn.commit()


def load_csv_to_db(csv_path: str, db_path: str):
    """Parses cell-count.csv and loads data into SQLite relational schema."""
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Source data file '{csv_path}' not found.")

    conn = sqlite3.connect(db_path)
    create_schema(conn)

    cursor = conn.cursor()

    projects_seen = set()
    subjects_dict = {}
    samples_list = []
    cell_counts_list = []

    with open(csv_path, mode="r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            proj = row["project"].strip()
            sbj = row["subject"].strip()
            sample_id = row["sample"].strip()
            condition = row["condition"].strip()
            age_str = row["age"].strip()
            age = int(age_str) if age_str.isdigit() else None
            sex = row["sex"].strip()
            treatment = row["treatment"].strip()
            response = row["response"].strip()
            sample_type = row["sample_type"].strip()
            time_val = int(row["time_from_treatment_start"].strip())

            projects_seen.add(proj)

            if sbj not in subjects_dict:
                subjects_dict[sbj] = (sbj, proj, condition, age, sex, treatment, response)

            samples_list.append((sample_id, sbj, sample_type, time_val))

            for pop in CELL_POPULATIONS:
                cnt = int(row[pop].strip())
                cell_counts_list.append((sample_id, pop, cnt))

    # Bulk insert for speed & transactional integrity
    cursor.executemany("INSERT INTO projects (project_id) VALUES (?);", [(p,) for p in sorted(projects_seen)])
    cursor.executemany("INSERT INTO subjects (subject_id, project_id, condition, age, sex, treatment, response) VALUES (?, ?, ?, ?, ?, ?, ?);", list(subjects_dict.values()))
    cursor.executemany("INSERT INTO samples (sample_id, subject_id, sample_type, time_from_treatment_start) VALUES (?, ?, ?, ?);", samples_list)
    cursor.executemany("INSERT INTO cell_counts (sample_id, population, count) VALUES (?, ?, ?);", cell_counts_list)

    conn.commit()

    # Verification counts
    n_proj = cursor.execute("SELECT COUNT(*) FROM projects;").fetchone()[0]
    n_sbj = cursor.execute("SELECT COUNT(*) FROM subjects;").fetchone()[0]
    n_samp = cursor.execute("SELECT COUNT(*) FROM samples;").fetchone()[0]
    n_counts = cursor.execute("SELECT COUNT(*) FROM cell_counts;").fetchone()[0]

    conn.close()

    print(f"Database successfully initialized at '{db_path}'.")
    print(f"Loaded: {n_proj} projects, {n_sbj} subjects, {n_samp} samples, {n_counts} cell count records.")


def main():
    root_dir = os.path.dirname(os.path.abspath(__file__))
    csv_path = os.path.join(root_dir, CSV_FILENAME)
    db_path = os.path.join(root_dir, DB_FILENAME)
    load_csv_to_db(csv_path, db_path)


if __name__ == "__main__":
    main()
