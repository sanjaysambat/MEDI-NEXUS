import { useState } from "react";
import { pharmacyApi } from "./api";
import { useDebounce, usePaged } from "./hooks";
import StatusBadge from "./StatusBadge";
import Pagination from "./Pagination";
import "./pharmacy.css";

const PAGE_SIZE = 15;

// Pharmacy-role dashboard: manage own inventory. Backend enforces ownership (403 otherwise).
export default function PharmacyDashboard({ pharmacyId }) {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [nonce, setNonce] = useState(0);
  const [edit, setEdit] = useState({});
  const [err, setErr] = useState(null);
  const dq = useDebounce(q);
  const { items, total, loading, error } = usePaged((p) => pharmacyApi.inventory(pharmacyId, p), { q: dq, page, page_size: PAGE_SIZE, n: nonce });

  const save = async (it) => {
    setErr(null);
    try {
      await pharmacyApi.setStock(pharmacyId, it.medicine.id, { quantity: Number(edit[it.medicine.id] ?? it.quantity), low_stock_threshold: it.low_stock_threshold });
      setEdit((e) => { const { [it.medicine.id]: _, ...rest } = e; return rest; });
      setNonce((n) => n + 1);
    } catch (e) { setErr(e.message); }
  };

  return (
    <section className="rx-page">
      <h1>Inventory</h1>
      <input className="rx-input" placeholder="Search inventory" aria-label="Search inventory" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
      {(error || err) && <p role="alert" className="rx-error">{error || err}</p>}
      {loading ? <p>Loading…</p> : (
        <table className="rx-table">
          <thead><tr><th>Medicine</th><th>Strength</th><th>Quantity</th><th>Status</th><th /></tr></thead>
          <tbody>
            {items.map((it) => (
              <tr key={it.medicine.id}>
                <td>{it.medicine.name}</td><td>{it.medicine.strength}</td>
                <td><input type="number" min="0" aria-label={`Quantity for ${it.medicine.name}`} className="rx-input rx-input--sm"
                           value={edit[it.medicine.id] ?? it.quantity}
                           onChange={(e) => setEdit({ ...edit, [it.medicine.id]: e.target.value })} /></td>
                <td><StatusBadge status={it.status} /></td>
                <td>{edit[it.medicine.id] !== undefined && <button className="rx-btn" onClick={() => save(it)}>Save</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onChange={setPage} />
    </section>
  );
}
