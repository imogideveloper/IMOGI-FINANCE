# Copyright (c) 2026, Imogi and contributors
"""Let an administrator hold a POS session open at more than one branch at a time.

ERPNext allows a user exactly one open POS Opening Entry ("Cashier is currently assigned to another
POS"). For a cashier that is right — a person stands at one till — and it stays enforced. For whoever
moves between outlets to supervise or to test, it is the thing that forces a cash count before every
hop, and the branch picker (public/js/pos_branch_switch.js) exists to make that hop immediate.

Only that one rule is relaxed, and only for the people who are allowed to pick a branch:

* **One session per POS Profile is kept** (`check_open_pos_exists`). Two people must never have the
  same till open, and a branch already running cannot be stepped into.
* Closing is unaffected. POS Closing Entry gathers invoices by `get_invoices(period_start, now,
  pos_profile, user)` — scoped to the profile — so each branch's session still counts its own sales
  and nobody else's. Several open sessions means several closings, one per branch, which is what
  several branches actually need.

The alternative was to sell into a branch with no open session at all. That is the thing the rule is
really protecting against, and it is not relaxed anywhere.
"""

import frappe
from erpnext.accounts.doctype.pos_opening_entry.pos_opening_entry import POSOpeningEntry

MAY_HOLD_SEVERAL = "System Manager"


def may_hold_several(user: str) -> bool:
	return user == "Administrator" or MAY_HOLD_SEVERAL in frappe.get_roles(user)


class IMOGIPOSOpeningEntry(POSOpeningEntry):
	def check_user_already_assigned(self):
		# the entry's own user, not the one creating it: an admin opening a till for a cashier must
		# still hit the ordinary one-till rule on that cashier's behalf
		if may_hold_several(self.user):
			return
		super().check_user_already_assigned()
