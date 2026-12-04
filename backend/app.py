import os
import re
import json
import uuid
import hmac
import hashlib
import logging

from pathlib import Path
from datetime import datetime

import requests

from flask import (
    Flask,
    request,
    jsonify,
    send_file,
    abort
)

from flask_cors import CORS
from dotenv import load_dotenv

from db import conn, all_rows


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

app = Flask(__name__)

CORS(
    app,
    origins=os.getenv(
        "FRONTEND_ORIGIN",
        "http://localhost:5173"
    ).split(",")
)

MAX_UPLOAD_MB = int(
    os.getenv("MAX_UPLOAD_MB", "10")
)

app.config["MAX_CONTENT_LENGTH"] = (
    MAX_UPLOAD_MB * 1024 * 1024
)

UPLOAD_DIR = Path(
    os.getenv("UPLOAD_DIR", "uploads")
).resolve()

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True
)

GRAPH_VERSION = os.getenv(
    "GRAPH_API_VERSION", ""
).strip()

ALLOWED_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/pdf": ".pdf"
}


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def normalize_phone(value):
    return re.sub(
        r"\D",
        "",
        str(value or "")
    )


def graph_url(path):

    if not GRAPH_VERSION:
        raise RuntimeError(
            "GRAPH_API_VERSION is missing in .env"
        )

    return (
        f"https://graph.facebook.com/"
        f"{GRAPH_VERSION}/{path.lstrip('/')}"
    )


def send_whatsapp_message(to, message):

    token = os.getenv(
        "WHATSAPP_ACCESS_TOKEN", ""
    ).strip()

    phone_id = os.getenv(
        "WHATSAPP_PHONE_NUMBER_ID", ""
    ).strip()

    if not token or not phone_id:
        raise RuntimeError(
            "WhatsApp credentials missing"
        )

    url = graph_url(
        f"{phone_id}/messages"
    )

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": normalize_phone(to),
        "type": "text",
        "text": {
            "preview_url": False,
            "body": message
        }
    }

    response = requests.post(
        url,
        headers=headers,
        json=payload,
        timeout=25
    )

    if not response.ok:
        app.logger.error(
            "WhatsApp API error: %s",
            response.text[:1000]
        )

    response.raise_for_status()

    return response.json()


# --------------------------------------------------
# CUSTOMER MANAGEMENT
# --------------------------------------------------

def ensure_customer(name, phone):

    phone = normalize_phone(phone)

    if len(phone) < 8:
        raise ValueError(
            "Invalid WhatsApp phone number"
        )

    connection = conn()
    cursor = connection.cursor()

    try:

        cursor.execute(
            "SELECT id FROM customers WHERE phone=%s",
            (phone,)
        )

        row = cursor.fetchone()

        if row:

            customer_id = row[0]

            if name:
                cursor.execute(
                    """
                    UPDATE customers
                    SET name=%s
                    WHERE id=%s
                    """,
                    (name[:150], customer_id)
                )

        else:

            cursor.execute(
                """
                INSERT INTO customers(name, phone)
                VALUES(%s, %s)
                """,
                (
                    (name or "WhatsApp Customer")[:150],
                    phone
                )
            )

            customer_id = cursor.lastrowid

        cursor.execute(
            """
            SELECT id
            FROM chat_sessions
            WHERE customer_id=%s
            LIMIT 1
            """,
            (customer_id,)
        )

        if not cursor.fetchone():

            cursor.execute(
                """
                INSERT INTO chat_sessions(customer_id, state)
                VALUES(%s, 'WHATSAPP')
                """,
                (customer_id,)
            )

        connection.commit()

        return customer_id, phone

    finally:
        cursor.close()
        connection.close()


# --------------------------------------------------
# SAVE CHAT MESSAGE
# --------------------------------------------------

def save_message(
    customer_id,
    direction,
    body,
    message_type="text",
    whatsapp_id=None
):

    connection = conn()
    cursor = connection.cursor()

    try:

        if whatsapp_id:

            cursor.execute(
                """
                INSERT IGNORE INTO chat_messages
                (
                    customer_id,
                    direction,
                    body,
                    message_type,
                    whatsapp_message_id
                )
                VALUES(%s, %s, %s, %s, %s)
                """,
                (
                    customer_id,
                    direction,
                    body,
                    message_type,
                    whatsapp_id
                )
            )

            inserted = cursor.rowcount == 1

        else:

            cursor.execute(
                """
                INSERT INTO chat_messages
                (
                    customer_id,
                    direction,
                    body,
                    message_type
                )
                VALUES(%s, %s, %s, %s)
                """,
                (
                    customer_id,
                    direction,
                    body,
                    message_type
                )
            )

            inserted = True

        connection.commit()

        return inserted

    finally:
        cursor.close()
        connection.close()


# --------------------------------------------------
# META WEBHOOK SIGNATURE VALIDATION
# --------------------------------------------------

def verify_signature(raw_body):

    app_secret = os.getenv(
        "META_APP_SECRET", ""
    ).strip()

    signature = request.headers.get(
        "X-Hub-Signature-256", ""
    )

    if not app_secret:
        return False

    if not signature.startswith("sha256="):
        return False

    expected = (
        "sha256="
        + hmac.new(
            app_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256
        ).hexdigest()
    )

    return hmac.compare_digest(
        expected,
        signature
    )


# --------------------------------------------------
# DOWNLOAD WHATSAPP MEDIA
# --------------------------------------------------

def download_whatsapp_media(
    media_id,
    expected_mime
):

    token = os.getenv(
        "WHATSAPP_ACCESS_TOKEN", ""
    ).strip()

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Get media information from Meta

    response = requests.get(
        graph_url(media_id),
        headers=headers,
        timeout=20
    )

    response.raise_for_status()

    info = response.json()

    mime = (
        info.get("mime_type")
        or expected_mime
        or ""
    ).split(";")[0].lower()

    if mime not in ALLOWED_MIME:
        raise ValueError(
            "Only JPG, PNG and PDF files are accepted"
        )

    media_url = info.get("url")

    if not media_url:
        raise ValueError(
            "Media download URL not found"
        )

    # Download actual file from Meta

    response = requests.get(
        media_url,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()

    if len(response.content) > app.config[
        "MAX_CONTENT_LENGTH"
    ]:
        raise ValueError(
            "Prescription file exceeds size limit"
        )

    # Save file with random name

    filename = (
        uuid.uuid4().hex
        + ALLOWED_MIME[mime]
    )

    file_path = UPLOAD_DIR / filename

    file_path.write_bytes(
        response.content
    )

    return str(file_path), filename, mime


# --------------------------------------------------
# PRESCRIPTION MANAGEMENT
# --------------------------------------------------

def create_prescription(
    customer_id,
    filename,
    file_path,
    mime
):

    connection = conn()
    cursor = connection.cursor()

    try:

        extraction = {
            "items": [],
            "notice": (
                "No automated medicine extraction. "
                "Original prescription requires pharmacist review."
            )
        }

        cursor.execute(
            """
            INSERT INTO prescriptions
            (
                customer_id,
                file_name,
                stored_path,
                mime_type,
                status,
                extraction_json,
                extraction_is_demo
            )
            VALUES(
                %s,
                %s,
                %s,
                %s,
                'UNDER_REVIEW',
                %s,
                0
            )
            """,
            (
                customer_id,
                filename,
                file_path,
                mime,
                json.dumps(extraction)
            )
        )

        prescription_id = cursor.lastrowid

        connection.commit()

        return prescription_id

    finally:
        cursor.close()
        connection.close()


# --------------------------------------------------
# PROCESS INCOMING WHATSAPP MESSAGE
# --------------------------------------------------

def process_incoming_message(
    message,
    contact_name=None
):

    sender = message.get("from", "")

    customer_id, phone = ensure_customer(
        contact_name or "WhatsApp Customer",
        sender
    )

    whatsapp_id = message.get("id")

    message_type = message.get(
        "type", "unknown"
    )

    # Ignore already processed messages

    if whatsapp_id:

        existing = all_rows(
            """
            SELECT id
            FROM chat_messages
            WHERE whatsapp_message_id=%s
            LIMIT 1
            """,
            (whatsapp_id,)
        )

        if existing:
            return

    reply = (
        "Thank you for contacting MediStation. "
        "Please describe your medicine requirement "
        "or send your prescription as JPG, PNG or PDF. "
        "A pharmacist will review prescriptions "
        "before an order is confirmed."
    )

    # TEXT MESSAGE

    if message_type == "text":

        body = (
            message.get("text") or {}
        ).get("body", "").strip()

        if not body:
            body = "[Empty text message]"

        inserted = save_message(
            customer_id,
            "IN",
            body,
            "text",
            whatsapp_id
        )

        if not inserted:
            return

        lower_body = body.lower()

        if lower_body in {
            "hi",
            "hello",
            "hey",
            "start"
        }:

            reply = (
                "Hello! Welcome to MediStation. "
                "You can send your medicine request "
                "or upload a prescription image/PDF. "
                "Our pharmacist will verify prescription medicines."
            )

        elif (
            "human" in lower_body
            or "pharmacist" in lower_body
        ):

            reply = (
                "Your request for pharmacist assistance "
                "has been recorded. Our pharmacy team "
                "will review it."
            )

    # IMAGE OR DOCUMENT

    elif message_type in {
        "image",
        "document"
    }:

        media = message.get(
            message_type
        ) or {}

        media_id = media.get("id")

        if not media_id:

            save_message(
                customer_id,
                "IN",
                "[Attachment missing media ID]",
                message_type,
                whatsapp_id
            )

            reply = (
                "We could not access your attachment. "
                "Please send the prescription again."
            )

        else:

            try:

                file_path, filename, mime = (
                    download_whatsapp_media(
                        media_id,
                        media.get("mime_type")
                    )
                )

                prescription_id = create_prescription(
                    customer_id,
                    filename,
                    file_path,
                    mime
                )

                caption = media.get(
                    "caption", ""
                )

                save_message(
                    customer_id,
                    "IN",
                    (
                        f"Prescription received: {filename}. "
                        f"{caption}"
                    ),
                    message_type,
                    whatsapp_id
                )

                reply = (
                    f"Thank you! Your prescription "
                    f"has been received. Reference: RX-{prescription_id}. "
                    "It is awaiting pharmacist review. "
                    "It is not approved yet."
                )

            except Exception:

                app.logger.exception(
                    "Prescription media processing failed"
                )

                save_message(
                    customer_id,
                    "IN",
                    "[Attachment could not be downloaded]",
                    message_type,
                    whatsapp_id
                )

                reply = (
                    "We received your attachment but could not "
                    "process it. Please resend a JPG, PNG or PDF."
                )

    # UNSUPPORTED MESSAGE TYPE

    else:

        save_message(
            customer_id,
            "IN",
            f"[Unsupported message type: {message_type}]",
            message_type,
            whatsapp_id
        )

        reply = (
            "MediStation currently accepts text messages "
            "and prescription JPG, PNG or PDF files."
        )

    # SEND AUTOMATIC REPLY

    try:

        result = send_whatsapp_message(
            phone,
            reply
        )

        outgoing_id = (
            (result.get("messages") or [{}])[0]
        ).get("id")

        save_message(
            customer_id,
            "OUT",
            reply,
            "text",
            outgoing_id
        )

    except Exception:

        app.logger.exception(
            "WhatsApp automatic reply failed"
        )


# --------------------------------------------------
# HEALTH API
# --------------------------------------------------

@app.get("/api/health")
def health():

    return jsonify({
        "status": "ok",
        "whatsapp_mode": os.getenv(
            "WHATSAPP_MODE", "cloud"
        ),
        "webhook": "/webhook/whatsapp"
    })


# --------------------------------------------------
# PRODUCTS API
# --------------------------------------------------

@app.get("/api/products")
def products():

    result = all_rows(
        """
        SELECT
            id,
            sku,
            name,
            brand,
            price,
            stock_quantity,
            requires_prescription
        FROM products
        WHERE active=1
        ORDER BY name
        """
    )

    return jsonify(result)


# --------------------------------------------------
# CONVERSATIONS API
# --------------------------------------------------

@app.get("/api/conversations")
def conversations():

    result = all_rows(
        """
        SELECT
            c.id AS customer_id,
            c.name,
            c.phone,
            MAX(m.created_at) AS last_message_at,
            SUBSTRING_INDEX(
                GROUP_CONCAT(
                    m.body
                    ORDER BY m.id DESC
                    SEPARATOR '|||'
                ),
                '|||',
                1
            ) AS last_message
        FROM customers c
        JOIN chat_messages m
            ON m.customer_id=c.id
        GROUP BY
            c.id,
            c.name,
            c.phone
        ORDER BY MAX(m.id) DESC
        """
    )

    return jsonify(result)


@app.get(
    "/api/conversations/<int:customer_id>/messages"
)
def conversation_messages(customer_id):

    result = all_rows(
        """
        SELECT
            id,
            direction,
            message_type,
            body,
            created_at
        FROM chat_messages
        WHERE customer_id=%s
        ORDER BY id ASC
        LIMIT 300
        """,
        (customer_id,)
    )

    return jsonify(result)


# --------------------------------------------------
# SEND WHATSAPP REPLY FROM DASHBOARD
# --------------------------------------------------

@app.post("/api/whatsapp/send")
def send_reply():

    data = request.get_json(
        silent=True
    ) or {}

    customer_id = data.get(
        "customer_id"
    )

    body = (
        data.get("message") or ""
    ).strip()

    if not customer_id or not body:

        return jsonify({
            "error": "Customer and message are required"
        }), 400

    rows = all_rows(
        """
        SELECT phone
        FROM customers
        WHERE id=%s
        """,
        (customer_id,)
    )

    if not rows:

        return jsonify({
            "error": "Customer not found"
        }), 404

    try:

        result = send_whatsapp_message(
            rows[0]["phone"],
            body
        )

        whatsapp_id = (
            (result.get("messages") or [{}])[0]
        ).get("id")

        save_message(
            customer_id,
            "OUT",
            body,
            "text",
            whatsapp_id
        )

        return jsonify({
            "sent": True,
            "whatsapp_message_id": whatsapp_id
        })

    except Exception:

        app.logger.exception(
            "Manual WhatsApp send failed"
        )

        return jsonify({
            "error": (
                "WhatsApp send failed. Check your "
                "token, recipient permissions and backend logs."
            )
        }), 502


# --------------------------------------------------
# PRESCRIPTION API
# --------------------------------------------------

@app.get(
    "/api/prescriptions"
)
def prescriptions():

    result = all_rows(
        """
        SELECT
            p.*,
            c.name AS customer_name,
            c.phone
        FROM prescriptions p
        JOIN customers c
            ON c.id=p.customer_id
        ORDER BY p.id DESC
        """
    )

    return jsonify(result)


@app.get(
    "/api/prescriptions/<int:prescription_id>/file"
)
def prescription_file(prescription_id):

    rows = all_rows(
        """
        SELECT stored_path, file_name
        FROM prescriptions
        WHERE id=%s
        """,
        (prescription_id,)
    )

    if not rows:
        abort(404)

    file_path = Path(
        rows[0]["stored_path"]
    ).resolve()

    # Prevent access to files outside the upload directory

    if UPLOAD_DIR not in file_path.parents:
        abort(403)

    if not file_path.is_file():
        abort(404)

    return send_file(
        file_path,
        as_attachment=False,
        download_name=rows[0]["file_name"]
    )


# --------------------------------------------------
# PHARMACIST REVIEW API
# --------------------------------------------------

@app.post(
    "/api/prescriptions/<int:prescription_id>/review"
)
def review_prescription(prescription_id):

    data = request.get_json(
        silent=True
    ) or {}

    decision = data.get("decision")

    pharmacist = (
        data.get("pharmacist_name") or ""
    ).strip()

    notes = data.get("notes", "")

    if decision not in {
        "APPROVED",
        "REJECTED",
        "CLARIFICATION_REQUIRED"
    }:

        return jsonify({
            "error": "Invalid review decision"
        }), 400

    if not pharmacist:

        return jsonify({
            "error": "Pharmacist name is required"
        }), 400

    connection = conn()
    cursor = connection.cursor()

    try:

        cursor.execute(
            """
            SELECT id, status
            FROM prescriptions
            WHERE id=%s
            """,
            (prescription_id,)
        )

        prescription = cursor.fetchone()

        if not prescription:

            return jsonify({
                "error": "Prescription not found"
            }), 404

        if prescription[1] == "APPROVED":

            return jsonify({
                "error": "Prescription is already approved"
            }), 400

        if decision == "APPROVED":

            try:

                product_id = int(
                    data.get("product_id")
                )

                quantity = int(
                    data.get("quantity", 1)
                )

            except (TypeError, ValueError):

                return jsonify({
                    "error": "Select a valid product and quantity"
                }), 400

            if quantity < 1:

                return jsonify({
                    "error": "Quantity must be greater than zero"
                }), 400

            cursor.execute(
                """
                SELECT stock_quantity
                FROM products
                WHERE id=%s AND active=1
                """,
                (product_id,)
            )

            product = cursor.fetchone()

            if not product or product[0] < quantity:

                return jsonify({
                    "error": "Product unavailable or insufficient stock"
                }), 400

            cursor.execute(
                """
                DELETE FROM prescription_items
                WHERE prescription_id=%s
                """,
                (prescription_id,)
            )

            cursor.execute(
                """
                INSERT INTO prescription_items
                (
                    prescription_id,
                    extracted_name,
                    dosage,
                    quantity,
                    matched_product_id,
                    verified
                )
                VALUES(%s,%s,%s,%s,%s,1)
                """,
                (
                    prescription_id,
                    "Pharmacist-verified item",
                    "Verified by pharmacist",
                    quantity,
                    product_id
                )
            )

        cursor.execute(
            """
            UPDATE prescriptions
            SET
                status=%s,
                pharmacist_note=%s,
                reviewed_by=%s,
                reviewed_at=NOW()
            WHERE id=%s
            """,
            (
                decision,
                notes,
                pharmacist,
                prescription_id
            )
        )

        cursor.execute(
            """
            INSERT INTO pharmacist_reviews
            (
                prescription_id,
                pharmacist_name,
                decision,
                notes
            )
            VALUES(%s,%s,%s,%s)
            """,
            (
                prescription_id,
                pharmacist,
                decision,
                notes
            )
        )

        connection.commit()

        return jsonify({
            "status": decision
        })

    except Exception:

        connection.rollback()

        app.logger.exception(
            "Pharmacist review failed"
        )

        return jsonify({
            "error": "Could not save prescription review"
        }), 500

    finally:
        cursor.close()
        connection.close()


# --------------------------------------------------
# ORDERS API
# --------------------------------------------------

@app.get("/api/orders")
def get_orders():

    result = all_rows(
        """
        SELECT
            o.*,
            c.name AS customer_name,
            c.phone
        FROM orders o
        JOIN customers c
            ON c.id=o.customer_id
        ORDER BY o.id DESC
        """
    )

    return jsonify(result)


@app.post("/api/orders")
def create_order():

    data = request.get_json(
        silent=True
    ) or {}

    prescription_id = data.get(
        "prescription_id"
    )

    if not prescription_id:

        return jsonify({
            "error": "Prescription ID is required"
        }), 400

    connection = conn()
    cursor = connection.cursor(
        dictionary=True
    )

    try:

        connection.start_transaction()

        cursor.execute(
            """
            SELECT *
            FROM prescriptions
            WHERE id=%s
            FOR UPDATE
            """,
            (prescription_id,)
        )

        prescription = cursor.fetchone()

        if not prescription:

            raise ValueError(
                "Prescription not found"
            )

        if prescription["status"] != "APPROVED":

            raise ValueError(
                "Only pharmacist-approved prescriptions can be ordered"
            )

        cursor.execute(
            """
            SELECT
                pi.matched_product_id AS product_id,
                pi.quantity,
                pr.price,
                pr.stock_quantity,
                pr.name
            FROM prescription_items pi
            JOIN products pr
                ON pr.id=pi.matched_product_id
            WHERE
                pi.prescription_id=%s
                AND pi.verified=1
            FOR UPDATE
            """,
            (prescription_id,)
        )

        items = cursor.fetchall()

        if not items:

            raise ValueError(
                "No verified products found"
            )

        total = 0

        for item in items:

            if item["stock_quantity"] < item["quantity"]:

                raise ValueError(
                    "Insufficient stock for "
                    + item["name"]
                )

            total += (
                float(item["price"])
                * item["quantity"]
            )

        order_number = (
            "MS-"
            + datetime.now().strftime("%y%m%d")
            + "-"
            + uuid.uuid4().hex[:6].upper()
        )

        cursor.execute(
            """
            INSERT INTO orders
            (
                order_number,
                customer_id,
                prescription_id,
                total_amount,
                status
            )
            VALUES(%s,%s,%s,%s,'CONFIRMED')
            """,
            (
                order_number,
                prescription["customer_id"],
                prescription_id,
                total
            )
        )

        order_id = cursor.lastrowid

        for item in items:

            cursor.execute(
                """
                INSERT INTO order_items
                (
                    order_id,
                    product_id,
                    quantity,
                    unit_price
                )
                VALUES(%s,%s,%s,%s)
                """,
                (
                    order_id,
                    item["product_id"],
                    item["quantity"],
                    item["price"]
                )
            )

            cursor.execute(
                """
                UPDATE products
                SET stock_quantity =
                    stock_quantity - %s
                WHERE id=%s
                """,
                (
                    item["quantity"],
                    item["product_id"]
                )
            )

        connection.commit()

        return jsonify({
            "order_number": order_number,
            "total_amount": round(total, 2),
            "status": "CONFIRMED"
        }), 201

    except ValueError as error:

        connection.rollback()

        return jsonify({
            "error": str(error)
        }), 400

    except Exception:

        connection.rollback()

        app.logger.exception(
            "Order creation failed"
        )

        return jsonify({
            "error": "Order creation failed"
        }), 500

    finally:
        cursor.close()
        connection.close()


@app.patch(
    "/api/orders/<int:order_id>/status"
)
def update_order_status(order_id):

    data = request.get_json(
        silent=True
    ) or {}

    status = data.get("status")

    allowed_statuses = {
        "PROCESSING",
        "DISPATCHED",
        "DELIVERED",
        "CANCELLED"
    }

    if status not in allowed_statuses:

        return jsonify({
            "error": "Invalid order status"
        }), 400

    connection = conn()
    cursor = connection.cursor()

    try:

        cursor.execute(
            """
            UPDATE orders
            SET status=%s
            WHERE id=%s
            """,
            (status, order_id)
        )

        changed = cursor.rowcount

        connection.commit()

        if not changed:

            return jsonify({
                "error": "Order not found"
            }), 404

        return jsonify({
            "status": status
        })

    finally:
        cursor.close()
        connection.close()


# --------------------------------------------------
# META WEBHOOK VERIFICATION
# --------------------------------------------------

@app.get("/webhook/whatsapp")
def verify_webhook():

    mode = request.args.get(
        "hub.mode"
    )

    token = request.args.get(
        "hub.verify_token"
    )

    challenge = request.args.get(
        "hub.challenge", ""
    )

    expected_token = os.getenv(
        "WHATSAPP_VERIFY_TOKEN", ""
    )

    if (
        mode == "subscribe"
        and expected_token
        and token
        and hmac.compare_digest(
            token,
            expected_token
        )
    ):

        return (
            challenge,
            200,
            {"Content-Type": "text/plain"}
        )

    return "Webhook verification failed", 403


# --------------------------------------------------
# RECEIVE WHATSAPP WEBHOOK EVENTS
# --------------------------------------------------

@app.post("/webhook/whatsapp")
def receive_webhook():

    raw_body = request.get_data()

    if not verify_signature(raw_body):

        app.logger.warning(
            "Rejected webhook: invalid signature"
        )

        return jsonify({
            "error": "Invalid webhook signature"
        }), 403

    payload = request.get_json(
        silent=True
    ) or {}

    if payload.get("object") != "whatsapp_business_account":

        return jsonify({
            "received": True
        }), 200

    try:

        for entry in payload.get("entry", []):

            for change in entry.get("changes", []):

                value = change.get(
                    "value"
                ) or {}

                contacts = value.get(
                    "contacts"
                ) or []

                contact_names = {}

                for contact in contacts:

                    contact_names[
                        contact.get("wa_id")
                    ] = (
                        contact.get("profile") or {}
                    ).get("name")

                for message in value.get(
                    "messages", []
                ):

                    process_incoming_message(
                        message,
                        contact_names.get(
                            message.get("from")
                        )
                    )

    except Exception:

        app.logger.exception(
            "Webhook processing failed"
        )

    return jsonify({
        "received": True
    }), 200


# --------------------------------------------------
# START FLASK SERVER
# --------------------------------------------------

if __name__ == "__main__":

    logging.basicConfig(
        level=logging.INFO
    )

    app.run(
        host="0.0.0.0",
        port=int(
            os.getenv("PORT", "5000")
        ),
        debug=False
    )