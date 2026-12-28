import { useEffect, useState } from "react";
import { medicationApi } from "./api";
import "./pharmacy.css";

// Drop into the existing patient dashboard. Renders nothing until real backend data arrives.
export default function MedicationSummaryCard({ onOpen }) {
  const [s, setS] = useState(null);
  useEffect(() => { medicationApi.summary().then(setS).catch(() => setS(null)); }, []);
  if (!s) return null;
  return (
    <div className="rx-card" onClick={onOpen}>
      <h3>Current Medications</h3>
      <p><strong>{s.active_count}</strong> Active</p>
      {s.next_reminder && <p>Next reminder: {s.next_reminder.slice(0, 5)}</p>}
    </div>
  );
}
