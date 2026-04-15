from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
import random
import math
import uuid
from model import demand_agent

def dist(a, b):
    return math.sqrt((a[0] - b[0])**2 + (a[1] - b[1])**2)

app = Flask(__name__)
CORS(app)
warehouses = {
    "tambaram": (12.9249, 80.1000),
    "guduvancheri": (12.8420, 80.0600),
    "chengalpattu": (12.6925, 79.9770)
}
# ---------------- DATABASE ----------------
def connect():
    return sqlite3.connect("database.db", check_same_thread=False, timeout=10)

def init_db():
    conn = connect()
    c = conn.cursor()

    c.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT,
        role TEXT
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS inventory(
        product TEXT PRIMARY KEY,
        stock INTEGER
    )
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product TEXT,
        qty INTEGER,
        status TEXT,
        otp INTEGER,
        username TEXT,
        warehouse TEXT
    )
    """)

    items = [
        ("milk",150), ("chocolate",50), ("rice",200), ("wheat",180),
        ("sugar",120), ("salt",90), ("oil",140), ("biscuits",110),
        ("tea",130), ("coffee",100), ("soap",80), ("shampoo",70)
    ]

    for item in items:
        c.execute("INSERT OR IGNORE INTO inventory VALUES (?,?)", item)

    conn.commit()
    conn.close()

init_db()
import sqlite3

# ---------------- INVENTORY AGENT ----------------
def inventory_agent(product, change_qty):

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    item = cur.execute(
        "SELECT stock FROM inventory WHERE product=?",
        (product,)
    ).fetchone()

    if item:
        current_stock = item[0]
        new_stock = current_stock + change_qty

        if new_stock < 0:
            new_stock = 0

        cur.execute(
            "UPDATE inventory SET stock=? WHERE product=?",
            (new_stock, product)
        )

    else:
        if change_qty < 0:
            change_qty = 0

        cur.execute(
            "INSERT INTO inventory (product, stock) VALUES (?, ?)",
            (product, change_qty)
        )

    conn.commit()
    conn.close()
    print("\n--- DECISION AGENT (INVENTORY EVALUATION) ---")

# assume demand = 100 (or call demand_agent if needed)
    demand = 100
    distance = 5

    reward = decision_agent("inventory_agent", new_stock, demand, distance)

    print("Product:", product)
    print("New Stock:", new_stock)
    print("Reward:", reward)
    print("----------------------")

    return {"msg": "Inventory updated"}

def check_inventory():

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    items = cur.execute(
        "SELECT product, stock FROM inventory"
    ).fetchall()

    low_stock = []

    for product, stock in items:
        if stock < 50:
            low_stock.append(product)

    conn.close()

    return low_stock
@app.route("/clear_orders", methods=["POST"])
def clear_orders():
    data = request.json
    status = data.get("status")

    conn = connect()
    cur = conn.cursor()

    cur.execute("DELETE FROM orders WHERE status=?", (status,))
    conn.commit()
    conn.close()

    return jsonify({"message": f"{status} orders cleared"})
@app.route("/update_order", methods=["POST"])
def update_order():
    data = request.json
    order_id = data.get("id")
    status = data.get("status")

    conn = connect()
    cur = conn.cursor()

    cur.execute(
        "UPDATE orders SET status=? WHERE id=?",
        (status, order_id)
    )

    conn.commit()
    conn.close()

    return jsonify({"message": "Order updated"})

# ---------------- ROUTE OPTIMIZATION AGENT ----------------
@app.route("/route", methods=["POST"])
def route():

    data = request.json

    lat = data.get("lat")
    lng = data.get("lng")
    products = data.get("products")

    if not products:
        return jsonify({"error": "No products received"}), 400

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    warehouses = [
        {"name": "tambaram", "lat": 12.9249, "lng": 80.1000},
        {"name": "guduvancheri", "lat": 12.8420, "lng": 80.0600},
        {"name": "chengalpattu", "lat": 12.6925, "lng": 79.9770}
    ]

    best = min(
        warehouses,
        key=lambda w: (w["lat"] - lat)**2 + (w["lng"] - lng)**2
    )

    total_stock = 0
    total_demand = 0

    for product in products:
        stock_row = cur.execute(
            "SELECT stock FROM inventory WHERE product=?",
            (product,)
        ).fetchone()

        stock = stock_row[0] if stock_row else 0
        total_stock += stock

        demand = demand_agent(product, 10, stock)
        total_demand += demand

    distance = ((best["lat"] - lat)**2 + (best["lng"] - lng)**2) ** 0.5

    reward = decision_agent(best, total_stock, total_demand, distance)

    debug = data.get("debug", False)

    if debug:
      print("\n--- DECISION AGENT (route) ---")
      print("Nearest Warehouse:", best["name"])
      print("Products:", products)
      print("Total Stock:", total_stock)
      print("Total Demand:", total_demand)
      print("Reward:", reward)
      print("----------------------")
    conn.close()

    return jsonify({
        "warehouses": warehouses,
        "best_route": [
            [lat, lng],
            [best["lat"], best["lng"]]
        ]
    })
@app.route("/signup", methods=["POST"])
def signup():
    try:
        data = request.json
        print("SIGNUP DATA:", data)

        username = data.get("username")
        password = data.get("password")
        role = data.get("role")
        age = data.get("age")

        if not username or not password or not role:
            return jsonify({"error": "Missing fields"}), 400
        print("Received products:", products)

        conn = connect()
        cur = conn.cursor()

        # check if user already exists
        existing = cur.execute(
            "SELECT * FROM users WHERE username=?",
            (username,)
        ).fetchone()

        if existing:
            return jsonify({"error": "User already exists"}), 400

        cur.execute("""
            INSERT INTO users (username, password, role, age)
            VALUES (?, ?, ?, ?)
        """, (username, password, role, age))

        conn.commit()
        conn.close()

        return jsonify({"msg": "Signup successful"})

    except Exception as e:
        print("SIGNUP ERROR:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/login", methods=["POST"])
def login():
    data = request.json

    conn = connect()
    user = conn.execute(
        "SELECT * FROM users WHERE username=? AND password=?",
        (data["username"], data["password"])
    ).fetchone()
    conn.close()

    return jsonify({"success": bool(user)})

# ---------------- PRODUCTS ----------------
@app.route("/products")
def products():
    conn = connect()
    data = conn.execute("SELECT * FROM inventory").fetchall()
    conn.close()
    return jsonify(data)

# ---------------- INVENTORY ----------------
@app.route("/inventory")
def inventory():
    conn = connect()
    data = conn.execute("SELECT * FROM inventory").fetchall()
    conn.close()
    return jsonify(data)

# ---------------- SEARCH ----------------
@app.route("/search")
def search():
    name = request.args.get("name")

    conn = connect()
    result = conn.execute(
        "SELECT * FROM inventory WHERE product=?",
        (name,)
    ).fetchone()
    conn.close()

    if result:
        return jsonify({"name": result[0], "stock": result[1]})
    return jsonify({"msg": "Not found"}), 404

# ---------------- decision  AGENT ----------------
def decision_agent(warehouse, stock, demand, distance):

    reward = 0

    # ---------------- STOCK FACTOR ----------------
    if stock >= demand:
        reward += 50
    else:
        reward -= 100   # cannot fulfill order

    # ---------------- DISTANCE FACTOR ----------------
    if distance < 5:
        reward += 30
    elif distance < 15:
        reward += 10
    else:
        reward -= 20

    # ---------------- DEMAND FACTOR ----------------
    if demand > 100:
        reward += 20   # high priority item

    # ---------------- FINAL DECISION ----------------
    return reward

# ---------------- PLACE ORDER ----------------
import uuid

import random
import uuid

@app.route("/order", methods=["POST"])
def order():

    data = request.json

    username = data.get("username")
    products = data.get("products")
    quantities = data.get("quantities")

    # ✅ SAFETY CHECKS
    if not username:
        return jsonify({"msg": "Username missing"}), 400

    if not products or not quantities:
        return jsonify({"msg": "Invalid order data"}), 400

    if len(products) != len(quantities):
        return jsonify({"msg": "Products & quantities mismatch"}), 400

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    import random, uuid

    otp = random.randint(1000, 9999)
    order_id = str(uuid.uuid4())[:6]

    print("GENERATED OTP:", otp, "ORDER ID:", order_id)
    print("Products:", products)
    print("Quantities:", quantities)

    for i in range(len(products)):
        cur.execute("""
            INSERT INTO orders (product, qty, status, otp, username, warehouse, order_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            products[i],
            quantities[i],
            "pending",
            otp,
            username,
            "guduvancheri",
            order_id
        ))

    conn.commit()
    conn.close()

    return jsonify({
        "msg": "Order placed successfully ✅",
        "otp": otp
    })
# ---------------- GET ORDERS ----------------
@app.route("/orders")
def orders():
    username = request.args.get("username")
    warehouse = request.args.get("warehouse")

    conn = connect()

    if username:
        data = conn.execute(
            "SELECT * FROM orders WHERE username=?",
            (username,)
        ).fetchall()

    elif warehouse:
        data = conn.execute(
            "SELECT * FROM orders WHERE warehouse=?",
            (warehouse,)
        ).fetchall()
    else:
        data = conn.execute("SELECT * FROM orders").fetchall()

    conn.close()
    return jsonify(data)

# ---------------- ACCEPT ----------------
@app.route("/accept", methods=["POST"])
def accept():
    data = request.json

    conn = connect()
    conn.execute(
        "UPDATE orders SET status='accepted' WHERE id=?",
        (data["id"],)
    )
    conn.execute(
        "UPDATE inventory SET stock=stock-? WHERE product=?",
        (data["qty"], data["product"])
    )
    conn.commit()
    conn.close()

    return jsonify({"msg": "Accepted"})

# ---------------- CANCEL ----------------
@app.route("/cancel", methods=["POST"])
def cancel():
    data = request.json

    conn = connect()
    conn.execute(
        "UPDATE orders SET status='cancelled' WHERE id=?",
        (data["id"],)
    )
    conn.commit()
    conn.close()

    return jsonify({"msg": "Cancelled"})

# ---------------- VERIFY OTP ----------------
@app.route("/verify", methods=["POST"])
def verify():

    data = request.json
    order_id = data["order_id"]
    entered_otp = int(data["otp"])

    print("RECEIVED ORDER_ID:", order_id)
    print("ENTERED OTP:", entered_otp)

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    # ✅ get ALL items of that order
    orders = cur.execute(
        "SELECT product, qty, otp FROM orders WHERE order_id=?",
        (order_id,)
    ).fetchall()

    # ❌ if no order found
    if not orders:
        conn.close()
        return jsonify({"msg": "Order not found ❌"})

    # ✅ get OTP (same for all rows)
    db_otp = orders[0][2]

    print("DB OTP:", db_otp)

    # ✅ OTP check
    if entered_otp == db_otp:

        # 🔥 update ALL items status
        cur.execute(
            "UPDATE orders SET status='delivered' WHERE order_id=?",
            (order_id,)
        )

        # 🔥 reduce stock for EACH product
        for product, qty, _ in orders:
            cur.execute(
                "UPDATE inventory SET stock = stock - ? WHERE product=?",
                (qty, product)
            )

        conn.commit()
        conn.close()

        return jsonify({"msg": "Delivered successfully ✅"})

    else:
        conn.close()
        return jsonify({"msg": "Wrong OTP ❌"})
    


@app.route("/add_item", methods=["POST"])
def add_item():

    data = request.json
    product = data["name"]
    qty = int(data["qty"])

    result = inventory_agent(product, qty)

    return jsonify(result)
# ---------------- DEMAND PREDICTION AGENT ----------------
@app.route("/predict")
def predict():

    conn = connect()
    cur = conn.cursor()

    data = cur.execute("SELECT product, stock FROM inventory").fetchall()

    today = 10  # or use datetime

    result = []

    for product, stock in data:

        predicted = demand_agent(product, today, stock)

        if predicted > stock:
            add = predicted - stock
        else:
            add = 0

        result.append({
            "product": product,
            "add": add
        })

    conn.close()
    print("\n--- DECISION AGENT (DEMAND EVALUATION) ---")

    for product, stock in data:

        predicted = demand_agent(product, today, stock)

        # fake distance (not used here but needed)
        distance = 5  

        reward = decision_agent("demand_agent", stock, predicted, distance)

        print("Product:", product)
        print("Stock:", stock)
        print("Predicted Demand:", predicted)
        print("Reward:", reward)
        print("----------------------")
    return jsonify(result)

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(debug=True)