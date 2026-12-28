# MediNexus AI — Frontend
```
cd frontend
npm install
cp .env.example .env.local
npm run dev     # http://localhost:3000
npm run build
```
Services in `src/services` use mock data; swap their bodies for `api()` calls (uses `NEXT_PUBLIC_API_URL`) when the backend is ready.
