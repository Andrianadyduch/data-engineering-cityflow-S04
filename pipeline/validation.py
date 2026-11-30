import json
import hashlib

from pathlib import Path
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation

ALLOWED_CURRENCIES = {"UAH", "USD", "EUR"}

ALLOWED_STATUSES = {
    "delivered",
    "cancelled",
    "refunded",
    "partially_refunded",
    "failed",
    "in_progress",
}

ALLOWED_EVENTS = {
    "order_created",
    "payment_confirmed",
    "merchant_accepted",
    "preparation_started",
    "ready_for_pickup",
    "courier_assigned",
    "courier_picked_up",
    "courier_arrived",
    "delivered",
}

# Перевірка ідентифікатора
def valid_identifier(value):
    return isinstance(value, str) and bool(value.strip())


# Перевірка дати та часового поясу
def parse_timestamp(value):
    if not isinstance(value, str):
        return None

    try:
        result = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if result.utcoffset() is None:
            return None

        return result.astimezone(timezone.utc)

    except ValueError:
        return None


# Перевірка числових значень
def parse_amount(value):
    if isinstance(value, bool):
        return None

    if not isinstance(value, (str, int, Decimal)):
        return None

    try:
        result = Decimal(value)

        if not result.is_finite():
            return None

        return result

    except (InvalidOperation, ValueError):
        return None


# Перевірка кількості товарів
def valid_quantity(value):
    return type(value) is int and value > 0

# Обов'язкові файли робочого експорту
REQUIRED_FILES = (
    "core_customers.json",
    "core_merchants.json",
    "core_products.json",
    "core_orders.json",
    "core_order_items.json",
    "api_orders.json",
    "events.json",
)


# Помилка, яка блокує публікацію
class QualityBlocked(Exception):
    pass

# Q01 — перевірка цілісності експорту
def load_export(directory, student_id):
    directory = Path(directory)

    try:
        manifest = json.loads(
            (directory / "manifest.json").read_text(
                encoding="utf-8"
            )
        )

        if manifest["student_id"] != student_id:
            raise QualityBlocked("STUDENT_MISMATCH")

        data = {}

        for filename in REQUIRED_FILES:
            metadata = manifest["files"][filename]

            content = (directory / filename).read_bytes()

            checksum = hashlib.sha256(content).hexdigest()

            if checksum != metadata["sha256"]:
                raise QualityBlocked(
                    f"CHECKSUM_MISMATCH: {filename}"
                )

            rows = json.loads(content)

            if not isinstance(rows, list):
                raise QualityBlocked(
                    f"INVALID_FILE_FORMAT: {filename}"
                )

            if len(rows) != metadata["rows"]:
                raise QualityBlocked(
                    f"ROW_COUNT_MISMATCH: {filename}"
                )

            data[Path(filename).stem] = rows

        return data, manifest

    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise QualityBlocked("EXPORT_INCOMPLETE") from exc

# Обов'язкові числові поля замовлення
ORDER_AMOUNTS = (
    "subtotal_amount",
    "delivery_fee",
    "discount_amount",
    "total_amount",
)

# Обов'язкові числові поля товарної позиції
ITEM_AMOUNTS = (
    "unit_price",
    "line_discount",
    "line_total",
)

# Перевірка обов'язкових ідентифікаторів
def check_identifiers(record, fields):
    reasons = []

    for field in fields:
        if not valid_identifier(record.get(field)):
            reasons.append("INVALID_IDENTIFIER:" + field)

    return reasons

# Перевірка грошових значень
def check_amounts(record, fields):
    reasons = []

    for field in fields:
        amount = parse_amount(record.get(field))

        if amount is None:
            reasons.append("INVALID_VALUE:" + field)

        elif amount < 0:
            reasons.append("INVALID_DOMAIN:" + field)

    return reasons

# Перевірка замовлення
def validate_order(order):
    reasons = check_identifiers(
        order,
        ("order_id", "customer_id", "merchant_id")
    )

    if parse_timestamp(order.get("created_at")) is None:
        reasons.append("INVALID_VALUE:created_at")

    if order.get("currency") not in ALLOWED_CURRENCIES:
        reasons.append("INVALID_DOMAIN:currency")

    if order.get("order_status") not in ALLOWED_STATUSES:
        reasons.append("INVALID_DOMAIN:order_status")

    reasons.extend(check_amounts(order, ORDER_AMOUNTS))

    return reasons

# Перевірка товарної позиції
def validate_item(item):
    reasons = check_identifiers(
        item,
        ("order_item_id", "order_id", "product_id")
    )

    if not valid_quantity(item.get("quantity")):
        reasons.append("INVALID_VALUE:quantity")

    if item.get("currency") not in ALLOWED_CURRENCIES:
        reasons.append("INVALID_DOMAIN:currency")

    reasons.extend(check_amounts(item, ITEM_AMOUNTS))

    return reasons

# Перевірка події доставки
def validate_event(event):
    reasons = check_identifiers(
        event,
        ("event_id", "delivery_id", "order_id")
    )

    if event.get("event_type") not in ALLOWED_EVENTS:
        reasons.append("INVALID_EVENT:event_type")

    version = event.get("payload_version")

    if type(version) is not int or version != 1:
        reasons.append("INVALID_EVENT:payload_version")

    for field in ("occurred_at", "available_at"):
        if parse_timestamp(event.get(field)) is None:
            reasons.append("INVALID_VALUE:" + field)

    return reasons

# Бізнес-поля для порівняння замовлень
ORDER_FIELDS = (
    "order_id",
    "customer_id",
    "merchant_id",
    "created_at",
    "order_status",
    "currency",
    "subtotal_amount",
    "delivery_fee",
    "discount_amount",
    "total_amount",
)

# Бізнес-поля товарних позицій
ITEM_FIELDS = (
    "order_item_id",
    "order_id",
    "product_id",
    "quantity",
    "unit_price",
    "line_discount",
    "line_total",
    "currency",
)

# Бізнес-поля подій доставки
EVENT_FIELDS = (
    "event_id",
    "delivery_id",
    "order_id",
    "event_type",
    "occurred_at",
    "available_at",
    "courier_id",
    "service_zone_id",
    "sequence_no",
    "payload_version",
    "source",
)

TIMESTAMP_FIELDS = {
    "created_at",
    "occurred_at",
    "available_at",
}

AMOUNT_FIELDS = set(ORDER_AMOUNTS + ITEM_AMOUNTS)

# Нормалізація бізнес-значень
def normalize_record(record, fields):
    normalized = {}

    for field in fields:
        value = record.get(field)

        if field in TIMESTAMP_FIELDS:
            value = parse_timestamp(value)

        elif field in AMOUNT_FIELDS:
            value = parse_amount(value)

            if value is not None:
                value = value.quantize(Decimal("0.01"))

        normalized[field] = value

    return normalized

def classify_records(sources, key_field, fields, validator):
    decisions = []
    groups = defaultdict(list)

    for source_name, records in sources.items():

        for row_no, record in enumerate(records, start=1):

            reasons = validator(record)
            key = record.get(key_field)

            decision = {
                "source_name": source_name,
                "source_row_no": row_no,
                "business_key": key,
                "decision": "rejected" if reasons else "accepted",
                "reason_codes": reasons,
                "payload": record,
            }

            decisions.append(decision)

            if valid_identifier(key):
                groups[key].append(decision)

    for key, group in groups.items():

        group.sort(
            key=lambda row: (
                row["source_name"],
                row["source_row_no"]
            )
        )

        first = normalize_record(
            group[0]["payload"], fields
        )

        conflict = any(
            normalize_record(row["payload"], fields) != first
            for row in group[1:]
        )

        # Q06 — конфліктні записи
        if conflict:

            for row in group:
                row["decision"] = "rejected"
                row["reason_codes"].append("CONFLICTING_KEY")

        # Q05 — точні дублікати
        else:

            valid_rows = [
                row for row in group
                if row["decision"] == "accepted"
            ]

            for row in valid_rows[1:]:
                row["decision"] = "duplicate"
                row["reason_codes"].append("EXACT_DUPLICATE")

    return decisions

# Отримання ідентифікаторів прийнятих записів
def accepted_keys(decisions):
    return {
        row["business_key"]
        for row in decisions
        if row["decision"] == "accepted"
    }

# Q07 — перевірка батьківських записів
def check_references(decisions, references):

    for row in decisions:

        if row["decision"] == "rejected":
            continue

        payload = row["payload"]
        reasons = []

        for field, allowed_keys in references.items():

            if payload.get(field) not in allowed_keys:
                reasons.append("PARENT_REJECTED:" + field)

        if reasons:
            row["decision"] = "rejected"
            row["reason_codes"].extend(reasons)

    return decisions

# Загальна класифікація робочих даних
def classify_project(data):

    customer_ids = {
        row["customer_id"]
        for row in data["core_customers"]
    }

    merchant_ids = {
        row["merchant_id"]
        for row in data["core_merchants"]
    }

    product_ids = {
        row["product_id"]
        for row in data["core_products"]
    }

    # Класифікація замовлень
    orders = classify_records(
        {
            "core_orders": data["core_orders"],
            "api_orders": data["api_orders"],
        },
        "order_id",
        ORDER_FIELDS,
        validate_order
    )

    check_references(
        orders,
        {
            "customer_id": customer_ids,
            "merchant_id": merchant_ids,
        }
    )

    order_ids = accepted_keys(orders)

    # Класифікація товарних позицій
    items = classify_records(
        {"core_order_items": data["core_order_items"]},
        "order_item_id",
        ITEM_FIELDS,
        validate_item
    )

    check_references(
        items,
        {
            "order_id": order_ids,
            "product_id": product_ids,
        }
    )

    # Класифікація подій доставки
    events = classify_records(
        {"events": data["events"]},
        "event_id",
        EVENT_FIELDS,
        validate_event
    )

    check_references(
        events,
        {"order_id": order_ids}
    )

    return {
        "orders": orders,
        "order_items": items,
        "delivery_events": events,
    }

# Q09 — перевірка загальної суми замовлення
def check_order_amounts(decisions):
    warnings = []

    for row in decisions:

        if row["decision"] != "accepted":
            continue

        order = row["payload"]

        subtotal = parse_amount(order["subtotal_amount"])
        delivery = parse_amount(order["delivery_fee"])
        discount = parse_amount(order["discount_amount"])
        total = parse_amount(order["total_amount"])

        expected = subtotal + delivery - discount

        difference = abs(total - expected)

        if difference > Decimal("0.01"):
            warnings.append({
                "business_key": row["business_key"],
                "reason_code": "AMOUNT_MISMATCH",
                "difference": str(difference),
            })

    return warnings

# Q10 — перевірка свіжості подій
def check_freshness(decisions, reference_time):

    reference = parse_timestamp(reference_time)

    if reference is None:
        raise ValueError("Invalid reference_time")

    timestamps = [
        parse_timestamp(row["payload"]["available_at"])
        for row in decisions
        if row["decision"] == "accepted"
    ]

    if not timestamps:
        return {
            "status": "NOT_EVALUATED",
            "latest_available_at": None,
        }

    latest = max(timestamps)

    age = reference - latest

    return {
        "status": (
            "WARN"
            if age > timedelta(days=10)
            else "PASS"
        ),
        "latest_available_at": latest.isoformat(),
        "reference_time": reference.isoformat(),
        "age_days": age.total_seconds() / 86400,
    }
# Перевірка можливості публікації
def check_publication(results):

    for entity, decisions in results.items():

        if decisions and not accepted_keys(decisions):
            raise QualityBlocked(
                "NO_ACCEPTED_KEYS:" + entity
            )

# Перевірка контрольних тестових наборів
def validate_fixture(data):

    orders = data["orders"]
    events = data["events"]

    # Перевірка повноти тестового набору
    if len(events) != data["expected_event_rows"]:
        raise QualityBlocked("EXPORT_INCOMPLETE")

    # Класифікація вбудованих замовлень
    order_decisions = classify_records(
        {"orders": orders},
        "order_id",
        ORDER_FIELDS,
        validate_order
    )

    order_ids = accepted_keys(order_decisions)

    # Класифікація подій
    event_decisions = classify_records(
        {"events": events},
        "event_id",
        EVENT_FIELDS,
        validate_event
    )

    # Перевірка зв'язків із замовленнями
    check_references(
        event_decisions,
        {"order_id": order_ids}
    )

    # Перевірка можливості публікації
    check_publication({
        "orders": order_decisions,
        "delivery_events": event_decisions,
    })

    return event_decisions