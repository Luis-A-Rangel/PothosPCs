-- =====================================================
-- PothosPCs: Important SQL Queries
-- Database: pothos_pcs
-- Values like 1 and 'user@example.com' are examples.
-- Run the file with:
--   mysql -u testuser --password=password pothos_pcs < queries.sql
-- Before running: register a customer and place one order in the
-- app so customer 1 and order 1 exist.
-- =====================================================


-- =====================================================
-- 1. SELECT: queries the web application runs
-- =====================================================

-- Home page: featured PCs
SELECT pc_ID, model_name, price, specs, type, image
FROM PC
WHERE is_featured = TRUE;

-- Shop page: all PCs
SELECT pc_ID, model_name, price, specs, type, image
FROM PC;

-- PC details page
SELECT pc_ID, model_name, price, specs, type,
       promo_text, description, image
FROM PC
WHERE pc_ID = 1;

-- Cart: look up the PCs in the session cart
SELECT pc_ID, model_name, price, specs, image
FROM PC
WHERE pc_ID IN (1, 2, 3);

-- Registration: check whether an email already exists
SELECT customer_ID
FROM Customer
WHERE email = 'user@example.com';

-- Customer login: fetch the stored password hash
SELECT customer_ID, first_Name, last_Name, password
FROM Customer
WHERE email = 'user@example.com';

-- Customer account page
SELECT customer_ID, first_Name, last_Name, email, phone
FROM Customer
WHERE customer_ID = 1;

-- Employee login: fetch the stored password hash and role
SELECT emp_ID, first_name, last_name, email, password, role
FROM Employee
WHERE email = 'admin@example.com';

-- Admin access check: only Managers and Administrators
SELECT role
FROM Employee
WHERE emp_ID = 1;

-- Order confirmation: the order (only if it belongs to the customer)
SELECT order_ID, order_date, total_price, payment_method
FROM Orders
WHERE order_ID = 1 AND customer_ID = 1;

-- Order confirmation: PCs in that order (2-table join)
SELECT PC.pc_ID, PC.model_name, PC.specs, PC.image,
       OrderItem.quantity, OrderItem.unit_price
FROM PC
JOIN OrderItem ON PC.pc_ID = OrderItem.pc_ID
WHERE OrderItem.order_ID = 1;

-- Order history: a customer's orders with items (3-table join)
SELECT Orders.order_ID, Orders.order_date, Orders.total_price,
       Orders.payment_method, PC.pc_ID, PC.model_name,
       OrderItem.quantity, OrderItem.unit_price
FROM Orders
JOIN OrderItem ON Orders.order_ID = OrderItem.order_ID
JOIN PC ON OrderItem.pc_ID = PC.pc_ID
WHERE Orders.customer_ID = 1
ORDER BY Orders.order_date DESC, Orders.order_ID DESC;

-- Admin: all PCs
SELECT pc_ID, model_name, type, price, image, is_featured
FROM PC
ORDER BY pc_ID;


-- =====================================================
-- 2. INSERT, UPDATE, DELETE
-- Everything between START TRANSACTION and ROLLBACK is
-- undone, so running this file does not change your data.
-- =====================================================

START TRANSACTION;

-- Register a customer (the app stores a hashed password)
INSERT INTO Customer (email, password, first_Name, last_Name, phone)
VALUES ('demo@example.com', 'hashed_password_here', 'Demo', 'User', '555-0100');

-- Checkout: create the order, then its line items
INSERT INTO Orders (order_date, total_price, payment_method, customer_ID)
VALUES (CURDATE(), 2599.98, 'Credit Card', 1);

SET @new_order = LAST_INSERT_ID();

INSERT INTO OrderItem (order_ID, pc_ID, quantity, unit_price)
VALUES (@new_order, 1, 2, 1299.99);

-- Admin: add a PC
INSERT INTO PC (model_name, price, specs, type, promo_text,
                description, image, is_featured)
VALUES ('Temp Test PC', 999.99, 'Ryzen 5, 16GB RAM', 'Gaming',
        NULL, 'Temporary row for testing', NULL, FALSE);

SET @temp_pc = LAST_INSERT_ID();

-- Admin: edit that PC
UPDATE PC
SET price = 949.99,
    promo_text = 'Test sale',
    is_featured = TRUE
WHERE pc_ID = @temp_pc;

-- Admin: delete that PC (works because no order references it)
DELETE FROM PC
WHERE pc_ID = @temp_pc;

ROLLBACK;

-- Deleting a PC that has been ordered is blocked by
-- ON DELETE RESTRICT on OrderItem.pc_ID. Run this by hand
-- to demonstrate it; it fails with a foreign key error:
-- DELETE FROM PC WHERE pc_ID = 1;


-- =====================================================
-- 3. Multi-table and aggregate queries
-- Useful for reports. NOT currently exposed in the web app.
-- =====================================================

-- Revenue and units sold per PC
SELECT PC.model_name,
       SUM(OrderItem.quantity) AS units_sold,
       SUM(OrderItem.quantity * OrderItem.unit_price) AS revenue
FROM PC
JOIN OrderItem ON PC.pc_ID = OrderItem.pc_ID
GROUP BY PC.pc_ID, PC.model_name
ORDER BY revenue DESC;

-- Each customer's order count and total spent (includes customers with none)
SELECT Customer.customer_ID,
       CONCAT(Customer.first_Name, ' ', Customer.last_Name) AS customer,
       COUNT(Orders.order_ID) AS orders_placed,
       COALESCE(SUM(Orders.total_price), 0) AS total_spent
FROM Customer
LEFT JOIN Orders ON Customer.customer_ID = Orders.customer_ID
GROUP BY Customer.customer_ID, Customer.first_Name, Customer.last_Name;

-- PCs that have never been ordered
SELECT PC.pc_ID, PC.model_name
FROM PC
LEFT JOIN OrderItem ON PC.pc_ID = OrderItem.pc_ID
WHERE OrderItem.pc_ID IS NULL;

-- Orders larger than the average order (subquery)
SELECT order_ID, order_date, total_price
FROM Orders
WHERE total_price > (SELECT AVG(total_price) FROM Orders);

-- Consistency check: stored order total vs. sum of its items
-- (should return no rows)
SELECT Orders.order_ID, Orders.total_price,
       SUM(OrderItem.quantity * OrderItem.unit_price) AS items_total
FROM Orders
JOIN OrderItem ON Orders.order_ID = OrderItem.order_ID
GROUP BY Orders.order_ID, Orders.total_price
HAVING Orders.total_price <> SUM(OrderItem.quantity * OrderItem.unit_price);

-- Service jobs with the PC and assigned employees (schema supports this)
SELECT Service.service_ID, Service.service_type, Service.status,
       Service.eta, PC.model_name,
       CONCAT(Employee.first_name, ' ', Employee.last_name) AS technician
FROM Service
JOIN PC ON Service.pc_ID = PC.pc_ID
LEFT JOIN ServiceEmployee ON Service.service_ID = ServiceEmployee.service_ID
LEFT JOIN Employee ON ServiceEmployee.emp_ID = Employee.emp_ID;

-- Parts used in each service, with their supplier
SELECT ServicePart.service_ID, Part.part_name, Part.category,
       Part.price, Supplier.supplier_name
FROM ServicePart
JOIN Part ON ServicePart.part_ID = Part.part_ID
JOIN Supplier ON Part.supplier_ID = Supplier.supplier_ID;