# Local settings

Set environment variables before starting any service. Keep local values outside version control. Replace previously published values and invalidate old tokens before deployment.

* Spring Boot reads settings listed in `backend/springboot/.env.example`. Copy it to the ignored sibling `.env` for local development. Supply fresh database, mail, provider and management credentials.
* Tiny Karuna needs `POSTGRES_URL`, `POSTGRES_USERNAME`, `POSTGRES_PASSWORD`, `MONGODB_URI` and `KARUNA_JWT_SECRET` in the process environment before import.
* FastAPI requires `DATABASE_URL` and `JWT_SECRET`. Generate a separate random signing secret for each trust domain with at least 32 characters. The optional server key is `TOMTOM_API_KEY`.
* The citizen app skips direct map requests unless you set `VITE_TOMTOM_PUBLIC_KEY` at build time. This value is visible to visitors. Use a separate restricted browser key with origin and usage limits. Never paste a server credential here.
