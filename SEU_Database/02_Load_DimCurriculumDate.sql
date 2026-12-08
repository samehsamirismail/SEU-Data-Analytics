/*
   Fills [SEU].[DimCurriculumDate], the date dimension every fact table points to.
   Run it once after ErpSaturn_SEU_TableStructure.sql, on Azure SQL Database or SQL Server 2016 and later.

   Keys are dates written as YYYYMMDD (20211025 for 25 Oct 2021), the form the
   fact tables store in their *_DATE columns. Key 0 means "no date", for example
   DROPOUT_DATE of a student who has not dropped out, so those NOT NULL columns
   still have a valid foreign key.

   Hijri parts use the Umm al-Qura calendar (culture ar-SA).
*/

DECLARE @FromDate date = '2000-01-01';
DECLARE @ToDate   date = '2035-12-31';

SET DATEFIRST 7;  -- weeks start on Sunday

DELETE FROM [SEU].[DimCurriculumDate];

INSERT INTO [SEU].[DimCurriculumDate]
    ([CURRICULUM_DATE_SEQNO], [CURRICULUM_DATE], [CURRICULUM_YEAR], [CURRICULUM_QUARTER], [CURRICULUM_MONTH],
     [CURRICULUM_YEARWEEK], [CURRICULUM_MONTHWEEK], [CURRICULUM_DAY], [CURRICULUM_DAY_NAME],
     [CURRICULUM_HIJRI_YEAR], [CURRICULUM_HIJRI_MONTH], [CURRICULUM_HIJRI_DAY], [DATA_ORIGIN])
VALUES (0, NULL, 0, 0, 0, 0, 0, 0, N'No date', NULL, NULL, NULL, N'Generated');

WITH Days AS (
    SELECT @FromDate AS d
    UNION ALL
    SELECT DATEADD(day, 1, d) FROM Days WHERE d < @ToDate
)
INSERT INTO [SEU].[DimCurriculumDate]
    ([CURRICULUM_DATE_SEQNO], [CURRICULUM_DATE], [CURRICULUM_YEAR], [CURRICULUM_QUARTER], [CURRICULUM_MONTH],
     [CURRICULUM_YEARWEEK], [CURRICULUM_MONTHWEEK], [CURRICULUM_DAY], [CURRICULUM_DAY_NAME],
     [CURRICULUM_HIJRI_YEAR], [CURRICULUM_HIJRI_MONTH], [CURRICULUM_HIJRI_DAY], [DATA_ORIGIN])
SELECT
    CONVERT(int, CONVERT(char(8), d, 112)),
    d,
    YEAR(d),
    DATEPART(quarter, d),
    MONTH(d),
    DATEPART(week, d),
    DATEPART(week, d) - DATEPART(week, DATEFROMPARTS(YEAR(d), MONTH(d), 1)) + 1,
    DAY(d),
    DATENAME(weekday, d),
    TRY_CAST(FORMAT(d, 'yyyy', 'ar-SA') AS numeric(4, 0)),
    TRY_CAST(FORMAT(d, 'MM', 'ar-SA') AS numeric(2, 0)),
    TRY_CAST(FORMAT(d, 'dd', 'ar-SA') AS numeric(2, 0)),
    N'Generated'
FROM Days
OPTION (MAXRECURSION 0);

-- Quick check: one row per day plus the "no date" row.
SELECT COUNT(*) AS [Rows], MIN([CURRICULUM_DATE_SEQNO]) AS [FirstKey], MAX([CURRICULUM_DATE_SEQNO]) AS [LastKey]
FROM [SEU].[DimCurriculumDate];
