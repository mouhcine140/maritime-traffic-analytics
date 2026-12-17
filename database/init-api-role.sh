
#!/bin/sh

(
    set -eu

    psql -X -v ON_ERROR_STOP=1 \
        --username "$POSTGRES_USER" \
        --dbname "$POSTGRES_DB" <<'SQL'

\getenv api_password POSTGRES_API_PASSWORD

SELECT 'CREATE ROLE maritime_api LOGIN'
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles
    WHERE rolname = 'maritime_api'
)
\gexec

ALTER ROLE maritime_api PASSWORD :'api_password';

GRANT USAGE ON SCHEMA public TO maritime_api;

GRANT SELECT ON
    ais_positions,
    vessel_statistics,
    data_quality
TO maritime_api;

SQL
)
