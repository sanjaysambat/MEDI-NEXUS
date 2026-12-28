import { useCallback, useEffect, useState } from "react";
import { medicationApi } from "./api";
import { usePaged } from "./hooks";
import StatusBadge from "./StatusBadge";
import Pagination from "./Pagination";
import "./pharmacy.css";

const TABS = [["current", "Current"], ["previous", "Previous"], ["completed", "Completed"], ["archived", "Archived"]];
const PAGE_SIZE = 10;

function Reminders({ rx, reminders, reload }) {
  const [time, setTime] = useState("08:00");
  const [err, setErr] = useState(null);
  const mine = reminders.filter((r) => r.prescription_id === rx.id);
  const add = async () => {
    setErr(null);
    try { await medicationApi.addReminder({ prescription_id: rx.id, remind_time: `${time}:00` }); reload(); }
    catch (e) { setErr(e.message); }
  };
  return (
    <div className="rx-reminders">
      <strong>Reminders</strong>
      {mine.map((r) => (
        <div key={r.id}>
          {r.remind_time.slice(0, 5)}
          <button className="rx-link" onClick={() => medicationApi.patchReminder(r.id, { is_active: !r.is_active }).then(reload)}>{r.is_active ? "Pause" : "Resume"}</button>
          <button className="rx-link" onClick={() => medicationApi.deleteReminder(r.id).then(reload)}>Delete</button>
        </div>
      ))}
      {rx.status === "ACTIVE" && (
        <div>
          <input type="time" value={time} aria-label="Reminder time" onChange={(e) => setTime(e.target.value)} />
          <button className="rx-btn" onClick={add}>Add reminder</button>
          <small> Reminders follow your prescribed schedule{rx.times_per_day ? ` (${rx.times_per_day}×/day)` : ""}.</small>
        </div>
      )}
      {err && <p role="alert" className="rx-error">{err}</p>}
    </div>
  );
}

export default function MyMedications() {
  const [tab, setTab] = useState("current");
  const [page, setPage] = useState(1);
  const [nonce, setNonce] = useState(0);
  const [reminders, setReminders] = useState([]);
  const { items, total, loading, error } = usePaged(medicationApi.list, { bucket: tab, page, page_size: PAGE_SIZE, n: nonce });
  const reload = useCallback(() => { medicationApi.reminders().then(setReminders).catch(() => {}); setNonce((n) => n + 1); }, []);
  useEffect(() => { medicationApi.reminders().then(setReminders).catch(() => {}); }, []);

  return (
    <section className="rx-page">
      <h1>My Medications</h1>
      <div role="tablist" className="rx-tabs">
        {TABS.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "is-active" : ""}
                  onClick={() => { setTab(k); setPage(1); }}>{label}</button>
        ))}
      </div>
      {error && <p role="alert" className="rx-error">{error}</p>}
      {loading ? <p>Loading…</p> : items.length === 0 ? <p>No medications here.</p> : items.map((rx) => (
        <article key={rx.id} className="rx-card">
          <header><h3>{rx.medicine.name} <small>{rx.medicine.strength}</small></h3><StatusBadge status={rx.status} /></header>
          <dl className="rx-dl">
            <dt>Dosage</dt><dd>{rx.dosage}</dd>
            <dt>Frequency</dt><dd>{rx.frequency}</dd>
            <dt>Start</dt><dd>{rx.start_date}</dd>
            {rx.end_date && (<><dt>End</dt><dd>{rx.end_date}</dd></>)}
            {rx.instructions && (<><dt>Instructions</dt><dd>{rx.instructions}</dd></>)}
          </dl>
          <Reminders rx={rx} reminders={reminders} reload={reload} />
          {rx.status !== "ACTIVE" && (
            <button className="rx-link" onClick={() => medicationApi.archive(rx.id, tab !== "archived").then(reload)}>
              {tab === "archived" ? "Unarchive" : "Archive"}
            </button>
          )}
        </article>
      ))}
      <Pagination page={page} pageSize={PAGE_SIZE} total={total} onChange={setPage} />
    </section>
  );
}
