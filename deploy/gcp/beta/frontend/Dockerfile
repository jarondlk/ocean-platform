# Official Node image (index digest for all platforms); build context is source-only.
FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e AS build
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /opt/ocean/frontend-v1
COPY frontend-v1/package.json frontend-v1/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
WORKDIR /opt/ocean/frontend-v1/hosting
COPY frontend-v1/hosting/package.json frontend-v1/hosting/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
WORKDIR /opt/ocean
COPY frontend-v1/ frontend-v1/
WORKDIR /opt/ocean/frontend-v1/hosting
RUN npm run build

FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=8080
WORKDIR /opt/ocean
COPY --from=build --chown=node:node /opt/ocean/frontend-v1/hosting/.next/standalone/ ./
COPY --chown=node:node source-manifest.json ./source-manifest.json
COPY --chown=0:0 --chmod=0444 forwarded-adapter.cjs /opt/ocean/serving-frontend-adapter.cjs
COPY --chown=0:0 --chmod=0444 wait-api.cjs /opt/ocean/beta-wait-api.cjs
USER node
EXPOSE 8080
CMD ["node", "--require", "/opt/ocean/serving-frontend-adapter.cjs", "/opt/ocean/beta-wait-api.cjs"]
