"""Only ``app/modules/orders/state_machine.py`` may write ``Order.status``.

Scans every Python file under ``app/`` and ``tests/`` (except the state
machine and this file) with ``ast`` and fails on anything that sets an order's
status:

- an assignment to ``<x>.status`` (``=``, ``+=``, annotated) whose value
  mentions ``OrderStatus`` or whose target mentions ``order``;
- ``setattr(<x>, "status", ...)`` under the same conditions;
- ``Order(..., status=...)``: new orders take the model's default;
- a statement built on ``update(Order)`` / ``insert(Order)`` that sets
  ``status`` (keyword or dict key), or any ``{Order.status: ...}`` mapping;
- raw SQL in a string literal: ``UPDATE orders ... SET ... status``.

Other models' ``status`` (carts, merchants, couriers, checkout groups) and
reading ``Order.status`` in queries are fine. Migrations are not scanned.
"""

import ast
import re
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[3]
SCANNED_DIRS = [BACKEND_DIR / "app", BACKEND_DIR / "tests"]
ALLOWED_FILES = {
    BACKEND_DIR / "app" / "modules" / "orders" / "state_machine.py",
    Path(__file__).resolve(),
}
RAW_SQL_STATUS_UPDATE = re.compile(
    r"\bupdate\s+(?:\w+\.)?\"?orders\"?\s.*?\bset\b.*?(?<![\w.])status\b",
    re.IGNORECASE | re.DOTALL,
)


def _names(node: ast.AST) -> set[str]:
    """Every identifier and attribute name inside ``node``."""
    found: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name):
            found.add(sub.id)
        elif isinstance(sub, ast.Attribute):
            found.add(sub.attr)
    return found


def _is_order_class(node: ast.AST) -> bool:
    return (isinstance(node, ast.Name) and node.id == "Order") or (
        isinstance(node, ast.Attribute) and node.attr == "Order"
    )


def _looks_like_order(target: ast.AST, value: ast.AST | None) -> bool:
    if value is not None and "OrderStatus" in _names(value):
        return True
    return any("order" in name.lower() for name in _names(target))


def _is_order_status_attr(node: ast.AST) -> bool:
    return isinstance(node, ast.Attribute) and node.attr == "status" and _is_order_class(node.value)


def _status_key(node: ast.AST | None) -> bool:
    return (isinstance(node, ast.Constant) and node.value == "status") or (
        node is not None and _is_order_status_attr(node)
    )


def _sets_status(node: ast.AST) -> bool:
    """A ``status=`` keyword or a ``"status"`` / ``Order.status`` dict key anywhere inside."""
    for sub in ast.walk(node):
        if isinstance(sub, ast.keyword) and sub.arg == "status":
            return True
        if isinstance(sub, ast.Dict) and any(_status_key(key) for key in sub.keys):
            return True
    return False


def _builds_on_order_statement(node: ast.Call) -> bool:
    """``node`` contains ``update(Order)`` or ``insert(Order)``."""
    for sub in ast.walk(node):
        if (
            isinstance(sub, ast.Call)
            and sub.args
            and _is_order_class(sub.args[0])
            and (
                (isinstance(sub.func, ast.Name) and sub.func.id in {"update", "insert"})
                or (isinstance(sub.func, ast.Attribute) and sub.func.attr in {"update", "insert"})
            )
        ):
            return True
    return False


def _flatten(targets: list[ast.expr]) -> list[ast.expr]:
    flat: list[ast.expr] = []
    for target in targets:
        if isinstance(target, ast.Tuple | ast.List):
            flat.extend(_flatten(list(target.elts)))
        else:
            flat.append(target)
    return flat


def _assigns_status(node: ast.Assign | ast.AugAssign | ast.AnnAssign) -> bool:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return any(
        isinstance(target, ast.Attribute)
        and target.attr == "status"
        and _looks_like_order(target, node.value)
        for target in _flatten(list(targets))
    )


def _call_sets_status(node: ast.Call) -> bool:
    func, args = node.func, node.args
    if isinstance(func, ast.Name) and func.id == "setattr":
        return (
            len(args) >= 2
            and isinstance(args[1], ast.Constant)
            and args[1].value == "status"
            and _looks_like_order(args[0], args[2] if len(args) > 2 else None)
        )
    if _is_order_class(func):
        return any(kw.arg == "status" for kw in node.keywords)
    return _builds_on_order_statement(node) and _sets_status(node)


def _writes_status(node: ast.AST) -> bool:
    if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign):
        return _assigns_status(node)
    if isinstance(node, ast.Call):
        return _call_sets_status(node)
    if isinstance(node, ast.Dict):
        return any(key is not None and _is_order_status_attr(key) for key in node.keys)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return RAW_SQL_STATUS_UPDATE.search(node.value) is not None
    return False


def status_writes(source: str) -> list[int]:
    """Line numbers of every write to an order's status in ``source``."""
    return sorted(
        {
            node.lineno
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.stmt | ast.expr) and _writes_status(node)
        }
    )


def _scanned_files() -> list[Path]:
    return sorted(
        path
        for directory in SCANNED_DIRS
        for path in directory.rglob("*.py")
        if path.resolve() not in ALLOWED_FILES
    )


def test_no_code_outside_the_state_machine_writes_order_status() -> None:
    files = _scanned_files()
    assert len(files) > 100  # the scan really covers the code base
    offences = [
        f"{path.relative_to(BACKEND_DIR)}:{line}"
        for path in files
        for line in status_writes(path.read_text(encoding="utf-8"))
    ]
    assert offences == [], (
        "Order.status is written outside app/modules/orders/state_machine.py; "
        "use state_machine.transition instead:\n" + "\n".join(offences)
    )


def test_the_state_machine_itself_is_seen_writing_status() -> None:
    """The scan would catch the state machine's own write, were it not allowed."""
    source = (BACKEND_DIR / "app/modules/orders/state_machine.py").read_text(encoding="utf-8")
    assert status_writes(source) != []


# ---------------------------------------------------------------------------
# The scanner itself

FORBIDDEN = {
    "assign": "order.status = OrderStatus.ACCEPTED",
    "assign_other_name": "o.status = OrderStatus.ACCEPTED",
    "assign_order_named": "self.order.status = new_status",
    "assign_indexed": "orders[0].status = value",
    "aug_assign": "order.status += 'x'",
    "ann_assign": "order.status: OrderStatus = OrderStatus.FAILED",
    "tuple_assign": "order.status, x = OrderStatus.FAILED, 1",
    "chained_assign": "a = order.status = OrderStatus.FAILED",
    "setattr": "setattr(order, 'status', OrderStatus.DELIVERED)",
    "constructor": "Order(customer_id=c, status=OrderStatus.ACCEPTED)",
    "constructor_module": "models.Order(status=s)",
    "update_values": "update(Order).where(Order.id == i).values(status=OrderStatus.FAILED)",
    "update_dict": "update(Order).values({'status': 'failed'})",
    "update_column_key": "stmt.values({Order.status: OrderStatus.FAILED})",
    "bulk_update": "session.execute(update(Order), [{'id': i, 'status': 'failed'}])",
    "sa_update": "sa.update(Order).values(status=s)",
    "insert": "insert(Order).values(status='accepted')",
    "raw_sql": "text('UPDATE orders SET status = :s WHERE id = :i')",
    "raw_sql_multiline": "'''\n  update public.orders\n  set version = 2, status = 'x'\n'''",
}

ALLOWED = {
    "cart": "cart.status = CartStatus.CHECKED_OUT",
    "merchant": "merchant.status = MerchantStatus.APPROVED",
    "checkout_group": "group_row.status = CheckoutGroupStatus.CANCELLED",
    "dispatch": "order.dispatch_status = DispatchStatus.ASSIGNED",
    "read": "select(Order).where(Order.status == OrderStatus.ACCEPTED)",
    "compare": "assert order.status == OrderStatus.ACCEPTED",
    "local_variable": "status = OrderStatus.ACCEPTED",
    "other_update": "update(Courier).values(status=CourierStatus.APPROVED)",
    "order_dispatch_update": "update(Order).values(dispatch_status='assigned')",
    "raw_sql_dispatch": "text('UPDATE orders SET dispatch_status = :s')",
    "raw_sql_where": "text('UPDATE carts SET status = 1 WHERE id IN (SELECT id FROM orders)')",
    "schema_field": "OrderOut(status=order.status)",
}


@pytest.mark.parametrize("snippet", FORBIDDEN.values(), ids=FORBIDDEN.keys())
def test_scanner_flags(snippet: str) -> None:
    assert status_writes(snippet) != []


@pytest.mark.parametrize("snippet", ALLOWED.values(), ids=ALLOWED.keys())
def test_scanner_ignores(snippet: str) -> None:
    assert status_writes(snippet) == []
