-- Rôle en lecture seule utilisé par l'agent : il ne peut que lire les tables.
CREATE ROLE agent_ro LOGIN PASSWORD 'agent_ro';
ALTER ROLE agent_ro SET default_transaction_read_only = on;
ALTER ROLE agent_ro SET statement_timeout = '10s';
GRANT CONNECT ON DATABASE souk TO agent_ro;
GRANT USAGE ON SCHEMA public TO agent_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE souk IN SCHEMA public GRANT SELECT ON TABLES TO agent_ro;
