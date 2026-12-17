# =============================================================================
# Dockerfile — Frontend (Vite + React)
# =============================================================================
# Build:  docker build -t rag-frontend -f Dockerfile .
# Run:    docker run -p 3000:3000 rag-frontend
# =============================================================================

# ── Builder ───────────────────────────────────────────────────────────────────
FROM node:22-alpine AS builder

ARG VITE_API_URL
ARG VITE_GOOGLE_CLIENT_ID
ENV VITE_API_URL=$VITE_API_URL
ENV VITE_GOOGLE_CLIENT_ID=$VITE_GOOGLE_CLIENT_ID

WORKDIR /app

# Copy package manifest (lockfile generated automatically inside container)
COPY package.json ./

# Install all deps (including dev) for the build
RUN npm install --no-fund --no-audit --progress=false

# Copy source
COPY . .

# Limit Node heap to prevent OOM on low-memory hosts
ENV NODE_OPTIONS="--max-old-space-size=512"
# CI=true disables spinner/color overhead during build
ENV CI=true

# Build the Vite application
RUN npm run build

# ── Runner ────────────────────────────────────────────────────────────────────
FROM nginx:alpine AS runner

# Copy built static assets
COPY --from=builder /app/dist /usr/share/nginx/html

# SPA routing and the /api/v1 proxy to the backend (plain COPY: works without BuildKit).
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]