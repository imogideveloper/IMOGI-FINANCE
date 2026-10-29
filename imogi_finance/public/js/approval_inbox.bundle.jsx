// Approval inbox (page approval-inbox), in React: the list (/app/approval-inbox) and one document
// (/app/approval-inbox/<doctype>/<name>); the page's route says which. Server: imogi_finance/approval_inbox.py.
import React, { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import InboxList from "./approval_inbox/inbox_list.jsx";
import InboxDetail from "./approval_inbox/inbox_detail.jsx";
import { call, forget_previews } from "./approval_inbox/ui.jsx";

// an error while drawing: said, with a way back, not a blank page
class Guard extends React.Component {
	state = { error: null };
	static getDerivedStateFromError(error) {
		return { error };
	}
	componentDidCatch(error) {
		console.error("Approval inbox:", error);
	}
	componentDidUpdate(previous) {
		if (previous.route_key !== this.props.route_key && this.state.error) this.setState({ error: null });
	}
	render() {
		if (!this.state.error) return this.props.children;
		return (
			<div className="imf-ax">
				<div className="imf-ax-empty">
					Halaman ini gagal ditampilkan ({String(this.state.error.message || this.state.error)}).{" "}
					<a href="#" onClick={(e) => (e.preventDefault(), frappe.set_route("approval-inbox"))}>Kembali ke daftar</a>
				</div>
			</div>
		);
	}
}

const FILTERS = { kind: "", branch: "", text: "", card: "waiting" };
const remembered = (key, fallback) => {
	try {
		return localStorage.getItem(`imf-approval-${key}`) || fallback;
	} catch (e) {
		return fallback;
	}
};

function App({ route, shown }) {
	const [data, setData] = useState(null);
	const [loading, setLoading] = useState(false);
	const [period, setPeriodState] = useState(() => remembered("period", "month"));
	const [filters, setFilters] = useState(FILTERS);

	const [opened, setOpened] = useState(null);

	const load = useCallback(() => {
		setLoading(true);
		forget_previews();
		call("get_inbox", { period })
			.then(setData)
			.finally(() => setLoading(false));
	}, [period]);

	// each time the page is shown (and the period changes): the queue as it is now
	useEffect(() => {
		if (!route.doctype) load();
	}, [load, shown, route.doctype]);

	const setPeriod = (value) => {
		try {
			localStorage.setItem("imf-approval-period", value);
		} catch (e) {}
		setPeriodState(value);
	};
	const open = (doctype, name, row) => {
		setOpened(row);
		frappe.set_route("approval-inbox", doctype, name);
	};
	const back = () => frappe.set_route("approval-inbox");

	useEffect(() => {
		window.scrollTo(0, 0);
	}, [route.doctype, route.name]);

	if (route.doctype && route.name)
		return (
			<InboxDetail doctype={route.doctype} name={route.name} back={back} after_action={back}
				row={opened?.document_type === route.doctype && opened?.document === route.name ? opened : null} />
		);
	return (
		<InboxList data={data} loading={loading} period={period} setPeriod={setPeriod} filters={filters} setFilters={setFilters}
			open={open} reload={load} />
	);
}

frappe.provide("imogi_finance.approval_inbox");
let root = null;
let shown = 0;
imogi_finance.approval_inbox.render = (element) => {
	const [, doctype, name] = frappe.get_route();
	root ||= createRoot(element);
	root.render(
		<Guard route_key={`${doctype}|${name}`}>
			<App route={{ doctype, name }} shown={++shown} />
		</Guard>
	);
};
