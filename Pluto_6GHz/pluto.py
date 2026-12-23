"""ADALM-Pluto 1R1T | Estensione AD9364, controllo e ritorno al profilo iniziale.
Python >= 3.10, OpenSSH. Nessuna libreria esterna. Non genera dati TX.
"""
import argparse
import csv
import datetime as dt
import hashlib
import html
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
STANDARD = ('ad9363', 'ad9363a')
TARGET = dict(attr_name='compatible', attr_val='ad9364', compatible='ad9364')
KEYS = tuple(TARGET)
FREQ = (70, 100, 325, 1000, 2400, 3800, 4500, 5000, 5800, 6000)
ACTIONS = ('stato', 'backup', 'estendi', 'verifica', 'test-rx', 'ripristina', 'confronta', 'verifica-backup')
AGENT = (ROOT / 'scheda.sh').read_text(encoding='ascii')
class Stop(Exception):
    pass

def check(ok, message):
    if not ok:
        raise Stop(message)

def ssh(host, body):
    exe = shutil.which('ssh')
    check(exe, 'Installa il client OpenSSH e riapri il terminale.')
    print('Connessione a root@' + host + ' (autenticazione tramite OpenSSH)...', flush=True)
    # Script ASCII con terminatori LF. La password resta nel terminale di OpenSSH.
    args = [exe, '-T', '-o', 'ConnectTimeout=10', '-o', 'StrictHostKeyChecking=ask',
            '-o', 'ClearAllForwardings=yes', 'root@' + host, 'sh', '-s']
    result = subprocess.run(args, input=(AGENT+'\n'+body+'\n').encode('ascii'),
                            stdout=subprocess.PIPE, timeout=180, check=False)
    out = result.stdout.decode('utf-8', 'replace').splitlines()
    if result.returncode:
        raise Stop(f'SSH o script remoto interrotto ({result.returncode}). '
                   'Se era in corso una scrittura, rileggi lo stato prima di riavviare.')
    return [s[4:] for s in out if s.startswith('P6: ')]

def read_state(host):
    data = {}
    for line in ssh(host,'show_state'):
        name, sep, value = line.partition('=')
        check(sep and name not in data, 'Risposta incompleta o duplicata.')
        data[name] = value
    required = {'serial','model','firmware','active','mode','lo', *KEYS}
    check(set(data) == required, 'Identificazione incompleta. Controlla il firmware.')
    check('plutosdr' in data['model'].lower(), 'Il modello non risulta PlutoSDR.')
    check(re.fullmatch('[a-zA-Z0-9_-]{6,80}', data['serial']), 'Seriale USB non valido.')
    check(data['firmware'] and data['lo'].isdigit(), 'Firmware o RX LO assente.')
    for key in (*KEYS,'mode'):
        if data[key] == '@absent':
            data[key] = None
    return data

def env(s):
    return {k:s[k] for k in KEYS}

def validate(s):
    check(s['mode'] in (None, '1r1t'), 'Modalita diversa da 1R1T. Nessuna modifica.')
    check(s['active'] in (*STANDARD,'ad9364'), 'Profilo attivo non gestito.')
    check(s['attr_name'] in (None, 'compatible'), 'attr_name personalizzato. Stop.')
    for k in ('attr_val','compatible'):
        check(s[k] in (None,*STANDARD,'ad9364'), f'{k} non previsto. Stop.')

def original(s):
    validate(s)
    check(s['active'] in STANDARD and 'ad9364' not in env(s).values(),
          'Profilo gia esteso o transizione pendente. Conserva il backup esistente.')

def snapshot(s):
    return {k:v for k,v in s.items() if k != 'lo'}

def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()

def backup_path(root, s):
    return root / 'backup' / ('pluto_' + s['serial'] + '.json')

def read_backup(root, s):
    path = backup_path(root,s)
    check(path.is_file(),'Backup iniziale mancante per questa scheda. Esegui backup dal profilo originale.')
    obj = json.loads(path.read_text(encoding='utf-8'))
    check(isinstance(obj,dict) and obj.get('schema') == 1, 'Formato backup sconosciuto.')
    b = obj.get('initial')
    check(isinstance(b,dict) and set(b)==set(snapshot(s)) and digest(b)==obj.get('sha256'),
          'Backup non integro. Recupera la copia originale.')
    original(b)
    for k in ('serial','firmware','mode'):
        check(b[k]==s[k],f'Backup incompatibile ({k}). Nessuna modifica.')
    # Rev.B v0.37: hw_model cambia suffisso insieme al profilo software.
    # Accettiamo solo la coppia osservata. Revisione e SoC restano identici.
    observed_transition = (
        b['model'] == 'Analog Devices PlutoSDR Rev.B (Z7010-AD9363A)'
        and b['active'] == 'ad9363a'
        and s['model'] == 'Analog Devices PlutoSDR Rev.B (Z7010-AD9364)'
        and s['active'] == 'ad9364'
    )
    check(b['model']==s['model'] or observed_transition,
          'Backup incompatibile (model). Nessuna modifica.')
    return b

def restore_target(root,s):
    validate(s)
    b=read_backup(root,s)
    for k in KEYS:
        check(s[k] in (b[k],TARGET[k]),'Variabili modificate da altri. Stop.')
    return env(b)

def save_backup(root,s):
    original(s)
    path=backup_path(root,s)
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        check(read_backup(root,s)==snapshot(s),'Backup diverso. Non verra sovrascritto.')
        return 'Backup gia presente e identico: '+str(path)
    b=snapshot(s)
    with path.open('x',encoding='utf-8') as f:
        json.dump({'schema':1,'created':dt.datetime.now().astimezone().isoformat(),
                   'initial':b,'sha256':digest(b)},f,indent=2)
        f.flush()
        os.fsync(f.fileno())
    check(read_backup(root,s)==b,'Controllo del backup fallito.')
    return 'Backup verificato: '+str(path)

def guard(s):
    # Nessun dato libero nella shell. Scrittura subordinata a nuova identificazione.
    validate(s)
    values = [s[k] if s[k] is not None else '@absent' for k in ('serial','active','mode',*KEYS)]
    check(all(re.fullmatch('[a-zA-Z0-9_@-]+',v) for v in values),'Valori non ammessi.')
    return 'expect_state '+' '.join(values)+'\n'

def change(host, root, s, restore, ask=input):
    validate(s)
    if restore:
        target=restore_target(root,s)
        keyword='RIPRISTINA'
    else:
        b=read_backup(root,s)
        target=TARGET
        keyword='ESTENDI'
    if env(s)==target:
        return 'Valori gia presenti. Nessuna scrittura. Controlla il profilo attivo.'
    if not restore:
        check(snapshot(s)==b,'Stato cambiato dal backup. Verifica prima di estendere.')
    print('Seriale:',s['serial'])
    command=guard(s)
    for k,v in target.items():
        if s[k]!=v:
            print(f'  {k}: {s[k]} -> {v}')
            command += 'modify '+k+' '+(v or '@absent')+'\n'
    command += 'confirm_values '+' '.join(target[k] or '@absent' for k in KEYS)
    token=keyword+' '+s['serial'][-6:]
    check(ask('Per scrivere in flash digita '+token+' oppure Invio per annullare: ').strip()==token,
          'Annullato prima della scrittura.')
    check(ssh(host,command)==['saved'],'Esito incerto. Controlla lo stato prima di riavviare.')
    return ('SCRITTURA RILETTA. Riavvia con ssh root@'+host+' reboot e, dopo il ritorno USB, esegui '
            +('confronta' if restore else 'verifica')+'.')

def test_rx(host,s):
    validate(s)
    seq=[m*1000000 for m in FREQ if s['active']=='ad9364' or 325<=m<=3800]
    lines=ssh(host,guard(s)+'test_lo '+' '.join(map(str,seq)))
    check(len(lines)==len(seq)+1 and lines[-1]=='restored='+s['lo'],
          'Ripristino RX LO non confermato o frequenza cambiata. Rileggi lo stato.')
    rows=[]
    for f,line in zip(seq,lines):
        fields=line.split()
        check(len(fields)==2 and fields[0]==str(f) and (fields[1].isdigit() or fields[1]=='ERR'),
              'Risposta RX LO non valida.')
        ok=fields[1].isdigit() and abs(int(fields[1])-f)<=1000
        rows.append((f,fields[1],'OK' if ok else 'KO'))
    return rows

def report(folder, name, s, message, rows, status):
    folder.mkdir(parents=True,exist_ok=True)
    now=dt.datetime.now().astimezone()
    file=folder/(now.strftime('%Y%m%d_%H%M%S_%f_')+name)
    if rows:
        with file.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f,delimiter=';')
            w.writerow(('richiesta_Hz','riletta_Hz','esito_software'))
            w.writerows(rows)
    def table(headers,items):
        return ('<table><tr>'+''.join('<th>'+html.escape(x)+'</th>' for x in headers)+'</tr>'+
                ''.join('<tr>'+''.join('<td>'+html.escape(str(i) if i is not None else 'assente')+
                '</td>' for i in row)+'</tr>' for row in items)+'</table>')
    doc='''<!doctype html><html lang="it"><meta charset="utf-8"><title>Pluto | Report locale</title>
<style>body{max-width:760px;margin:6% auto;font:16px/1.5 system-ui;color:#153245;padding:1em}
th,td{text-align:left;padding:.45em;border-bottom:1px solid #cadde3}th{background:#e5f4f1}
table{width:100%;margin-bottom:2em}h1{color:#116e70}p{overflow-wrap:anywhere}</style>'''
    doc+=f'<p>ADALM-PLUTO &nbsp; / &nbsp; {now.isoformat(timespec="seconds")}</p>'
    doc+='<h1>'+html.escape(name+' | '+status)+'</h1><p>'+html.escape(message)+'</p>'
    if s:
        doc+=table(('Prima del comando','Valore'),s.items())
    if rows:
        doc+=table(('Richiesta (Hz)','Rilettura (Hz)','Esito'),rows)
    doc+='<p>Solo configurazione software. Nessuna misura RF. Test RX con tolleranza di 1 kHz.</p></html>'
    file.with_suffix('.html').write_text(doc,encoding='utf-8')
    print('Report:',file.with_suffix('.html'))

def execute(name,host,root=ROOT):
    s={}
    rows=[]
    status='INTERROTTO'
    message='Operazione incompleta. Rileggi lo stato.'
    (root/'risultati').mkdir(exist_ok=True,parents=True)
    try:
        s=read_state(host)
        for k,v in s.items():
            print(f'{k:12} {v if v is not None else "(assente)"}')
        if name=='stato':
            message='Lettura completata.'
        elif name=='backup':
            message=save_backup(root,s)
        elif name in ('estendi','ripristina'):
            message=change(host,root,s,name=='ripristina')
        elif name=='verifica':
            validate(s)
            check(s['active']=='ad9364' and env(s)==TARGET,
                  'Profilo esteso del progetto non confermato. Controlla riavvio e variabili.')
            message='AD9364 attivo e tre variabili coerenti. Ora esegui test-rx.'
        elif name=='verifica-backup':
            # Usa le stesse condizioni del ripristino senza generare comandi di scrittura.
            target=restore_target(root,s)
            for k,v in target.items():
                print('Backup',k,'=',v if v is not None else '(assente)')
            message='Backup compatibile. Nessuna scrittura sulla Pluto.'
        elif name=='confronta':
            check(snapshot(s)==read_backup(root,s),'Profilo diverso dal backup iniziale.')
            message='Profilo e variabili coincidono con il backup.'
        elif name=='test-rx':
            rows=test_rx(host,s)
            for row in rows:
                print(*row)
            failed=sum(row[2]=='KO' for row in rows)
            check(not failed,f'{failed} punti RX fuori tolleranza o rifiutati. RX LO ripristinato.')
            message=f'{len(rows)} frequenze RX rilette. RX LO ripristinato.'
        status='OK'
    except (Stop,OSError,ValueError,TypeError,subprocess.TimeoutExpired,KeyboardInterrupt) as exc:
        message=str(exc) or 'Interruzione. Controlla lo stato prima di procedere.'
    print(status, message)
    report(root/'risultati',name,s,message,rows,status)
    return 0 if status=='OK' else 1

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('azione',choices=ACTIONS,nargs='?',default='stato')
    parser.add_argument('--ip',default='192.168.2.1',help='IPv4 privato della tua Pluto USB')
    args=parser.parse_args()
    try:
        addr=ipaddress.IPv4Address(args.ip)
        if not any(addr in ipaddress.IPv4Network(x) for x in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
            raise ValueError()
    except ValueError:
        parser.error('Usa un IPv4 privato della tua scheda.')
    try:
        return execute(args.azione,str(addr))
    except OSError as exc:
        print('Errore di accesso ai file. Controlla la cartella e lo stato della scheda.',exc)
        return 2

if __name__=='__main__':
    sys.exit(main())
