import { useEffect, useState } from "react";

export function useDebounce(value, delay = 350) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay);
    return () => clearTimeout(t);
  }, [value, delay]);
  return v;
}

// Server-side paginated fetch; ignores stale responses.
export function usePaged(fetcher, params) {
  const [state, setState] = useState({ items: [], total: 0, loading: true, error: null });
  const key = JSON.stringify(params);
  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    fetcher(params)
      .then((r) => live && setState({ items: r.items, total: r.total, loading: false, error: null }))
      .catch((e) => live && setState((s) => ({ ...s, loading: false, error: e.message })));
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return state;
}
