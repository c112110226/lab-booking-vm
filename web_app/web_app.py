import os
from datetime import date
import requests
from flask import Flask, flash, redirect, render_template, request, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "lab-booking-vm-secret")

API_BASE_URL = os.environ.get("API_BASE_URL", "http://127.0.0.1:5000")


def call_api(method, path, **kwargs):
    try:
        resp = requests.request(method, f"{API_BASE_URL}{path}", timeout=5, **kwargs)
    except requests.exceptions.RequestException:
        return False, 503, "無法連線至後端 RESTful API（請確認 api_service/api_app.py 已啟動於 Port 5000）"

    try:
        data = resp.json()
    except ValueError:
        data = {}

    if resp.status_code >= 400:
        msg = data.get("error") if isinstance(data, dict) else None
        return False, resp.status_code, msg or f"API 請求失敗（HTTP {resp.status_code}）"

    return True, resp.status_code, data


@app.route("/")
def index():
    selected_type = request.args.get("type", "").strip()
    params = {"type": selected_type} if selected_type in ("equipment", "room") else None

    ok, _, items_or_err = call_api("GET", "/api/items", params=params)
    items = items_or_err if ok else []
    if not ok:
        flash(items_or_err, "error")

    all_ok, _, all_items_or_err = call_api("GET", "/api/items")
    all_items = all_items_or_err if all_ok else items

    return render_template(
        "index.html",
        items=items,
        all_items=all_items,
        selected_type=selected_type,
        today=date.today().isoformat(),
    )


@app.route("/bookings/create", methods=["POST"])
def create_booking():
    payload = {
        "item_id": request.form.get("item_id", "").strip(),
        "user_name": request.form.get("user_name", "").strip(),
        "date": request.form.get("date", "").strip(),
        "start_time": request.form.get("start_time", "").strip(),
        "end_time": request.form.get("end_time", "").strip(),
        "purpose": request.form.get("purpose", "").strip(),
    }

    ok, _, data_or_err = call_api("POST", "/api/bookings", json=payload)
    if ok:
        flash(
            f"預約成功！編號：{data_or_err['booking_id']}（{data_or_err['item_id']} / "
            f"{data_or_err['date']} {data_or_err['start_time']}-{data_or_err['end_time']}）",
            "success",
        )
    else:
        flash(data_or_err, "error")

    return redirect(url_for("index"))


@app.route("/bookings")
def bookings_page():
    filter_item_id = request.args.get("item_id", "").strip()
    filter_date = request.args.get("date", "").strip()

    items_ok, _, items_or_err = call_api("GET", "/api/items")
    items = items_or_err if items_ok else []
    item_map = {i["item_id"]: i["name"] for i in items}
    if not items_ok:
        flash(items_or_err, "error")

    params = {}
    if filter_item_id:
        params["item_id"] = filter_item_id
    if filter_date:
        params["date"] = filter_date

    b_ok, _, bookings_or_err = call_api("GET", "/api/bookings", params=params)
    bookings = bookings_or_err if b_ok else []
    if not b_ok and items_ok:
        flash(bookings_or_err, "error")

    return render_template(
        "bookings.html",
        items=items,
        item_map=item_map,
        bookings=bookings,
        filter_item_id=filter_item_id,
        filter_date=filter_date,
    )


@app.route("/bookings/<booking_id>/update", methods=["POST"])
def update_booking(booking_id):
    payload = {
        "date": request.form.get("date", "").strip(),
        "start_time": request.form.get("start_time", "").strip(),
        "end_time": request.form.get("end_time", "").strip(),
        "purpose": request.form.get("purpose", "").strip(),
    }

    ok, _, data_or_err = call_api("PUT", f"/api/bookings/{booking_id}", json=payload)
    if ok:
        flash(f"已更新預約 {booking_id} 的時段與備註。", "success")
    else:
        flash(data_or_err, "error")

    return redirect(url_for("bookings_page"))


@app.route("/bookings/<booking_id>/delete", methods=["POST"])
def delete_booking(booking_id):
    ok, _, data_or_err = call_api("DELETE", f"/api/bookings/{booking_id}")
    if ok:
        flash(data_or_err.get("message", f"已取消預約 {booking_id}"), "success")
    else:
        flash(data_or_err, "error")

    return redirect(url_for("bookings_page"))


@app.route("/admin")
def admin_page():
    limit = request.args.get("limit", "50").strip()

    items_ok, _, items_or_err = call_api("GET", "/api/items")
    items = items_or_err if items_ok else []
    if not items_ok:
        flash(items_or_err, "error")

    logs_ok, _, logs_or_err = call_api("GET", "/api/logs", params={"limit": limit})
    logs = logs_or_err.get("logs", []) if logs_ok and isinstance(logs_or_err, dict) else []
    if not logs_ok and items_ok:
        flash(logs_or_err, "error")

    return render_template("admin.html", items=items, logs=logs, limit=limit)


@app.route("/admin/items/create", methods=["POST"])
def create_item():
    payload = {
        "item_id": request.form.get("item_id", "").strip(),
        "name": request.form.get("name", "").strip(),
        "type": request.form.get("type", "").strip(),
        "location": request.form.get("location", "").strip(),
        "description": request.form.get("description", "").strip(),
    }

    ok, _, data_or_err = call_api("POST", "/api/items", json=payload)
    if ok:
        flash(f"已新增項目 {data_or_err['item_id']}（{data_or_err['name']}）。", "success")
    else:
        flash(data_or_err, "error")

    return redirect(url_for("admin_page"))


@app.route("/admin/items/<item_id>/delete", methods=["POST"])
def delete_item(item_id):
    ok, _, data_or_err = call_api("DELETE", f"/api/items/{item_id}")
    if ok:
        flash(data_or_err.get("message", f"已下架項目 {item_id}"), "success")
    else:
        flash(data_or_err, "error")

    return redirect(url_for("admin_page"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=False)
