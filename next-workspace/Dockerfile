FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY next-workspace/package.json next-workspace/package-lock.json ./
RUN npm ci
COPY next-workspace/app ./app
COPY next-workspace/components ./components
COPY next-workspace/lib ./lib
COPY next-workspace/next.config.ts next-workspace/tsconfig.json ./
ENV NEXT_TELEMETRY_DISABLED=1
ENV CURRENTCAST_BACKEND=http://api:8000
RUN npm run build

FROM node:22-bookworm-slim AS runtime
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV CURRENTCAST_BACKEND=http://api:8000
COPY --from=build --chown=node:node /app ./
USER node
EXPOSE 3001
CMD ["npm", "run", "start"]
