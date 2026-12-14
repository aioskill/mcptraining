#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p .state
cd .state
if [[ ! -f ca.pem || ! -f ca.key || ! -f server.pem || ! -f server.key ]]; then
    openssl req -x509 -newkey rsa:2048 -nodes -days 14 -sha256 \
        -subj '/CN=MCP Workshop CA' -addext 'basicConstraints=critical,CA:TRUE' \
        -addext 'keyUsage=critical,keyCertSign,cRLSign' -keyout ca.key -out ca.pem
    openssl req -new -newkey rsa:2048 -nodes -subj '/CN=localhost' \
        -keyout server.key -out server.csr
    cat > extensions.cnf <<'CONFIG'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost
CONFIG
    openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial \
        -out server.pem -days 7 -sha256 -extfile extensions.cnf
fi
# Keycloak reads only the synthetic realm fixture. Private TLS keys stay mode 0600.
cd ..
cat > .state/nginx.conf <<'CONFIG'
pid nginx.pid;
error_log nginx-error.log warn;
events {}
http {
    access_log off;
    client_max_body_size 64k;
    client_body_temp_path body-temp;
    proxy_temp_path proxy-temp;
    fastcgi_temp_path fastcgi-temp;
    uwsgi_temp_path uwsgi-temp;
    scgi_temp_path scgi-temp;
    ssl_certificate server.pem;
    ssl_certificate_key server.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    server {
        listen 127.0.0.1:8443 ssl;
        server_name localhost;
        location / {
            proxy_pass http://127.0.0.1:18081;
            proxy_http_version 1.1;
            proxy_set_header Host $http_host;
            proxy_buffering off;
        }
    }
    server {
        listen 127.0.0.1:8444 ssl;
        server_name localhost;
        location / {
            proxy_pass http://127.0.0.1:18080;
            proxy_set_header Host $http_host;
            proxy_set_header X-Forwarded-Proto https;
            proxy_set_header X-Forwarded-Host $http_host;
            proxy_set_header X-Forwarded-Port 8444;
            proxy_set_header X-Forwarded-For $remote_addr;
        }
    }
}
CONFIG
nginx -p "$PWD/.state/" -c "$PWD/.state/nginx.conf" -t
nginx -p "$PWD/.state/" -c "$PWD/.state/nginx.conf"
