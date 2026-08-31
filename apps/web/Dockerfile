FROM node:20-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --prefer-offline 2>/dev/null || npm install

FROM node:20-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
# next.config.js's rewrites() is resolved once at build time under `output: "standalone"`
# and baked into .next/required-server-files.json — setting API_INTERNAL_URL only at
# container runtime (e.g. via docker-compose `environment:`) has no effect. It must be
# present here, at build time, for the server-to-server Docker rewrite to work.
ARG API_INTERNAL_URL=http://api:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
# public/ may be empty; the trailing slash+wildcard avoids a build error if it has no files
COPY --from=builder /app/public/ ./public/

USER nextjs
EXPOSE 3000
ENV PORT=3000
CMD ["node", "server.js"]
