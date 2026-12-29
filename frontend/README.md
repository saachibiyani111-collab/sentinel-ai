# Sentinel AI dashboard

The Next.js front end of Sentinel AI: a map of Pune with the modeled AQI of eight localities, a ward card with a health advisory and enforcement priorities, and the intervention scenario panel.

How to run it, and what the numbers mean, is in the [README at the top of the repository](../README.md).

```bash
npm install
npm run dev      # http://localhost:3000, expects the backend on http://localhost:8000
```

To use a backend at another address, set `NEXT_PUBLIC_BACKEND_URL` before starting.

Checks: `npm run lint`, `npx tsc --noEmit`, `npm run build`.
