"""
Smart Restaurant Table Order Allocation System
------------------------------------------------
Core engine. Framework-agnostic on purpose: this module has zero Flask/HTTP
code in it, so it can be unit-tested or reused by any interface (CLI, API,
GUI) without modification.
"""

import heapq
from datetime import datetime
from enum import Enum
from dataclasses import dataclass, field, asdict
from typing import Optional


class TableStatus(Enum):
    AVAILABLE = "AVAILABLE"
    OCCUPIED = "OCCUPIED"
    RESERVED = "RESERVED"


class AllocationError(Exception):
    """Raised for any invalid or out-of-order operation on the system."""
    pass


@dataclass
class Table:
    table_id: int
    capacity: int
    status: TableStatus = TableStatus.AVAILABLE
    current_group_id: Optional[int] = None

    def to_dict(self):
        d = asdict(self)
        d["status"] = self.status.value
        return d


@dataclass
class Order:
    order_id: int
    table_id: int
    group_size: int
    items: dict = field(default_factory=dict)  # item -> (qty, price)
    total_bill: float = 0.0

    def add_item(self, name: str, qty: int, price: float):
        if qty <= 0 or price < 0:
            raise AllocationError("Quantity must be positive and price non-negative.")
        prev_qty, prev_price = self.items.get(name, (0, price))
        new_qty = prev_qty + qty
        self.items[name] = (new_qty, price)
        self.total_bill += qty * price

    def to_dict(self):
        return {
            "order_id": self.order_id,
            "table_id": self.table_id,
            "group_size": self.group_size,
            "items": [{"name": n, "qty": q, "price": p} for n, (q, p) in self.items.items()],
            "total_bill": round(self.total_bill, 2),
        }


@dataclass
class HistoryEntry:
    table_id: int
    group_id: int
    group_size: int
    check_in: datetime
    check_out: Optional[datetime]
    bill: float
    order_type: str  # "WALK_IN" or "RESERVATION"

    def to_dict(self):
        return {
            "table_id": self.table_id,
            "group_id": self.group_id,
            "group_size": self.group_size,
            "check_in": self.check_in.strftime("%Y-%m-%d %H:%M:%S"),
            "check_out": self.check_out.strftime("%Y-%m-%d %H:%M:%S") if self.check_out else None,
            "bill": round(self.bill, 2),
            "order_type": self.order_type,
            "status": "ACTIVE" if self.check_out is None else "COMPLETED",
        }


class RestaurantAllocationSystem:
    def __init__(self):
        self.tables: dict[int, Table] = {}
        self.orders: dict[int, Order] = {}          # table_id -> active Order
        self.group_table_map: dict[int, int] = {}   # group_id -> table_id
        self.waiting_queue: list[tuple[int, int, int]] = []  # (arrival_seq, group_size, group_id)
        self.reservations: dict[int, tuple[int, int]] = {}   # group_id -> (table_id, group_size)
        self.history: list[HistoryEntry] = []
        self._order_seq = 1
        self._arrival_seq = 0
        self._last_auto_seated: list[int] = []

    # ---------- Table setup ----------
    def add_table(self, table_id: int, capacity: int):
        if table_id in self.tables:
            raise AllocationError(f"Table {table_id} already exists.")
        if capacity <= 0:
            raise AllocationError("Capacity must be a positive number.")
        self.tables[table_id] = Table(table_id, capacity)

    def remove_table(self, table_id: int):
        table = self.tables.get(table_id)
        if table is None:
            raise AllocationError(f"Table {table_id} does not exist.")
        if table.status != TableStatus.AVAILABLE:
            raise AllocationError(f"Cannot remove Table {table_id}: it is currently {table.status.value}.")
        del self.tables[table_id]

    # ---------- Best-fit allocation (minimizes wasted seats) ----------
    def _find_best_table(self, group_size: int) -> Optional[Table]:
        candidates = [
            t for t in self.tables.values()
            if t.status == TableStatus.AVAILABLE and t.capacity >= group_size
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda t: t.capacity)

    # ---------- Walk-in ----------
    def walk_in(self, group_id: int, group_size: int) -> dict:
        if group_size <= 0:
            raise AllocationError("Group size must be a positive number.")
        if group_id in self.group_table_map:
            raise AllocationError(f"Group {group_id} is already seated.")
        if any(g == group_id for _, _, g in self.waiting_queue):
            raise AllocationError(f"Group {group_id} is already in the waiting queue.")
        if group_id in self.reservations:
            raise AllocationError(f"Group {group_id} has a pending reservation; use 'honor reservation' instead.")

        table = self._find_best_table(group_size)
        if table is None:
            self._arrival_seq += 1
            heapq.heappush(self.waiting_queue, (self._arrival_seq, group_size, group_id))
            return {"seated": False, "message": f"No table available. Group {group_id} added to the waiting queue."}

        self._assign_table(table, group_id, group_size, "WALK_IN")
        return {"seated": True, "table_id": table.table_id,
                "message": f"Group {group_id} seated at Table {table.table_id} (capacity {table.capacity})."}

    # ---------- Reservation ----------
    def reserve_table(self, group_id: int, group_size: int) -> dict:
        if group_size <= 0:
            raise AllocationError("Group size must be a positive number.")
        if group_id in self.reservations:
            raise AllocationError(f"Group {group_id} already has a reservation.")
        if group_id in self.group_table_map:
            raise AllocationError(f"Group {group_id} is already seated.")

        table = self._find_best_table(group_size)
        if table is None:
            raise AllocationError("No suitable table is available to reserve right now.")

        table.status = TableStatus.RESERVED
        self.reservations[group_id] = (table.table_id, group_size)
        return {"table_id": table.table_id, "message": f"Table {table.table_id} reserved for Group {group_id}."}

    def honor_reservation(self, group_id: int) -> dict:
        if group_id not in self.reservations:
            raise AllocationError(f"No reservation found for Group {group_id}.")
        table_id, group_size = self.reservations.pop(group_id)
        table = self.tables[table_id]
        table.status = TableStatus.AVAILABLE
        self._assign_table(table, group_id, group_size, "RESERVATION")
        return {"table_id": table_id, "message": f"Reservation honored. Group {group_id} seated at Table {table_id}."}

    def cancel_reservation(self, group_id: int) -> dict:
        if group_id not in self.reservations:
            raise AllocationError(f"No reservation found for Group {group_id}.")
        table_id, _ = self.reservations.pop(group_id)
        self.tables[table_id].status = TableStatus.AVAILABLE
        return {"message": f"Reservation for Group {group_id} cancelled. Table {table_id} is free again."}

    # ---------- Internal assignment ----------
    def _assign_table(self, table: Table, group_id: int, group_size: int, order_type: str):
        table.status = TableStatus.OCCUPIED
        table.current_group_id = group_id
        self.group_table_map[group_id] = table.table_id

        order = Order(self._order_seq, table.table_id, group_size)
        self.orders[table.table_id] = order
        self._order_seq += 1

        self.history.append(HistoryEntry(
            table_id=table.table_id, group_id=group_id, group_size=group_size,
            check_in=datetime.now(), check_out=None, bill=0.0, order_type=order_type
        ))

    # ---------- Order management ----------
    def add_order_item(self, group_id: int, item: str, qty: int, price: float) -> dict:
        table_id = self.group_table_map.get(group_id)
        if table_id is None:
            raise AllocationError(f"Group {group_id} does not have an active table.")
        self.orders[table_id].add_item(item, qty, price)
        return self.orders[table_id].to_dict()

    # ---------- Checkout ----------
    def checkout(self, group_id: int) -> dict:
        table_id = self.group_table_map.pop(group_id, None)
        if table_id is None:
            raise AllocationError(f"Group {group_id} does not have an active table to check out.")

        table = self.tables[table_id]
        order = self.orders.pop(table_id)

        for entry in reversed(self.history):
            if entry.table_id == table_id and entry.group_id == group_id and entry.check_out is None:
                entry.check_out = datetime.now()
                entry.bill = order.total_bill
                break

        table.status = TableStatus.AVAILABLE
        table.current_group_id = None

        self._last_auto_seated = []
        self._serve_waiting_queue()

        return {
            "message": f"Group {group_id} checked out from Table {table_id}. Bill: {order.total_bill:.2f}.",
            "bill": round(order.total_bill, 2),
            "table_id": table_id,
            "auto_seated": list(self._last_auto_seated),
        }

    # ---------- Waiting queue processing ----------
    def _serve_waiting_queue(self):
        pending = []
        while self.waiting_queue:
            arrival_seq, group_size, group_id = heapq.heappop(self.waiting_queue)
            table = self._find_best_table(group_size)
            if table:
                self._assign_table(table, group_id, group_size, "WALK_IN")
                self._last_auto_seated.append({"group_id": group_id, "table_id": table.table_id})
            else:
                pending.append((arrival_seq, group_size, group_id))
        for p in pending:
            heapq.heappush(self.waiting_queue, p)

    # ---------- Reports ----------
    def occupancy_report(self) -> dict:
        total = len(self.tables)
        occupied = sum(1 for t in self.tables.values() if t.status == TableStatus.OCCUPIED)
        reserved = sum(1 for t in self.tables.values() if t.status == TableStatus.RESERVED)
        available = total - occupied - reserved
        return {
            "total_tables": total,
            "occupied": occupied,
            "reserved": reserved,
            "available": available,
            "occupancy_rate_percent": round((occupied / total) * 100, 2) if total else 0.0,
            "waiting_count": len(self.waiting_queue),
        }

    def revenue_report(self) -> dict:
        completed = [h for h in self.history if h.check_out is not None]
        total_revenue = sum(h.bill for h in completed)
        return {
            "completed_orders": len(completed),
            "total_revenue": round(total_revenue, 2),
            "average_bill": round(total_revenue / len(completed), 2) if completed else 0.0,
        }

    # ---------- Serialization helpers for the API layer ----------
    def state_dict(self) -> dict:
        return {
            "tables": [t.to_dict() for t in sorted(self.tables.values(), key=lambda t: t.table_id)],
            "orders": {tid: o.to_dict() for tid, o in self.orders.items()},
            "queue": [{"group_id": g, "group_size": s, "position": i + 1}
                      for i, (_, s, g) in enumerate(sorted(self.waiting_queue))],
            "reservations": [{"group_id": g, "table_id": t, "group_size": s}
                              for g, (t, s) in self.reservations.items()],
            "history": [h.to_dict() for h in reversed(self.history)],
            "occupancy": self.occupancy_report(),
            "revenue": self.revenue_report(),
        }