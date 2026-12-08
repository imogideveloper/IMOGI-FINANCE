# Copyright (c) 2026, Imogi and contributors
"""Email the approver when a document reaches their level.

`approval.ask()` already creates a ToDo with `notify: 1`, which is Frappe's own assignment mail --
a one-line "Approve Purchase Order PUR/ORD/… (level 1)" with no amount, no supplier, no branch.
That is enough to tell someone a job exists and not enough to act on, and it offers nowhere to put
house wording.

So the ask also sends a real message, written from a template in **IMOGI Approval Notification**:
subject, body, CC and which doctypes it covers all live there, editable without touching code.

Two rules this follows:

- **An email must never block an approval.** Everything here is wrapped: if the template is
  broken, the SMTP account is wrong or the mail server is down, the failure is logged and the
  document still moves to the next level. An approval queue that stalls because a mail server is
  unreachable would be a far worse bug than a missing email.
- **The credential is not ours to hold.** The sender is a Link to Frappe's own Email Account,
  which encrypts its password and owns the SMTP details. Nothing here stores a password.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import get_url_to_form

SETTINGS = "IMOGI Approval Notification"

DEFAULT_SUBJECT = "[Butuh Approval] {{ doc.doctype }} {{ doc.name }} - {{ amount }}"

DEFAULT_MESSAGE = """<p style="margin:0 0 6px;font-size:15px;color:#111827">Halo <strong>{{ approver }}</strong>,</p>
<p style="margin:0 0 22px;font-size:14px;line-height:1.55;color:#4b5563">Ada dokumen yang menunggu persetujuan Anda.</p>

<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;font-size:14px">
  <tr>
    <td style="padding:11px 0;border-top:1px solid #edeff2;color:#6b7280;width:130px">Dokumen</td>
    <td style="padding:11px 0;border-top:1px solid #edeff2;color:#111827;font-weight:600">{{ doc.doctype }} {{ doc.name }}</td>
  </tr>
  <tr>
    <td style="padding:11px 0;border-top:1px solid #edeff2;color:#6b7280">Nilai</td>
    <td style="padding:11px 0;border-top:1px solid #edeff2;color:#111827;font-size:19px;font-weight:700;letter-spacing:-.2px">{{ amount }}</td>
  </tr>
  <tr>
    <td style="padding:11px 0;border-top:1px solid #edeff2;color:#6b7280">Diajukan oleh</td>
    <td style="padding:11px 0;border-top:1px solid #edeff2;color:#111827">{{ requester }}</td>
  </tr>
  <tr>
    <td style="padding:11px 0;border-top:1px solid #edeff2;border-bottom:1px solid #edeff2;color:#6b7280">Tanggal</td>
    <td style="padding:11px 0;border-top:1px solid #edeff2;border-bottom:1px solid #edeff2;color:#111827">{{ frappe.format_value(doc.get("transaction_date") or doc.get("posting_date"), {"fieldtype": "Date"}) }}</td>
  </tr>
</table>
"""

# The chrome around the message: header strip, the action button, the footer. It lives in code and
# not in the editable template on purpose -- the settings field is a rich-text editor, and a rich-text
# editor rewrites the markup it is handed. Table layout and inline styles throughout, because Outlook
# renders mail with Word's engine: flexbox, grid and <style> blocks are ignored there.
SHELL = """<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;margin:0;padding:28px 12px;font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif">
<tr><td align="center">
  <table role="presentation" cellpadding="0" cellspacing="0" width="580" style="width:580px;max-width:100%;background:#ffffff;border:1px solid #e4e7eb;border-radius:12px">
    <tr>
      <td style="background:#111827;padding:18px 28px;border-radius:12px 12px 0 0">
        <div style="color:#ffffff;font-size:16px;font-weight:600">Butuh Persetujuan Anda</div>
        <div style="color:#9ca3af;font-size:12px;padding-top:3px">Persetujuan level {{ level }}</div>
      </td>
    </tr>
    <tr><td style="padding:26px 28px 8px">{body}</td></tr>
    <tr>
      <td style="padding:4px 28px 26px">
        <table role="presentation" cellpadding="0" cellspacing="0">
          <tr><td style="background:#ea6a1e;border-radius:7px">
            <a href="{{ url }}" style="display:inline-block;padding:13px 26px;color:#ffffff;font-size:14px;font-weight:600;text-decoration:none">Tinjau &amp; Setujui</a>
          </td></tr>
        </table>
        <p style="margin:16px 0 0;font-size:12px;color:#9ca3af;line-height:1.5">Tombol tidak berfungsi? Salin tautan ini:<br>
          <span style="color:#6b7280;word-break:break-all">{{ url }}</span></p>
      </td>
    </tr>
    <tr>
      <td style="background:#fafbfc;border-top:1px solid #edeff2;padding:15px 28px;border-radius:0 0 12px 12px">
        <p style="margin:0;font-size:11px;color:#9ca3af;line-height:1.5">Dikirim otomatis oleh sistem ERP. Mohon tidak membalas email ini.</p>
      </td>
    </tr>
  </table>
</td></tr>
</table>
"""


def wrap(body: str) -> str:
	"""Put the editable body inside the standard frame."""
	return SHELL.replace("{body}", body)



def settings():
	try:
		return frappe.get_cached_doc(SETTINGS)
	except Exception:
		return None


def can_send() -> bool:
	"""Whether this site has any way to send mail at all.

	Outbound SMTP is blocked by the host here, so until an Email Account exists every send would
	raise and leave an Error Log behind on each approval -- noise that says nothing new. Checked
	up front instead: no account, no attempt, and the approval moves on exactly as before.
	"""
	return bool(
		frappe.get_all("Email Account", filters={"enable_outgoing": 1}, limit=1)
	)


def wanted(doc, config) -> bool:
	"""Whether this document is one the settings ask for. No list means every document."""
	chosen = [row.document_type for row in (config.doctypes or [])]
	return not chosen or doc.doctype in chosen


def context_for(doc, level: int, user: str) -> dict:
	amount_field = "grand_total" if doc.meta.has_field("grand_total") else "total"
	amount = doc.get(amount_field)
	return {
		"doc": doc,
		"level": level,
		"approver": frappe.db.get_value("User", user, "full_name") or user,
		"requester": frappe.db.get_value("User", doc.owner, "full_name") or doc.owner,
		"url": get_url_to_form(doc.doctype, doc.name),
		"amount": frappe.format_value(
			amount, {"fieldtype": "Currency", "options": doc.get("currency")}
		)
		if amount is not None
		else "",
		"frappe": frappe,
	}


def notify_approver(doc, level: int, user: str) -> None:
	"""Hand the send to a background worker. Never raises -- see the module docstring.

	The send does not happen here. Writing it inline would tie the Submit button to the mail
	server's response time, and merely parking it in the Email Queue left it waiting for the
	scheduler's sweep -- up to five minutes before an approver learns anything. A worker gives
	both: Submit returns at once and the mail leaves within seconds.

	`enqueue_after_commit` matters. The job is only handed over once the transaction commits, so a
	submit that rolls back never produces an email about a document that does not exist.
	"""
	try:
		config = settings()
		if not config or not config.enabled or not wanted(doc, config):
			return
		if not can_send():
			return

		recipient = frappe.db.get_value("User", user, "email") or user
		if not recipient or "@" not in recipient:
			return

		frappe.enqueue(
			"imogi_finance.approval_email.deliver",
			queue="short",
			enqueue_after_commit=True,
			doctype=doc.doctype,
			name=doc.name,
			level=level,
			user=user,
		)
	except Exception:
		frappe.log_error(
			title=f"Approval email failed to enqueue: {doc.doctype} {doc.name} level {level}",
			message=frappe.get_traceback(),
		)


def deliver(doctype: str, name: str, level: int, user: str) -> None:
	"""Render and send, inside the worker. Also never raises.

	The document is re-read rather than carried across: by the time this runs the transaction has
	committed, and the stored row is the version the approver is being asked about.

	A failure here still leaves an Email Queue row behind in "Not Sent", which the scheduler's
	ordinary sweep retries -- so the worst case degrades to the old timing rather than to silence.
	"""
	try:
		config = settings()
		if not config or not config.enabled:
			return

		doc = frappe.get_doc(doctype, name)
		recipient = frappe.db.get_value("User", user, "email") or user
		ctx = context_for(doc, level, user)
		subject = frappe.render_template(config.subject or DEFAULT_SUBJECT, ctx)
		message = frappe.render_template(wrap(config.message or DEFAULT_MESSAGE), ctx)
		cc = [part.strip() for part in (config.cc or "").split(",") if part.strip()]

		frappe.sendmail(
			recipients=[recipient],
			cc=cc or None,
			sender=frappe.db.get_value("Email Account", config.sender, "email_id")
			if config.sender
			else None,
			subject=subject,
			message=message,
			reference_doctype=doctype,
			reference_name=name,
			# nobody is waiting on this thread, so send it on the spot
			now=True,
		)
	except Exception:
		frappe.log_error(
			title=f"Approval email failed: {doctype} {name} level {level}",
			message=frappe.get_traceback(),
		)


@frappe.whitelist()
def send_test(recipient: str | None = None) -> str:
	"""Prove the SMTP account works, without needing a real document to approve."""
	frappe.only_for(["System Manager", "Accounts Manager"])
	config = settings()
	recipient = recipient or (config and config.test_recipient)
	if not recipient:
		frappe.throw(_("Isi Email Uji dulu."))

	frappe.sendmail(
		recipients=[recipient],
		sender=frappe.db.get_value("Email Account", config.sender, "email_id")
		if config and config.sender
		else None,
		subject=_("Tes email approval dari {0}").format(frappe.local.site),
		message=_(
			"<p>Kalau email ini sampai, pengaturan SMTP untuk notifikasi approval sudah benar.</p>"
		),
		# sent on the spot: a test that only queues proves nothing about the account
		now=True,
	)
	return recipient
