# Nginx reverse proxy

Nginx runs as a fourth Compose service; Windows needs Docker Desktop, not a
native Nginx installation. Only Nginx publishes a host port (`80`). All four
containers share the Compose `app` network, where service names resolve to
container addresses. `nginx.conf` routes by the longest matching path prefix:

| Public path | Upstream | Prefix behavior |
| --- | --- | --- |
| `/chat/` | `frontend:8501` | Preserved; Streamlit uses `server.baseUrlPath=chat` |
| `/monitor/` | `monitoring:8502` | Preserved; Streamlit uses `server.baseUrlPath=monitor` |
| `/api/` | `backend:8000` | Stripped by trailing `/` in `proxy_pass`; Uvicorn uses `--root-path /api` |

`proxy_http_version 1.1`, `Upgrade`, and `Connection` carry Streamlit's
WebSocket handshake. The long read timeout keeps live sessions and slow AI
answers open. `proxy_buffering off` allows streaming progress to reach the
browser promptly. `Host` and forwarded headers preserve the original client
address and scheme. The `X-Content-Type-Options`, `Referrer-Policy`, and
`X-Frame-Options` headers apply to the public responses. Add HSTS only after
HTTPS is active on the public endpoint.

## Run on Windows

From the repository root, create `.env` from `.env.example` if needed. Set
private API keys and initialize the databases as described in the main README.
Create a monitoring password file before starting Compose. The following
PowerShell example prompts for a password without writing it to shell history:

```powershell
$secure = Read-Host 'Monitoring password' -AsSecureString
$plain = [System.Net.NetworkCredential]::new('', $secure).Password
@'
import bcrypt, os, pathlib
password = os.environ['MONITOR_PASSWORD']
hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
pathlib.Path('nginx/monitor.htpasswd').write_text('monitor:' + hashed + '\n')
'@ | Set-Content -Path nginx/create_password.py
$env:MONITOR_PASSWORD = $plain
.\.venv\Scripts\python.exe nginx/create_password.py
Remove-Item -LiteralPath nginx/create_password.py
Remove-Item Env:MONITOR_PASSWORD
$plain = $null
docker compose build
docker compose up -d
docker compose exec nginx nginx -t
docker compose ps
```

The password file is ignored by Git. Use a valid virtual environment with
`bcrypt` installed, or create the file with any standard `htpasswd` tool.
Open `http://localhost/chat/`, `http://localhost/monitor/` (user `monitor`),
and `http://localhost/api/docs`.

```powershell
curl.exe -I http://localhost/chat/
curl.exe -I http://localhost/monitor/
curl.exe -I http://localhost/api/docs
curl.exe -I http://localhost/api/openapi.json
docker compose logs --tail 100 nginx frontend monitoring backend
```

The unauthenticated monitoring request should return 401. For an authenticated
check, use `curl.exe -u monitor:<password> -I http://localhost/monitor/`.
`docker compose down` stops the stack without removing host-mounted databases.

## Troubleshooting

- **502 Bad Gateway:** Check `docker compose ps`, `docker compose logs nginx`,
  and upstream logs. Check health checks and DNS with
  `docker compose exec nginx wget -qO- http://frontend:8501/chat/_stcore/health`.
- **404 or blank page:** Check the exact trailing slash and prefix. Nginx keeps
  `/chat/` and `/monitor/` but strips `/api/`. Streamlit's base paths and
  Uvicorn's root path must match those choices. Inspect the browser Network tab
  for a failed `/chat/static/...` or `/monitor/static/...` request.
- **WebSocket failure:** Check for a 101 status on
  `/chat/_stcore/stream` or `/monitor/_stcore/stream`. Keep HTTP/1.1, `Upgrade`,
  `Connection`, and the long read timeout in the proxy locations. If an Azure
  gateway sits in front, enable its WebSocket support too.
- **Docker networking:** The upstream names are Compose service names; do not
  use `localhost` inside Nginx. Check the shared network with
  `docker network inspect knowledgehub_app`.

## Azure deployment

On an Azure VM, install Docker Engine and the Compose plugin, copy the project
and persistent `data/` and `storage/` directories, then use the same Compose
commands. Set the domain's A record to the VM public IP. Restrict the VM's
network security group to 80 and 443. For HTTPS, terminate TLS at Azure
Application Gateway or configure a certificate and renewal process in Nginx;
redirect HTTP to HTTPS and then enable HSTS. Keep the API keys in protected
environment settings or Azure Key Vault rather than committed files.

Azure Container Apps does not deploy this Compose file directly. Publish the
four images to Azure Container Registry and define one Container App with
Nginx as the ingress container on port 80 and the other three as sidecars, or
deploy separate internal apps behind one public gateway. Enable external
ingress only on the Nginx listener, map the domain to the Container App, and
use an Azure managed certificate or a supplied certificate for TLS. Container
Apps can scale replicas; this project's SQLite databases, Chroma index, and
local logs require a shared persistent store or replacement services before
multi-replica deployment. Keep this deployment at one replica until that is
addressed. For monitoring, use Azure identity or network access restrictions
in addition to Basic Auth on internet-facing deployments.
