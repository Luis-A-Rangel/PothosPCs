
from flask import Blueprint, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_db_connection

customers = Blueprint("customers", __name__)


@customers.route("/register", methods=["GET", "POST"])
def register():

    error = None
    success = None

    if request.method == "POST":

        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")

        if not all([first_name, last_name, email, phone, password]):
            error = "Please fill in all fields."

        else:
            connection = get_db_connection()

            if connection is None:
                error = "Could not connect to the database."

            else:
                cursor = connection.cursor(dictionary=True)

                cursor.execute(
                    "SELECT customer_ID FROM Customer WHERE email = %s",
                    (email,)
                )

                existing_customer = cursor.fetchone()

                if existing_customer:
                    error = "An account with that email already exists."

                else:
                    hashed_password = generate_password_hash(password)

                    cursor.execute("""
                        INSERT INTO Customer
                        (email, password, first_Name, last_Name, phone)
                        VALUES (%s, %s, %s, %s, %s)
                    """, (
                        email,
                        hashed_password,
                        first_name,
                        last_name,
                        phone
                    ))

                    connection.commit()

                    success = "Your account was created successfully!"

                cursor.close()
                connection.close()

                if success:
                    return render_template("login.html", error=error, registered=request.args.get("registered"))

    return render_template(
        "register.html",
        error=error,
        success=success
    )


@customers.route("/login", methods=["GET", "POST"])
def login():

    error = None

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        connection = get_db_connection()

        if connection is None:
            error = "Could not connect to the database."

        else:
            cursor = connection.cursor(dictionary=True)

            cursor.execute("""
                SELECT customer_ID, first_Name, last_Name, password
                FROM Customer
                WHERE email = %s
            """, (email,))

            customer = cursor.fetchone()

            cursor.close()
            connection.close()

            if customer and check_password_hash(customer["password"], password):

                saved_cart = session.get("cart", {})
                session.clear()
                session["cart"] = saved_cart

                session["customer_id"] = customer["customer_ID"]
                session["customer_name"] = customer["first_Name"]

                # Send the customer back to where they were (e.g. checkout)
                next_page = request.args.get("next", "")

                if next_page.startswith("/") and not next_page.startswith("//"):
                    return redirect(next_page)

                return redirect(url_for("main.home"))

            else:
                error = "Invalid email or password."

    return render_template("login.html", error=error)


@customers.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("main.home"))


@customers.route("/account")
def account():

    if "customer_id" not in session:
        return redirect(url_for("customers.login", next=request.path))

    connection = get_db_connection()

    if connection is None:
        return "Could not connect to the database."

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT customer_ID, first_Name, last_Name, email, phone
        FROM Customer
        WHERE customer_ID = %s
    """, (session["customer_id"],))

    customer = cursor.fetchone()

    cursor.close()
    connection.close()

    if customer is None:
        session.clear()
        return redirect(url_for("customers.login"))

    return render_template("account.html", customer=customer)



@customers.route("/account/orders")
def account_orders():

    if "customer_id" not in session:
        return redirect(url_for("customers.login", next=request.path))

    connection = get_db_connection()

    if connection is None:
        return "Could not connect to the database."

    cursor = connection.cursor(dictionary=True)

    # Retrieve the customer's orders and the PCs purchased.
    cursor.execute("""
        SELECT Orders.order_ID,
               Orders.order_date,
               Orders.total_price,
               Orders.payment_method,
               PC.pc_ID,
               PC.model_name,
               PC.image,
               OrderItem.quantity,
               OrderItem.unit_price
        FROM Orders, OrderItem, PC
        WHERE Orders.order_ID = OrderItem.order_ID
        AND OrderItem.pc_ID = PC.pc_ID
        AND Orders.customer_ID = %s
        ORDER BY Orders.order_date DESC, Orders.order_ID DESC
    """, (session["customer_id"],))

    rows = cursor.fetchall()

    cursor.close()
    connection.close()

    # Group PCs together under their respective orders.
    orders_by_id = {}

    for row in rows:

        order_id = row["order_ID"]

        if order_id not in orders_by_id:
            orders_by_id[order_id] = {
                "order_ID": order_id,
                "order_date": row["order_date"],
                "total_price": row["total_price"],
                "payment_method": row["payment_method"],
                "pcs": [],
                "total_quantity": 0
            }

        orders_by_id[order_id]["pcs"].append({
            "pc_ID": row["pc_ID"],
            "model_name": row["model_name"],
            "image": row["image"],
            "quantity": row["quantity"],
            "unit_price": row["unit_price"]
        })

        orders_by_id[order_id]["total_quantity"] += row["quantity"]

    orders = list(orders_by_id.values())

    return render_template("account_orders.html", orders=orders)

