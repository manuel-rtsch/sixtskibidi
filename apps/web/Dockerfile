# Frontend image. Build context is the repository root (the npm workspace and its lock file live there):
#   docker build -f apps/web/Dockerfile .
# The first build downloads the packages; later builds reuse the cached layers until package files change.
FROM node:20-slim

WORKDIR /repo

# Dependencies first (cached until the package files change)
COPY package.json package-lock.json ./
COPY apps/web/package.json apps/web/
RUN npm ci

# The app. The address of the backend is baked in at build time (the browser calls it directly).
COPY apps/web apps/web
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build --workspace @sixt/web

ENV WEB_PORT=5173
EXPOSE 5173
CMD ["sh", "-c", "npm run preview --workspace @sixt/web -- --host 0.0.0.0 --port ${WEB_PORT} --strictPort"]
