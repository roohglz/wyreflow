"""
Flask API for the Smart Restaurant Table Order Allocation System.
 
Run with:  python app.py
Then open: http://127.0.0.1:5000
"""
 
from flask import Flask, request, jsonify, render_template
from restaurant_system import RestaurantAllocationSystem, AllocationError
 
app = Flask(__name__)
system = RestaurantAllocationSystem()
 
# Seed with a starter floor plan so the demo isn't empty on first load.
for table_id, capacity in [(1, 2), (2, 2), (3, 4), (4, 4), (5, 6), (6, 8)]:
    system.add_table(table_id, capacity)
 
 
def ok(data=None, message=None):
    payload = {"success": True}
    if message:
        payload["message"] = message
    if data is not None:
        payload["data"] = data
    payload["state"] = system.state_dict()
    return jsonify(payload)
 
 
def fail(message, code=400):
    return jsonify({"success": False, "message": message}), code
 
 
@app.errorhandler(AllocationError)
def handle_allocation_error(e):
    return fail(str(e))
 
 
@app.route("/")
def index():
    return render_template("index.html")
 
 
@app.route("/api/state", methods=["GET"])
def get_state():
    return jsonify({"success": True, "state": system.state_dict()})
 
 
@app.route("/api/tables", methods=["POST"])
def add_table():
    body = request.get_json(force=True)
    table_id = int(body.get("table_id"))
    capacity = int(body.get("capacity"))
    system.add_table(table_id, capacity)
    return ok(message=f"Table {table_id} added (capacity {capacity}).")
 
 
@app.route("/api/tables/<int:table_id>", methods=["DELETE"])
def remove_table(table_id):
    system.remove_table(table_id)
    return ok(message=f"Table {table_id} removed.")
 
 
@app.route("/api/walkin", methods=["POST"])
def walkin():
    body = request.get_json(force=True)
    group_id = int(body.get("group_id"))
    group_size = int(body.get("group_size"))
    result = system.walk_in(group_id, group_size)
    return ok(message=result["message"])
 
 
@app.route("/api/reserve", methods=["POST"])
def reserve():
    body = request.get_json(force=True)
    group_id = int(body.get("group_id"))
    group_size = int(body.get("group_size"))
    result = system.reserve_table(group_id, group_size)
    return ok(message=result["message"])
 
 
@app.route("/api/honor", methods=["POST"])
def honor():
    body = request.get_json(force=True)
    group_id = int(body.get("group_id"))
    result = system.honor_reservation(group_id)
    return ok(message=result["message"])
 
 
@app.route("/api/reservations/<int:group_id>", methods=["DELETE"])
def cancel_reservation(group_id):
    result = system.cancel_reservation(group_id)
    return ok(message=result["message"])
 
 
@app.route("/api/order-item", methods=["POST"])
def order_item():
    body = request.get_json(force=True)
    group_id = int(body.get("group_id"))
    item = str(body.get("item"))
    qty = int(body.get("qty"))
    price = float(body.get("price"))
    system.add_order_item(group_id, item, qty, price)
    return ok(message=f"Added {qty} x {item} to Group {group_id}'s order.")
 
 
@app.route("/api/checkout", methods=["POST"])
def checkout():
    body = request.get_json(force=True)
    group_id = int(body.get("group_id"))
    result = system.checkout(group_id)
    return ok(message=result["message"])
 
 
if __name__ == "__main__":
    app.run(debug=True)