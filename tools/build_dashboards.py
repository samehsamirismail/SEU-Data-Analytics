"""Builds the five SEU dashboards as a Power BI Project (PBIP) in PowerBI/.

Run from the repository root after changing the layout or the measures:
    python tools/build_dashboards.py

The report has a live connection to the SEUTabularModel Analysis Services
database, so it holds no data. Open PowerBI/SEU_Dashboards.pbip in Power BI
Desktop and use File > Save As to get a .pbix.
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "PowerBI"
NAME = "SEU_Dashboards"
SERVER = "localhost"          # change to your Analysis Services server
DATABASE = "SEUTabularModel"

SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/"
REPORT_SCHEMA = SCHEMA + "item/report/definition/report/1.3.0/schema.json"
PAGE_SCHEMA = SCHEMA + "item/report/definition/page/1.4.0/schema.json"
VISUAL_SCHEMA = SCHEMA + "item/report/definition/visualContainer/2.0.0/schema.json"
BASE_THEME = "CY25SU12"

HEADER = "#7F7F7F"   # gray title bar, as in the mockups
BAND = "#4472C4"     # blue section band


# ---------------------------------------------------------------- field helpers

def col(table, column):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}


def measure(table, name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def projection(field):
    kind = "Column" if "Column" in field else "Measure"
    ref = f'{field[kind]["Expression"]["SourceRef"]["Entity"]}.{field[kind]["Property"]}'
    return {"field": field, "queryRef": ref, "nativeQueryRef": field[kind]["Property"]}


def literal(value):
    return {"expr": {"Literal": {"Value": value}}}


def text(value):
    return literal("'" + value.replace("'", "''") + "'")


# Fields used on the pages
REG = "FactStudentRegistration"
SC = "FactStudentCourse"
IC = "FactInstructorCourse"
ATT = "FactStudentAttendance"
PROGRAM_LEVEL = col("DimProgram", "PROGRAM_LEVEL")
SPECIALIZATION = col("DimProgram", "PROGRAM_NAME")
BRANCH = col("DimBranch", "BRANCH_NAME")
COLLEGE = col("DimCollege", "COLLEGE_NAME")
YEAR = col("DimUniversityYear", "UNIVERSITY_YEAR_NAME")
SEMESTER = col("DimSemester", "SEMESTER_DESCRIPTION")
SECTION = col("DimSection", "SECTION_DESCRIPTION")
COURSE = col("DimCourse", "COURSE_NAME")
INSTRUCTOR = col("FactInstructorInfo", "Instructor Name")
CONTRACT = col("FactInstructorInfo", "CONTRACT_TYPE")
JOB_TITLE = col("DimJobTitle", "JOB_TITLE_NAME")
DEPARTMENT = col("DimScientificDepartment", "SCIENTIFIC_DEPARTMENT_NAME")
QUARTER = col("DimCurriculumDate", "Year Quarter")
DATE = col("DimCurriculumDate", "CURRICULUM_DATE")

REGISTERED = measure(REG, "Registered Students")
DROPPED = measure(REG, "Dropped Out Students")
RETAINED = measure(REG, "Retained Students")
GRADUATED = measure(REG, "Graduated Students")
PASSED = measure("FactStudentYearPass", "Passed Students")
IN_COURSES = measure(SC, "Students in Courses")
ATTENDING = measure(ATT, "Attending Students")
INSTRUCTORS = measure(IC, "Instructors Teaching")
DEPT_INSTRUCTORS = measure("FactInstructorRegistration", "Registered Instructors")


# ---------------------------------------------------------------- visual builders

class Page:
    def __init__(self, key, title, slicer_label, band):
        self.key, self.title, self.visuals = key, title, []
        self.textbox("title", title, 0, 0, 1280, 40, HEADER, 18)
        self.textbox("slicerLabel", slicer_label, 8, 48, 140, 36, BAND, 11)
        self.slicer(156, 44, 420, 44)
        self.textbox("band", band, 0, 96, 1280, 30, BAND, 14)

    def _add(self, name, x, y, w, h, visual):
        z = len(self.visuals) * 1000
        self.visuals.append({
            "$schema": VISUAL_SCHEMA,
            "name": name,
            "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z},
            "visual": visual,
        })

    def textbox(self, name, value, x, y, w, h, background, size):
        self._add(name, x, y, w, h, {
            "visualType": "textbox",
            "objects": {"general": [{"properties": {"paragraphs": [{
                "textRuns": [{"value": value, "textStyle": {"fontSize": f"{size}pt", "color": "#FFFFFF"}}],
                "horizontalTextAlignment": "center",
            }]}}]},
            "visualContainerObjects": {"background": [{"properties": {
                "show": literal("true"),
                "color": {"solid": {"color": literal(f"'{background}'")}},
                "transparency": literal("0D"),
            }}]},
            "drillFilterOtherVisuals": True,
        })

    def slicer(self, x, y, w, h):
        self._add("dateSlicer", x, y, w, h, {
            "visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [projection(DATE)]}}},
            "objects": {"data": [{"properties": {"mode": text("Between")}}]},
            "drillFilterOtherVisuals": True,
        })

    def chart(self, name, kind, title, x, y, w, h, measures, category=None, labels=True):
        state = {"Y": {"projections": [projection(m) for m in measures]}}
        if category:
            state["Category"] = {"projections": [projection(category)]}
        visual = {
            "visualType": kind,
            "query": {"queryState": state},
            "visualContainerObjects": {"title": [{"properties": {"show": literal("true"), "text": text(title)}}]},
            "drillFilterOtherVisuals": True,
        }
        if labels:
            visual["objects"] = {"labels": [{"properties": {"show": literal("true")}}]}
        self._add(name, x, y, w, h, visual)


def pie_grid(page, items, measure_field, x0, y0, w, h, columns):
    """Places pie charts in a grid. items: (name, title, category)."""
    for i, (name, title, category) in enumerate(items):
        x = x0 + (i % columns) * w
        y = y0 + (i // columns) * h
        page.chart(name, "pieChart", title, x, y, w - 4, h - 4, [measure_field], category)


# ---------------------------------------------------------------- the five pages

def build_pages():
    pages = []

    p = Page("retention", "Students Retention/Drop-out Rate", "Admission Date", "Number of Admitted Students")
    pie_grid(p, [("programs", "Programs", PROGRAM_LEVEL), ("branches", "Branches", BRANCH),
                 ("colleges", "College", COLLEGE), ("specialization", "Specialization", SPECIALIZATION)],
             REGISTERED, 0, 130, 320, 300, 4)
    p.chart("studentStatus", "clusteredBarChart", "Number of students", 0, 432, 1280, 284, [DROPPED, RETAINED])
    pages.append(p)

    p = Page("journey", "Students Journey", "Event Date", "Number of Admitted Students")
    pie_grid(p, [("programs", "Programs", PROGRAM_LEVEL), ("branches", "Branches", BRANCH),
                 ("colleges", "College", COLLEGE), ("specialization", "Specialization", SPECIALIZATION),
                 ("academicYear", "Academic Year", YEAR), ("semester", "Semester", SEMESTER)],
             REGISTERED, 0, 130, 260, 196, 2)
    p.chart("course", "clusteredColumnChart", "Course", 524, 130, 756, 290, [IN_COURSES], COURSE)
    p.chart("journeyStages", "clusteredBarChart", "Number of students", 524, 424, 756, 292,
            [PASSED, GRADUATED, REGISTERED])
    pages.append(p)

    p = Page("relation", "Student/Staff/Dept/Branch Relation", "Section Start Date", "Number of Registered Students")
    pie_grid(p, [("programs", "Programs", PROGRAM_LEVEL), ("branches", "Branches", BRANCH),
                 ("colleges", "College", COLLEGE), ("specialization", "Specialization", SPECIALIZATION),
                 ("academicYear", "Academic Year", YEAR), ("semester", "Semester", SEMESTER)],
             IN_COURSES, 0, 130, 240, 196, 2)
    p.chart("course", "clusteredColumnChart", "Course", 484, 130, 396, 290, [IN_COURSES], COURSE)
    p.chart("instructor", "clusteredColumnChart", "Instructor", 884, 130, 396, 290, [IN_COURSES], INSTRUCTOR)
    p.chart("section", "pieChart", "Section", 484, 424, 240, 292, [IN_COURSES], SECTION)
    p.chart("trend", "lineChart", "Number of students", 728, 424, 552, 292, [IN_COURSES], QUARTER)
    pages.append(p)

    p = Page("workload", "Instructor Teaching Workload", "Section Start Date", "Number of Registered Students")
    pie_grid(p, [("department", "Scientific Dept", DEPARTMENT)], DEPT_INSTRUCTORS, 0, 130, 220, 196, 1)
    pie_grid(p, [("contractType", "Contract Type", CONTRACT), ("jobTitle", "Job Title", JOB_TITLE)],
             INSTRUCTORS, 0, 326, 220, 196, 1)
    pie_grid(p, [("programs", "Programs", PROGRAM_LEVEL), ("branches", "Branches", BRANCH),
                 ("section", "Section", SECTION), ("colleges", "College", COLLEGE),
                 ("specialization", "Specialization", SPECIALIZATION), ("semester", "Semester", SEMESTER),
                 ("academicYear", "Academic Year", YEAR)],
             IN_COURSES, 220, 130, 220, 196, 3)
    p.chart("course", "clusteredColumnChart", "Course", 884, 130, 396, 260, [IN_COURSES], COURSE)
    p.chart("studentsPerInstructor", "clusteredColumnChart", "Students per instructor",
            884, 394, 396, 322, [IN_COURSES], INSTRUCTOR)
    pages.append(p)

    p = Page("attendance", "Students Attendance", "Section Start Date", "Number of Registered Students")
    pie_grid(p, [("programs", "Programs", PROGRAM_LEVEL), ("branches", "Branches", BRANCH),
                 ("colleges", "College", COLLEGE), ("specialization", "Specialization", SPECIALIZATION),
                 ("academicYear", "Academic Year", YEAR), ("semester", "Semester", SEMESTER)],
             IN_COURSES, 0, 130, 240, 196, 2)
    p.chart("instructor", "clusteredColumnChart", "Instructor", 484, 130, 396, 290, [IN_COURSES], INSTRUCTOR)
    p.chart("course", "clusteredColumnChart", "Course", 884, 130, 396, 290, [IN_COURSES], COURSE)
    p.chart("section", "pieChart", "Section", 484, 424, 240, 292, [IN_COURSES], SECTION)
    p.chart("registeredVsAttended", "clusteredColumnChart", "Number of students", 728, 424, 552, 292,
            [IN_COURSES, ATTENDING], QUARTER)
    pages.append(p)
    return pages


# ---------------------------------------------------------------- writing the project

def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build():
    for folder in (OUT / f"{NAME}.Report", OUT / f"{NAME}.SemanticModel"):
        shutil.rmtree(folder, ignore_errors=True)

    write(OUT / f"{NAME}.pbip", {
        "$schema": SCHEMA + "pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0",
        "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
        "settings": {"enableAutoRecovery": True},
    })

    model = OUT / f"{NAME}.SemanticModel"
    write(model / "definition.pbism", {
        "$schema": SCHEMA + "item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2",
        "settings": {},
    })
    write(model / "modelReference.json", {
        "$schema": SCHEMA + "item/semanticModel/modelReference/2.0.0/schema.json",
        "connectionString": f"Data Source={SERVER};Initial Catalog={DATABASE};Cube=Model",
        "isMultiDimentional": False,
        "connectionType": "analysisServicesDatabaseLive",
    })

    report = OUT / f"{NAME}.Report"
    write(report / "definition.pbir", {
        "$schema": SCHEMA + "item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0",
        "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}},
    })
    themes = report / "StaticResources" / "SharedResources" / "BaseThemes"
    themes.mkdir(parents=True)
    # Power BI's base theme, from Microsoft's fabric-samples repository (MIT license).
    shutil.copy(Path(__file__).with_name(f"{BASE_THEME}.json"), themes / f"{BASE_THEME}.json")
    definition = report / "definition"
    write(definition / "version.json", {
        "$schema": SCHEMA + "item/report/definition/versionMetadata/1.0.0/schema.json",
        "version": "2.0.0",
    })
    write(definition / "report.json", {
        "$schema": REPORT_SCHEMA,
        "layoutOptimization": "None",
        "themeCollection": {"baseTheme": {"name": BASE_THEME, "reportVersionAtImport": "5.70", "type": "SharedResources"}},
        "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [
            {"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json", "type": "BaseTheme"}]}],
        "settings": {
            "useStylableVisualContainerHeader": True,
            "defaultDrillFilterOtherVisuals": True,
            "allowChangeFilterTypes": True,
            "useEnhancedTooltips": True,
        },
    })

    pages = build_pages()
    write(definition / "pages" / "pages.json", {
        "$schema": SCHEMA + "item/report/definition/pagesMetadata/1.0.0/schema.json",
        "pageOrder": [p.key for p in pages],
        "activePageName": pages[0].key,
    })
    for p in pages:
        folder = definition / "pages" / p.key
        write(folder / "page.json", {
            "$schema": PAGE_SCHEMA, "name": p.key, "displayName": p.title,
            "displayOption": "FitToPage", "height": 720, "width": 1280,
        })
        for v in p.visuals:
            write(folder / "visuals" / v["name"] / "visual.json", v)
        names = [v["name"] for v in p.visuals]
        assert len(names) == len(set(names)), f"duplicate visual names on {p.key}"  # self-check
    print(f"{len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals written to {OUT}")


if __name__ == "__main__":
    build()
