# Copyright (c) 2026, Imogi Indonesia and contributors
"""Dynamic QRIS checkout in the POS, via Xendit's Payment Requests API.

The POS page (public/js/pos_xendit_qris.js) asks create_qris_payment() for a QR tied to
the amount still owed, shows it, and waits. ERPNext's own POS already has a listener for
exactly this kind of event - setup_listener_for_payments() in pos_payment.js reacts to a
"process_phone_payment" realtime event by calling events.submit_invoice() itself, the same
path the "Complete Order" button uses. So once Xendit confirms the money arrived (webhook,
with check_status() as a polling fallback since the webhook isn't verified working yet),
all this module does is publish that same event to the cashier who asked for the QR -
ERPNext finishes the sale the normal way, posting to whatever account the "QRIS NEW" Mode
of Payment already points at.

No Sales Invoice is created up front: reference_id is a random token covering just the
amount, independent of any document, so Frappe's real insert()+submit() lifecycle (and
every on_submit hook, pos_bom_stock.deduct_bom_stock included) fires exactly once, for
real, from the usual "Complete Order" path - this module never calls submit itself.
"""

import base64
import io

import frappe
import qrcode
import requests
from frappe import _
from frappe.utils import flt
from frappe.utils.password import get_decrypted_password

XENDIT_API = "https://api.xendit.co"


def _settings():
	return frappe.get_single("Xendit Settings")


def _api_key():
	return get_decrypted_password("Xendit Settings", "Xendit Settings", "api_key", raise_exception=False)


def _webhook_token():
	return get_decrypted_password(
		"Xendit Settings", "Xendit Settings", "webhook_verification_token", raise_exception=False
	)


def _headers():
	api_key = _api_key()
	if not api_key:
		frappe.throw(_("Xendit API Key belum diatur di Xendit Settings."))
	auth = base64.b64encode(f"{api_key}:".encode()).decode()
	return {"Authorization": f"Basic {auth}", "Content-Type": "application/json"}


def _qr_data_uri(qr_string: str) -> str:
	img = qrcode.make(qr_string)
	buf = io.BytesIO()
	img.save(buf, format="PNG")
	return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@frappe.whitelist()
def create_qris_payment(amount, pos_profile=None):
	settings = _settings()
	if not settings.enabled:
		frappe.throw(_("Pembayaran QRIS Xendit sedang dimatikan di Xendit Settings."))

	amount = flt(amount)
	if amount <= 0:
		frappe.throw(_("Jumlah pembayaran tidak valid."))

	reference_id = f"POS-{frappe.generate_hash(length=16)}"
	resp = requests.post(
		f"{XENDIT_API}/payment_requests",
		headers=_headers(),
		json={
			"currency": "IDR",
			"amount": int(amount),
			"reference_id": reference_id,
			"payment_method": {
				"type": "QR_CODE",
				"reusability": "ONE_TIME_USE",
				"qr_code": {"channel_code": "QRIS"},
			},
		},
		timeout=30,
	)
	if resp.status_code not in (200, 201):
		frappe.log_error(title="Xendit QR create failed", message=resp.text[:5000])
		frappe.throw(_("Gagal membuat QR Xendit: {0}").format(resp.text[:200]))

	data = resp.json()
	payment_request_id = data.get("id")
	qr_code = (data.get("payment_method") or {}).get("qr_code") or {}
	qr_string = (qr_code.get("channel_properties") or {}).get("qr_string")
	if not qr_string:
		frappe.log_error(title="Xendit QR missing qr_string", message=frappe.as_json(data))
		frappe.throw(_("Xendit tidak mengembalikan QR string."))

	frappe.get_doc(
		{
			"doctype": "Xendit QR Payment",
			"reference_id": reference_id,
			"xendit_payment_request_id": payment_request_id,
			"amount": amount,
			"status": "Pending",
			"requested_by": frappe.session.user,
			"pos_profile": pos_profile,
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()

	return {"reference_id": reference_id, "qr_image": _qr_data_uri(qr_string)}


def _mark_paid(record):
	if record.status == "Paid":
		return
	record.status = "Paid"
	record.save(ignore_permissions=True)
	frappe.db.commit()
	# A custom event, not core's "process_phone_payment": that one also pops ERPNext's
	# own "Payment Received" message and still runs the submit through frm.savesubmit(),
	# which always confirms ("Permanently Submit X?") no matter who's asking - redundant
	# once Xendit has already confirmed the money arrived. The frontend answers that
	# confirm itself (see pos_xendit_qris.js) instead of surfacing it to the cashier.
	frappe.publish_realtime(
		"imf_xendit_qris_paid",
		{"reference_id": record.reference_id, "amount": record.amount},
		user=record.requested_by,
	)


def _mark_terminal(record, status):
	if record.status != "Pending":
		return
	record.status = status
	record.save(ignore_permissions=True)
	frappe.db.commit()


@frappe.whitelist(allow_guest=True, methods=["POST"])
def webhook():
	"""Xendit calls this once a payment_request is confirmed. The exact envelope hasn't
	been seen live yet (the user's webhook dashboard page was erroring when this was
	built), so every call is logged in full and several shapes are tried - check Error
	Log / Xendit's own Webhook Logs after the first real payment to confirm or adjust.
	"""
	raw = frappe.request.get_data(as_text=True)
	frappe.log_error(title="Xendit webhook received", message=raw[:5000])

	token = frappe.get_request_header("x-callback-token")
	expected = _webhook_token()
	if expected and token != expected:
		frappe.local.response.http_status_code = 401
		return {"error": "invalid token"}

	payload = frappe.request.get_json(silent=True) or {}
	data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
	reference_id = data.get("reference_id") or payload.get("reference_id")
	status = str(data.get("status") or payload.get("status") or "").upper()

	if not reference_id or not frappe.db.exists("Xendit QR Payment", reference_id):
		frappe.local.response.http_status_code = 404
		return {"error": "unknown reference_id"}

	record = frappe.get_doc("Xendit QR Payment", reference_id)
	if status in ("SUCCEEDED", "COMPLETED", "PAID"):
		_mark_paid(record)
	elif status in ("FAILED",):
		_mark_terminal(record, "Failed")
	elif status in ("EXPIRED",):
		_mark_terminal(record, "Expired")

	return {"status": "ok"}


@frappe.whitelist()
def check_status(reference_id):
	"""Polling fallback the POS calls every few seconds, in case the webhook isn't
	registered yet or is slow - independent of it, asks Xendit directly."""
	record = frappe.get_doc("Xendit QR Payment", reference_id)
	if record.requested_by != frappe.session.user:
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	if record.status != "Pending":
		return {"status": record.status}

	resp = requests.get(
		f"{XENDIT_API}/payment_requests/{record.xendit_payment_request_id}",
		headers=_headers(),
		timeout=20,
	)
	if resp.status_code == 200:
		status = str(resp.json().get("status") or "").upper()
		if status in ("SUCCEEDED", "COMPLETED", "PAID"):
			_mark_paid(record)
			return {"status": "Paid"}
		if status == "FAILED":
			_mark_terminal(record, "Failed")
		elif status == "EXPIRED":
			_mark_terminal(record, "Expired")

	record.reload()
	return {"status": record.status}
