# Deployment Guide

## Quick Start

`ash
# Install Python dependencies
py -3.11 -m pip install -r requirements.txt

# Build frontend
cd web && npm install && npm run build && cd ..

# Start server
py -3.11 -m smartlit serve
`

The server starts at http://127.0.0.1:2659/ by default.

## Development Setup

### Frontend Development (Vite Dev Server)

When developing the frontend with hot-reload, you need to configure Vite to proxy API requests to the Python backend.

1. **Start the backend** on port 2659:
   `ash
   py -3.11 -m smartlit serve --port 2659
   `

2. **Configure Vite proxy** in web/vite.config.ts:
   `	ypescript
   import { defineConfig } from 'vite'
   import react from '@vitejs/plugin-react'

   export default defineConfig({
     plugins: [react()],
     server: {
       port: 5173,
       proxy: {
         // Proxy API requests to the Python backend
         '/api': {
           target: 'http://127.0.0.1:2659',
           changeOrigin: true,
         },
         // Proxy WebSocket for real-time progress
         '/ws': {
           target: 'ws://127.0.0.1:2659',
           ws: true,
         },
       },
     },
   })
   `

3. **Start the frontend dev server**:
   `ash
   cd web && npm run dev
   `

4. **Open** http://localhost:5173 — API calls will be proxied to the backend.

### WebSocket Connection

The frontend connects to /ws/progress for real-time pipeline monitoring. In development mode, the Vite proxy handles WebSocket upgrade automatically. In production, FastAPI serves WebSocket directly.

If you experience WebSocket connection issues behind a reverse proxy (nginx, Apache), add these headers:

`
ginx
# nginx example
location /ws/ {
    proxy_pass http://127.0.0.1:2659;
    proxy_http_version 1.1;
    proxy_set_header Upgrade ;
    proxy_set_header Connection "upgrade";
    proxy_set_header Host System.Management.Automation.Internal.Host.InternalHost;
    proxy_read_timeout 86400;
}
`

## Production Deployment

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| OPENAI_API_KEY | OpenAI API key for AI extraction | (required) |
| MINERU_API_TOKEN | MinerU cloud API token | (optional) |
| NOTION_API_TOKEN | Notion integration token | (optional) |
| FEISHU_APP_ID | Feishu app ID | (optional) |
| FEISHU_APP_SECRET | Feishu app secret | (optional) |

### CORS Configuration

Edit config.default.yaml:

`yaml
api:
  allow_origins: ["https://your-domain.com"]
  auth_token: "your-secret-token"
`

### Reverse Proxy (nginx)

`
ginx
server {
    listen 443 ssl;
    server_name smartlit.your-domain.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://127.0.0.1:2659;
        proxy_set_header Host System.Management.Automation.Internal.Host.InternalHost;
        proxy_set_header X-Real-IP ;
        proxy_set_header X-Forwarded-For ;
        proxy_set_header X-Forwarded-Proto ;
    }

    location /ws/ {
        proxy_pass http://127.0.0.1:2659;
        proxy_http_version 1.1;
        proxy_set_header Upgrade ;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 86400;
    }
}
`

## Authentication

SmartLit supports optional Bearer Token authentication:

`yaml
api:
  auth_token: "your-secret-token"  # Set to enable auth
  token_ttl_minutes: 60
`

When enabled, all write operations (POST/PUT/DELETE) require the Authorization: Bearer <token> header. Read operations (GET) are public by default.

**Security note:** Auth tokens are stored in-memory on the client side (never persisted to localStorage). For production, consider using HttpOnly cookies with CSRF protection.
