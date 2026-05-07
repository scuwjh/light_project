-- Fix MySQL User Permissions
-- Run this in MySQL Docker container

-- Grant all privileges to assess_user from any host
GRANT ALL PRIVILEGES ON assess_db.* TO 'assess_user'@'%';
GRANT ALL PRIVILEGES ON assess_db.* TO 'assess_user'@'localhost';
GRANT ALL PRIVILEGES ON assess_db.* TO 'assess_user'@'172.17.0.1';

-- Flush privileges
FLUSH PRIVILEGES;

-- Show grants
SHOW GRANTS FOR 'assess_user'@'%';

SELECT 'User permissions fixed!' AS status;
