FROM node:24-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine
# Açılışta yalnızca MAX_BODY_MB yerine konur; nginx'in kendi değişkenleri olduğu gibi kalır.
ENV NGINX_ENVSUBST_FILTER=^MAX_BODY_MB$
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --chmod=755 body-limit.envsh /docker-entrypoint.d/16-body-limit.envsh
COPY --from=build /src/dist /usr/share/nginx/html
