// Copyright (c) 2026, Imogi Indonesia and contributors
// For license information, please see license.txt

{% include "imogi_finance/public/js/vat_register.js" %}

frappe.query_reports["VAT Output Register"] = imf_vat_register("Output");
