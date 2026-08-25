"""
Automated Verification Test Suite for Loblaw Bio Clinical Analytics Platform.
Tests database integrity, pipeline outputs, statistical accuracy, and requirements.
"""

import csv
import json
import os
import sqlite3
import unittest

DB_FILE = "clinical_trial.db"
CSV_FILE = "cell-count.csv"
OUTPUT_DIR = "outputs"


class TestLoblawBioPipeline(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Ensure database is loaded
        if not os.path.exists(DB_FILE):
            import load_data
            load_data.main()
        if not os.path.exists(os.path.join(OUTPUT_DIR, "cell_frequency_summary.csv")):
            import analysis
            analysis.main()

    def test_database_table_counts(self):
        """Verify normalized SQLite database tables and expected row counts."""
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()

        n_proj = cursor.execute("SELECT COUNT(*) FROM projects;").fetchone()[0]
        n_sbj = cursor.execute("SELECT COUNT(*) FROM subjects;").fetchone()[0]
        n_samp = cursor.execute("SELECT COUNT(*) FROM samples;").fetchone()[0]
        n_counts = cursor.execute("SELECT COUNT(*) FROM cell_counts;").fetchone()[0]

        self.assertEqual(n_proj, 3, "Expected 3 projects (prj1, prj2, prj3)")
        self.assertEqual(n_sbj, 3500, "Expected 3,500 unique subjects")
        self.assertEqual(n_samp, 10500, "Expected 10,500 samples (3 timepoints x 3,500 subjects)")
        self.assertEqual(n_counts, 52500, "Expected 52,500 cell count records (5 populations x 10,500 samples)")
        conn.close()

    def test_part2_cell_frequencies(self):
        """Verify Part 2 summary table format and calculation accuracy."""
        csv_path = os.path.join(OUTPUT_DIR, "cell_frequency_summary.csv")
        self.assertTrue(os.path.exists(csv_path), "cell_frequency_summary.csv must exist")

        with open(csv_path, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            self.assertEqual(
                reader.fieldnames,
                ["sample", "total_count", "population", "count", "percentage"],
                "Headers must match Part 2 specifications"
            )
            rows = list(reader)

        self.assertEqual(len(rows), 52500, "Expected 52,500 rows in cell frequency summary")

        # Test first sample
        sample0_rows = [r for r in rows if r["sample"] == "sample00000"]
        self.assertEqual(len(sample0_rows), 5, "Sample 0 must have 5 cell populations")
        total_pct = sum(float(r["percentage"]) for r in sample0_rows)
        self.assertAlmostEqual(total_pct, 100.0, places=3, msg="Percentages must sum to 100% per sample")

    def test_part3_statistical_analysis(self):
        """Verify Part 3 statistical results and boxplot generation."""
        stat_csv = os.path.join(OUTPUT_DIR, "statistical_significance_report.csv")
        boxplot_img = os.path.join(OUTPUT_DIR, "melanoma_miraclib_response_boxplots.png")

        self.assertTrue(os.path.exists(stat_csv), "statistical_significance_report.csv must exist")
        self.assertTrue(os.path.exists(boxplot_img) or os.path.exists(boxplot_img.replace(".png", ".svg")), "Boxplot plot must exist")

        with open(stat_csv, mode="r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            stat_rows = {r["population"]: r for r in reader}

        self.assertEqual(len(stat_rows), 5, "Expected statistics for 5 populations")
        self.assertIn("cd4_t_cell", stat_rows)
        self.assertIn("b_cell", stat_rows)

    def test_part4_baseline_subset(self):
        """Verify Part 4 baseline Melanoma Miraclib PBMC subset metrics."""
        json_path = os.path.join(OUTPUT_DIR, "baseline_subset_summary.json")
        self.assertTrue(os.path.exists(json_path), "baseline_subset_summary.json must exist")

        with open(json_path, mode="r", encoding="utf-8") as f:
            summary = json.load(f)

        self.assertEqual(summary["total_baseline_samples"], 656)
        self.assertEqual(summary["samples_per_project"]["prj1"], 384)
        self.assertEqual(summary["samples_per_project"]["prj3"], 272)
        self.assertEqual(summary["subjects_response_breakdown"]["responders (yes)"], 331)
        self.assertEqual(summary["subjects_response_breakdown"]["non_responders (no)"], 325)
        self.assertEqual(summary["subjects_sex_breakdown"]["males (M)"], 344)
        self.assertEqual(summary["subjects_sex_breakdown"]["females (F)"], 312)

    def test_specific_analytical_question(self):
        """
        Verify the exact answer to:
        Considering Melanoma males of all sample and treatment types,
        what is the average number of B cells for responders at time=0?
        Expected: 10206.15
        """
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()
        query = """
            SELECT AVG(cc.count) 
            FROM cell_counts cc
            JOIN samples s ON cc.sample_id = s.sample_id
            JOIN subjects sub ON s.subject_id = sub.subject_id
            WHERE LOWER(sub.condition) = 'melanoma'
              AND UPPER(sub.sex) = 'M'
              AND LOWER(sub.response) = 'yes'
              AND s.time_from_treatment_start = 0
              AND cc.population = 'b_cell';
        """
        avg_val = cursor.execute(query).fetchone()[0]
        conn.close()

        self.assertAlmostEqual(avg_val, 10206.1505, places=2)
        self.assertEqual(f"{avg_val:.2f}", "10206.15")


if __name__ == "__main__":
    unittest.main()
