FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Provide placeholder env vars so Better Auth doesn't throw during next build's
# static-page collection. These are overridden by docker-compose environment: at
# runtime; the placeholder values are never used by a live container.
ARG BETTER_AUTH_SECRET=build-time-placeholder-secret-not-used-at-runtime
ARG BETTER_AUTH_ISSUER=http://localhost:3000
ARG BETTER_AUTH_AUDIENCE=scrum-board-api
ARG DATABASE_URL=postgresql://placeholder:placeholder@placeholder:5432/placeholder
ENV BETTER_AUTH_SECRET=$BETTER_AUTH_SECRET
ENV BETTER_AUTH_ISSUER=$BETTER_AUTH_ISSUER
ENV BETTER_AUTH_AUDIENCE=$BETTER_AUTH_AUDIENCE
ENV DATABASE_URL=$DATABASE_URL
RUN npm run build

FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
