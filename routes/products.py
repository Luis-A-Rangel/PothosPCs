from flask import Blueprint, render_template, abort, request
from db import get_db_connection

products = Blueprint("products", __name__)


@products.route("/shop")
def shop():
    search = request.args.get("q", "").strip()
    pc_type = request.args.get("type", "").strip()
    sort = request.args.get("sort", "")

    connection = get_db_connection()
    pcs = []
    types = []

    if connection:
        cursor = connection.cursor(dictionary=True)

        query = """
            SELECT pc_ID, model_name, price, specs, type, image
            FROM PC
            WHERE 1 = 1
        """
        params = []

        if search:
            query += " AND (model_name LIKE %s OR specs LIKE %s)"
            params.extend([f"%{search}%", f"%{search}%"])

        if pc_type:
            query += " AND type = %s"
            params.append(pc_type)

        if sort == "price_asc":
            query += " ORDER BY price ASC"
        elif sort == "price_desc":
            query += " ORDER BY price DESC"
        else:
            query += " ORDER BY model_name"

        cursor.execute(query, tuple(params))
        pcs = cursor.fetchall()

        cursor.execute("SELECT DISTINCT type FROM PC ORDER BY type")
        types = [row["type"] for row in cursor.fetchall()]

        cursor.close()
        connection.close()

    return render_template(
        "shop.html",
        pcs=pcs,
        types=types,
        search=search,
        selected_type=pc_type,
        sort=sort
    )


@products.route("/shop/<int:pc_id>")
def pc_details(pc_id):
    connection = get_db_connection()

    if connection is None:
        return "<h1>Database connection failed!</h1>"

    cursor = connection.cursor(dictionary=True)

    cursor.execute("""
        SELECT pc_ID, model_name, price, specs, type,
            promo_text, description, image
        FROM PC
        WHERE pc_ID = %s
    """, (pc_id,))

    pc = cursor.fetchone()

    cursor.close()
    connection.close()

    if pc is None:
        abort(404)

    return render_template("pc_details.html", pc=pc)