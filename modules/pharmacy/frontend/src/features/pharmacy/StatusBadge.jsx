import "./pharmacy.css";
const LABEL = {
  AVAILABLE: "Available", LIMITED: "Limited Availability", UNAVAILABLE: "Currently Unavailable",
  DISCONTINUED: "Discontinued", ACTIVE: "Active", COMPLETED: "Completed", EXPIRED: "Expired", CANCELLED: "Cancelled",
};
export default function StatusBadge({ status }) {
  return <span className={`rx-badge rx-badge--${String(status).toLowerCase()}`}>{LABEL[status] ?? status}</span>;
}
