# PothosPCs

A Flask + MySQL storefront for custom-built PCs. Customers can browse, search, filter, and sort PCs, register and log in, manage a shopping cart, check out, and view their account and order history.

Employees with authorized roles can access the administrative dashboard, view store statistics, and manage the PC catalog. Administrators also have access to Employee Management, where they can view employees, create employee accounts, and manage employee roles.

## Requirements

- Python 3
- MySQL or MariaDB
- MySQL running locally on port `3306`
- pip (Python package installer)
- A web browser
- VS Code or another code editor (recommended)

## Setup

### 1. Download the Project

Clone the project repository from GitHub or download the project files.

Open the project folder in VS Code or a terminal.

### 2. Create the Database and Database User

Make sure MySQL or MariaDB is running.

Create the database and database user by executing `perms.txt` as a MySQL administrator:

```bash
mysql -u root -p < perms.txt
```

This creates the `pothos_pcs` database and the database user required by the application.

### 3. Create the Tables and Populate the Database

Execute `statements.txt` to create the database tables and insert the sample data:

```bash
mysql -u testuser -p pothos_pcs < statements.txt
```

Enter the database user's password when prompted.

The SQL file also initializes the employee accounts, including the initial Administrator account. Employee passwords are stored as password hashes rather than plaintext.

Additional employee accounts can be created through the Employee Management page after logging in as an Administrator.

**Important:** The SQL file contains DROP TABLE statements, table creation statements, and sample data. Executing this file will reset the existing database tables and delete their stored data. Review the script before executing it on a database containing data you want to keep.

### 4. Configure the Database Connection

Open `db.py` and verify that the connection settings match your local MySQL configuration.

The connection settings include:

- Host: `localhost`
- Port: `3306`
- Database: `pothos_pcs`
- Username: The database user created in `perms.txt`
- Password: The password configured for that database user

Each developer may need to adjust these settings depending on their local database configuration.

### 5. Set Up Python and Install Dependencies

Create a Python virtual environment:

```bash
python -m venv .venv
```

Activate the virtual environment.

**Windows:**

```bash
.venv\Scripts\activate
```

**macOS/Linux:**

```bash
source .venv/bin/activate
```

Install the required dependencies:

```bash
pip install flask mysql-connector-python
```

### 6. Run the Application

Make sure MySQL is running and the Python virtual environment is activated.

Start the Flask application:

```bash
python app.py
```

Open a web browser and navigate to:

http://127.0.0.1:5000

The application should now be running locally.

## Customer Login

Customers can create an account directly through the website.

1. Open the website.
2. Click Register.
3. Complete the registration form.
4. Navigate to the Customer Login page.
5. Enter the registered email address and password.
6. Click Login.

Customers can browse PCs, manage their shopping cart, place orders, and view their account information and order history.

## Employee Login

Employee accounts are separate from customer accounts. Only employees assigned the Manager or Administrator role can log in to access the administrative area.

The initial Administrator account is initialized through `statements.txt` during database setup. A separate Administrator account creation script is not required.

To access the administrative dashboard:

1. Open http://127.0.0.1:5000 in your browser.
2. Navigate to the Login page.
3. Select the Employee Login option.
4. Enter the email address and password associated with an authorized employee account found in the emp_login_credentials.txt file.
5. Click Login.
6. Navigate to the Admin Dashboard.

Use the initial Administrator credentials provided by the project team when accessing the administrative area for the first time.

Customer accounts cannot be used to access the administrative dashboard.

## Employee Roles and Permissions

Administrative access is determined by the employee's assigned role in the `Employee` table.

| Role | Permissions |
| --- | --- |
| Administrator | Access the administrative dashboard, store statistics, PC management, and Employee Management. Can create employee accounts and change employee roles. |
| Manager | Access the administrative dashboard, store statistics, and PC management. Cannot create employee accounts or change employee roles. |
| Employee | Does not have access to the administrative dashboard. |
| Customer | Access customer storefront and account features only. |

Employee Management is restricted to employees with the Administrator role.

Administrative permissions are verified on the server using the employee's current role stored in the database.

## Employee Management

Administrators can manage employee accounts directly through the website without manually executing SQL statements.

To access Employee Management:

1. Log in using an Administrator account.
2. Navigate to the Admin Dashboard.
3. Select Employee Management.

The Employee Management page displays employee IDs, names, email addresses, and assigned roles. Employees are sorted alphabetically by last name and then by first name.

### Creating Employee Accounts

Administrators can create new employee accounts through the Employee Management page.

1. Navigate to Employee Management.
2. Click + Add Employee.
3. Enter the employee's first name, last name, and email address.
4. Select the employee's assigned role.
5. Enter and confirm the employee's password.
6. Click Create Employee.

New employee accounts are stored in the `Employee` table.

The employee creation form includes the following validation:

- All fields are required.
- First and last names cannot exceed 100 characters.
- Email addresses cannot exceed 255 characters and must pass email validation.
- Employee email addresses must be
## Product Photos

PC product photos are stored in `static/images/` and linked to each PC through the `image` column. `statements.txt` sets these filenames when the database is created, so rebuilding the database keeps the photos. Customers see them on the Home and Shop pages. Employees can replace a photo from the PC edit page. The photos are sample images used for demonstration only.
