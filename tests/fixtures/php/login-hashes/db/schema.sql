-- Synthetic tables of members-web.
CREATE TABLE members (id INT PRIMARY KEY AUTO_INCREMENT, username VARCHAR(64), password_hash VARCHAR(255), failed_logins INT);
CREATE TABLE old_members (id INT PRIMARY KEY AUTO_INCREMENT, username VARCHAR(64), salt VARCHAR(16), password_hash CHAR(32));
