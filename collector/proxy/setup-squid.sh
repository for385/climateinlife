#!/usr/bin/env bash
# 재난문자 API 중계 서버 설치(Oracle Cloud Ubuntu VM에서 한 번 실행).
# GitHub Actions가 이 서버를 거쳐 www.safetydata.go.kr 에만 나가도록 squid를 설치한다.
# 비밀번호는 이 서버에서 새로 만들어 화면에 한 번만 보여준다(저장소에는 비밀이 없다).
#   curl -fsSL https://raw.githubusercontent.com/for385/climateinlife/main/collector/proxy/setup-squid.sh | sudo bash
set -euo pipefail
PORT=3128
USER_NAME=climate

apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq squid apache2-utils iptables-persistent >/dev/null

PASS=$(openssl rand -hex 16)
htpasswd -bc /etc/squid/passwd "$USER_NAME" "$PASS" >/dev/null 2>&1
chown proxy:proxy /etc/squid/passwd && chmod 640 /etc/squid/passwd

cat > /etc/squid/squid.conf <<CONF
http_port $PORT
auth_param basic program /usr/lib/squid/basic_ncsa_auth /etc/squid/passwd
auth_param basic realm climate-proxy
acl authed proxy_auth REQUIRED
acl target dstdomain www.safetydata.go.kr
acl SSL_ports port 443
acl CONNECT method CONNECT
http_access deny !authed
http_access deny CONNECT !SSL_ports
http_access allow target
http_access deny all
cache deny all
forwarded_for delete
access_log daemon:/var/log/squid/access.log squid
CONF

squid -k parse >/dev/null 2>&1
systemctl restart squid
systemctl enable squid >/dev/null 2>&1

# Oracle Ubuntu 이미지는 서버 안 방화벽(iptables)이 기본으로 막혀 있어 포트를 연다.
iptables -C INPUT -p tcp --dport $PORT -j ACCEPT 2>/dev/null || iptables -I INPUT -p tcp --dport $PORT -j ACCEPT
netfilter-persistent save >/dev/null 2>&1 || true

IP=$(curl -fsS https://checkip.amazonaws.com | tr -d '[:space:]')
CODE=$(curl -s -o /dev/null -w '%{http_code}' -x "http://$USER_NAME:$PASS@127.0.0.1:$PORT" https://www.safetydata.go.kr/ || true)
echo
echo "=== 설치 끝 ==="
echo "자체 점검(safetydata.go.kr 접속): HTTP $CODE  (200이면 정상)"
echo "1) safetydata.go.kr 활용 IP에 등록할 주소:  $IP"
echo "2) GitHub Secret SAFETYDATA_PROXY 에 넣을 값(채팅에 붙여 넣지 마세요):"
echo "   http://$USER_NAME:$PASS@$IP:$PORT"
