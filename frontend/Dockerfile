FROM node:22-alpine AS build
WORKDIR /app
COPY . .
RUN --mount=type=secret,id=session_ca if [ -f /run/secrets/session_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/session_ca; fi; npm ci && npm run build && chmod -R a+rX dist
FROM nginx:1.28-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
