# Stage 1: Node environment for dev & build
FROM node:22-alpine AS base
WORKDIR /app
COPY frontend/package*.json ./
RUN npm install

FROM base AS dev
COPY frontend/ ./
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]

FROM base AS builder
COPY frontend/ ./
RUN npm run build

# Stage 2: Production Nginx serving built SPA + reverse proxying /api and /ws
FROM nginx:1.27-alpine AS prod
COPY infrastructure/docker/nginx.conf /etc/nginx/nginx.conf
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
