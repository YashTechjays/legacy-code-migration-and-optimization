-- Login and payout tables of account-web (synthetic). Only manifest-account.yaml lists this
-- file, so the base demo project (manifest.yaml) and its ground truth are unchanged.
CREATE TABLE user_logins (id INT PRIMARY KEY AUTO_INCREMENT, user_id INT, username VARCHAR(64), password_md5 CHAR(32), failed_logins INT);
CREATE TABLE payouts (id INT PRIMARY KEY AUTO_INCREMENT, user_id INT, amount DECIMAL(10,2), provider_ref VARCHAR(64), status VARCHAR(20), created_at DATETIME);
