-- =============================================================
-- 智约平台 MySQL 8 数据库初始化脚本
-- 用途：创建数据库、用户，并赋予权限（建表由 Alembic 迁移完成）。
--
-- 重要说明：
--   1. 本脚本仅负责「建库 + 建用户 + 授权」，不负责建表；
--      表结构由 Alembic（backend/alembic）统一管理，避免两处维护不一致。
--   2. 敏感信息（数据库密码）禁止写入 Git；实际部署时替换 <DB_PASSWORD>。
--   3. 执行方式（需 MySQL 8 已安装）：
--        mysql -u root -p < backend/scripts/init_db.sql
--   4. 生产环境请使用独立强密码，并通过环境变量注入，勿硬编码。
-- =============================================================

-- 创建数据库（utf8mb4 字符集，兼容中文与 emoji）
CREATE DATABASE IF NOT EXISTS `zhiyue`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

-- 创建应用账号（仅授权本项目库，最小权限原则）
-- 注意：'%' 允许任意主机连接；生产环境建议收紧为具体主机或内网网段。
CREATE USER IF NOT EXISTS 'zhiyue'@'%' IDENTIFIED BY '<DB_PASSWORD>';

-- 授权：本项目库的全部表权限（不授予全局/系统库权限）
GRANT ALL PRIVILEGES ON `zhiyue`.* TO 'zhiyue'@'%';

-- 应用更改
FLUSH PRIVILEGES;

-- =============================================================
-- 说明：以下内容由 Alembic 迁移创建，此处仅列出预期表清单供核对，
--       不作为建表 SQL（避免与迁移文件不一致）。
--
-- 预期表（14 张）：
--   colleges              学院
--   users                 用户
--   user_roles            用户-角色关联
--   venues                场地
--   venue_hours           场地开放时间
--   venue_maintenance     场地维护时段
--   bookings              预约
--   booking_checkins      签到记录
--   credit_accounts       信用分账户
--   credit_records        信用分流水
--   no_show_settlements   爽约结算
--   appeals               申诉
--   appeal_attachments    申诉附件
--   audit_logs            操作审计日志
--
-- 迁移执行命令（在 backend 目录下）：
--   alembic upgrade head
-- =============================================================
