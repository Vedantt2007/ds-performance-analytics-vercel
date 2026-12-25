-- ============================================================================
-- DS PERFORMANCE ANALYTICS SYSTEM (APSIT - CSE Data Science)
-- Normalized MySQL 8.x Schema (3NF)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `ds_performance_analytics`
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE `ds_performance_analytics`;

-- ----------------------------------------------------------------------------
-- 1. ROLES & USERS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `roles` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `name` VARCHAR(32) NOT NULL,
    `description` VARCHAR(255) NOT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_roles_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `users` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `role_id` INT NOT NULL,
    `username` VARCHAR(64) NOT NULL,
    `email` VARCHAR(150) NOT NULL,
    `password_hash` VARCHAR(255) NOT NULL,
    `is_active` BOOLEAN NOT NULL DEFAULT TRUE,
    `last_login` DATETIME NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_users_username` (`username`),
    UNIQUE KEY `uq_users_email` (`email`),
    KEY `idx_users_role_active` (`role_id`, `is_active`),
    CONSTRAINT `fk_users_role` FOREIGN KEY (`role_id`) REFERENCES `roles`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 2. ACADEMIC CALENDAR & STRUCTURE
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `academic_years` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `year_label` VARCHAR(16) NOT NULL,
    `start_date` DATE NOT NULL,
    `end_date` DATE NOT NULL,
    `is_current` BOOLEAN NOT NULL DEFAULT FALSE,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_academic_years_label` (`year_label`),
    CONSTRAINT `chk_academic_years_dates` CHECK (`end_date` > `start_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `semesters` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `academic_year_id` INT NOT NULL,
    `sem_number` TINYINT UNSIGNED NOT NULL,
    `term_type` VARCHAR(16) NOT NULL,
    `is_active` BOOLEAN NOT NULL DEFAULT FALSE,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_semesters_year_num` (`academic_year_id`, `sem_number`),
    KEY `idx_semesters_active` (`is_active`),
    CONSTRAINT `chk_semesters_num` CHECK (`sem_number` BETWEEN 1 AND 8),
    CONSTRAINT `chk_semesters_term` CHECK (`term_type` IN ('ODD', 'EVEN')),
    CONSTRAINT `fk_semesters_year` FOREIGN KEY (`academic_year_id`) REFERENCES `academic_years`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `divisions` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `academic_year_id` INT NOT NULL,
    `division_code` VARCHAR(16) NOT NULL,
    `program_year` TINYINT UNSIGNED NOT NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_divisions_year_code` (`academic_year_id`, `division_code`),
    CONSTRAINT `chk_divisions_program_year` CHECK (`program_year` BETWEEN 1 AND 4),
    CONSTRAINT `fk_divisions_year` FOREIGN KEY (`academic_year_id`) REFERENCES `academic_years`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 3. STUDENTS & FACULTY
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `students` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `user_id` INT NULL,
    `sr_no` INT NULL,
    `student_uid` VARCHAR(32) NOT NULL,
    `roll_number` VARCHAR(16) NULL,
    `first_name` VARCHAR(60) NOT NULL,
    `last_name` VARCHAR(60) NOT NULL,
    `full_name` VARCHAR(120) NOT NULL,
    `email` VARCHAR(150) NOT NULL,
    `current_division_id` INT NULL,
    `current_semester_id` INT NULL,
    `lab_batch` VARCHAR(16) NULL,
    `admission_year_id` INT NOT NULL,
    `is_dse` BOOLEAN NOT NULL DEFAULT FALSE,
    `status` VARCHAR(24) NOT NULL DEFAULT 'ACTIVE',
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_students_user` (`user_id`),
    UNIQUE KEY `uq_students_sr_no` (`sr_no`),
    UNIQUE KEY `uq_students_uid` (`student_uid`),
    UNIQUE KEY `uq_students_email` (`email`),
    UNIQUE KEY `uq_students_div_roll` (`current_division_id`, `roll_number`),
    KEY `idx_students_name` (`full_name`),
    KEY `idx_students_status` (`status`),
    CONSTRAINT `chk_students_status` CHECK (`status` IN ('ACTIVE', 'GRADUATED', 'DROPPED', 'YEAR_DOWN')),
    CONSTRAINT `fk_students_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT `fk_students_division` FOREIGN KEY (`current_division_id`) REFERENCES `divisions`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT `fk_students_semester` FOREIGN KEY (`current_semester_id`) REFERENCES `semesters`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL,
    CONSTRAINT `fk_students_admission_year` FOREIGN KEY (`admission_year_id`) REFERENCES `academic_years`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `faculty` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `user_id` INT NULL,
    `employee_code` VARCHAR(32) NOT NULL,
    `full_name` VARCHAR(120) NOT NULL,
    `designation` VARCHAR(80) NOT NULL,
    `email` VARCHAR(150) NOT NULL,
    `department` VARCHAR(80) NOT NULL DEFAULT 'CSE (Data Science)',
    `is_active` BOOLEAN NOT NULL DEFAULT TRUE,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_faculty_user` (`user_id`),
    UNIQUE KEY `uq_faculty_emp_code` (`employee_code`),
    UNIQUE KEY `uq_faculty_email` (`email`),
    CONSTRAINT `fk_faculty_user` FOREIGN KEY (`user_id`) REFERENCES `users`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 4. CONFIGURABLE EXAM SCHEMES, SUBJECTS & FACULTY ASSIGNMENTS
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `exam_schemes` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `scheme_name` VARCHAR(80) NOT NULL,
    `ia1_max` SMALLINT UNSIGNED NOT NULL DEFAULT 20,
    `ia2_max` SMALLINT UNSIGNED NOT NULL DEFAULT 20,
    `ia_agg_rule` VARCHAR(16) NOT NULL DEFAULT 'AVG',
    `ese_max` SMALLINT UNSIGNED NOT NULL DEFAULT 80,
    `tw_max` SMALLINT UNSIGNED NOT NULL DEFAULT 25,
    `pr_or_max` SMALLINT UNSIGNED NOT NULL DEFAULT 25,
    `min_pass_pct` DECIMAL(5,2) NOT NULL DEFAULT 40.00,
    `component_pass_req` BOOLEAN NOT NULL DEFAULT TRUE,
    `credits` TINYINT UNSIGNED NOT NULL DEFAULT 3,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_exam_schemes_name` (`scheme_name`),
    CONSTRAINT `chk_exam_schemes_ia_rule` CHECK (`ia_agg_rule` IN ('AVG', 'BEST', 'SUM', 'NONE')),
    CONSTRAINT `chk_exam_schemes_pass_pct` CHECK (`min_pass_pct` BETWEEN 0.00 AND 100.00),
    CONSTRAINT `chk_exam_schemes_credits` CHECK (`credits` >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `subjects` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `subject_code` VARCHAR(24) NOT NULL,
    `subject_name` VARCHAR(150) NOT NULL,
    `semester_id` INT NOT NULL,
    `exam_scheme_id` INT NOT NULL,
    `subject_type` VARCHAR(24) NOT NULL DEFAULT 'THEORY_LAB',
    `is_elective` BOOLEAN NOT NULL DEFAULT FALSE,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_subjects_sem_code` (`semester_id`, `subject_code`),
    KEY `idx_subjects_scheme` (`exam_scheme_id`),
    CONSTRAINT `chk_subjects_type` CHECK (`subject_type` IN ('THEORY', 'THEORY_LAB', 'LAB', 'PROJECT')),
    CONSTRAINT `fk_subjects_semester` FOREIGN KEY (`semester_id`) REFERENCES `semesters`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_subjects_scheme` FOREIGN KEY (`exam_scheme_id`) REFERENCES `exam_schemes`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `faculty_subject_assignments` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `faculty_id` INT NOT NULL,
    `subject_id` INT NOT NULL,
    `division_id` INT NOT NULL,
    `semester_id` INT NOT NULL,
    `assignment_type` VARCHAR(24) NOT NULL DEFAULT 'THEORY',
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_fsa_assignment` (`faculty_id`, `subject_id`, `division_id`, `semester_id`, `assignment_type`),
    KEY `idx_fsa_div_sem` (`division_id`, `semester_id`),
    CONSTRAINT `chk_fsa_type` CHECK (`assignment_type` IN ('THEORY', 'LAB', 'COORDINATOR')),
    CONSTRAINT `fk_fsa_faculty` FOREIGN KEY (`faculty_id`) REFERENCES `faculty`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_fsa_subject` FOREIGN KEY (`subject_id`) REFERENCES `subjects`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_fsa_division` FOREIGN KEY (`division_id`) REFERENCES `divisions`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_fsa_semester` FOREIGN KEY (`semester_id`) REFERENCES `semesters`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 5. ENROLLMENTS, MARKS & MONTHLY ATTENDANCE
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `enrollments` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `student_id` INT NOT NULL,
    `subject_id` INT NOT NULL,
    `semester_id` INT NOT NULL,
    `division_id` INT NULL,
    `attempt_no` TINYINT UNSIGNED NOT NULL DEFAULT 1,
    `is_backlog_attempt` BOOLEAN NOT NULL DEFAULT FALSE,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_enrollments_attempt` (`student_id`, `subject_id`, `semester_id`, `attempt_no`),
    KEY `idx_enrollments_sem_div_sub` (`semester_id`, `division_id`, `subject_id`),
    CONSTRAINT `chk_enrollments_attempt` CHECK (`attempt_no` >= 1),
    CONSTRAINT `fk_enrollments_student` FOREIGN KEY (`student_id`) REFERENCES `students`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_enrollments_subject` FOREIGN KEY (`subject_id`) REFERENCES `subjects`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_enrollments_semester` FOREIGN KEY (`semester_id`) REFERENCES `semesters`(`id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_enrollments_division` FOREIGN KEY (`division_id`) REFERENCES `divisions`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `marks` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `enrollment_id` INT NOT NULL,
    `ia1_marks` DECIMAL(5,2) NULL,
    `ia2_marks` DECIMAL(5,2) NULL,
    `ia_final` DECIMAL(5,2) NULL,
    `ese_marks` DECIMAL(5,2) NULL,
    `tw_marks` DECIMAL(5,2) NULL,
    `pr_or_marks` DECIMAL(5,2) NULL,
    `total_marks` DECIMAL(6,2) NULL,
    `percentage` DECIMAL(5,2) NULL,
    `grade_letter` VARCHAR(4) NULL,
    `grade_point` DECIMAL(4,2) NULL,
    `result_status` VARCHAR(16) NOT NULL DEFAULT 'PENDING',
    `is_locked` BOOLEAN NOT NULL DEFAULT FALSE,
    `updated_by` INT NULL,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_marks_enrollment` (`enrollment_id`),
    KEY `idx_marks_status_enrollment` (`result_status`, `enrollment_id`),
    CONSTRAINT `chk_marks_status` CHECK (`result_status` IN ('PASS', 'FAIL_KT', 'ABSENT', 'PENDING')),
    CONSTRAINT `fk_marks_enrollment` FOREIGN KEY (`enrollment_id`) REFERENCES `enrollments`(`id`)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT `fk_marks_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `users`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `attendance` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `enrollment_id` INT NOT NULL,
    `year_month` CHAR(7) NOT NULL,
    `lectures_conducted` SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    `lectures_attended` SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    `updated_by` INT NULL,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_attendance_enroll_month` (`enrollment_id`, `year_month`),
    KEY `idx_attendance_month_enroll` (`year_month`, `enrollment_id`),
    CONSTRAINT `chk_attendance_counts` CHECK (
        `lectures_conducted` >= 0
        AND `lectures_attended` >= 0
        AND `lectures_attended` <= `lectures_conducted`
    ),
    CONSTRAINT `fk_attendance_enrollment` FOREIGN KEY (`enrollment_id`) REFERENCES `enrollments`(`id`)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT `fk_attendance_updated_by` FOREIGN KEY (`updated_by`) REFERENCES `users`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- 6. AUDIT LOGS, IMPORT HISTORY & SYSTEM CONFIGURATION
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `audit_logs` (
    `id` BIGINT AUTO_INCREMENT PRIMARY KEY,
    `actor_user_id` INT NULL,
    `entity_type` VARCHAR(48) NOT NULL,
    `entity_id` INT NOT NULL,
    `action` VARCHAR(24) NOT NULL,
    `old_value_json` TEXT NULL,
    `new_value_json` TEXT NULL,
    `reason` VARCHAR(255) NULL,
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY `idx_audit_entity_time` (`entity_type`, `entity_id`, `created_at`),
    KEY `idx_audit_actor_time` (`actor_user_id`, `created_at`),
    CONSTRAINT `chk_audit_action` CHECK (`action` IN ('CREATE', 'UPDATE', 'DELETE', 'IMPORT_UPDATE', 'LOCK')),
    CONSTRAINT `fk_audit_actor` FOREIGN KEY (`actor_user_id`) REFERENCES `users`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `import_batches` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `uploaded_by` INT NULL,
    `import_type` VARCHAR(32) NOT NULL,
    `file_name` VARCHAR(255) NOT NULL,
    `total_rows` INT UNSIGNED NOT NULL DEFAULT 0,
    `inserted_rows` INT UNSIGNED NOT NULL DEFAULT 0,
    `updated_rows` INT UNSIGNED NOT NULL DEFAULT 0,
    `failed_rows` INT UNSIGNED NOT NULL DEFAULT 0,
    `status` VARCHAR(24) NOT NULL DEFAULT 'COMPLETED',
    `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY `idx_import_batches_type_time` (`import_type`, `created_at`),
    CONSTRAINT `fk_import_batches_user` FOREIGN KEY (`uploaded_by`) REFERENCES `users`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `system_configs` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `config_key` VARCHAR(64) NOT NULL,
    `config_value_json` TEXT NOT NULL,
    `description` VARCHAR(255) NOT NULL,
    `updated_by` INT NULL,
    `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY `uq_system_configs_key` (`config_key`),
    CONSTRAINT `fk_system_configs_user` FOREIGN KEY (`updated_by`) REFERENCES `users`(`id`)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
