
import os
import uuid
from decimal import Decimal, InvalidOperation
from functools import wraps
from datetime import date

from flask import (
    Blueprint, render_template, request, redirect, url_for, session, abort,
    current_app
)

from db import get_db_connection
from mysql.connector import Error as MySQLError
from werkzeug.security import generate_password_hash

admin = Blueprint("admin", __name__)

ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


# =========================
# ADMIN ACCESS CONTROL
# =========================

def admin_required(view_function):
    @wraps(view_function)
    def wrapped_view(*args, **kwargs):

        # Make sure an employee is logged in
        if "employee_id" not in session:
            return redirect(url_for("employees.login"))

        connection = get_db_connection()

        if connection is None:
            abort(503)

        cursor = connection.cursor(dictionary=True)

        cursor.execute("""
            SELECT role
            FROM Employee
            WHERE emp_ID = %s
        """, (session["employee_id"],))

        employee = cursor.fetchone()

        cursor.close()
        connection.close()

        # Only Managers and Administrators can access the admin area
        allowed_roles = ["Manager", "Administrator"]

        if employee is None or employee["role"].strip().casefold() not in [
            role.casefold() for role in allowed_roles
        ]:
            session.clear()
            abort(403)

        session["employee_role"] = employee["role"]

        return view_function(*args, **kwargs)

    return wrapped_view


# =========================
# ADMIN DASHBOARD
# =========================

@admin.route("/")
@admin_required
def dashboard():

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT COUNT(*) AS order_count,
               COALESCE(SUM(total_price), 0) AS revenue
        FROM Orders
    """)

    totals = cursor.fetchone()

    cursor.execute("""
        SELECT COUNT(*) AS customer_count
        FROM Customer
    """)

    customers = cursor.fetchone()

    cursor.execute("""
        SELECT PC.model_name, SUM(OrderItem.quantity) AS units_sold
        FROM OrderItem, PC
        WHERE OrderItem.pc_ID = PC.pc_ID
        GROUP BY PC.pc_ID, PC.model_name
        ORDER BY units_sold DESC
        LIMIT 1
    """)

    top_pc = cursor.fetchone()

    # Retrieve service statistics
    cursor.execute("""
        SELECT COUNT(*) AS total_services,
               COALESCE(SUM(labor_cost), 0) AS total_labor_cost
        FROM Service
    """)

    service_totals = cursor.fetchone()

    # Count active services
    cursor.execute("""
        SELECT COUNT(*) AS active_services
        FROM Service
        WHERE status != 'Completed'
    """)

    active_services = cursor.fetchone()

    # Count overdue services
    cursor.execute("""
        SELECT COUNT(*) AS overdue_services
        FROM Service
        WHERE eta < CURDATE()
        AND status != 'Completed'
    """)

    overdue_services = cursor.fetchone()

    cursor.close()
    connection.close()

    return render_template(
        "admin/dashboard.html",
        totals=totals,
        customers=customers,
        top_pc=top_pc,
        service_totals=service_totals,
        active_services=active_services,
        overdue_services=overdue_services
    )


# =========================
# EMPLOYEE MANAGEMENT
# =========================

@admin.route("/employees")
@admin_required
def employees_list():

    # Only Administrators can manage employees
    if session.get("employee_role") != "Administrator":
        abort(403)

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT emp_ID, first_name, last_name, email, role
        FROM Employee
        ORDER BY last_name, first_name
    """)

    employees = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/employees.html",
        employees=employees
    )


# =========================
# CHANGE EMPLOYEE ROLE
# =========================

@admin.route("/employees/<int:emp_id>/role", methods=["POST"])
@admin_required
def change_employee_role(emp_id):

    # Only Administrators can change employee roles
    if session.get("employee_role") != "Administrator":
        abort(403)

    # Prevent Administrators from changing their own role
    if emp_id == session["employee_id"]:
        abort(403)

    new_role = request.form.get("role", "").strip()

    allowed_roles = [
        "Employee",
        "Manager",
        "Administrator"
    ]

    # Make sure the selected role is valid
    if new_role not in allowed_roles:
        abort(400)

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Make sure the employee exists
    cursor.execute("""
        SELECT emp_ID
        FROM Employee
        WHERE emp_ID = %s
    """, (emp_id,))

    employee = cursor.fetchone()

    if employee is None:
        cursor.close()
        connection.close()
        abort(404)

    # Update the employee's role
    cursor.execute("""
        UPDATE Employee
        SET role = %s
        WHERE emp_ID = %s
    """, (new_role, emp_id))

    connection.commit()

    cursor.close()
    connection.close()

    return redirect(url_for("admin.employees_list"))


# =========================
# ADD EMPLOYEE
# =========================

@admin.route("/employees/new", methods=["GET", "POST"])
@admin_required
def add_employee():

    # Only Administrators can create employee accounts
    if session.get("employee_role") != "Administrator":
        abort(403)

    error = None

    form = {
        "first_name": "",
        "last_name": "",
        "email": "",
        "role": "Employee"
    }

    allowed_roles = [
        "Employee",
        "Manager",
        "Administrator"
    ]

    if request.method == "POST":

        form = {
            "first_name": request.form.get("first_name", "").strip(),
            "last_name": request.form.get("last_name", "").strip(),
            "email": request.form.get("email", "").strip().lower(),
            "role": request.form.get("role", "").strip()
        }

        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # Validate the form
        if not all(form.values()) or not password or not confirm_password:
            error = "Please fill in all required fields."

        elif len(form["first_name"]) > 100 or len(form["last_name"]) > 100:
            error = "Names cannot exceed 100 characters."

        elif "@" not in form["email"] or len(form["email"]) > 255:
            error = "Please enter a valid email address."

        elif form["role"] not in allowed_roles:
            error = "Please select a valid employee role."

        elif len(password) < 8:
            error = "Password must contain at least 8 characters."

        elif password != confirm_password:
            error = "Passwords do not match."

        if error is None:

            connection = get_db_connection()

            if connection is None:
                abort(503)

            cursor = connection.cursor(dictionary=True)

            # Check whether the email is already registered
            cursor.execute("""
                SELECT emp_ID
                FROM Employee
                WHERE email = %s
            """, (form["email"],))

            existing_employee = cursor.fetchone()

            if existing_employee:
                error = "An employee with this email already exists."

            else:

                hashed_password = generate_password_hash(password)

                try:
                    cursor.execute("""
                        INSERT INTO Employee
                        (first_name, last_name, email, password, role)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        form["first_name"],
                        form["last_name"],
                        form["email"],
                        hashed_password,
                        form["role"]
                    ))

                    connection.commit()

                except MySQLError as err:
                    connection.rollback()

                    if err.errno == 1062:
                        error = "An employee with this email already exists."
                    else:
                        error = "Could not create the employee account."

            cursor.close()
            connection.close()

            if error is None:
                return redirect(url_for("admin.employees_list"))

    return render_template(
        "admin/employee_form.html",
        error=error,
        form=form,
        allowed_roles=allowed_roles
    )


# =========================
# VIEW ALL PCS
# =========================

@admin.route("/pcs")
@admin_required
def pcs():

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT pc_ID, model_name, type, price, image, is_featured
        FROM PC
        ORDER BY pc_ID
    """)

    all_pcs = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template("admin/pcs.html", pcs=all_pcs)


# =========================
# ADD A PC
# =========================

@admin.route("/pcs/new", methods=["GET", "POST"])
@admin_required
def add_pc():

    error = None
    form = {}

    if request.method == "POST":

        form, price, image, error = read_pc_form()

        if error is None:

            connection = get_db_connection()

            if connection is None:
                error = "Could not connect to the database."

            else:
                image_filename = save_image(image) if image else None

                cursor = connection.cursor()

                cursor.execute("""
                    INSERT INTO PC
                    (model_name, price, specs, type, promo_text,
                     description, image, is_featured)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    form["model_name"],
                    price,
                    form["specs"],
                    form["type"],
                    form["promo_text"] or None,
                    form["description"],
                    image_filename,
                    form["is_featured"]
                ))

                connection.commit()
                pc_id = cursor.lastrowid

                cursor.close()
                connection.close()

                return redirect(
                    url_for("products.pc_details", pc_id=pc_id)
                )

    return render_template(
        "admin/pc_form.html",
        error=error,
        form=form,
        pc=None
    )


# =========================
# EDIT A PC
# =========================

@admin.route("/pcs/<int:pc_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_pc(pc_id):

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT pc_ID, model_name, price, specs, type, promo_text,
               description, image, is_featured
        FROM PC
        WHERE pc_ID = %s
    """, (pc_id,))

    pc = cursor.fetchone()

    if pc is None:
        cursor.close()
        connection.close()
        abort(404)

    error = None

    form = {
        "model_name": pc["model_name"],
        "price": f"{pc['price']:.2f}",
        "type": pc["type"],
        "specs": pc["specs"],
        "description": pc["description"],
        "promo_text": pc["promo_text"] or "",
        "is_featured": bool(pc["is_featured"]),
    }

    if request.method == "POST":

        form, price, image, error = read_pc_form()

        if error is None:

            image_filename = (
                save_image(image) if image else pc["image"]
            )

            cursor.execute("""
                UPDATE PC
                SET model_name = %s,
                    price = %s,
                    specs = %s,
                    type = %s,
                    promo_text = %s,
                    description = %s,
                    image = %s,
                    is_featured = %s
                WHERE pc_ID = %s
            """, (
                form["model_name"],
                price,
                form["specs"],
                form["type"],
                form["promo_text"] or None,
                form["description"],
                image_filename,
                form["is_featured"],
                pc_id
            ))

            connection.commit()

            cursor.close()
            connection.close()

            return redirect(url_for("admin.pcs"))

    cursor.close()
    connection.close()

    return render_template(
        "admin/pc_form.html",
        error=error,
        form=form,
        pc=pc
    )


# =========================
# PC FORM VALIDATION
# =========================

def read_pc_form():

    form = {
        "model_name": request.form.get("model_name", "").strip(),
        "price": request.form.get("price", "").strip(),
        "type": request.form.get("type", "").strip(),
        "specs": request.form.get("specs", "").strip(),
        "description": request.form.get("description", "").strip(),
        "promo_text": request.form.get("promo_text", "").strip(),
        "is_featured": request.form.get("is_featured") == "1",
    }

    image = request.files.get("image")

    if image is not None and image.filename == "":
        image = None

    try:
        price = Decimal(form["price"])
    except InvalidOperation:
        price = None

    required = [
        "model_name",
        "price",
        "type",
        "specs",
        "description"
    ]

    error = None

    if not all(form[field] for field in required):
        error = "Please fill in all required fields."

    elif price is None or not price.is_finite() or price <= 0:
        error = "Price must be a number greater than 0."

    elif image and not allowed_image(image.filename):
        error = "Image must be a PNG, JPG or WEBP file."

    return form, price, image, error


# =========================
# IMAGE UPLOAD FUNCTIONS
# =========================

def image_extension(filename):
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def allowed_image(filename):
    return image_extension(filename) in ALLOWED_IMAGE_EXTENSIONS


def save_image(image):
    """Save an uploaded image to static/images/."""

    filename = (
        f"{uuid.uuid4().hex}.{image_extension(image.filename)}"
    )

    image_folder = os.path.join(
        current_app.static_folder,
        "images"
    )

    # Create the folder if it does not already exist
    os.makedirs(image_folder, exist_ok=True)

    image.save(os.path.join(image_folder, filename))

    return filename


@admin.route("/pcs/<int:pc_id>/delete", methods=["POST"])

@admin_required
def delete_pc(pc_id):

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)
    error = None

    try:
        cursor.execute("DELETE FROM PC WHERE pc_ID = %s", (pc_id,))
        connection.commit()
    except MySQLError:
        connection.rollback()
        error = ("This PC can't be deleted because it appears "
                 "in customer orders or service records.")

    if error is None:
        cursor.close()
        connection.close()
        return redirect(url_for("admin.pcs"))

    cursor.execute("""
        SELECT pc_ID, model_name, type, price, image, is_featured
        FROM PC
        ORDER BY pc_ID
    """)
    all_pcs = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template("admin/pcs.html", pcs=all_pcs, error=error)


# =========================
# VIEW ALL PARTS
# =========================

@admin.route("/parts")
@admin_required
def parts_list():

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT Part.part_ID,
               Part.part_name,
               Part.category,
               Part.price,
               Part.availability_status,
               Part.eta,
               Supplier.supplier_name
        FROM Part, Supplier
        WHERE Part.supplier_ID = Supplier.supplier_ID
        ORDER BY Part.part_name
    """)

    parts = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/parts.html",
        parts=parts
    )


# =========================
# ADD PART
# =========================

@admin.route("/parts/new", methods=["GET", "POST"])
@admin_required
def add_part():

    error = None

    availability_options = [
        "In Stock",
        "On Order",
        "Out of Stock"
    ]

    form = {
        "part_name": "",
        "category": "",
        "price": "",
        "availability_status": "In Stock",
        "eta": "",
        "supplier_ID": ""
    }

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Retrieve available suppliers
    cursor.execute("""
        SELECT supplier_ID, supplier_name
        FROM Supplier
        ORDER BY supplier_name
    """)

    suppliers = cursor.fetchall()

    if request.method == "POST":

        form = {
            "part_name": request.form.get("part_name", "").strip(),
            "category": request.form.get("category", "").strip(),
            "price": request.form.get("price", "").strip(),
            "availability_status": request.form.get("availability_status", ""),
            "eta": request.form.get("eta", ""),
            "supplier_ID": request.form.get("supplier_ID", "")
        }

        # Validate required fields
        if not all([
            form["part_name"],
            form["category"],
            form["price"],
            form["supplier_ID"]
        ]):
            error = "Please fill in all required fields."

        elif len(form["part_name"]) > 150:
            error = "Part name cannot exceed 150 characters."

        elif len(form["category"]) > 100:
            error = "Category cannot exceed 100 characters."

        elif form["availability_status"] not in availability_options:
            error = "Please select a valid availability status."

        elif form["supplier_ID"] not in [
            str(supplier["supplier_ID"]) for supplier in suppliers
        ]:
            error = "Please select a valid supplier."

        # Validate part price
        if error is None:

            try:
                price = Decimal(form["price"])

                if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
                    error = "Please enter a valid part cost."

            except InvalidOperation:
                error = "Please enter a valid part cost."

        # Validate ETA
        if error is None:

            eta = None

            if form["eta"]:
                try:
                    eta = date.fromisoformat(form["eta"])
                except ValueError:
                    error = "Please enter a valid ETA."

            if form["availability_status"] == "In Stock":
                eta = None

            elif form["availability_status"] == "On Order" and eta is None:
                error = "Please provide an ETA for the ordered part."

        # Insert the new part
        if error is None:

            try:
                cursor.execute("""
                    INSERT INTO Part
                    (part_name, category, price,
                     availability_status, eta, supplier_ID)
                    VALUES (%s, %s, %s, %s, %s, %s)
                """, (
                    form["part_name"],
                    form["category"],
                    price,
                    form["availability_status"],
                    eta,
                    int(form["supplier_ID"])
                ))

                connection.commit()

            except MySQLError:
                connection.rollback()
                error = "Could not add the part."

            if error is None:

                cursor.close()
                connection.close()

                return redirect(url_for("admin.parts_list"))

    cursor.close()
    connection.close()

    return render_template(
        "admin/part_form.html",
        form=form,
        suppliers=suppliers,
        availability_options=availability_options,
        error=error
    )


# =========================
# EDIT PART
# =========================

@admin.route("/parts/<int:part_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_part(part_id):

    error = None

    availability_options = [
        "In Stock",
        "On Order",
        "Out of Stock"
    ]

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Retrieve the existing part
    cursor.execute("""
        SELECT part_ID, part_name, category, price,
               availability_status, eta, supplier_ID
        FROM Part
        WHERE part_ID = %s
    """, (part_id,))

    part = cursor.fetchone()

    if part is None:
        cursor.close()
        connection.close()
        abort(404)

    # Retrieve available suppliers
    cursor.execute("""
        SELECT supplier_ID, supplier_name
        FROM Supplier
        ORDER BY supplier_name
    """)

    suppliers = cursor.fetchall()

    # Populate the form with existing part information
    form = {
        "part_name": part["part_name"],
        "category": part["category"],
        "price": str(part["price"]),
        "availability_status": part["availability_status"],
        "eta": part["eta"].isoformat() if part["eta"] else "",
        "supplier_ID": str(part["supplier_ID"])
    }

    if request.method == "POST":

        form = {
            "part_name": request.form.get("part_name", "").strip(),
            "category": request.form.get("category", "").strip(),
            "price": request.form.get("price", "").strip(),
            "availability_status": request.form.get("availability_status", ""),
            "eta": request.form.get("eta", ""),
            "supplier_ID": request.form.get("supplier_ID", "")
        }

        # Validate required fields
        if not all([
            form["part_name"],
            form["category"],
            form["price"],
            form["supplier_ID"]
        ]):
            error = "Please fill in all required fields."

        elif len(form["part_name"]) > 150:
            error = "Part name cannot exceed 150 characters."

        elif len(form["category"]) > 100:
            error = "Category cannot exceed 100 characters."

        elif form["availability_status"] not in availability_options:
            error = "Please select a valid availability status."

        elif form["supplier_ID"] not in [
            str(supplier["supplier_ID"]) for supplier in suppliers
        ]:
            error = "Please select a valid supplier."

        # Validate part price
        if error is None:

            try:
                price = Decimal(form["price"])

                if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
                    error = "Please enter a valid part cost."

            except InvalidOperation:
                error = "Please enter a valid part cost."

        # Validate ETA
        if error is None:

            eta = None

            if form["eta"]:
                try:
                    eta = date.fromisoformat(form["eta"])
                except ValueError:
                    error = "Please enter a valid ETA."

            if form["availability_status"] == "In Stock":
                eta = None

            elif form["availability_status"] == "On Order" and eta is None:
                error = "Please provide an ETA for the ordered part."

        # Update the existing part
        if error is None:

            try:
                cursor.execute("""
                    UPDATE Part
                    SET part_name = %s,
                        category = %s,
                        price = %s,
                        availability_status = %s,
                        eta = %s,
                        supplier_ID = %s
                    WHERE part_ID = %s
                """, (
                    form["part_name"],
                    form["category"],
                    price,
                    form["availability_status"],
                    eta,
                    int(form["supplier_ID"]),
                    part_id
                ))

                connection.commit()

            except MySQLError:
                connection.rollback()
                error = "Could not update the part."

            if error is None:

                cursor.close()
                connection.close()

                return redirect(url_for("admin.parts_list"))

    cursor.close()
    connection.close()

    return render_template(
        "admin/part_form.html",
        form=form,
        suppliers=suppliers,
        availability_options=availability_options,
        error=error,
        editing=True
    )


# =========================
# VIEW ALL SERVICES
# =========================

@admin.route("/services")
@admin_required
def services_list():

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT Service.service_ID,
               Service.service_type,
               Service.eta,
               Service.labor_cost,
               Service.status,
               Service.pc_ID,
               PC.model_name
        FROM Service, PC
        WHERE Service.pc_ID = PC.pc_ID
        ORDER BY Service.eta, Service.service_ID
    """)

    services = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin/services.html",
        services=services,
        today=date.today()
    )


# =========================
# ADD SERVICE
# =========================

@admin.route("/services/new", methods=["GET", "POST"])
@admin_required
def add_service():

    error = None

    service_types = [
        "Build",
        "Corrective Maintenance"
    ]

    status_options = [
        "Pending",
        "In Progress",
        "Waiting for Parts",
        "Completed"
    ]

    form = {
        "service_type": "Build",
        "eta": "",
        "labor_cost": "0.00",
        "status": "Pending",
        "pc_ID": ""
    }

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Retrieve available PC models
    cursor.execute("""
        SELECT pc_ID, model_name
        FROM PC
        ORDER BY model_name
    """)

    pcs = cursor.fetchall()

    if request.method == "POST":

        form = {
            "service_type": request.form.get("service_type", ""),
            "eta": request.form.get("eta", ""),
            "labor_cost": request.form.get("labor_cost", "").strip(),
            "status": request.form.get("status", ""),
            "pc_ID": request.form.get("pc_ID", "")
        }

        # Validate required fields
        if not all([
            form["service_type"],
            form["eta"],
            form["labor_cost"],
            form["status"],
            form["pc_ID"]
        ]):
            error = "Please fill in all required fields."

        elif form["service_type"] not in service_types:
            error = "Please select a valid service type."

        elif form["status"] not in status_options:
            error = "Please select a valid service status."

        elif form["pc_ID"] not in [
            str(pc["pc_ID"]) for pc in pcs
        ]:
            error = "Please select a valid PC model."

        # Validate labor cost
        if error is None:

            try:
                labor_cost = Decimal(form["labor_cost"])

                if (
                    not labor_cost.is_finite()
                    or labor_cost < 0
                    or labor_cost > Decimal("99999999.99")
                ):
                    error = "Please enter a valid labor cost."

            except InvalidOperation:
                error = "Please enter a valid labor cost."

        # Validate estimated completion date
        if error is None:

            try:
                eta = date.fromisoformat(form["eta"])

            except ValueError:
                error = "Please enter a valid estimated completion date."

        # Insert the new service
        if error is None:

            try:
                cursor.execute("""
                    INSERT INTO Service
                    (service_type, eta, labor_cost, status, pc_ID)
                    VALUES (%s, %s, %s, %s, %s)
                """, (
                    form["service_type"],
                    eta,
                    labor_cost,
                    form["status"],
                    int(form["pc_ID"])
                ))

                connection.commit()

            except MySQLError:
                connection.rollback()
                error = "Could not create the service."

            if error is None:

                cursor.close()
                connection.close()

                return redirect(url_for("admin.services_list"))

    cursor.close()
    connection.close()

    return render_template(
        "admin/service_form.html",
        form=form,
        pcs=pcs,
        service_types=service_types,
        status_options=status_options,
        error=error
    )


# =========================
# EDIT SERVICE
# =========================

@admin.route("/services/<int:service_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_service(service_id):

    error = None

    service_types = [
        "Build",
        "Corrective Maintenance"
    ]

    status_options = [
        "Pending",
        "In Progress",
        "Waiting for Parts",
        "Completed"
    ]

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Retrieve the existing service
    cursor.execute("""
        SELECT service_ID, service_type, eta,
               labor_cost, status, pc_ID
        FROM Service
        WHERE service_ID = %s
    """, (service_id,))

    service = cursor.fetchone()

    if service is None:
        cursor.close()
        connection.close()
        abort(404)

    # Retrieve available PC models
    cursor.execute("""
        SELECT pc_ID, model_name
        FROM PC
        ORDER BY model_name
    """)

    pcs = cursor.fetchall()

    # Populate the form with existing service information
    form = {
        "service_type": service["service_type"],
        "eta": service["eta"].isoformat(),
        "labor_cost": str(service["labor_cost"]),
        "status": service["status"],
        "pc_ID": str(service["pc_ID"])
    }

    if request.method == "POST":

        form = {
            "service_type": request.form.get("service_type", ""),
            "eta": request.form.get("eta", ""),
            "labor_cost": request.form.get("labor_cost", "").strip(),
            "status": request.form.get("status", ""),
            "pc_ID": request.form.get("pc_ID", "")
        }

        # Validate required fields
        if not all([
            form["service_type"],
            form["eta"],
            form["labor_cost"],
            form["status"],
            form["pc_ID"]
        ]):
            error = "Please fill in all required fields."

        elif form["service_type"] not in service_types:
            error = "Please select a valid service type."

        elif form["status"] not in status_options:
            error = "Please select a valid service status."

        elif form["pc_ID"] not in [
            str(pc["pc_ID"]) for pc in pcs
        ]:
            error = "Please select a valid PC model."

        # Validate labor cost
        if error is None:

            try:
                labor_cost = Decimal(form["labor_cost"])

                if (
                    not labor_cost.is_finite()
                    or labor_cost < 0
                    or labor_cost > Decimal("99999999.99")
                ):
                    error = "Please enter a valid labor cost."

            except InvalidOperation:
                error = "Please enter a valid labor cost."

        # Validate estimated completion date
        if error is None:

            try:
                eta = date.fromisoformat(form["eta"])

            except ValueError:
                error = "Please enter a valid estimated completion date."

        # Update the existing service
        if error is None:

            try:
                cursor.execute("""
                    UPDATE Service
                    SET service_type = %s,
                        eta = %s,
                        labor_cost = %s,
                        status = %s,
                        pc_ID = %s
                    WHERE service_ID = %s
                """, (
                    form["service_type"],
                    eta,
                    labor_cost,
                    form["status"],
                    int(form["pc_ID"]),
                    service_id
                ))

                connection.commit()

            except MySQLError:
                connection.rollback()
                error = "Could not update the service."

            if error is None:

                cursor.close()
                connection.close()

                return redirect(url_for("admin.services_list"))

    cursor.close()
    connection.close()

    return render_template(
        "admin/service_form.html",
        form=form,
        pcs=pcs,
        service_types=service_types,
        status_options=status_options,
        error=error,
        editing=True
    )


# =========================
# SERVICE DETAILS
# =========================

@admin.route("/services/<int:service_id>")
@admin_required
def service_details(service_id):

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Retrieve service and PC information
    cursor.execute("""
        SELECT Service.service_ID,
               Service.service_type,
               Service.eta,
               Service.labor_cost,
               Service.status,
               Service.pc_ID,
               PC.model_name
        FROM Service, PC
        WHERE Service.pc_ID = PC.pc_ID
        AND Service.service_ID = %s
    """, (service_id,))

    service = cursor.fetchone()

    if service is None:
        cursor.close()
        connection.close()
        abort(404)

    # Retrieve employees assigned to the service
    cursor.execute("""
        SELECT Employee.emp_ID,
               Employee.first_name,
               Employee.last_name,
               Employee.role
        FROM Employee, ServiceEmployee
        WHERE Employee.emp_ID = ServiceEmployee.emp_ID
        AND ServiceEmployee.service_ID = %s
        ORDER BY Employee.last_name, Employee.first_name
    """, (service_id,))

    assigned_employees = cursor.fetchall()

    # Retrieve parts assigned to the service
    cursor.execute("""
        SELECT Part.part_ID,
               Part.part_name,
               Part.category,
               Part.price,
               Part.availability_status,
               Part.eta
        FROM Part, ServicePart
        WHERE Part.part_ID = ServicePart.part_ID
        AND ServicePart.service_ID = %s
        ORDER BY Part.part_name
    """, (service_id,))

    assigned_parts = cursor.fetchall()

        # Retrieve parts not already assigned to this service
    cursor.execute("""
        SELECT part_ID, part_name, category,
               price, availability_status
        FROM Part
        WHERE part_ID NOT IN (
            SELECT part_ID
            FROM ServicePart
            WHERE service_ID = %s
        )
        ORDER BY part_name
    """, (service_id,))

    available_parts = cursor.fetchall()

        # Retrieve employees not already assigned to this service
    cursor.execute("""
        SELECT emp_ID, first_name, last_name, role
        FROM Employee
        WHERE emp_ID NOT IN (
            SELECT emp_ID
            FROM ServiceEmployee
            WHERE service_ID = %s
        )
        ORDER BY last_name, first_name
    """, (service_id,))

    available_employees = cursor.fetchall()

    # Calculate the estimated parts cost
    cursor.execute("""
        SELECT COALESCE(SUM(Part.price), 0) AS parts_cost
        FROM Part, ServicePart
        WHERE Part.part_ID = ServicePart.part_ID
        AND ServicePart.service_ID = %s
    """, (service_id,))

    parts_cost = cursor.fetchone()["parts_cost"]

    # Calculate the estimated total service cost
    total_cost = service["labor_cost"] + parts_cost

    cursor.close()
    connection.close()

    return render_template(
        "admin/service_details.html",
        service=service,
        assigned_employees=assigned_employees,
        available_employees=available_employees,
        assigned_parts=assigned_parts,
        available_parts=available_parts,
        parts_cost=parts_cost,
        total_cost=total_cost,
        today=date.today()
    )


# =========================
# ASSIGN EMPLOYEE TO SERVICE
# =========================

@admin.route("/services/<int:service_id>/employees/add", methods=["POST"])
@admin_required
def assign_employee(service_id):

    emp_id = request.form.get("emp_ID", type=int)

    if emp_id is None:
        abort(400)

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Make sure the service exists
    cursor.execute("""
        SELECT service_ID
        FROM Service
        WHERE service_ID = %s
    """, (service_id,))

    service = cursor.fetchone()

    if service is None:
        cursor.close()
        connection.close()
        abort(404)

    # Make sure the employee exists
    cursor.execute("""
        SELECT emp_ID
        FROM Employee
        WHERE emp_ID = %s
    """, (emp_id,))

    employee = cursor.fetchone()

    if employee is None:
        cursor.close()
        connection.close()
        abort(404)

    # Check whether the employee is already assigned
    cursor.execute("""
        SELECT emp_ID
        FROM ServiceEmployee
        WHERE service_ID = %s
        AND emp_ID = %s
    """, (service_id, emp_id))

    existing_assignment = cursor.fetchone()

    # Assign the employee if not already assigned
    if existing_assignment is None:

        try:
            cursor.execute("""
                INSERT INTO ServiceEmployee
                (service_ID, emp_ID)
                VALUES (%s, %s)
            """, (service_id, emp_id))

            connection.commit()

        except MySQLError as err:
            connection.rollback()

            if err.errno != 1062:
                cursor.close()
                connection.close()
                abort(500)

    cursor.close()
    connection.close()

    return redirect(
        url_for("admin.service_details", service_id=service_id)
    )


# =========================
# REMOVE EMPLOYEE FROM SERVICE
# =========================

@admin.route("/services/<int:service_id>/employees/<int:emp_id>/remove",
             methods=["POST"])
@admin_required
def remove_employee(service_id, emp_id):

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor()

    try:
        cursor.execute("""
            DELETE FROM ServiceEmployee
            WHERE service_ID = %s
            AND emp_ID = %s
        """, (service_id, emp_id))

        connection.commit()

    except MySQLError:
        connection.rollback()
        abort(500)

    finally:
        cursor.close()
        connection.close()

    return redirect(
        url_for("admin.service_details", service_id=service_id)
    )


# =========================
# ASSIGN PART TO SERVICE
# =========================

@admin.route("/services/<int:service_id>/parts/add", methods=["POST"])
@admin_required
def assign_part(service_id):

    part_id = request.form.get("part_ID", type=int)

    if part_id is None:
        abort(400)

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor(dictionary=True)

    # Make sure the service exists
    cursor.execute("""
        SELECT service_ID
        FROM Service
        WHERE service_ID = %s
    """, (service_id,))

    service = cursor.fetchone()

    if service is None:
        cursor.close()
        connection.close()
        abort(404)

    # Make sure the part exists
    cursor.execute("""
        SELECT part_ID
        FROM Part
        WHERE part_ID = %s
    """, (part_id,))

    part = cursor.fetchone()

    if part is None:
        cursor.close()
        connection.close()
        abort(404)

    # Check whether the part is already assigned
    cursor.execute("""
        SELECT part_ID
        FROM ServicePart
        WHERE service_ID = %s
        AND part_ID = %s
    """, (service_id, part_id))

    existing_assignment = cursor.fetchone()

    # Assign the part if not already assigned
    if existing_assignment is None:

        try:
            cursor.execute("""
                INSERT INTO ServicePart
                (service_ID, part_ID)
                VALUES (%s, %s)
            """, (service_id, part_id))

            connection.commit()

        except MySQLError as err:
            connection.rollback()

            if err.errno != 1062:
                cursor.close()
                connection.close()
                abort(500)

    cursor.close()
    connection.close()

    return redirect(
        url_for("admin.service_details", service_id=service_id)
    )


# =========================
# REMOVE PART FROM SERVICE
# =========================

@admin.route("/services/<int:service_id>/parts/<int:part_id>/remove",
             methods=["POST"])
@admin_required
def remove_part(service_id, part_id):

    connection = get_db_connection()

    if connection is None:
        abort(503)

    cursor = connection.cursor()

    try:
        cursor.execute("""
            DELETE FROM ServicePart
            WHERE service_ID = %s
            AND part_ID = %s
        """, (service_id, part_id))

        connection.commit()

    except MySQLError:
        connection.rollback()
        abort(500)

    finally:
        cursor.close()
        connection.close()

    return redirect(
        url_for("admin.service_details", service_id=service_id)
    )