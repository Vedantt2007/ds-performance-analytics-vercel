# DS Performance Analytics — Vercel Migration

This is a migration of the APSIT DS Performance Analytics Streamlit project to a **Next.js frontend + FastAPI Python API** suitable for Vercel. Existing SQLAlchemy models, database schema, authentication service, academic calculation services, analytics, import services and report-generation modules are retained. The Streamlit UI is replaced by a responsive Next.js interface.

## Important architecture notes
- Vercel is hosting the web frontend and Python API; it is **not** a persistent database host. Configure a managed MySQL 8 database with network access from Vercel.
- Do not use local SQLite on Vercel for production: serverless filesystem storage is ephemeral.
- No student roster CSV or production credentials are bundled. Import only authorized data after access controls are configured.
- The new web UI currently includes login, role-aware navigation, overview KPIs, student directory, academic records, risk analytics and audit activity. The original Python domain services remain in the repo for continued migration of the advanced Streamlit workflows (bulk import preview/commit, admin academic setup, full report-builder UI and detailed faculty/student dashboards). Those advanced screens are not yet feature-parity in this first Vercel migration.

## Deploy
1. Create a managed MySQL 8 database and allow Vercel outbound connections.
2. Apply `database/schema.sql` (or run the original database initialization from a trusted local environment).
3. Set Vercel project root to this repository root.
4. Add Environment Variables: `APP_ENV=production`, `APP_SECRET_KEY` (long random secret), and `DATABASE_URL` (`mysql+pymysql://...`).
5. Import/seed authorized initial users from a secure environment. **Do not expose the original demo password or publish roster records.**
6. Deploy with Vercel. Framework preset: Next.js. Build command: `next build`.
7. Test `/api/health`, sign-in, role-based pages and database operations.

## Local development
- Frontend: `npm install && npm run dev`
- Python API locally: `pip install -r requirements.txt && uvicorn api.index:app --reload`
- For local combined testing, configure a reverse proxy so `/api/*` reaches FastAPI. Vercel uses `vercel.json` to route API calls to the Python function.

## API surface
- `GET /api/health`
- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`
- `GET /api/dashboard/summary`, `GET /api/filters`
- `GET /api/students`, `GET /api/performance`, `GET /api/analytics/risks`
- `PUT /api/marks/{enrollment_id}`, `PUT /api/attendance/{enrollment_id}`
- `GET /api/audit`

## Security
- Session cookie is HttpOnly, Secure and time-limited.
- API enforces role checks for sensitive routes.
- Configure a strong `APP_SECRET_KEY`, TLS-only database access, least-privilege DB credentials and backups.
- Restrict CORS to the production domain if you later split the frontend and API into separate deployments.
