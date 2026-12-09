# OSP Logistics — VPS review package
Copyright 2026 Online Software Pro. Source snapshot f72923285b1516ff6df19c55f30423f47eed2821.
Complete source of the currently published visual review, including local images.
This is NOT a production backend: credentials and records are browser-local, not secure multi-tenant storage. Use fictional data only. No real payments, AI integrations, server database, or completed 75 requirements. Do not use for real customer information.

## Deploy on Ubuntu/Debian with Docker Engine and Docker Compose
Unzip, enter the folder, copy .env.example to .env, then:
```sh
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8080/health
```
Use a reverse proxy (Nginx/Caddy) for your domain and TLS. See nginx-vps.example.conf.
For temporary review via VPS IP set OSP_BIND=0.0.0.0 in .env, allow port 8080 in your firewall and run docker compose up -d. Use fictional data only. Never expose real credentials/data in this demo.
Login demo: admin / 101010. Other fictional accounts: negocio_demo, cliente_demo, vendedor_demo, tienda_demo (same initial password). Existing browser local storage is not included.
Update: docker compose up -d --build. Stop: docker compose down.
No changes have been made to the live Render service or TARSIS main branch.
