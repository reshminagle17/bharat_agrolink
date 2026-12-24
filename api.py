"""FastAPI backend for the Bharat Agrolink Mini Agriculture Marketplace."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

PRODUCTS_FILE = Path(__file__).resolve().parent / "products.json"
GST_RATE = 0.18

app = FastAPI(
    title="Bharat Agrolink API",
    description="Lightweight REST API for product listing and seller-grouped order calculation.",
    version="1.0.0",
)


class Product(BaseModel):
    id: int
    name: str
    category: str
    seller: str
    price: float
    stock: int
    unit: str = ""
    icon: str = "🌱"
    description: str = ""


class CartItem(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0, description="Requested quantity must be at least 1.")


class GroupedOrderItem(BaseModel):
    product_id: int
    name: str
    category: str
    seller: str
    unit_price: float
    quantity: int
    line_total: float
    stock: int


class SellerGroup(BaseModel):
    items: list[GroupedOrderItem]
    seller_subtotal: float


class OrderCalculationResponse(BaseModel):
    seller_groups: dict[str, SellerGroup]
    subtotal: float
    gst: float
    total: float


def load_products() -> list[dict[str, Any]]:
    """Load product records from products.json."""
    with PRODUCTS_FILE.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError("products.json must contain a JSON array of products.")
    return data


def get_products_data(category: str | None = None) -> list[dict[str, Any]]:
    """Return all products, optionally filtered by category (case-insensitive)."""
    products = load_products()
    if category and category.strip().lower() != "all":
        target = category.strip().lower()
        return [p for p in products if str(p.get("category", "")).strip().lower() == target]
    return products


def get_categories() -> list[str]:
    """Return sorted unique product categories."""
    return sorted({str(p["category"]) for p in load_products() if p.get("category")})


def calculate_order_data(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate stock, group items by seller, and calculate subtotal, 18% GST, and total.

    Raises:
        LookupError: If a requested product_id does not exist.
        ValueError: If quantity is invalid or exceeds available stock.
    """
    if not items:
        return {
            "seller_groups": {},
            "subtotal": 0.0,
            "gst": 0.0,
            "total": 0.0,
        }

    products_by_id = {int(p["id"]): p for p in load_products()}

    # Aggregate quantities per product_id so duplicate entries cannot bypass stock checks.
    aggregated_qty: dict[int, int] = defaultdict(int)
    for raw_item in items:
        product_id = int(raw_item["product_id"])
        quantity = int(raw_item["quantity"])
        if quantity <= 0:
            raise ValueError(f"Quantity for product ID {product_id} must be greater than 0.")
        aggregated_qty[product_id] += quantity

    seller_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seller_subtotals: dict[str, float] = defaultdict(float)
    subtotal = 0.0

    for product_id, quantity in aggregated_qty.items():
        product = products_by_id.get(product_id)
        if product is None:
            raise LookupError(f"Product with ID {product_id} was not found.")

        available_stock = int(product["stock"])
        if quantity > available_stock:
            raise ValueError(
                f"Insufficient stock for {product['name']}: "
                f"requested {quantity}, available {available_stock}."
            )

        price = float(product["price"])
        line_total = round(price * quantity, 2)
        seller = str(product["seller"])

        seller_buckets[seller].append(
            {
                "product_id": product_id,
                "name": str(product["name"]),
                "category": str(product["category"]),
                "seller": seller,
                "unit_price": price,
                "quantity": quantity,
                "line_total": line_total,
                "stock": available_stock,
            }
        )
        seller_subtotals[seller] = round(seller_subtotals[seller] + line_total, 2)
        subtotal = round(subtotal + line_total, 2)

    seller_groups = {
        seller: {
            "items": seller_buckets[seller],
            "seller_subtotal": seller_subtotals[seller],
        }
        for seller in sorted(seller_buckets.keys())
    }

    gst = round(subtotal * GST_RATE, 2)
    total = round(subtotal + gst, 2)

    return {
        "seller_groups": seller_groups,
        "subtotal": subtotal,
        "gst": gst,
        "total": total,
    }


@app.get("/", tags=["Health"])
def health_check() -> dict[str, str]:
    """Basic API health check endpoint."""
    return {"service": "Bharat Agrolink API", "status": "ok"}


@app.get("/products", response_model=list[Product], tags=["Catalog"])
def list_products(
    category: str | None = Query(
        default=None,
        description="Optional category filter (e.g., Seeds, Fertilizers, Crop Protection).",
    ),
) -> list[dict[str, Any]]:
    """List products from products.json, optionally filtered by category."""
    return get_products_data(category=category)


@app.post("/calculate-order", response_model=OrderCalculationResponse, tags=["Orders"])
def calculate_order(items: list[CartItem]) -> dict[str, Any]:
    """Validate stock, group cart items by seller, and return subtotal, 18% GST, and total."""
    payload = [item.model_dump() for item in items]
    try:
        return calculate_order_data(payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
