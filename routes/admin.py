
import os
import uuid
from decimal import Decimal, InvalidOperation
from functools import wraps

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

    cursor.close()
    connection.close()

    return render_template(
        "admin/dashboard.html",
        totals=totals,
        customers=customers,
        top_pc=top_pc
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