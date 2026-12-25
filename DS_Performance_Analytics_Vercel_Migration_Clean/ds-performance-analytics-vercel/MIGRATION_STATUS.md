# Migration status and feature parity

## Included in this Vercel migration package
- Next.js responsive interface with light/dark theme, sign-in screen, role-aware navigation, overview cards, student directory, academic records, risk register, and audit table.
- FastAPI API entry point designed for Vercel Python Functions.
- Existing SQLAlchemy models, database schema, authentication, academic calculations, analytics/risk engine, student/marks import services, marks/attendance services, and PDF/Excel report modules retained from the source project.
- API endpoints for login/logout/current user, health, dashboard KPIs, filters, student search, performance records, risk analytics, marks updates, attendance updates, and audit records.
- Original student roster CSV intentionally excluded from the deployment package for privacy.

## Not yet at full Streamlit feature parity
The original Streamlit app has 6,700+ lines across pages and services. The first Vercel migration establishes the new architecture and ports the highest-value read/write flows, but the following Streamlit screens still need dedicated Next.js forms and API wiring before calling it a complete replacement:
- Admin academic-year, semester, division, exam-scheme and subject configuration.
- Faculty account creation and subject assignments.
- Student roster import preview/duplicate/error review and commit UI.
- Bulk marks and attendance import preview/commit UI and downloadable templates.
- Detailed faculty and student portal dashboards.
- Full PDF/Excel report selection and download workflows.
- Full student profile editing, division/semester assignment and account activation controls.

The source Python services for much of this functionality are retained, but retention of service code does not mean the corresponding browser screens are already migrated.

## Required before production
- Provision an external persistent MySQL 8 database and configure `DATABASE_URL`.
- Apply the schema and seed authorized users securely.
- Set a strong `APP_SECRET_KEY` in Vercel.
- Test every role and workflow with non-production test records.
- Restrict CORS to the actual app domain and verify Vercel routing/cookies in a deployed preview.
