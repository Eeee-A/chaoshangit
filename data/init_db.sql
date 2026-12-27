-- ============================================================
-- 潮汕文化宣传平台 — 数据库建表 SQL
-- MySQL 5.7+, utf8mb4
-- 与 backend/models/ 下 SQLAlchemy 模型保持严格一致
-- ============================================================

CREATE DATABASE IF NOT EXISTS chaoshan_platform
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE chaoshan_platform;

-- -----------------------------------------------------------
-- 用户表
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    email           VARCHAR(255)  NOT NULL,
    phone           VARCHAR(11)   NULL,
    password_hash   VARCHAR(255)  NOT NULL,
    nickname        VARCHAR(50)   NOT NULL DEFAULT '',
    avatar_url      VARCHAR(500)  NOT NULL DEFAULT '',
    persona_type    VARCHAR(20)   NOT NULL DEFAULT 'tourist',
    interests       JSON          DEFAULT NULL,
    role            VARCHAR(10)   NOT NULL DEFAULT 'user',
    is_disabled     BOOL          NOT NULL DEFAULT FALSE,
    token_version   INT           NOT NULL DEFAULT 0 COMMENT 'JWT 撤销用版本号，登出时递增',
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE INDEX ix_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 邮箱验证码（phone 列名复用，实际存邮箱地址）
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS sms_codes (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    phone       VARCHAR(255) NOT NULL,
    code        VARCHAR(10)  NOT NULL,
    purpose     VARCHAR(20)  NOT NULL,
    used        BOOL         NOT NULL DEFAULT FALSE,
    expires_at  DATETIME     NOT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_sms_codes_phone_time (phone, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 登录失败记录（phone 列名复用，实际存邮箱地址）
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS login_attempts (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    phone       VARCHAR(255) NOT NULL,
    ip_address  VARCHAR(45)  NOT NULL DEFAULT '',
    success     BOOL         NOT NULL DEFAULT FALSE,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_login_attempts_phone_time (phone, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 美食分类
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS food_categories (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(50)  NOT NULL,
    icon        VARCHAR(255) NOT NULL DEFAULT '',
    sort_order  INT          NOT NULL DEFAULT 0,
    INDEX ix_food_categories_sort (sort_order)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 美食/店铺
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS foods (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    category_id     INT            NOT NULL,
    name            VARCHAR(100)   NOT NULL,
    type            VARCHAR(10)    NOT NULL DEFAULT 'dish' COMMENT 'dish | shop',
    description     TEXT           NOT NULL,
    image_url       VARCHAR(500)   NOT NULL DEFAULT '',
    address         VARCHAR(255)   NOT NULL DEFAULT '',
    latitude        DECIMAL(10,7)  DEFAULT NULL,
    longitude       DECIMAL(10,7)  DEFAULT NULL,
    price_range     VARCHAR(20)    NOT NULL DEFAULT '',
    rating          DECIMAL(2,1)   DEFAULT NULL,
    tags            JSON           DEFAULT NULL,
    is_recommended  BOOL           NOT NULL DEFAULT FALSE,
    view_count      INT            NOT NULL DEFAULT 0,
    created_at      DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX ix_foods_category_id (category_id),
    INDEX ix_foods_type (type),
    INDEX ix_foods_is_recommended (is_recommended)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 非遗项目
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS heritages (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100)  NOT NULL,
    category    VARCHAR(50)   NOT NULL COMMENT '国家级/省级/市级',
    type        VARCHAR(50)   NOT NULL COMMENT '传统戏剧/传统技艺/民俗...',
    description TEXT          NOT NULL,
    image_url   VARCHAR(500)  NOT NULL DEFAULT '',
    video_url   VARCHAR(500)  NOT NULL DEFAULT '',
    inheritor   VARCHAR(50)   NOT NULL DEFAULT '',
    region      VARCHAR(50)   NOT NULL,
    latitude    DECIMAL(10,7) DEFAULT NULL,
    longitude   DECIMAL(10,7) DEFAULT NULL,
    address     VARCHAR(255)  NOT NULL DEFAULT '',
    view_count  INT           NOT NULL DEFAULT 0,
    created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_heritages_category (category),
    INDEX ix_heritages_type (type),
    INDEX ix_heritages_region (region)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 民俗活动/节日
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS folk_events (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100)  NOT NULL,
    description TEXT          NOT NULL,
    event_date  DATE          NOT NULL,
    lunar_date  VARCHAR(50)   NOT NULL DEFAULT '',
    region      VARCHAR(50)   NOT NULL,
    latitude    DECIMAL(10,7) DEFAULT NULL,
    longitude   DECIMAL(10,7) DEFAULT NULL,
    address     VARCHAR(255)  NOT NULL DEFAULT '',
    image_url   VARCHAR(500)  NOT NULL DEFAULT '',
    event_type  VARCHAR(10)   NOT NULL COMMENT 'festival | event | custom',
    created_at  DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_folk_events_event_date (event_date),
    INDEX ix_folk_events_event_type (event_type),
    INDEX ix_folk_events_region (region)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 用户收藏
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_favorites (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT          NOT NULL,
    item_type   VARCHAR(20)  NOT NULL COMMENT 'food | heritage | event',
    item_id     INT          NOT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_user_favorites_user_id (user_id),
    UNIQUE INDEX ix_user_favorites_unique (user_id, item_type, item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 客服对话记录
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS chat_messages (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT          DEFAULT NULL,
    session_id  VARCHAR(64)  NOT NULL,
    role        VARCHAR(10)  NOT NULL COMMENT 'user | assistant',
    content     TEXT         NOT NULL,
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_chat_messages_session_id (session_id),
    INDEX ix_chat_messages_user_id (user_id),
    INDEX ix_chat_messages_user_session (user_id, session_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- AI 会话状态
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS chat_sessions (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    session_id    VARCHAR(64)  NOT NULL,
    user_id       INT          DEFAULT NULL,
    title         VARCHAR(200) NOT NULL DEFAULT '新对话',
    intent_state  JSON         DEFAULT NULL COMMENT 'intent/collected_params/turn/interest_hints',
    status        VARCHAR(10)  NOT NULL DEFAULT 'active' COMMENT 'active | closed',
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE INDEX ix_chat_sessions_session_id (session_id),
    INDEX ix_chat_sessions_user_updated (user_id, updated_at),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 行程计划
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS trip_plans (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT          NOT NULL,
    title         VARCHAR(100) NOT NULL,
    days          INT          NOT NULL,
    crowd_type    VARCHAR(20)  NOT NULL,
    preferences   JSON         NOT NULL,
    plan_content  JSON         DEFAULT NULL,
    status        VARCHAR(20)  NOT NULL DEFAULT 'generated',
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_trip_plans_user_id (user_id),
    INDEX ix_trip_plans_user_time (user_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 社区动态
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS community_posts (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT          NOT NULL,
    title         VARCHAR(200) NOT NULL,
    content       TEXT         NOT NULL,
    images        JSON         DEFAULT NULL,
    tags          JSON         DEFAULT NULL,
    post_type     VARCHAR(20)  NOT NULL COMMENT 'recommend | challenge | social | study',
    view_count    INT          NOT NULL DEFAULT 0,
    like_count    INT          NOT NULL DEFAULT 0,
    comment_count INT          NOT NULL DEFAULT 0,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX ix_community_posts_user_id (user_id),
    INDEX ix_community_posts_user_time (user_id, created_at),
    INDEX ix_community_posts_post_type (post_type),
    INDEX ix_community_posts_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 评论
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS post_comments (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    post_id     INT      NOT NULL,
    user_id     INT      NOT NULL,
    content     TEXT     NOT NULL,
    parent_id   INT      DEFAULT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_post_comments_post_id (post_id),
    INDEX ix_post_comments_post_time (post_id, created_at),
    INDEX ix_post_comments_parent_id (parent_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 点赞
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS post_likes (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    post_id     INT      NOT NULL,
    user_id     INT      NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE INDEX ix_post_likes_unique (post_id, user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 私信
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS private_messages (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    sender_id   INT      NOT NULL,
    receiver_id INT      NOT NULL,
    content     TEXT     NOT NULL,
    is_read     BOOL     NOT NULL DEFAULT FALSE,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_private_messages_sender_id (sender_id),
    INDEX ix_private_messages_receiver_id (receiver_id),
    INDEX ix_private_messages_sender_receiver (sender_id, receiver_id, created_at),
    INDEX ix_private_messages_receiver_sender (receiver_id, sender_id, created_at),
    INDEX ix_private_messages_unread (receiver_id, is_read)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 气象数据
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS weather_records (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    region        VARCHAR(50)   NOT NULL,
    temperature   DECIMAL(5,1)  NOT NULL,
    humidity      INT           NOT NULL,
    weather_desc  VARCHAR(50)   NOT NULL,
    wind_level    INT           NOT NULL DEFAULT 0,
    record_time   DATETIME      NOT NULL,
    created_at    DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_weather_records_region (region),
    INDEX ix_weather_records_record_time (record_time),
    INDEX ix_weather_records_region_time (region, record_time)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 酒店
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS hotels (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100)  NOT NULL,
    region          VARCHAR(50)   NOT NULL,
    address         VARCHAR(255)  NOT NULL DEFAULT '',
    latitude        DECIMAL(10,7) DEFAULT NULL,
    longitude       DECIMAL(10,7) DEFAULT NULL,
    stars           INT           NOT NULL DEFAULT 3,
    price_min       INT           NOT NULL DEFAULT 0,
    price_max       INT           NOT NULL DEFAULT 0,
    image_url       VARCHAR(500)  NOT NULL DEFAULT '',
    tags            JSON          DEFAULT NULL,
    description     TEXT          NOT NULL,
    is_recommended  BOOL          NOT NULL DEFAULT FALSE,
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX ix_hotels_region (region),
    INDEX ix_hotels_stars (stars),
    INDEX ix_hotels_is_recommended (is_recommended)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 新溪街道特色点位
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS xinqi_spots (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100) NOT NULL COMMENT '点位名称',
    category        VARCHAR(50)  NOT NULL DEFAULT '' COMMENT '分类标签',
    description     TEXT         COMMENT '详细介绍',
    image_url       VARCHAR(500) DEFAULT '' COMMENT '封面图',
    address         VARCHAR(255) DEFAULT '' COMMENT '地址',
    sort_order      INT          NOT NULL DEFAULT 0 COMMENT '排序',
    view_count      INT          NOT NULL DEFAULT 0 COMMENT '浏览次数',
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 系统配置表
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS system_configs (
    id      INT AUTO_INCREMENT PRIMARY KEY,
    `key`   VARCHAR(64) NOT NULL,
    value   TEXT        NOT NULL,
    UNIQUE INDEX ix_system_configs_key (`key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------
-- 用户点击追踪（行程规划按点击次数排序取 Top N）
-- -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS user_click_logs (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT         NOT NULL,
    item_type   VARCHAR(20) NOT NULL COMMENT 'community | folk_event',
    item_id     INT         NOT NULL,
    click_count INT         NOT NULL DEFAULT 1,
    created_at  DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX ix_user_click_logs_user_id (user_id),
    UNIQUE INDEX uq_user_click (user_id, item_type, item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
