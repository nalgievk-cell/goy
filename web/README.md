# Channel Finder Mini App frontend

This Vite/React app is served in production by the Python backend in the parent project. It has no separate demo server or seed data.

For local UI development, run the Python bot/API from the project root and run `npm install` followed by `npm run dev` in this directory. Vite proxies `/api` to `http://127.0.0.1:8765`; API access still requires valid Telegram Mini App `initData` for the configured owner.

For production, run `npm run build`; the Python API serves `dist/`. Configure the public HTTPS URL in the root `.env` as `WEB_APP_URL` and register that Mini App URL with BotFather.
