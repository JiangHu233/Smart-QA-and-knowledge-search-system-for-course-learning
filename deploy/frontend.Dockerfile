# 前端镜像：第一阶段构建静态文件，第二阶段用 Nginx 提供页面并反向代理 /api/ 到后端。
FROM node:20-alpine AS build

WORKDIR /app
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
# 【ADAPT】构建脚本名以 frontend/package.json 为准（默认 build）
RUN npm run build

FROM nginx:1.27-alpine

COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
