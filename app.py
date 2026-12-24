"""Streamlit UI for the Bharat Agrolink Mini Agriculture Marketplace."""

from __future__ import annotations

import requests
import streamlit as st

import api as backend

API_BASE_URL = "http://127.0.0.1:8000"
API_PROBE_TIMEOUT = 0.35
API_REQUEST_TIMEOUT = 2.0

st.set_page_config(
    page_title="Bharat Agrolink | Mini Agriculture Marketplace",
    page_icon="🌾",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def format_inr(amount: float) -> str:
    """Format numeric value in INR with commas and clean decimals."""
    value = round(float(amount), 2)
    if value.is_integer():
        return f"₹{int(value):,}"
    return f"₹{value:,.2f}"


def init_session_state() -> None:
    """Initialize cart and UI feedback keys in Streamlit session state."""
    if "cart" not in st.session_state:
        st.session_state.cart = {}
    if "stock_warning" not in st.session_state:
        st.session_state.stock_warning = None
    if "order_success" not in st.session_state:
        st.session_state.order_success = None


@st.cache_data(ttl=10, show_spinner=False)
def is_api_online(base_url: str = API_BASE_URL) -> bool:
    """Quickly check whether the FastAPI server is running."""
    try:
        response = requests.get(f"{base_url}/", timeout=API_PROBE_TIMEOUT)
        return response.status_code == 200
    except requests.RequestException:
        return False


@st.cache_data(ttl=30, show_spinner=False)
def fetch_products(category: str = "All", use_api: bool = False) -> tuple[list[dict], str]:
    """Fetch products from FastAPI with instant fallback to local backend functions."""
    params = None if category == "All" else {"category": category}
    if use_api:
        try:
            response = requests.get(
                f"{API_BASE_URL}/products",
                params=params,
                timeout=API_REQUEST_TIMEOUT,
            )
            response.raise_for_status()
            return response.json(), "api"
        except requests.RequestException:
            pass
    return backend.get_products_data(category=None if category == "All" else category), "local"


def calculate_order_summary(
    cart_items: list[dict[str, int]],
    use_api: bool = False,
) -> tuple[dict | None, str | None, str]:
    """Call POST /calculate-order, falling back to api.calculate_order_data if offline."""
    if not cart_items:
        return (
            {"seller_groups": {}, "subtotal": 0.0, "gst": 0.0, "total": 0.0},
            None,
            "api" if use_api else "local",
        )

    if use_api:
        try:
            response = requests.post(
                f"{API_BASE_URL}/calculate-order",
                json=cart_items,
                timeout=API_REQUEST_TIMEOUT,
            )
            if response.status_code == 200:
                return response.json(), None, "api"
            detail = response.json().get("detail", "Order calculation failed.")
            return None, str(detail), "api"
        except requests.RequestException:
            pass

    try:
        return backend.calculate_order_data(cart_items), None, "local"
    except (LookupError, ValueError) as exc:
        return None, str(exc), "local"


def add_to_cart(product: dict) -> None:
    """Add one unit of product to cart while enforcing available stock."""
    product_id = int(product["id"])
    stock = int(product["stock"])
    current_qty = int(st.session_state.cart.get(product_id, 0))
    st.session_state.order_success = None

    if stock <= 0:
        st.session_state.stock_warning = f"{product['name']} is currently out of stock."
        return

    if current_qty >= stock:
        st.session_state.stock_warning = (
            f"Cannot add more {product['name']}. Maximum available stock is {stock}."
        )
        return

    st.session_state.cart[product_id] = current_qty + 1
    st.session_state.stock_warning = None


def increase_qty(product: dict) -> None:
    """Increase quantity by 1 if stock allows; otherwise set a warning."""
    add_to_cart(product)


def decrease_qty(product_id: int) -> None:
    """Decrease quantity by 1, removing the item when it reaches 0."""
    st.session_state.stock_warning = None
    st.session_state.order_success = None
    current_qty = int(st.session_state.cart.get(product_id, 0))
    if current_qty <= 1:
        st.session_state.cart.pop(product_id, None)
    else:
        st.session_state.cart[product_id] = current_qty - 1


def remove_from_cart(product_id: int) -> None:
    """Remove an item completely from the cart."""
    st.session_state.stock_warning = None
    st.session_state.order_success = None
    st.session_state.cart.pop(product_id, None)


def clear_cart() -> None:
    """Empty the entire shopping cart."""
    st.session_state.cart = {}
    st.session_state.stock_warning = None
    st.session_state.order_success = None


def main() -> None:
    init_session_state()

    api_online = is_api_online()
    all_products, catalog_source = fetch_products("All", use_api=api_online)
    products_by_id = {int(p["id"]): p for p in all_products}

    # Header bar
    title_col, status_col = st.columns([3, 1])
    with title_col:
        st.title("🌾 Bharat Agrolink")
        st.caption("Mini Agriculture Marketplace · Seeds, Fertilizers & Crop Protection")
    with status_col:
        st.write("")
        if catalog_source == "api":
            st.success("API Connected", icon="🟢")
        else:
            st.info("Local Fallback Mode", icon="⚡")
            if st.button("Retry API Connection", use_container_width=True):
                is_api_online.clear()
                fetch_products.clear()
                st.rerun()

    st.divider()

    if st.session_state.stock_warning:
        st.warning(st.session_state.stock_warning, icon="⚠️")

    # Main layout: Product Catalog (left) & Cart / Order Summary (right)
    catalog_col, cart_col = st.columns([2.2, 1.15], gap="large")

    with catalog_col:
        categories = ["All"] + sorted({str(p["category"]) for p in all_products})
        filter_col, count_col = st.columns([2.2, 1])
        with filter_col:
            selected_category = st.selectbox(
                "Filter by Category",
                options=categories,
                index=0,
            )
        filtered_products, _ = fetch_products(selected_category, use_api=api_online)
        with count_col:
            st.metric("Products Shown", len(filtered_products))

        if not filtered_products:
            st.info("No products found in this category.")
        else:
            # Render 3-column product grid
            for start_idx in range(0, len(filtered_products), 3):
                row_products = filtered_products[start_idx : start_idx + 3]
                cols = st.columns(3, gap="medium")
                for col, product in zip(cols, row_products):
                    with col:
                        with st.container(border=True):
                            image_url = product.get("image_url")
                            if image_url:
                                st.image(image_url, use_container_width=True)
                            else:
                                st.markdown(f"# {product.get('icon', '🌱')}")

                            st.subheader(product["name"])
                            st.caption(f"Category: **{product['category']}**")
                            st.caption(f"Seller: **{product['seller']}**")
                            if product.get("unit"):
                                st.caption(f"Pack: {product['unit']}")

                            price_col, stock_col = st.columns(2)
                            with price_col:
                                st.markdown(f"### {format_inr(product['price'])}")
                            with stock_col:
                                stock = int(product["stock"])
                                if stock > 0:
                                    st.markdown(f"**Stock:** {stock}")
                                else:
                                    st.markdown("**Stock:** 0")

                            product_id = int(product["id"])
                            qty_in_cart = int(st.session_state.cart.get(product_id, 0))

                            if stock == 0:
                                st.warning("Out of Stock")
                                st.button(
                                    "Add to Cart",
                                    key=f"add_{product_id}",
                                    disabled=True,
                                    use_container_width=True,
                                )
                            else:
                                if st.button(
                                    "Add to Cart",
                                    key=f"add_{product_id}",
                                    type="primary",
                                    use_container_width=True,
                                ):
                                    add_to_cart(product)
                                    st.rerun()

                                if qty_in_cart > 0:
                                    st.caption(f"In cart: **{qty_in_cart} / {stock}**")

    with cart_col:
        st.subheader("🛒 Cart & Order Summary")

        if st.session_state.order_success:
            st.success(st.session_state.order_success, icon="✅")

        # Keep cart synced with existing products
        valid_cart = {
            pid: qty for pid, qty in st.session_state.cart.items() if pid in products_by_id and qty > 0
        }
        st.session_state.cart = valid_cart

        if not valid_cart:
            st.info("Your cart is empty. Add products to view seller-wise totals and GST.")
            return

        # Editable cart items with +, -, and Remove controls
        with st.container(border=True):
            st.markdown("**Cart Items**")
            for product_id, qty in list(valid_cart.items()):
                product = products_by_id[product_id]
                stock = int(product["stock"])
                line_price = float(product["price"]) * qty

                st.markdown(f"**{product.get('icon', '🌱')} {product['name']}**")
                st.caption(
                    f"{product['seller']} · {format_inr(product['price'])} each · "
                    f"Stock: {stock} · Line: **{format_inr(line_price)}**"
                )

                btn_minus, btn_qty, btn_plus, btn_remove = st.columns([1, 1, 1, 1.3])
                with btn_minus:
                    if st.button("➖", key=f"dec_{product_id}", use_container_width=True):
                        decrease_qty(product_id)
                        st.rerun()
                with btn_qty:
                    st.markdown(f"**{qty}**")
                with btn_plus:
                    if st.button("➕", key=f"inc_{product_id}", use_container_width=True):
                        increase_qty(product)
                        st.rerun()
                with btn_remove:
                    if st.button("Remove", key=f"rem_{product_id}", use_container_width=True):
                        remove_from_cart(product_id)
                        st.rerun()

                st.divider()

            if st.button("Clear Cart", use_container_width=True):
                clear_cart()
                st.rerun()

        # Call /calculate-order (or local backend fallback)
        payload = [
            {"product_id": int(pid), "quantity": int(qty)}
            for pid, qty in st.session_state.cart.items()
        ]
        order_data, error_msg, calc_source = calculate_order_summary(payload, use_api=api_online)

        if error_msg:
            st.warning(error_msg, icon="⚠️")
            return

        if order_data is None:
            st.error("Unable to calculate order total right now.")
            return

        # Seller-wise breakdown
        with st.container(border=True):
            st.markdown("**Seller-wise Breakdown**")
            seller_groups = order_data.get("seller_groups", {})
            for seller_name, group in seller_groups.items():
                st.markdown(f"**{seller_name}**")
                for item in group["items"]:
                    st.write(
                        f"- {item['name']} × {item['quantity']} — {format_inr(item['line_total'])}"
                    )
                st.caption(f"{seller_name} Subtotal: **{format_inr(group['seller_subtotal'])}**")
                st.divider()

            # Totals
            st.markdown("**Price Summary**")
            s_left, s_right = st.columns([1.4, 1])
            with s_left:
                st.write("Subtotal (₹)")
                st.write("GST 18% (₹)")
                st.markdown("**Final Order Total (₹)**")
            with s_right:
                st.write(format_inr(order_data["subtotal"]))
                st.write(format_inr(order_data["gst"]))
                st.markdown(f"**{format_inr(order_data['total'])}**")

            st.caption(
                f"Calculated via {'FastAPI /calculate-order' if calc_source == 'api' else 'local backend fallback'}"
            )

            if st.button("Place Order (Demo)", type="primary", use_container_width=True):
                total_display = format_inr(order_data["total"])
                clear_cart()
                st.session_state.order_success = (
                    f"Order placed successfully! Final Total: {total_display} (incl. 18% GST)."
                )
                st.rerun()


if __name__ == "__main__":
    main()
