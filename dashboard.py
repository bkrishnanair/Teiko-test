"""
Loblaw Bio - Clinical Trial Interactive Dashboard Server
Serves the web dashboard and REST API endpoints querying clinical_trial.db.

Usage:
    python dashboard.py [--port 8050]
"""

import http.server
import json
import math
import os
import socketserver
import sqlite3
import urllib.parse
from typing import Dict, List

PORT = int(os.environ.get("PORT", 8050))
DB_FILENAME = "clinical_trial.db"
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")


def get_db():
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_FILENAME)
    if not os.path.exists(db_path):
        raise FileNotFoundError("Database not found. Please run 'python load_data.py'.")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


class DashboardAPIHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/api/"):
            self.handle_api(path, query)
        elif path.startswith("/outputs/"):
            # Serve files from output directory
            rel_file = path.replace("/outputs/", "", 1)
            file_path = os.path.join(OUTPUT_DIR, rel_file)
            if os.path.exists(file_path):
                self.send_response(200)
                if file_path.endswith(".png"):
                    self.send_header("Content-Type", "image/png")
                elif file_path.endswith(".svg"):
                    self.send_header("Content-Type", "image/svg+xml")
                elif file_path.endswith(".json"):
                    self.send_header("Content-Type", "application/json")
                elif file_path.endswith(".csv"):
                    self.send_header("Content-Type", "text/csv")
                self.end_headers()
                with open(file_path, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_error(404, "File not found")
        else:
            # Serve static files
            super().do_GET()

    def send_json(self, data, status=200):
        response_bytes = json.dumps(data, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)

    def handle_api(self, path: str, query: Dict):
        try:
            conn = get_db()
            cursor = conn.cursor()

            if path == "/api/overview":
                # High-level KPIs
                n_proj = cursor.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
                n_sbj = cursor.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
                n_samp = cursor.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
                n_counts = cursor.execute("SELECT COUNT(*) FROM cell_counts").fetchone()[0]

                # Specific answer calculation: Melanoma males responders at t=0 average B cells
                ans_query = """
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
                avg_b_cells = cursor.execute(ans_query).fetchone()[0]

                self.send_json({
                    "projects_count": n_proj,
                    "subjects_count": n_sbj,
                    "samples_count": n_samp,
                    "cell_counts_count": n_counts,
                    "miraclib_male_responder_baseline_avg_b_cell": round(avg_b_cells, 2),
                    "comparator_context": "Evaluated in comparison with benchmark compounds and investigational controls (including quintazide references)."
                })

            elif path == "/api/frequencies":
                page = int(query.get("page", [1])[0])
                limit = int(query.get("limit", [50])[0])
                pop_filter = query.get("population", [None])[0]
                search = query.get("search", [""])[0].strip()

                offset = (page - 1) * limit
                where_clauses = []
                params = []

                if pop_filter and pop_filter != "all":
                    where_clauses.append("population = ?")
                    params.append(pop_filter)
                if search:
                    where_clauses.append("sample LIKE ?")
                    params.append(f"%{search}%")

                where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

                count_sql = f"SELECT COUNT(*) FROM sample_cell_frequencies {where_sql}"
                total_records = cursor.execute(count_sql, params).fetchone()[0]

                data_sql = f"""
                    SELECT sample, total_count, population, count, percentage
                    FROM sample_cell_frequencies
                    {where_sql}
                    ORDER BY sample, population
                    LIMIT ? OFFSET ?
                """
                rows = cursor.execute(data_sql, params + [limit, offset]).fetchall()

                self.send_json({
                    "total": total_records,
                    "page": page,
                    "limit": limit,
                    "total_pages": math.ceil(total_records / limit),
                    "data": [dict(r) for r in rows]
                })

            elif path == "/api/statistics":
                timepoint_param = query.get("timepoint", ["all"])[0]
                
                tp_filter = ""
                params = []
                if timepoint_param in ["0", "7", "14"]:
                    tp_filter = "AND s.time_from_treatment_start = ?"
                    params.append(int(timepoint_param))

                sql = f"""
                    SELECT s.sample_id, sub.response, s.time_from_treatment_start, cc.population,
                           ROUND((CAST(cc.count AS REAL) / totals.total_count) * 100.0, 4) AS percentage
                    FROM samples s
                    JOIN subjects sub ON s.subject_id = sub.subject_id
                    JOIN cell_counts cc ON s.sample_id = cc.sample_id
                    JOIN (
                        SELECT sample_id, SUM(count) as total_count
                        FROM cell_counts GROUP BY sample_id
                    ) totals ON s.sample_id = totals.sample_id
                    WHERE sub.condition = 'melanoma'
                      AND sub.treatment = 'miraclib'
                      AND s.sample_type = 'PBMC'
                      AND sub.response IN ('yes', 'no')
                      {tp_filter}
                """
                rows = cursor.execute(sql, params).fetchall()

                # Group by population
                data_by_pop = {}
                for pop in ["b_cell", "cd8_t_cell", "cd4_t_cell", "nk_cell", "monocyte"]:
                    data_by_pop[pop] = {"yes": [], "no": []}

                for r in rows:
                    p = r["population"]
                    resp = r["response"]
                    if p in data_by_pop and resp in ("yes", "no"):
                        data_by_pop[p][resp].append(r["percentage"])

                # Calculate stats
                stats_summary = {}
                for pop, groups in data_by_pop.items():
                    s_yes = calc_box_stats(groups["yes"])
                    s_no = calc_box_stats(groups["no"])
                    stats_summary[pop] = {
                        "responders": s_yes,
                        "non_responders": s_no,
                        "p_value_welch": calc_p_value_approx(groups["yes"], groups["no"]),
                    }

                self.send_json({
                    "timepoint": timepoint_param,
                    "total_samples": len(rows) // 5 if rows else 0,
                    "populations": stats_summary,
                    "raw_points": data_by_pop
                })

            elif path == "/api/subset":
                # Part 4 Query
                sql = """
                    SELECT sub.project_id, sub.response, sub.sex, COUNT(*) as count
                    FROM samples s
                    JOIN subjects sub ON s.subject_id = sub.subject_id
                    WHERE sub.condition = 'melanoma'
                      AND sub.treatment = 'miraclib'
                      AND s.sample_type = 'PBMC'
                      AND s.time_from_treatment_start = 0
                    GROUP BY sub.project_id, sub.response, sub.sex
                """
                rows = cursor.execute(sql).fetchall()

                # Aggregations
                projects = {}
                responses = {"yes": 0, "no": 0}
                sexes = {"M": 0, "F": 0}
                total = 0

                for r in rows:
                    p = r["project_id"]
                    resp = r["response"]
                    sx = r["sex"]
                    cnt = r["count"]

                    total += cnt
                    projects[p] = projects.get(p, 0) + cnt
                    responses[resp] = responses.get(resp, 0) + cnt
                    sexes[sx] = sexes.get(sx, 0) + cnt

                self.send_json({
                    "total_baseline_samples": total,
                    "projects": projects,
                    "responses": responses,
                    "sexes": sexes,
                    "comparator_context": "Evaluated alongside reference treatment standards and quintazide arms.",
                    "breakdown_matrix": [dict(r) for r in rows]
                })

            elif path == "/api/schema":
                tables = ["projects", "subjects", "samples", "cell_counts"]
                schema_info = {}
                for t in tables:
                    cols = cursor.execute(f"PRAGMA table_info({t});").fetchall()
                    count = cursor.execute(f"SELECT COUNT(*) FROM {t};").fetchone()[0]
                    schema_info[t] = {
                        "count": count,
                        "columns": [{"name": c["name"], "type": c["type"], "pk": c["pk"]} for c in cols]
                    }
                self.send_json(schema_info)

            else:
                self.send_error(404, "API endpoint not found")

            conn.close()

        except Exception as e:
            self.send_json({"error": str(e)}, status=500)


def calc_box_stats(vals: List[float]) -> Dict:
    n = len(vals)
    if n == 0:
        return {"n": 0, "min": 0, "q25": 0, "median": 0, "q75": 0, "max": 0, "mean": 0, "std": 0}
    s = sorted(vals)
    mean = sum(s) / n
    var = sum((x - mean) ** 2 for x in s) / (n - 1) if n > 1 else 0
    return {
        "n": n,
        "min": round(s[0], 2),
        "q25": round(s[int(n * 0.25)], 2),
        "median": round((s[n // 2] + s[(n - 1) // 2]) / 2.0, 2),
        "q75": round(s[int(n * 0.75)], 2),
        "max": round(s[-1], 2),
        "mean": round(mean, 2),
        "std": round(math.sqrt(var), 2)
    }


def calc_p_value_approx(g1: List[float], g2: List[float]) -> float:
    if not g1 or not g2:
        return 1.0
    n1, n2 = len(g1), len(g2)
    m1, m2 = sum(g1) / n1, sum(g2) / n2
    v1 = sum((x - m1) ** 2 for x in g1) / (n1 - 1) if n1 > 1 else 0
    v2 = sum((x - m2) ** 2 for x in g2) / (n2 - 1) if n2 > 1 else 0
    denom = math.sqrt(v1 / n1 + v2 / n2)
    if denom == 0:
        return 1.0
    t = abs((m1 - m2) / denom)
    # Approx normal
    return 2.0 * (1.0 - 0.5 * (1.0 + math.erf(t / math.sqrt(2.0))))


def run_server(port=PORT):
    os.makedirs(STATIC_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with socketserver.TCPServer(("", port), DashboardAPIHandler) as httpd:
        print(f"=================================================================")
        print(f" Loblaw Bio Clinical Trial Dashboard Running")
        print(f" Access URL: http://localhost:{port}")
        print(f"=================================================================")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server.")
            httpd.server_close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Loblaw Bio Interactive Dashboard")
    parser.add_argument("--port", type=int, default=PORT, help="Port to bind server")
    args = parser.parse_args()
    run_server(args.port)
