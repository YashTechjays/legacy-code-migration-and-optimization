"""Delivery (CLAUDE.md layer 10): strangler-fig, route by route, small reversible pull
requests with evidence; data scripts dry-run on a sandbox copy only.

- routes:    route table (verified endpoints -> new app, everything else -> legacy) and
             its renderings: nginx (PHP -> FastAPI) and YARP (.NET).
- strangler: the generated nginx config run for real (Docker, offline) in front of the
             legacy app and the new app; every recording replayed through it.
- bundles:   one PR bundle per unit / endpoint: patch, PR description with the evidence,
             rollback; patches are checked to apply and to revert cleanly.
- data:      a SQL script run on a synthetic sandbox copy; row counts and checksums
             before / after. Production runs stay with a person.
"""
