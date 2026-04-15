from datetime import datetime
from pathlib import Path
import random
import sqlite3
import uuid

from flask import Flask, jsonify, request
from flask_cors import CORS

from agents import run_agent_graph
from agents.decision_agent import run_decision_agent
from agents.inventory_agent import run_inventory_agent
from agents.route_agent import run_route_agent
from model import demand_agent


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database.db"

app = Flask(__name__)
CORS(app)


DEFAULT_INVENTORY = [
    ("milk", 150),
    ("chocolate", 50),
    ("rice", 200),
    ("wheat", 180),
    ("sugar", 120),
    ("salt", 90),
    ("oil", 140),
    ("biscuits", 110),
    ("tea", 130),
    ("coffee", 100),
    ("soap", 80),
    ("shampoo", 70),
]

DEFAULT_USERS = [
    ("tambaram", "123", "warehouse", 21),
    ("guduvancheri", "123", "warehouse", 21),
    ("chengalpattu", "123", "warehouse", 21),
    ("delivery", "123", "delivery", 24),
]


def connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_column(table_name: str, column_name: str, definition: str) -> None:
    conn = connect()
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}
    if column_name not in columns:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")
        conn.commit()
    conn.close()


def init_db():
    conn = connect()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            age INTEGER
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS inventory (
            product TEXT PRIMARY KEY,
            stock INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_group_id TEXT,
            product TEXT NOT NULL,
            qty INTEGER NOT NULL,
            status TEXT NOT NULL,
            otp INTEGER NOT NULL,
            username TEXT NOT NULL,
            warehouse TEXT NOT NULL,
            lat REAL,
            lng REAL,
            created_at TEXT
        )
        """
    )
    conn.commit()
    conn.close()

    ensure_column("users", "age", "INTEGER")
    ensure_column("orders", "order_group_id", "TEXT")
    ensure_column("orders", "lat", "REAL")
    ensure_column("orders", "lng", "REAL")
    ensure_column("orders", "created_at", "TEXT")

    conn = connect()
    for item in DEFAULT_INVENTORY:
        conn.execute("INSERT OR IGNORE INTO inventory (product, stock) VALUES (?, ?)", item)
    for user in DEFAULT_USERS:
        conn.execute(
            "INSERT OR IGNORE INTO users (username, password, role, age) VALUES (?, ?, ?, ?)",
            user,
        )
    conn.commit()
    conn.close()


def normalize_inventory_rows(rows):
    return [
        {
            "product": row["product"],
            "stock": int(row["stock"]),
            "low_stock": int(row["stock"]) < 50,
        }
        for row in rows
    ]


def group_orders(rows):
    groups = {}
    for row in rows:
        order = dict(row)
        group_id = order["order_group_id"] or str(order["id"])
        groups.setdefault(
            group_id,
            {
                "order_group_id": group_id,
                "username": order["username"],
                "warehouse": order["warehouse"],
                "status": order["status"],
                "otp": order["otp"],
                "lat": order["lat"],
                "lng": order["lng"],
                "created_at": order["created_at"],
                "items": [],
            },
        )
        groups[group_id]["items"].append(
            {
                "id": order["id"],
                "product": order["product"],
                "qty": order["qty"],
                "status": order["status"],
            }
        )
    return list(groups.values())


def get_inventory_map():
    conn = connect()
    rows = conn.execute("SELECT product, stock FROM inventory").fetchall()
    conn.close()
    return {row["product"]: int(row["stock"]) for row in rows}


def calculate_route_for_products(lat, lng, products):
    inventory_map = get_inventory_map()
    total_stock = sum(inventory_map.get(product, 0) for product in products)
    total_demand = sum(demand_agent(product, 10, inventory_map.get(product, 0)) for product in products)
    route_result = run_route_agent(lat, lng)
    decision = run_decision_agent(total_stock, total_demand, route_result["distance"])
    return route_result, decision


def set_order_group_status(order_group_id: str, status: str):
    allowed_statuses = {"accepted", "rejected", "cancelled", "pending"}
    if status not in allowed_statuses:
        return jsonify({"error": "Unsupported status"}), 400

    conn = connect()
    existing = conn.execute(
        "SELECT id FROM orders WHERE order_group_id = ?",
        (order_group_id,),
    ).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Order not found"}), 404

    conn.execute(
        "UPDATE orders SET status = ? WHERE order_group_id = ?",
        (status, order_group_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": f"Order marked as {status}"})


init_db()


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "smart-warehouse"})


@app.route("/signup", methods=["POST"])
def signup():
    data = request.get_json(force=True)
    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", "")).strip()
    role = str(data.get("role", "")).strip().lower()
    age = data.get("age")

    if role not in {"user", "delivery"}:
        return jsonify({"error": "Only customer and delivery signup is allowed"}), 400
    if not username or not password:
        return jsonify({"error": "Username and password are required"}), 400
    if role == "delivery" and (age is None or int(age) < 18):
        return jsonify({"error": "Delivery users must be at least 18"}), 400

    conn = connect()
    existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": "User already exists"}), 400

    conn.execute(
        "INSERT INTO users (username, password, role, age) VALUES (?, ?, ?, ?)",
        (username, password, role, int(age) if age is not None else None),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Signup successful"})


@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True)
    username = str(data.get("username", "")).strip().lower()
    password = str(data.get("password", "")).strip()
    expected_role = data.get("role")

    conn = connect()
    user = conn.execute(
        "SELECT username, role FROM users WHERE username = ? AND password = ?",
        (username, password),
    ).fetchone()
    conn.close()

    if not user:
        return jsonify({"success": False, "error": "Invalid credentials"}), 401
    if expected_role and user["role"] != expected_role:
        return jsonify({"success": False, "error": "Role mismatch"}), 403

    return jsonify(
        {
            "success": True,
            "user": {
                "username": user["username"],
                "role": user["role"],
            },
        }
    )


@app.route("/products", methods=["GET"])
@app.route("/inventory", methods=["GET"])
def inventory():
    conn = connect()
    rows = conn.execute("SELECT product, stock FROM inventory ORDER BY product").fetchall()
    conn.close()
    return jsonify(normalize_inventory_rows(rows))


@app.route("/search", methods=["GET"])
def search():
    product_name = str(request.args.get("name", "")).strip().lower()
    conn = connect()
    row = conn.execute("SELECT product, stock FROM inventory WHERE product = ?", (product_name,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Product not found"}), 404
    return jsonify({"product": row["product"], "stock": int(row["stock"])})


@app.route("/inventory/update", methods=["POST"])
def update_inventory():
    data = request.get_json(force=True)
    product = str(data.get("product", "")).strip().lower()
    change_qty = int(data.get("qty", 0))
    if not product:
        return jsonify({"error": "Product is required"}), 400

    conn = connect()
    current_row = conn.execute("SELECT stock FROM inventory WHERE product = ?", (product,)).fetchone()
    conn.close()
    current_stock = int(current_row["stock"]) if current_row else 0
    result = run_inventory_agent(product, current_stock, change_qty, persist=True)
    return jsonify({"message": "Inventory updated", **result})


@app.route("/add_item", methods=["POST"])
def add_item():
    return update_inventory()


@app.route("/predict", methods=["GET"])
def predict():
    current_day = int(request.args.get("day", 10))
    conn = connect()
    rows = conn.execute("SELECT product, stock FROM inventory ORDER BY product").fetchall()
    conn.close()

    predictions = []
    for row in rows:
        product = row["product"]
        stock = int(row["stock"])
        predicted = demand_agent(product, current_day, stock)
        predictions.append(
            {
                "product": product,
                "stock": stock,
                "predicted_demand": predicted,
                "recommended_add": max(predicted - stock, 0),
            }
        )

    return jsonify(predictions)


@app.route("/route", methods=["POST"])
def route():
    data = request.get_json(force=True)
    lat = data.get("lat")
    lng = data.get("lng")
    products = data.get("products", [])

    if lat is None or lng is None:
        return jsonify({"error": "lat and lng are required"}), 400
    if not products:
        return jsonify({"error": "No products received"}), 400

    route_result, decision = calculate_route_for_products(float(lat), float(lng), products)
    return jsonify(
        {
            "warehouses": route_result["warehouses"],
            "best_route": route_result["best_route"],
            "selected_warehouse": route_result["selected_warehouse"],
            "distance": route_result["distance"],
            "decision": decision,
        }
    )


@app.route("/order", methods=["POST"])
def order():
    data = request.get_json(force=True)
    username = str(data.get("username", "")).strip().lower()
    products = data.get("products", [])
    quantities = data.get("quantities", [])
    lat = data.get("lat")
    lng = data.get("lng")

    if not username:
        return jsonify({"error": "Username is required"}), 400
    if lat is None or lng is None:
        return jsonify({"error": "Customer location is required"}), 400
    if not products or not quantities or len(products) != len(quantities):
        return jsonify({"error": "Products and quantities are invalid"}), 400

    conn = connect()
    user = conn.execute("SELECT username FROM users WHERE username = ?", (username,)).fetchone()
    if not user:
        conn.close()
        return jsonify({"error": "Unknown user"}), 404

    normalized_products = [str(product).strip().lower() for product in products]
    inventory_map = get_inventory_map()

    shortages = []
    for product, qty in zip(normalized_products, quantities):
        available = inventory_map.get(product, 0)
        if int(qty) <= 0:
            shortages.append({"product": product, "reason": "Quantity must be at least 1"})
        elif available < int(qty):
            shortages.append({"product": product, "reason": f"Only {available} in stock"})

    if shortages:
        conn.close()
        return jsonify({"error": "Some items cannot be fulfilled", "details": shortages}), 400

    route_result, decision = calculate_route_for_products(float(lat), float(lng), normalized_products)
    order_group_id = str(uuid.uuid4())[:8]
    otp = random.randint(1000, 9999)
    timestamp = datetime.utcnow().isoformat(timespec="seconds")

    for product, qty in zip(normalized_products, quantities):
        conn.execute(
            """
            INSERT INTO orders (order_group_id, product, qty, status, otp, username, warehouse, lat, lng, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_group_id,
                product,
                int(qty),
                "pending",
                otp,
                username,
                route_result["selected_warehouse"],
                float(lat),
                float(lng),
                timestamp,
            ),
        )

    conn.commit()
    conn.close()

    return jsonify(
        {
            "message": "Order placed successfully",
            "order_group_id": order_group_id,
            "otp": otp,
            "warehouse": route_result["selected_warehouse"],
            "route": route_result,
            "decision": decision,
        }
    )


@app.route("/orders", methods=["GET"])
def orders():
    username = request.args.get("username")
    warehouse = request.args.get("warehouse")
    status = request.args.get("status")

    query = "SELECT * FROM orders WHERE 1=1"
    params = []

    if username:
        query += " AND username = ?"
        params.append(username.strip().lower())
    if warehouse:
        query += " AND warehouse = ?"
        params.append(warehouse.strip().lower())
    if status:
        query += " AND status = ?"
        params.append(status.strip().lower())

    query += " ORDER BY created_at DESC, id DESC"

    conn = connect()
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return jsonify(group_orders(rows))


@app.route("/orders/<order_group_id>/status", methods=["POST"])
def update_order_status(order_group_id):
    data = request.get_json(force=True)
    status = str(data.get("status", "")).strip().lower()
    return set_order_group_status(order_group_id, status)


@app.route("/update_order", methods=["POST"])
def legacy_update_order():
    data = request.get_json(force=True)
    order_id = data.get("id")
    status = str(data.get("status", "")).strip().lower()
    if order_id is None:
        return jsonify({"error": "id is required"}), 400

    conn = connect()
    row = conn.execute("SELECT order_group_id FROM orders WHERE id = ?", (order_id,)).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "Order not found"}), 404
    return set_order_group_status(row["order_group_id"] or str(order_id), status)


@app.route("/clear_orders", methods=["POST"])
def clear_orders():
    data = request.get_json(force=True)
    status = str(data.get("status", "")).strip().lower()
    if not status:
        return jsonify({"error": "status is required"}), 400

    conn = connect()
    conn.execute("DELETE FROM orders WHERE status = ?", (status,))
    conn.commit()
    conn.close()
    return jsonify({"message": f"{status.title()} orders cleared"})


@app.route("/accept", methods=["POST"])
def accept():
    data = request.get_json(force=True)
    order_group_id = data.get("order_group_id")
    if not order_group_id:
        return jsonify({"error": "order_group_id is required"}), 400
    return set_order_group_status(order_group_id, "accepted")


@app.route("/cancel", methods=["POST"])
def cancel():
    data = request.get_json(force=True)
    order_group_id = data.get("order_group_id")
    if not order_group_id:
        return jsonify({"error": "order_group_id is required"}), 400
    return set_order_group_status(order_group_id, "cancelled")


@app.route("/verify", methods=["POST"])
def verify():
    data = request.get_json(force=True)
    order_group_id = str(data.get("order_id", "")).strip()
    entered_otp = int(data.get("otp", 0))

    conn = connect()
    rows = conn.execute(
        "SELECT id, product, qty, otp, status FROM orders WHERE order_group_id = ?",
        (order_group_id,),
    ).fetchall()
    if not rows:
        conn.close()
        return jsonify({"message": "Order not found"}), 404

    db_otp = int(rows[0]["otp"])
    if entered_otp != db_otp:
        conn.close()
        return jsonify({"message": "Wrong OTP"}), 400

    if all(row["status"] == "delivered" for row in rows):
        conn.close()
        return jsonify({"message": "Order already delivered"}), 400

    inventory_map = get_inventory_map()
    for row in rows:
        product = row["product"]
        new_stock = max(0, inventory_map.get(product, 0) - int(row["qty"]))
        run_inventory_agent(product, inventory_map.get(product, 0), new_stock - inventory_map.get(product, 0), persist=True)
        inventory_map[product] = new_stock

    conn.execute(
        "UPDATE orders SET status = 'delivered' WHERE order_group_id = ?",
        (order_group_id,),
    )
    conn.commit()
    conn.close()

    return jsonify({"message": "Delivered successfully"})


@app.route("/agents/run", methods=["POST"])
def agents_run():
    data = request.get_json(force=True)
    required = ["product", "day", "stock", "lat", "lng"]
    missing = [key for key in required if key not in data]
    if missing:
        return jsonify({"error": f"Missing fields: {', '.join(missing)}"}), 400

    result = run_agent_graph(
        product=str(data["product"]).strip().lower(),
        day=int(data["day"]),
        stock=int(data["stock"]),
        lat=float(data["lat"]),
        lng=float(data["lng"]),
    )
    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=True)
