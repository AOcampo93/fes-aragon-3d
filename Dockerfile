# Production image: nginx serving only the files the web viewer needs.
FROM nginx:1.27-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html app.js /usr/share/nginx/html/
COPY data/viewer.json data/trees.json /usr/share/nginx/html/data/
COPY models/city.json models/assets.json /usr/share/nginx/html/models/
COPY textures/satellite.jpg textures/satellite_small.jpg textures/splat_a.png textures/splat_b.png \
     textures/ground_detail.png \
     textures/ground_asphalt_diff.jpg textures/ground_paving_diff.jpg textures/ground_grass_diff.jpg \
     textures/ground_concrete_diff.jpg textures/ground_dirt_diff.jpg \
     /usr/share/nginx/html/textures/
COPY docs/preview.jpg /usr/share/nginx/html/docs/preview.jpg
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -q --spider http://127.0.0.1/ || exit 1
