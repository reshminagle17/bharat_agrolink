# Bharat Agrolink — Mini Agriculture Marketplace

A fast, lightweight **100% Python** agriculture marketplace module built with **FastAPI** (REST API backend) and **Streamlit** (responsive frontend UI) — with zero HTML, CSS, or JavaScript files.

## Project Structure

```text
.
├── products.json       # Sample product catalog database (5 items across 3 categories)
├── api.py              # FastAPI backend (catalog listing & order calculation)
├── app.py              # Cached Streamlit UI with automatic local fallback
├── requirements.txt    # Python dependencies
└── README.md           # Setup, run commands, API docs, and calculation logic
```

## Setup

Install the dependencies:

```bash
pip install -r requirements.txt
```

## Running the Application

### Option 1: Full Stack (FastAPI + Streamlit)

Start the FastAPI backend in Terminal 1:

```bash
uvicorn api:app --reload
```

Start the Streamlit frontend in Terminal 2:

```bash
streamlit run app.py
```

- FastAPI server: `http://127.0.0.1:8000`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`
- Streamlit app: `http://localhost:8501`

### Option 2: Standalone Streamlit (Automatic Fallback)

You can also run only:

```bash
streamlit run app.py
```

If the FastAPI server is not running on port `8000`, `app.py` automatically falls back to calling `api.py` helper functions directly so the UI never crashes or lags. Use the **Retry API Connection** button after starting `uvicorn`.

## API Endpoints

### `GET /products`

Reads `products.json` and returns the product list. Supports an optional `category` query parameter (case-insensitive).

- `GET /products` — Returns all products.
- `GET /products?category=Seeds` — Returns products in the `Seeds` category.

**Example Response:**

```json
[
  {
    "id": 1,
    "name": "Wheat Seeds",
    "category": "Seeds",
    "seller": "Seller A",
    "price": 500,
    "stock": 10,
    "unit": "5 kg bag",
    "icon": "🌾",
    "description": "High-yield certified wheat seeds suited for Rabi cultivation."
  }
]
```

### `POST /calculate-order`

Validates stock, groups items by seller, and calculates subtotal, 18% GST, and total.

**Request Body:**

```json
[
  { "product_id": 1, "quantity": 2 },
  { "product_id": 2, "quantity": 1 }
]
```

**Response (`200 OK`):**

```json
{
  "seller_groups": {
    "Seller A": {
      "items": [
        {
          "product_id": 1,
          "name": "Wheat Seeds",
          "category": "Seeds",
          "seller": "Seller A",
          "unit_price": 500.0,
          "quantity": 2,
          "line_total": 1000.0,
          "stock": 10
        }
      ],
      "seller_subtotal": 1000.0
    },
    "Seller B": {
      "items": [
        {
          "product_id": 2,
          "name": "Urea Fertilizer",
          "category": "Fertilizers",
          "seller": "Seller B",
          "unit_price": 300.0,
          "quantity": 1,
          "line_total": 300.0,
          "stock": 5
        }
      ],
      "seller_subtotal": 300.0
    }
  },
  "subtotal": 1300.0,
  "gst": 234.0,
  "total": 1534.0
}
```

**Error Responses:**
- `400 Bad Request` — Requested quantity exceeds available stock (or invalid quantity).
- `404 Not Found` — Unknown `product_id`.
- `422 Unprocessable Entity` — Payload does not match schema (e.g., `quantity <= 0`).

## Business Logic

### 1. Stock Validation
- **Backend (`api.py`):** Aggregates quantities by `product_id` first so duplicate entries in a request payload cannot bypass stock checks. Any quantity greater than available `stock` raises a `ValueError` mapped to HTTP `400`.
- **Frontend (`app.py`):** Out-of-stock products (`stock == 0`) show an **Out of Stock** warning with a disabled **Add to Cart** button. Attempting to add or increment past `stock` is blocked and shows a clear `st.warning` message.

### 2. Seller-Wise Grouping
- Cart items are grouped under their respective `seller` key (`Seller A`, `Seller B`, `Seller C`, etc.), sorted alphabetically, with each group containing its line items and `seller_subtotal`.

### 3. 18% GST Calculation
- `subtotal` = sum of `unit_price * quantity` across all items.
- `gst` = `round(subtotal * 0.18, 2)`.
- `total` = `round(subtotal + gst, 2)`.

**Verification Example:**
| Item | Seller | Qty | Unit Price | Line Total |
| :--- | :--- | :---: | :---: | :---: |
| Wheat Seeds | Seller A | 2 | ₹500 | ₹1,000 |
| Urea Fertilizer | Seller B | 1 | ₹300 | ₹300 |
| **Subtotal** | | | | **₹1,300** |
| **GST (18%)** | | | | **₹234** |
| **Final Total** | | | | **₹1,534** |

## Performance Notes
- `@st.cache_data` caches API reachability (`ttl=10`) and product listings (`ttl=30`) so filtering and cart updates feel instant.
- `st.session_state.cart` stores only `{product_id: quantity}` mappings for clean, minimal state management.
