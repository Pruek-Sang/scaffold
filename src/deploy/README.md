# 🚀 Deploy Layer — Infrastructure & DevOps

## Architecture

```
deploy/
├── docker/                  # Multi-stage Dockerfiles (reference; actual files in Docker/)
│   ├── Dockerfile.frontend   # Frontend build (Node → Nginx)
│   └── Dockerfile.backend    # Backend build (Python → Slim Image)
├── kubernetes/              # Production K8s manifests
│   ├── namespace.yaml
│   ├── configmap.yaml
│   ├── secrets.yaml         # (Template only, NEVER commit real secrets)
│   ├── deployment-backend.yaml
│   ├── deployment-frontend.yaml
│   ├── service.yaml
│   └── ingress.yaml
├── configs/                 # Environment-specific configs
│   ├── .env.development
│   ├── .env.staging
│   └── .env.production      # (Template, real values in K8s Secrets)
├── scripts/                 # Automation scripts
│   ├── deploy.sh
│   ├── rollback.sh
│   └── health-check.sh
├── test/                    # 🧪 Integration Tests (Deploy Gate)
│   ├── __init__.py           # Test suite documentation
│   └── test_pipeline.py      # 9 Electrical Calculation Pipeline Tests
└── terraform/               # Infrastructure as Code
    ├── main.tf               # Cloud provider setup
    ├── variables.tf          # Input variables
    ├── outputs.tf            # Output values
    └── terraform.tfvars      # (Template, real values in CI secrets)
```

## Docker Strategy

### Multi-Stage Builds (Industry Best Practice):
```dockerfile
# Stage 1: Build (full SDK, compiles assets)
FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci --production=false
COPY . .
RUN npm run build

# Stage 2: Production (minimal, only runtime)
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
EXPOSE 80
```
**Result:** Final image is <50MB (vs 1GB+ if using full Node image).

### Image Naming Convention:
```
ghcr.io/org/scaffold-{component}:{git-sha}
ghcr.io/org/scaffold-backend:a1b2c3d
ghcr.io/org/scaffold-frontend:a1b2c3d
```

## Kubernetes Deployment

### Resource Limits (Guardrails):
```yaml
resources:
  requests:
    cpu: 100m
    memory: 256Mi
  limits:
    cpu: 500m
    memory: 512Mi
```

### Health Probes:
- **Liveness:** `/health` — Restart if unresponsive
- **Readiness:** `/health` — Stop traffic if not ready
- **Startup:** `/health` — Allow initial warm-up

### Scaling:
```yaml
# Horizontal Pod Autoscaler
minReplicas: 2
maxReplicas: 10
metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
```

## Environment Strategy

| Environment | Purpose | Config Source | Deployment |
|-------------|---------|---------------|------------|
| `development` | Local dev | `.env.development` | docker-compose |
| `staging` | Pre-prod validation | K8s ConfigMap | CI/CD (develop branch) |
| `production` | Live users | K8s Secrets + Vault | CI/CD (main branch) |

## Cloud-Native Checklist
- [x] Stateless containers (no local storage)
- [x] 12-Factor App compliant (config via env vars)
- [x] Graceful shutdown (SIGTERM handling)
- [x] Health checks (liveness + readiness probes)
- [x] Resource limits (CPU + Memory)
- [x] Logs to stdout/stderr (not files)
- [x] Secrets externalized (K8s Secrets / Vault)
- [x] Immutable infrastructure (no manual changes)
- [x] Blue-green / rolling deployments
- [x] Automated rollback capability
