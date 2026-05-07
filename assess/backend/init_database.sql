-- LLM Assessment System - Database Initialization Script
-- This script creates the database and all tables

-- Create database (if using root user)
CREATE DATABASE IF NOT EXISTS assess_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE assess_db;

-- Drop existing tables if they exist (be careful in production!)
DROP TABLE IF EXISTS evaluations;
DROP TABLE IF EXISTS judgers;
DROP TABLE IF EXISTS responses;
DROP TABLE IF EXISTS contexts;
DROP TABLE IF EXISTS tasks;

-- Create tasks table
CREATE TABLE tasks (
    task_id CHAR(36) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    `desc` TEXT,
    ctx_ids JSON NOT NULL,
    judger_ids JSON NOT NULL,
    default_judger_id CHAR(36),
    judge_output_spec JSON NOT NULL,
    meta JSON NOT NULL,
    tags JSON NOT NULL,
    INDEX idx_task_name (name),
    INDEX idx_default_judger (default_judger_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create contexts table
CREATE TABLE contexts (
    ctx_id CHAR(36) PRIMARY KEY,
    msc_prompt TEXT NOT NULL,
    input JSON NOT NULL,
    note TEXT,
    tags JSON NOT NULL,
    meta JSON NOT NULL,
    INDEX idx_ctx_tags (tags(255))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create responses table
CREATE TABLE responses (
    resp_id CHAR(36) PRIMARY KEY,
    ctx_id CHAR(36) NOT NULL,
    content TEXT NOT NULL,
    producer JSON NOT NULL,
    meta JSON NOT NULL,
    INDEX idx_resp_ctx (ctx_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create judgers table
CREATE TABLE judgers (
    judger_id CHAR(36) PRIMARY KEY,
    name VARCHAR(255) NOT NULL UNIQUE,
    llm_backend JSON NOT NULL,
    prompt_template TEXT NOT NULL,
    meta JSON,
    INDEX idx_judger_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Create evaluations table
CREATE TABLE evaluations (
    eval_id CHAR(36) PRIMARY KEY,
    ctx_id CHAR(36) NOT NULL,
    resp_id CHAR(36) NOT NULL,
    judger_id CHAR(36),
    raw_judge JSON,
    grade_parse JSON,
    grade INT,
    human_review JSON,
    meta JSON NOT NULL,
    INDEX idx_eval_ctx (ctx_id),
    INDEX idx_eval_resp (resp_id),
    INDEX idx_eval_judger (judger_id),
    INDEX idx_eval_ctx_resp (ctx_id, resp_id),
    INDEX idx_eval_grade (grade)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Show created tables
SHOW TABLES;

-- Show table structures
DESCRIBE tasks;
DESCRIBE contexts;
DESCRIBE responses;
DESCRIBE judgers;
DESCRIBE evaluations;

SELECT 'Database initialization completed successfully!' AS status;
