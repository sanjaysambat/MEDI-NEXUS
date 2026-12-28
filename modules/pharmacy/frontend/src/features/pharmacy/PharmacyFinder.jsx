import { useState } from "react";
import { pharmacyApi } from "./api";
import { useDebounce, usePaged } from "./hooks";
import MedicineAutocomplete from "./MedicineAutocomplete";
import Pagination from "./Pagination";
import "./pharmacy.css";

const PAGE_SIZE = 12;

export default function PharmacyFinder({ onOpen }) {
  const [f, setF] = useState({ q: "", location: "", verified: false, delivery: false });
  const [medicine, setMedicine] = useState(null);
  const [coords, setCoords] = useState(null);
  const [page, setPage] = useState(1);
  const dq = useDebounce(f.q);
  const dl = useDebounce(f.location);
  const { items, total, loading, error } = usePaged(pharmacyApi.list, {
    q: dq, location: dl, verified: f.verified || "", delivery: f.delivery || "",
    medicine_id: medicine?.id, lat: coords?.lat, lng: coords?.lng, radius_km: coords ? 25 : "",
    page, page_size: PAGE_SIZE,
  });
  const set = (k, v) => { setF((s) => ({ ...s, [k]: v })); setPage(1); };
  const nearMe = () => navigator.geolocation?.getCurrentPosition(
    (p) => { setCoords({ lat: p.coords.latitude, lng: p.coords.longitude }); setPage(1); });

  return (
    <section className="rx-page">
      <h1>Find a Pharmacy</h1>
      <div className="rx-filters">
        <input className="rx-input" placeholder="Pharmacy name" aria-label="Pharmacy name" value={f.q} onChange={(e) => set("q", e.target.value)} />
        <input className="rx-input" placeholder="City or area" aria-label="Location" value={f.location} onChange={(e) => set("location", e.target.value)} />
        <MedicineAutocomplete onSelect={(m) => { setMedicine(m); setPage(1); }} />
        <label><input type="checkbox" checked={f.verified} onChange={(e) => set("verified", e.target.checked)} /> Verified only</label>
        <label><input type="checkbox" checked={f.delivery} onChange={(e) => set("delivery", e.target.checked)} /> Delivery</label>
        <button className="rx-btn" onClick={nearMe}>Near me</button>
        {medicine && <button className="rx-btn rx-btn--ghost" onClick={() => { setMedicine(null); setPage(1); }}>Clear medicine: {medicine.name}</button>}
      </div>
      {error && <p role="alert" className="rx-error">{error}</p>}
      {loading ? <p>Loading…</p> : items.length === 0 ? <p>No pharmacies match your search.</p> : (
        <ul className="rx-grid">
          {items.map((p) => (
            <li key={p.id} className="rx-card" onClick={() => onOpen?.(p.id)} tabIndex={0}>
              <h3>{p.name} {p.is_verified && <span className="rx-badge rx-badge--active">Verified</span>}</h3>
              <p>{p.address}{p.city ? `, ${p.city}` : ""}</p>
              {p.distance_km != null && <p>{p.distance_km} km away</p>}
              {p.is_open_now != null && <p>{p.is_open_now ? "Open now" : "Closed now"}</p>}
              <p>{[p.supports_pickup && "Pickup", p.supports_delivery && "Delivery"].filter(Boolean).join(" · ")}</p>
            </li>
          ))}
        </ul>
      )}
      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onChange={setPage} />
    </section>
  );
}
