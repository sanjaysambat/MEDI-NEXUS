import { useEffect, useState } from "react";
import { medicineApi } from "./api";
import { useDebounce } from "./hooks";

export default function MedicineAutocomplete({ onSelect }) {
  const [text, setText] = useState("");
  const [opts, setOpts] = useState([]);
  const q = useDebounce(text.trim());
  useEffect(() => {
    let live = true;
    if (q.length < 2) { setOpts([]); return; }
    medicineApi.autocomplete(q).then((r) => live && setOpts(r)).catch(() => live && setOpts([]));
    return () => { live = false; };
  }, [q]);
  return (
    <div className="rx-ac">
      <label className="rx-label" htmlFor="rx-med">Medicine</label>
      <input id="rx-med" className="rx-input" value={text} autoComplete="off" role="combobox"
             aria-expanded={opts.length > 0} placeholder="Search medicine, generic or brand name"
             onChange={(e) => setText(e.target.value)} />
      {opts.length > 0 && (
        <ul className="rx-ac__list" role="listbox">
          {opts.map((m) => (
            <li key={m.id} role="option" tabIndex={0}
                onClick={() => { onSelect(m); setText(m.name); setOpts([]); }}
                onKeyDown={(e) => e.key === "Enter" && (onSelect(m), setText(m.name), setOpts([]))}>
              {m.name} <small>{[m.strength, m.dosage_form].filter(Boolean).join(" · ")}</small>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
