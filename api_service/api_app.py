import json
import os
import re
import threading
from datetime import datetime
from flask import Flask, jsonify, request

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
ITEMS_FILE = os.path.join(DATA_DIR, "items.json")
BOOKINGS_FILE = os.path.join(DATA_DIR, "bookings.json")
LOG_FILE = os.path.join(DATA_DIR, "system.log")

file_lock = threading.Lock()
VALID_TYPES = ("equipment", "room")


def ensure_data_files():
    os.makedirs(DATA_DIR, exist_ok=True)
    if not os.path.exists(ITEMS_FILE):
        with open(ITEMS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False, indent=2)
    if not os.path.exists(BOOKINGS_FILE):
        with open(BOOKINGS_FILE, "w", encoding="utf-8") as f:
            json.dump([], f, ensure_ascii=False, indent=2)
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f.write(f"[{now}] [INIT] 系統資料檔初始化完成\n")


def read_json(path):
    ensure_data_files()
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    ensure_data_files()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def append_log(method, message):
    ensure_data_files()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] [{method}] {message}\n")


def is_valid_date(date_str):
    if not isinstance(date_str, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
        return False
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def is_valid_time(time_str):
    if not isinstance(time_str, str):
        return False
    return re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", time_str) is not None


def generate_booking_id(bookings):
    max_num = 0
    for b in bookings:
        bid = str(b.get("booking_id", ""))
        if re.fullmatch(r"B\d+", bid):
            max_num = max(max_num, int(bid[1:]))
    return f"B{max_num + 1:03d}"


def find_conflict(bookings, item_id, date_str, start_time, end_time, exclude_id=None):
    for b in bookings:
        if exclude_id and b.get("booking_id") == exclude_id:
            continue
        if b.get("item_id") == item_id and b.get("date") == date_str:
            if start_time < b.get("end_time", "") and end_time > b.get("start_time", ""):
                return b
    return None


@app.route("/api/items", methods=["GET"])
def get_items():
    item_type = request.args.get("type", "").strip()
    if item_type and item_type not in VALID_TYPES:
        return jsonify({"error": "type 參數僅接受 equipment 或 room"}), 400

    with file_lock:
        items = read_json(ITEMS_FILE)

    if item_type:
        items = [i for i in items if i.get("type") == item_type]
    return jsonify(items), 200


@app.route("/api/items", methods=["POST"])
def create_item():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "請求格式必須為 JSON 物件"}), 400

    item_id = str(payload.get("item_id", "")).strip()
    name = str(payload.get("name", "")).strip()
    item_type = str(payload.get("type", "")).strip()
    location = str(payload.get("location", "")).strip()
    description = str(payload.get("description", "")).strip()

    if not item_id or not name or item_type not in VALID_TYPES:
        return jsonify({"error": "請填寫 item_id、name，且 type 必須為 equipment 或 room"}), 400

    if not re.fullmatch(r"[A-Za-z0-9_-]+", item_id):
        return jsonify({"error": "item_id 僅允許英數字、底線與連字號"}), 400

    with file_lock:
        items = read_json(ITEMS_FILE)
        if any(i.get("item_id") == item_id for i in items):
            return jsonify({"error": f"項目編號 {item_id} 已存在"}), 409

        new_item = {
            "item_id": item_id,
            "name": name,
            "type": item_type,
            "location": location,
            "description": description,
        }
        items.append(new_item)
        write_json(ITEMS_FILE, items)
        append_log("POST", f"新增項目 {item_id} ({name} / {item_type})")

    return jsonify(new_item), 201


@app.route("/api/items/<item_id>", methods=["DELETE"])
def delete_item(item_id):
    with file_lock:
        items = read_json(ITEMS_FILE)
        target = next((i for i in items if i.get("item_id") == item_id), None)
        if not target:
            return jsonify({"error": f"找不到項目編號 {item_id}"}), 404

        bookings = read_json(BOOKINGS_FILE)
        if any(b.get("item_id") == item_id for b in bookings):
            return jsonify({"error": f"項目 {item_id} 尚有關聯預約，請先取消相關預約後再下架"}), 409

        items = [i for i in items if i.get("item_id") != item_id]
        write_json(ITEMS_FILE, items)
        append_log("DELETE", f"下架項目 {item_id} ({target.get('name', '')})")

    return jsonify({"message": f"已刪除項目 {item_id}"}), 200


@app.route("/api/bookings", methods=["GET"])
def get_bookings():
    item_id = request.args.get("item_id", "").strip()
    date_str = request.args.get("date", "").strip()

    if date_str and not is_valid_date(date_str):
        return jsonify({"error": "date 格式必須為 YYYY-MM-DD"}), 400

    with file_lock:
        bookings = read_json(BOOKINGS_FILE)

    if item_id:
        bookings = [b for b in bookings if b.get("item_id") == item_id]
    if date_str:
        bookings = [b for b in bookings if b.get("date") == date_str]

    bookings.sort(key=lambda b: (b.get("date", ""), b.get("start_time", ""), b.get("booking_id", "")))
    return jsonify(bookings), 200


@app.route("/api/bookings", methods=["POST"])
def create_booking():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "請求格式必須為 JSON 物件"}), 400

    item_id = str(payload.get("item_id", "")).strip()
    user_name = str(payload.get("user_name", "")).strip()
    date_str = str(payload.get("date", "")).strip()
    start_time = str(payload.get("start_time", "")).strip()
    end_time = str(payload.get("end_time", "")).strip()
    purpose = str(payload.get("purpose", "")).strip()

    if not all([item_id, user_name, date_str, start_time, end_time]):
        return jsonify({"error": "請填寫所有必填欄位（項目、預約人、日期、開始與結束時間）"}), 400

    if not is_valid_date(date_str):
        return jsonify({"error": "日期格式錯誤，請使用 YYYY-MM-DD"}), 400

    if not is_valid_time(start_time) or not is_valid_time(end_time):
        return jsonify({"error": "時間格式錯誤，請使用 24 小時制 HH:MM"}), 400

    if start_time >= end_time:
        return jsonify({"error": "結束時間必須晚於開始時間"}), 400

    with file_lock:
        items = read_json(ITEMS_FILE)
        if not any(i.get("item_id") == item_id for i in items):
            return jsonify({"error": f"不存在的項目編號：{item_id}"}), 400

        bookings = read_json(BOOKINGS_FILE)
        conflict = find_conflict(bookings, item_id, date_str, start_time, end_time)
        if conflict:
            return jsonify({
                "error": (
                    f"時段衝突！{item_id} 在 {date_str} "
                    f"{conflict['start_time']}-{conflict['end_time']} "
                    f"已被 {conflict['user_name']} 預約（{conflict['booking_id']}）"
                )
            }), 409

        booking_id = generate_booking_id(bookings)
        new_booking = {
            "booking_id": booking_id,
            "item_id": item_id,
            "user_name": user_name,
            "date": date_str,
            "start_time": start_time,
            "end_time": end_time,
            "purpose": purpose,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        bookings.append(new_booking)
        write_json(BOOKINGS_FILE, bookings)
        append_log(
            "POST",
            f"新增預約 {booking_id} ({item_id} / {date_str} {start_time}-{end_time} / {user_name})",
        )

    return jsonify(new_booking), 201


@app.route("/api/bookings/<booking_id>", methods=["PUT"])
def update_booking(booking_id):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "請求格式必須為 JSON 物件"}), 400

    with file_lock:
        bookings = read_json(BOOKINGS_FILE)
        target = next((b for b in bookings if b.get("booking_id") == booking_id), None)
        if not target:
            return jsonify({"error": f"找不到預約編號 {booking_id}"}), 404

        new_date = str(payload.get("date", target["date"])).strip()
        new_start = str(payload.get("start_time", target["start_time"])).strip()
        new_end = str(payload.get("end_time", target["end_time"])).strip()
        new_purpose = str(payload.get("purpose", target.get("purpose", ""))).strip()

        if not is_valid_date(new_date):
            return jsonify({"error": "日期格式錯誤，請使用 YYYY-MM-DD"}), 400
        if not is_valid_time(new_start) or not is_valid_time(new_end):
            return jsonify({"error": "時間格式錯誤，請使用 24 小時制 HH:MM"}), 400
        if new_start >= new_end:
            return jsonify({"error": "結束時間必須晚於開始時間"}), 400

        conflict = find_conflict(
            bookings,
            target["item_id"],
            new_date,
            new_start,
            new_end,
            exclude_id=booking_id,
        )
        if conflict:
            return jsonify({
                "error": (
                    f"修改失敗，時段衝突！{target['item_id']} 在 {new_date} "
                    f"{conflict['start_time']}-{conflict['end_time']} "
                    f"已被 {conflict['user_name']} 預約（{conflict['booking_id']}）"
                )
            }), 409

        target["date"] = new_date
        target["start_time"] = new_start
        target["end_time"] = new_end
        target["purpose"] = new_purpose
        write_json(BOOKINGS_FILE, bookings)
        append_log(
            "PUT",
            f"修改預約 {booking_id} 時段為 {new_date} {new_start}-{new_end}",
        )

    return jsonify(target), 200


@app.route("/api/bookings/<booking_id>", methods=["DELETE"])
def delete_booking(booking_id):
    with file_lock:
        bookings = read_json(BOOKINGS_FILE)
        target = next((b for b in bookings if b.get("booking_id") == booking_id), None)
        if not target:
            return jsonify({"error": f"找不到預約編號 {booking_id}"}), 404

        bookings = [b for b in bookings if b.get("booking_id") != booking_id]
        write_json(BOOKINGS_FILE, bookings)
        append_log(
            "DELETE",
            f"取消預約 {booking_id} ({target['item_id']} / {target['date']} {target['start_time']}-{target['end_time']})",
        )

    return jsonify({"message": f"已取消預約 {booking_id}"}), 200


@app.route("/api/logs", methods=["GET"])
def get_logs():
    raw_limit = request.args.get("limit", "50").strip()
    try:
        limit = int(raw_limit)
    except ValueError:
        return jsonify({"error": "limit 必須為整數"}), 400
    limit = max(1, min(limit, 500))

    with file_lock:
        ensure_data_files()
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            lines = [line.rstrip("\n") for line in f if line.strip()]

    tail = lines[-limit:]
    return jsonify({"count": len(tail), "logs": tail}), 200


if __name__ == "__main__":
    ensure_data_files()
    app.run(host="127.0.0.1", port=5000, debug=False)
