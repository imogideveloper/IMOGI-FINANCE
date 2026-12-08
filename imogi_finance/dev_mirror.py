# Copyright (c) 2026, Imogi and contributors
"""Pull production data into the dev mirror, from the desk instead of over SSH.

This module ships in the same app as production, so the first thing every entry point does is ask
whether it is on a mirror at all. The answer comes from **site_config**, not from the site name or a
document: `is_dev_mirror` cannot be set from any screen, so no one can turn a production site into a
thing that wipes itself by editing a record.

Three locks, each enough on its own:

- `is_dev_mirror` must be set in this site's site_config;
- the caller must be Administrator;
- `refresh-dev.sh` itself refuses any site whose name does not begin with `rcm-dev`.

The menu item is not gated in the browser at all. It is a Navbar Item row that exists only in the
mirror's database, so production has nothing to render -- which is a stronger guarantee than a
condition the client evaluates, and one fewer moving part than a boot flag.

The refresh stops the web process that is serving this very request, so it cannot run inside it. It
is handed to `setsid` and the browser follows the log instead.
"""

from __future__ import annotations

import os
import subprocess

import frappe
from frappe import _

SCRIPT = os.path.expanduser("~/frappe-rcm-dev/refresh-dev.sh")
LOG = os.path.expanduser("~/refresh-dev.log")


def is_mirror() -> bool:
	return bool(frappe.conf.get("is_dev_mirror"))


def _guard() -> None:
	if not is_mirror():
		frappe.throw(
			_("Site ini bukan mirror dev. Penarikan data produksi tidak tersedia di sini."),
			title=_("Tidak Tersedia"),
		)
	if frappe.session.user != "Administrator":
		frappe.throw(
			_("Hanya Administrator yang boleh menarik data produksi."),
			frappe.PermissionError,
			title=_("Akses Ditolak"),
		)


@frappe.whitelist()
def summary() -> dict:
	"""What the dialog shows before anyone commits to anything: how old the data is, and how old the
	newest backup on production is, so the choice between them is an informed one."""
	_guard()
	import glob
	import time

	backups = sorted(
		glob.glob(os.path.expanduser(
			"~/frappe-payroll/sites/rcm.imogi.co.id/private/backups/*-database.sql.gz"
		)),
		key=os.path.getmtime,
		reverse=True,
	)
	newest = backups[0] if backups else None
	return {
		"site": frappe.local.site,
		"running": _running(),
		"backup_age_minutes": int((time.time() - os.path.getmtime(newest)) / 60) if newest else None,
		"backup_size_mb": round(os.path.getsize(newest) / 1024 / 1024, 1) if newest else None,
	}


def _running() -> bool:
	try:
		out = subprocess.run(["pgrep", "-f", "refresh-dev.sh"], capture_output=True, text=True)
		return bool(out.stdout.strip())
	except Exception:
		return False


@frappe.whitelist()
def pull(fresh: int | str = 0) -> dict:
	"""Start the refresh and return at once.

	`fresh` asks production for a backup of this moment first -- the same `bench backup` it already
	runs every six hours, reading the database and writing one file. Without it the newest existing
	backup is used, which may be up to six hours old.
	"""
	_guard()
	if not os.path.exists(SCRIPT):
		frappe.throw(_("Skrip refresh tidak ditemukan di {0}.").format(SCRIPT))
	if _running():
		frappe.throw(_("Penarikan data sedang berjalan. Tunggu sampai selesai."))

	args = ["setsid", "nohup", "bash", SCRIPT]
	if int(fresh or 0):
		args.append("--fresh")

	# detached on purpose: the refresh stops the gunicorn worker answering this call
	subprocess.Popen(
		args,
		stdout=subprocess.DEVNULL,
		stderr=subprocess.DEVNULL,
		stdin=subprocess.DEVNULL,
		start_new_session=True,
	)
	frappe.logger().info(f"dev mirror: refresh dimulai oleh {frappe.session.user} (fresh={fresh})")
	return {"started": True, "fresh": int(fresh or 0)}


@frappe.whitelist()
def progress() -> dict:
	"""The tail of the refresh log, for the dialog to show while the site goes away and comes back."""
	_guard()
	try:
		with open(LOG, encoding="utf-8", errors="replace") as fh:
			lines = [line.rstrip("\n") for line in fh if line.strip()]
	except FileNotFoundError:
		return {"running": _running(), "done": False, "lines": []}

	# the restore prints a progress bar per doctype; none of it belongs on screen
	lines = [line for line in lines if "Updating DocTypes" not in line and "%|" not in line]
	return {
		"running": _running(),
		"done": any(line.startswith("=== selesai") for line in lines[-6:]),
		"lines": lines[-14:],
	}
