-- Complete MySQL User Setup
-- Run this in MySQL Docker container as root

-- Drop existing user if exists (to start fresh)
DROP USER IF EXISTS 'assess_user'@'%';
DROP USER IF EXISTS 'assess_user'@'localhost';
DROP USER IF EXISTS 'assess_user'@'172.17.0.1';

-- Create user with proper authentication
CREATE USER 'assess_user'@'%' IDENTIFIED BY 'assess_pass';

-- Grant all privileges on assess_db
GRANT ALL PRIVILEGES ON assess_db.* TO 'assess_user'@'%';

-- Flush privileges to apply changes
FLUSH PRIVILEGES;

-- Verify the user was created
SELECT User, Host FROM mysql.user WHERE User = 'assess_user';

-- Show grants to verify permissions
SHOW GRANTS FOR 'assess_user'@'%';

SELECT 'User setup completed successfully!' AS status;
