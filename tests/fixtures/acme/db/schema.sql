-- Shared MySQL schema used by all three repos. No foreign keys (legacy).
CREATE TABLE users (id INT PRIMARY KEY AUTO_INCREMENT, email VARCHAR(255) NOT NULL, created_at DATETIME);
CREATE TABLE products (id INT PRIMARY KEY AUTO_INCREMENT, name VARCHAR(255), price DECIMAL(10,2));
CREATE TABLE orders (id INT PRIMARY KEY AUTO_INCREMENT, user_id INT, total DECIMAL(10,2), status VARCHAR(20));
CREATE TABLE order_items (id INT PRIMARY KEY AUTO_INCREMENT, order_id INT, product_id INT, qty INT, price DECIMAL(10,2));
CREATE TABLE invoices (id INT PRIMARY KEY AUTO_INCREMENT, order_id INT, user_id INT, amount DECIMAL(10,2), due_date DATE, status VARCHAR(20), reminded_at DATETIME);
CREATE TABLE reminder_log (id INT PRIMARY KEY AUTO_INCREMENT, invoice_id INT, sent_at DATETIME);
CREATE TABLE carts (id INT PRIMARY KEY AUTO_INCREMENT, user_id INT, updated_at DATETIME);
