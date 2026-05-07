CREATE DATABASE IF NOT EXISTS advisor_db
CHARACTER SET utf8mb4
COLLATE utf8mb4_unicode_ci;

USE advisor_db;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS order_content;
DROP TABLE IF EXISTS advisor_services;
DROP TABLE IF EXISTS advisors;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS transactions;
DROP TABLE IF EXISTS user_follow_advisor; 
SET FOREIGN_KEY_CHECKS = 1;
-- 用户表
CREATE TABLE users (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '用户id',
    email VARCHAR(255) NOT NULL COMMENT '邮箱地址',
    phone VARCHAR(32) NOT NULL COMMENT '手机号码',
    password_hash VARCHAR(255) NOT NULL COMMENT '密码哈希值',
    name VARCHAR(64) NOT NULL COMMENT '姓名',
    gender ENUM('male', 'female', 'unspecified') NOT NULL DEFAULT 'unspecified' COMMENT '性别',
    coin DECIMAL(12, 2) NOT NULL DEFAULT 0.00 COMMENT '金币数量',
    date_of_birth DATE NULL COMMENT '出生日期',
    bio VARCHAR(255) NULL COMMENT '个人简介',
    avatar_url VARCHAR(255) NULL COMMENT '头像url',
    is_active TINYINT(1) NOT NULL DEFAULT  1 COMMENT '是否在线',
    is_advisor TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否顾问',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    -- 索引
    UNIQUE KEY uk_users_email (email),
    UNIQUE KEY uk_users_phone (phone),
    KEY idx_users_is_active (is_active),
    KEY idx_users_is_advisor (is_advisor)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT="用户表";

-- 顾问表
CREATE TABLE advisors (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '顾问id',
    user_id BIGINT NOT NULL COMMENT '关联用户id',
    display_name VARCHAR(64) NOT NULL COMMENT '显示名称',
    headline VARCHAR(128) NULL COMMENT '头衔',
    about_me TEXT NULL COMMENT '详细介绍',
    work_experience_year INT NOT NULL DEFAULT 0 COMMENT '工作年限',
    reading_counts INT NOT NULL DEFAULT 0 COMMENT '咨询次数',
    complete_counts INT NOT NULL DEFAULT 0 COMMENT '完成单数',
    rating DECIMAL(3, 2) NOT NULL DEFAULT 0.00 COMMENT '评分',
    comment_counts INT NOT NULL DEFAULT 0 COMMENT '评论次数',
    response_hours DECIMAL(5, 2) NOT NULL DEFAULT 0.00 COMMENT '响应时间【小时】',
    on_time_rate DECIMAL(5, 2) NOT NULL DEFAULT 0.00 COMMENT '准时率',
    status ENUM("in_service", "out_of_service") NOT NULL DEFAULT "out_of_service" COMMENT '服务状态',
    avatar_url VARCHAR(255) NULL COMMENT '头像url',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',

    -- 外键
    CONSTRAINT fk_advisors_user_id FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,

    -- 索引
    UNIQUE KEY uk_advisors_user_id (user_id),
    UNIQUE KEY uk_advisors_display_name (display_name),
    KEY idx_advisors_status (status),
    KEY idx_advisors_rating (rating),
    KEY idx_advisors_created_at (created_at)

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='顾问表';

-- 顾问服务表
CREATE TABLE advisor_services (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '服务id',
    advisor_id BIGINT NOT NULL COMMENT '关联顾问id',
    service_type ENUM('text', 'audio', 'video', 'chat') NOT NULL COMMENT '服务类型',
    is_enabled TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否启用',
    price_cents DECIMAL(12, 2) NOT NULL DEFAULT 0 COMMENT '价格【分】',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    -- 外键
    CONSTRAINT fk_advisors_services_advisor_id FOREIGN KEY (advisor_id) REFERENCES advisors(id) ON DELETE CASCADE,

    -- 索引

    UNIQUE KEY uq_service_type_advisor (service_type, advisor_id),
    KEY idx_advisor_services_advisor_id (advisor_id),
    KEY idx_advisor_service_service_type (service_type),
    KEY idx_advisor_services_is_enabled (is_enabled)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='顾问服务表';

-- 订单表
CREATE TABLE orders (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '订单id',
    user_id BIGINT NOT NULL COMMENT '用户id',
    advisor_id BIGINT NOT NULL COMMENT '顾问id',
    service_id BIGINT COMMENT '顾问服务id',
    status ENUM('pending', 'completed', 'expired', 'cancelled') NOT NULL COMMENT '订单状态',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    replied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '回复时间',
    snap_shot_type ENUM('text', 'audio', 'video', 'chat') NOT NULL COMMENT '下单时的服务类型',
    snap_shot_price DECIMAL(12, 2) NOT NULL DEFAULT 0.00 COMMENT '下单时的价格',
    is_expedited TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否加急',
    expedited_fee DECIMAL(12, 2) NOT NULL DEFAULT 0.00 COMMENT '加急费用',
    refunded_amount DECIMAL(12, 2) NOT NULL DEFAULT 0.00 COMMENT '退还金额',
    actual_paid DECIMAL(12, 2) NOT NULL DEFAULT 0.00 COMMENT '实际支付',

    -- 外键
    CONSTRAINT fk_orders_users FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
    CONSTRAINT fk_orders_advisors FOREIGN KEY (advisor_id) REFERENCES advisors(id) ON DELETE RESTRICT,
    CONSTRAINT fk_orders_service FOREIGN KEY (service_id) REFERENCES advisor_services(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='订单表';
     
-- 订单服务内容表
CREATE TABLE order_content (
    order_id BIGINT PRIMARY KEY COMMENT '订单id',
    general_situation TEXT COMMENT '用户咨询问题的大致情况',
    specific_question TEXT COMMENT '具体要咨询的问题',
    reply_content TEXT COMMENT '顾问回复内容',
    -- 外键
    CONSTRAINT fk_order_content_order FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE

) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='订单内容表';

-- 评论表
CREATE TABLE reviews (
    order_id BIGINT PRIMARY KEY COMMENT '订单id', 
    review_content TEXT COMMENT '评论内容',
    rating DECIMAL(5, 2) NOT NULL DEFAULT 5.00 COMMENT '评分',
    tip_coin DECIMAL(12, 2) NOT NULL DEFAULT 0.00 COMMENT '打赏金额',
    service_type ENUM('text', 'audio', 'video', 'chat') NOT NULL COMMENT '服务类型',
    review_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '评论时间', 
    -- 外键
    
    CONSTRAINT fk_reviews_orders FOREIGN KEY (order_id) REFERENCES orders(id) ON  DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='评论表';

-- 交易表 
CREATE TABLE transactions (
    id BIGINT  AUTO_INCREMENT PRIMARY KEY COMMENT '交易id',
    user_id BIGINT NOT NULL COMMENT '用户id', 
    tran_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '交易时间',
    detail TEXT COMMENT '交易详情',
    credit DECIMAL(12, 2) NOT NULL DEFAULT 0.00 COMMENT '交易金额',
    -- 外键
    CONSTRAINT fk_transactions_users FOREIGN KEY (user_id) REFERENCES users(id) on DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT = '交易表';

-- 收藏关系表
CREATE TABLE user_follow_advisor (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '收藏关系id',
    user_id BIGINT NOT NULL COMMENT '用户id',
    advisor_id BIGINT NOT NULL COMMENT '顾问id',
    is_active TINYINT(1) NOT NULL DEFAULT 1 COMMENT '是否收藏',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE(user_id, advisor_id),
    -- 外键
    CONSTRAINT fk_follow_users FOREIGN KEY (user_id) REFERENCES users(id) on DELETE CASCADE,
    CONSTRAINT fk_follow_advisor FOREIGN KEY (advisor_id) REFERENCES advisors(id) on DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT = '收藏关系表';
