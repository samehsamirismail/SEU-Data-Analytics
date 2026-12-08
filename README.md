# SEU-Data-Analytics

A proof of concept for Saudi Electronic University (SEU) data analytics, built in 2021. It shows how the university could bring student and staff data from its ERP and student information system (SIS) into a data mart on Azure, model it for analysis and report on the KPIs in the statement of work:

- Student retention and dropout rates
- The student journey, from admission to graduation, by education level
- How students, staff, departments and branches relate
- Instructor teaching workload per department
- Student attendance (an optional extra)

## Architecture

```mermaid
flowchart LR
    A[ERP and SIS data dumps] --> B[Azure Data Lake]
    B -->|Azure pipelines| C[(SEU data mart<br/>Azure SQL, schema SEU)]
    C --> D[SSAS tabular model<br/>SEUTabularModel]
    C --> E[SSAS multidimensional cubes<br/>SEU_Multidimensional_Project]
    D --> F[Power BI dashboards]
```

The data mart is a snowflake schema in the `SEU` schema. The diagram below shows its main tables.

![Data mart ERD](docs/data-mart-erd.jpg)

## Repository layout

```
SEU-Data-Analytics/
├── SEU_Database/
│   ├── ErpSaturn_SEU_TableStructure.sql   # Creates the SEU schema: dimensions, facts and keys
│   └── 02_Load_DimCurriculumDate.sql      # Fills the date dimension, with Hijri dates
├── SEUTabularModel/                       # SSAS tabular project (Visual Studio / SSDT)
│   └── Model.bim                          # Tables, relationships and KPI measures
├── SEU_Multidimensional_Project/          # SSAS multidimensional project with the StudentInfoCube
├── PowerBI/
│   └── SEU_Dashboards.pbip                # The five dashboards, as a Power BI Project
├── tools/
│   ├── build_tabular_model.py             # Rebuilds Model.bim from the table structure script
│   └── build_dashboards.py                # Rebuilds the Power BI Project
└── docs/
    ├── data-mart-erd.jpg
    └── dashboards/                        # Dashboard mockups for the five KPI areas
```

## Data mart

`ErpSaturn_SEU_TableStructure.sql` drops and recreates the whole `SEU` schema, so running it deletes any data already loaded.

| Area | Tables |
|---|---|
| Students | `FactStudentInfo`, `FactStudentRegistration`, `FactStudentYearPass`, `FactStudentCourse`, `FactStudentAttendance` |
| Instructors | `FactInstructorInfo`, `FactInstructorRegistration`, `FactInstructorCourse` |
| Courses | `FactCourseOffer`, `DimCourse`, `DimCoursePrerequisites`, `DimSection`, `DimGrade` |
| Organization | `DimCollege`, `DimBranch`, `DimScientificDepartment`, `DimProgram`, `DimJobTitle` |
| Calendar | `DimCurriculumDate`, `DimUniversityYear`, `DimSemester` |
| Status and reference | `DimStudentStatus`, `DimRegistrationStatus`, `DimCountry`, `Dropout_Reason` |
| Staging from the SIS | `Addmission_Application`, `Application_Attributes`, `Student_Address` |

Date columns in the fact tables hold keys of `DimCurriculumDate` in the form `YYYYMMDD`. Key `0` means "no date", for example the dropout date of a student who is still enrolled. `DimCurriculumDate[CURRICULUM_DATE]` holds the date itself, for date slicers.

## Tabular model and KPIs

`SEUTabularModel/Model.bim` holds the data mart tables (staging tables left out), a relationship per foreign key and these measures:

| Dashboard | Measures |
|---|---|
| Students Retention/Drop-out Rate | Registered Students, Dropped Out Students, Retained Students, Dropout Rate, Retention Rate |
| Students Journey | Registered Students, Passed Students, Graduated Students, Course Registrations |
| Student/Staff/Dept/Branch Relation | Students in Courses, Course Registrations, by course, instructor, section and quarter |
| Instructor Teaching Workload | Sections Taught, Instructors Teaching, Registered Instructors, Teaching Hours, Students per Instructor |
| Students Attendance | Class Sessions, Attended Sessions, Attendance Rate, Attending Students |

A tabular model allows only one active filter path between two tables. The active date for each fact is the one the dashboards filter on: the registration date, the course start date and the year pass date. The other dates (graduation, dropout, subscribe, session, birth, ID expiry) are inactive relationships. Use them in a measure with `USERELATIONSHIP`.

The model also adds three calculated columns for report labels: `DimCurriculumDate[Year Quarter]` (for example `Q1-2021`), its sort key, and `FactInstructorInfo[Instructor Name]`.

After changing the table structure, rebuild the model:

```bash
python tools/build_tabular_model.py
```

## Dashboards

`PowerBI/SEU_Dashboards.pbip` is a Power BI Project with one page per dashboard. It has a live connection to the `SEUTabularModel` database on Analysis Services, so it holds no data of its own.

To open it:

1. Deploy the tabular model (see Set it up below).
2. If the model isn't on `localhost`, change `Data Source` in `PowerBI/SEU_Dashboards.SemanticModel/modelReference.json`, or change `SERVER` in `tools/build_dashboards.py` and run it again.
3. Open `SEU_Dashboards.pbip` in Power BI Desktop.
4. To get a single file, choose File > Save As and pick the `.pbix` type.

Each page has a date range slicer on `DimCurriculumDate[CURRICULUM_DATE]`, pie charts for the breakdowns, column charts for courses and instructors, and the trend or totals chart from the mockup. The mockups used 3D columns, which Power BI doesn't have, so the report uses flat columns.

To change the layout or the fields, edit `tools/build_dashboards.py` and run it:

```bash
python tools/build_dashboards.py
```

The mockups below show the target design, with sample numbers. They filter by date and break the KPIs down by program, branch, college, specialization, academic year, semester, course, section and instructor.

| | |
|---|---|
| ![Students retention and dropout rate](docs/dashboards/1-student-retention-dropout.jpeg) | ![Students journey](docs/dashboards/2-student-journey.jpeg) |
| ![Student, staff, department and branch relation](docs/dashboards/3-student-staff-dept-branch.jpeg) | ![Instructor teaching workload](docs/dashboards/4-instructor-workload.jpeg) |
| ![Students attendance](docs/dashboards/5-student-attendance.jpeg) | |

In the model, "Programs" is `DimProgram[PROGRAM_LEVEL]` (undergraduate or post-graduate), "Specialization" is `DimProgram[PROGRAM_NAME]` and "Contract Type" is `FactInstructorInfo[CONTRACT_TYPE]`.

## Set it up

1. Create an Azure SQL database. The POC used server `sssynapsesqlserver.database.windows.net` and database `sssynapsesqldatabase`.
2. Run `SEU_Database/ErpSaturn_SEU_TableStructure.sql`, then `SEU_Database/02_Load_DimCurriculumDate.sql`.
3. Load the dimension and fact tables from the ERP and SIS dumps with Azure Data Factory or Synapse pipelines.
4. Open `SEUTabularModel/SEUTabularModel.sln` in Visual Studio with the Analysis Services projects extension. Under Model > Existing Connections, edit `SEU Data Mart`, enter the SQL login and set impersonation. Then process and deploy the model.
5. Open `PowerBI/SEU_Dashboards.pbip` in Power BI Desktop.

The POC also provisioned an Azure Synapse dedicated SQL pool, `SSAzDedicatedSQLPool` (Gen2, DW1000c, SQL authentication, collation `SQL_Latin1_General_CP1_CI_AS`). To host the data mart there instead, change the script first. Dedicated SQL pools don't enforce primary and foreign keys: declare them `NOT ENFORCED` or leave them out, and add a `DISTRIBUTION` option to each table.

## Tech stack

Azure Data Lake, Azure pipelines, Azure SQL Database, Azure Synapse Analytics, SQL Server Analysis Services (tabular and multidimensional), Power BI (PBIP), T-SQL and DAX.

## Notes

- `SEU_Multidimensional_Project` still holds the `CustomerAddressCube` sample, built on the `SalesLT` tables. It isn't part of the SEU model.
- `tools/CY25SU12.json` is Power BI's base theme, taken from Microsoft's [fabric-samples](https://github.com/microsoft/fabric-samples) repository (MIT license).
- The repository holds no data and no passwords. Keep SQL logins out of the connection strings you commit.
