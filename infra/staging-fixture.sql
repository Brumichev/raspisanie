BEGIN;
INSERT INTO semesters (academic_year, semester_name, date_from, date_to)
VALUES ('2026/2027', 'Осенний', '2026-09-01', '2026-12-30');
INSERT INTO academic_weeks (semester_id, week_number, date_from, date_to, week_type)
VALUES (1, 1, '2026-09-01', '2026-09-06', 'числитель');
INSERT INTO programs (code, education_level) VALUES ('CI', 'специалитет');
INSERT INTO student_groups (name, course, program_id) VALUES ('CI-5', 5, 1);
INSERT INTO subjects (name) VALUES ('Тестовая дисциплина');
INSERT INTO lesson_times (lesson_number) VALUES (1);
INSERT INTO classrooms(code) VALUES ('CI-A'), ('CI-B');
INSERT INTO schedule_entries
(semester_id, group_id, subject_id, day_of_week, lesson_number, subgroup, raw_text, source_page, classroom_id)
VALUES (1, 1, 1, 2, 1, 1, 'CI', 1, 1);
INSERT INTO student_groups (name, course, program_id) VALUES ('CI-5B', 5, 1);
INSERT INTO teachers (full_name) VALUES ('Тестовый преподаватель');
INSERT INTO classrooms(code) VALUES ('402-2');
UPDATE lesson_times SET start_time = '08:30', end_time = '10:00' WHERE lesson_number = 1;
INSERT INTO schedule_entries
(semester_id, group_id, subject_id, day_of_week, lesson_number, raw_text, source_page, classroom_id)
VALUES (1, 2, 1, 2, 1, 'CI-5B', 1, 3);
INSERT INTO schedule_teachers (schedule_entry_id, teacher_id) VALUES (2, 1);
COMMIT;
