// Thin client. REPLACE `request` with your existing API client (axios instance / auth interceptor).
const BASE = import.meta.env?.VITE_API_URL ?? "";
const token = () => localStorage.getItem("access_token"); // adapt to your auth store

async function request(path, { method = "GET", body, params } = {}) {
  const qs = params
    ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null)).toString()
    : "";
  const res = await fetch(`${BASE}/api${path}${qs}`, {
    method,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token()}` },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw Object.assign(new Error((await res.json().catch(() => ({}))).detail || res.statusText), { status: res.status });
  return res.status === 204 ? null : res.json();
}

export const pharmacyApi = {
  list: (params) => request("/pharmacies", { params }),
  get: (id) => request(`/pharmacies/${id}`),
  update: (id, body) => request(`/pharmacies/${id}`, { method: "PATCH", body }),
  inventory: (id, params) => request(`/pharmacies/${id}/inventory`, { params }),
  setStock: (id, medId, body) => request(`/pharmacies/${id}/inventory/${medId}`, { method: "PUT", body }),
};
export const medicineApi = {
  list: (params) => request("/medicines", { params }),
  autocomplete: (q) => request("/medicines/autocomplete", { params: { q } }),
};
export const medicationApi = {
  list: (params) => request("/medications", { params }),
  summary: () => request("/medications/summary"),
  archive: (id, archived = true) => request(`/medications/${id}/archive?archived=${archived}`, { method: "PATCH" }),
  reminders: () => request("/medication-reminders"),
  addReminder: (body) => request("/medication-reminders", { method: "POST", body }),
  patchReminder: (id, body) => request(`/medication-reminders/${id}`, { method: "PATCH", body }),
  deleteReminder: (id) => request(`/medication-reminders/${id}`, { method: "DELETE" }),
};
