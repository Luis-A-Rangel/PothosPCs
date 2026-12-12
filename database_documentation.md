## Database Documentation

### Database Overview

The PothosPCs application uses a relational MySQL database named `pothos_pcs`. The database supports customer purchasing, product catalog management, employee administration, parts inventory, and internal computer build and corrective maintenance services.

The database consists of ten related tables. Primary keys, foreign keys, and associative tables are used to organize information, maintain relationships, and enforce referential integrity.

### Database Tables

| Table | Purpose |
|---|---|
| Customer | Stores customer account information and authentication credentials. |
| Supplier | Stores supplier contact and address information. |
| Employee | Stores employee account information, authentication credentials, and organizational roles. |
| Orders | Stores customer purchase transactions, order dates, payment methods, and order totals. |
| PC | Stores computer models, prices, specifications, descriptions, images, and featured product information. |
| Part | Stores internal computer components, prices, categories, availability statuses, estimated arrival dates, and supplier references. |
| Service | Stores internal build and corrective maintenance records, labor costs, estimated completion dates, and service statuses. |
| OrderItem | Associates orders with PC models and records purchase quantities and historical unit prices. |
| ServiceEmployee | Associates employees with assigned services. |
| ServicePart | Associates required computer parts with services. |

### Relational Schema

PK represents a primary key, and FK represents a foreign key.

- **Customer:** customer_ID (PK), email, password, first_Name, last_Name, phone
- **Supplier:** supplier_ID (PK), supplier_name, contact_info, supplier_addr
- **Employee:** emp_ID (PK), first_name, last_name, role, email, password
- **Orders:** order_ID (PK), order_date, total_price, payment_method, customer_ID (FK)
- **PC:** pc_ID (PK), model_name, price, specs, type, promo_text, description, image, is_featured
- **Part:** part_ID (PK), part_name, category, price, availability_status, eta, supplier_ID (FK)
- **Service:** service_ID (PK), service_type, eta, labor_cost, status, pc_ID (FK)
- **OrderItem:** order_ID (PK, FK), pc_ID (PK, FK), quantity, unit_price
- **ServiceEmployee:** service_ID (PK, FK), emp_ID (PK, FK)
- **ServicePart:** service_ID (PK, FK), part_ID (PK, FK)

The complete database definition, including data types, constraints, foreign keys, and initial sample data, is provided in `statements.txt`.

### Database Relationships

| Parent Table | Related Table | Cardinality |
|---|---|---|
| Customer | Orders | One-to-many |
| Orders | OrderItem | One-to-many |
| PC | OrderItem | One-to-many |
| Supplier | Part | One-to-many |
| PC | Service | One-to-many |
| Service | ServiceEmployee | One-to-many |
| Employee | ServiceEmployee | One-to-many |
| Service | ServicePart | One-to-many |
| Part | ServicePart | One-to-many |

The database also supports the following many-to-many relationships through associative tables:

- Orders and PC through OrderItem.
- Service and Employee through ServiceEmployee.
- Service and Part through ServicePart.

Each order must reference an existing customer, each part must reference an existing supplier, and each service must reference an existing PC model.

Customers can exist without placing orders, and employees can exist without service assignments. Services can also be created before employees or parts are assigned.

### Major Database Design Decisions

#### Customer and Employee Separation

Customer and employee accounts are stored in separate tables because they serve different organizational purposes.

Customers use the application to browse products, place orders, and review their purchase history. Employee accounts support internal business operations and role-based administrative access.

Administrative permissions are restricted to Managers and Administrators. Employee account management is restricted to Administrators.

#### Order and OrderItem Separation

Orders stores general transaction information, while OrderItem stores the individual PC models purchased within each transaction.

This structure allows customers to purchase multiple PC models and multiple quantities of the same model within a single order.

The composite primary key in OrderItem prevents duplicate records for the same PC model within an order. The quantity attribute represents the number of units purchased.

#### Historical Purchase Prices

The PC table stores the current selling price of each computer model. OrderItem stores the unit price at the time of purchase.

This ensures that changes to current product prices do not alter historical transaction prices.

#### Supplier and Part Relationships

Supplier information is stored separately from part information to avoid duplicating supplier contact details across multiple components.

Each part references one supplier. The application is initialized with a single supplier to simplify inventory management.

Parts are maintained for internal computer builds and corrective maintenance services rather than being sold individually through the customer storefront.

#### Service Management

The Service table supports internal computer build and corrective maintenance operations.

Each service references a PC model and stores its estimated completion date, labor cost, service type, and current status.

ServiceEmployee allows multiple employees to be assigned to a service. ServicePart allows multiple distinct components to be associated with a service.

Composite primary keys prevent duplicate employee and part assignments within the same service.

#### Normalization and Data Organization

The database follows relational normalization principles by separating information into entities according to their purpose.

Customer information is stored independently of purchase transactions, supplier information is stored independently of parts, and employee information is stored independently of service assignments.

Associative tables resolve many-to-many relationships without requiring repeated groups or duplicated entity information.

This organization reduces unnecessary redundancy and helps prevent insertion, update, and deletion anomalies.

#### Data Integrity

The database uses the following constraints to maintain consistent information:

- Primary keys uniquely identify records.
- Foreign keys enforce valid relationships between tables.
- Composite primary keys prevent duplicate associations.
- UNIQUE constraints prevent duplicate account email addresses within each account table.
- NOT NULL constraints require essential information.
- DEFAULT values provide initial values for selected attributes.
- ON DELETE RESTRICT protects referenced records from inappropriate deletion.
- ON DELETE CASCADE removes dependent association records when applicable.
- ON UPDATE CASCADE maintains foreign key references when referenced identifiers change.

The application also uses input validation, parameterized SQL queries, password hashing, and transaction handling to support data consistency and security.

### Database Integration

The Flask backend communicates with MySQL using MySQL Connector/Python.

When a user interacts with the application, Flask processes the request, validates the submitted information, and executes the appropriate SQL queries. Retrieved information is passed to Jinja templates and displayed through the web interface.

The application uses SELECT, INSERT, UPDATE, and DELETE statements to support its implemented functionality.

Multi-table queries and aggregate functions are used to retrieve related information and calculate business statistics, including:

- Total customer orders.
- Recorded sales revenue.
- Registered customer count.
- Best-selling PC model.
- Total internal services.
- Active services.
- Overdue services.
- Total recorded labor costs.
- Estimated service parts and labor costs.

### Database Scope and Limitations

The current database is designed to support customer PC purchases and internal service management as separate business operations.

Services reference PC models rather than individual customer purchases. Therefore, service records are managed internally and are not directly associated with customer orders.

Parts inventory tracks availability statuses and estimated arrival dates rather than exact physical stock quantities.

Estimated service costs are calculated using recorded labor costs and the current prices of assigned parts.

The application records selected payment methods but does not process real financial transactions.

Dashboard revenue represents recorded customer order totals rather than net business profit.