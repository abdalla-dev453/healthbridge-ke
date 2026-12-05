FROM node:22-alpine AS development
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_URL=/api/v1
ARG VITE_WHATSAPP_URL=
ARG VITE_GA4_ID=
ARG VITE_META_PIXEL_ID=
ENV VITE_API_URL=${VITE_API_URL} \
    VITE_WHATSAPP_URL=${VITE_WHATSAPP_URL} \
    VITE_GA4_ID=${VITE_GA4_ID} \
    VITE_META_PIXEL_ID=${VITE_META_PIXEL_ID}
RUN npm run build

FROM nginx:stable-alpine3.24 AS production
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
