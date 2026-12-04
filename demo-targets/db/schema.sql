-- Shared MySQL database used by all three repos (no foreign keys, legacy style).
CREATE TABLE users (id INT PRIMARY KEY AUTO_INCREMENT, email VARCHAR(255));
CREATE TABLE orders (id INT PRIMARY KEY AUTO_INCREMENT, user_id INT, total DECIMAL(10,2), status VARCHAR(20), created_at DATETIME);
CREATE TABLE invoices (id INT PRIMARY KEY AUTO_INCREMENT, order_id INT, user_id INT, amount DECIMAL(10,2), status VARCHAR(20));
