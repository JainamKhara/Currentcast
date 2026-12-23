# Local operation and production boundary

Currentcast is an unauthenticated local research demo by default. The Compose setup binds the web port to loopback and keeps the API on the Compose network. An optional shared bearer token protects local experiments and reviews; it is not a multi-user identity or authorization system.

Before any public deployment, choose an identity provider and hosting environment; implement authenticated users, resource ownership and authorization, server-side rate limits, HTTPS, trusted-proxy configuration and security logging. The Next.js proxy caps request bodies at 16 KiB, but this is not a rate limit or a substitute for backend controls. Model health and dependency checks do not prove data freshness, prediction quality, uptime or incident handling. Do not expose the local API directly to untrusted networks.

The Compose configuration uses a named SQLite volume. Back up the volume using your deployment platform's supported consistent-snapshot process and test a restore before relying on it. Model promotion, drift alerts and rollback are described as proposed procedures in `MODEL_OPERATIONS.md`; they are not implemented or monitored in production.

Docker Compose is intended to provide a reproducible local preview. A successful local build and smoke test are required in the target environment before claiming that it runs there.
