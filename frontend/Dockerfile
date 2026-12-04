# Stage 1: build static assets with Node
FROM node:20-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Same-origin API via Nginx reverse proxy (see nginx.conf)
ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL

# Sidebar Knowledge Base (PDF/TXT) rail — default off (hidden).
ARG VITE_ENABLE_KB_SIDEBAR=false
ENV VITE_ENABLE_KB_SIDEBAR=$VITE_ENABLE_KB_SIDEBAR

RUN npm run build

# Stage 2: serve with Nginx only (no Node in final image)
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=5 \
  CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
