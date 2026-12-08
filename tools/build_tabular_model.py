"""Builds SEUTabularModel/Model.bim from the data mart DDL.

Run from the repository root after changing the table structure:
    python tools/build_tabular_model.py

It adds one table per dimension and fact, a relationship per foreign key and
the KPI measures the dashboards use. When two active relationships would give
two filter paths between the same tables, the later one is made inactive, which
tabular models require.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DDL = ROOT / "SEU_Database" / "ErpSaturn_SEU_TableStructure.sql"
MODEL = ROOT / "SEUTabularModel" / "Model.bim"

# Staging tables with no keys in the star schema stay out of the model.
SKIP = {"Application_Attributes", "Student_Address", "Addmission_Application", "Dropout_Reason"}

# Date keys the dashboards filter on. They are added first, so they stay active.
PREFERRED = [("FactStudentRegistration", "REGISTRATION_DATE"), ("FactStudentCourse", "START_DATE"),
             ("FactStudentYearPass", "PASS_DATE")]
# Person attributes (birth date, ID expiry, citizenship) are added last, so they give way.
PERSON_TABLES = {"FactStudentInfo", "FactInstructorInfo"}

CONNECTION = ("Provider=SQLNCLI11;Data Source=sssynapsesqlserver.database.windows.net;"
              "Initial Catalog=sssynapsesqldatabase;Persist Security Info=False")

MEASURES = {
    "FactStudentRegistration": [
        ("Registered Students", "DISTINCTCOUNT(FactStudentRegistration[STUDENT_AIDM])", "#,0"),
        ("Dropped Out Students",
         "CALCULATE(DISTINCTCOUNT(FactStudentRegistration[STUDENT_AIDM]), FactStudentRegistration[DROPOUT_INDICATOR] = \"Y\")", "#,0"),
        ("Retained Students", "[Registered Students] - [Dropped Out Students]", "#,0"),
        ("Dropout Rate", "DIVIDE([Dropped Out Students], [Registered Students])", "0.0%"),
        ("Retention Rate", "1 - [Dropout Rate]", "0.0%"),
        ("Graduated Students",
         "CALCULATE(DISTINCTCOUNT(FactStudentRegistration[STUDENT_AIDM]), FactStudentRegistration[GRADUATION_DATE] <> 0)", "#,0"),
    ],
    "FactStudentYearPass": [
        ("Passed Students", "DISTINCTCOUNT(FactStudentYearPass[STUDENT_AIDM])", "#,0"),
    ],
    "FactStudentCourse": [
        ("Course Registrations", "COUNTROWS(FactStudentCourse)", "#,0"),
        ("Students in Courses", "DISTINCTCOUNT(FactStudentCourse[STUDENT_AIDM])", "#,0"),
    ],
    "FactInstructorCourse": [
        ("Sections Taught", "COUNTROWS(FactInstructorCourse)", "#,0"),
        ("Instructors Teaching", "DISTINCTCOUNT(FactInstructorCourse[INSTRUCTOR_SEQNO])", "#,0"),
        ("Teaching Hours", "SUMX(FactInstructorCourse, RELATED(DimCourse[COURSE_TEACHING_HOURS]))", "#,0"),
        ("Students per Instructor", "DIVIDE([Students in Courses], [Instructors Teaching])", "#,0.0"),
    ],
    "FactInstructorRegistration": [
        ("Registered Instructors", "DISTINCTCOUNT(FactInstructorRegistration[INSTRUCTOR_SEQNO])", "#,0"),
    ],
    "FactStudentAttendance": [
        ("Class Sessions", "COUNTROWS(FactStudentAttendance)", "#,0"),
        ("Attended Sessions",
         "CALCULATE(COUNTROWS(FactStudentAttendance), FactStudentAttendance[ATTENDED_INDICATOR] = \"Y\")", "#,0"),
        ("Attendance Rate", "DIVIDE([Attended Sessions], [Class Sessions])", "0.0%"),
        ("Attending Students",
         "CALCULATE(DISTINCTCOUNT(FactStudentCourse[STUDENT_AIDM]), "
         "FILTER(FactStudentAttendance, FactStudentAttendance[ATTENDED_INDICATOR] = \"Y\"))", "#,0"),
    ],
}


# Calculated columns for report labels: (name, data type, DAX, sort-by column or None).
CALCULATED = {
    "DimCurriculumDate": [
        ("Year Quarter Key", "int64", "DimCurriculumDate[CURRICULUM_YEAR] * 10 + DimCurriculumDate[CURRICULUM_QUARTER]", None),
        ("Year Quarter", "string",
         "\"Q\" & DimCurriculumDate[CURRICULUM_QUARTER] & \"-\" & DimCurriculumDate[CURRICULUM_YEAR]", "Year Quarter Key"),
    ],
    "FactInstructorInfo": [
        ("Instructor Name", "string", "TRIM(FactInstructorInfo[FIRST_NAME]) & \" \" & TRIM(FactInstructorInfo[LAST_NAME])", None),
    ],
}


def data_type(sql_type, scale):
    if sql_type == "date":
        return "dateTime"
    if sql_type == "numeric":
        return "int64" if scale in (None, "0") else "decimal"
    return "string"


def parse_ddl(text):
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("--"))
    tables = {}
    for m in re.finditer(r"CREATE TABLE \[SEU\]\.\[(\w+)\]\((.*?)\n\)", text, re.S):
        cols = [(c, data_type(t, sc)) for c, t, sc in
                re.findall(r"^\s*\[(\w+)\] \[(\w+)\](?:\(\d+(?:,\s*(\d+))?\))?", m.group(2), re.M)]
        tables[m.group(1)] = cols
    fks = re.findall(r"ALTER TABLE \[SEU\]\.\[(\w+)\].*?FOREIGN KEY\(\[(\w+)\]\)\s*"
                     r"REFERENCES \[SEU\]\.\[(\w+)\] \(\[(\w+)\]\)", text)
    return tables, fks


def paths(edges, start, end, seen=()):
    """Number of distinct many-to-one paths from start to end over active edges."""
    if start == end:
        return 1
    return sum(paths(edges, b, end, seen + (start,)) for a, b in edges if a == start and b not in seen)


def build():
    text = DDL.read_bytes().decode("utf-16")
    tables, fks = parse_ddl(text)
    tables = {t: c for t, c in tables.items() if t not in SKIP}

    def priority(fk):
        if fk[:2] in PREFERRED:
            return 0
        if fk[0] in PERSON_TABLES and fk[2] in ("DimCountry", "DimCurriculumDate"):
            return 2 if fk[0] == "FactStudentInfo" else 3  # students' citizenship wins over instructors'
        return 1
    fks.sort(key=priority)
    relationships, active = [], []
    for table, col, ref, ref_col in fks:
        if table not in tables or ref not in tables or table == ref:
            continue
        trial = active + [(table, ref)]
        nodes = {n for e in trial for n in e}
        is_active = all(paths(trial, a, b) <= 1 for a in nodes for b in nodes if a != b)
        if is_active:
            active = trial
        rel = {"name": f"{table}_{col}_{ref}", "fromTable": table, "fromColumn": col,
               "toTable": ref, "toColumn": ref_col}
        if not is_active:
            rel["isActive"] = False
        relationships.append(rel)

    model_tables = []
    for name, cols in tables.items():
        table = {
            "name": name,
            "columns": [{"name": c, "dataType": t, "sourceColumn": c} for c, t in cols],
            "partitions": [{
                "name": name,
                "dataView": "full",
                "source": {"type": "query", "query": f"SELECT * FROM [SEU].[{name}]", "dataSource": "SEU Data Mart"},
            }],
        }
        for col, dtype, expr, sort_by in CALCULATED.get(name, []):
            calc = {"type": "calculated", "name": col, "dataType": dtype, "isDataTypeInferred": True, "expression": expr}
            if sort_by:
                calc["sortByColumn"] = sort_by
            table["columns"].append(calc)
        if name in MEASURES:
            table["measures"] = [{"name": n, "expression": e, "formatString": f} for n, e, f in MEASURES[name]]
        model_tables.append(table)

    model = {
        "name": "SemanticModel",
        "compatibilityLevel": 1200,
        "model": {
            "culture": "en-US",
            "dataSources": [{
                "name": "SEU Data Mart",
                "connectionString": CONNECTION,
                "impersonationMode": "impersonateServiceAccount",
            }],
            "tables": model_tables,
            "relationships": relationships,
            "annotations": [{"name": "ClientCompatibilityLevel", "value": "400"}],
        },
        "id": "SemanticModel",
    }
    columns = {t["name"]: {c["name"] for c in t["columns"]} for t in model_tables}
    for r in relationships:  # self-check before writing
        assert r["fromColumn"] in columns[r["fromTable"]] and r["toColumn"] in columns[r["toTable"]], r
    MODEL.write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    inactive = [r["name"] for r in relationships if r.get("isActive") is False]
    print(f"{len(model_tables)} tables, {len(relationships)} relationships ({len(inactive)} inactive), "
          f"{sum(len(v) for v in MEASURES.values())} measures")
    for r in inactive:
        print("  inactive:", r)


if __name__ == "__main__":
    build()
