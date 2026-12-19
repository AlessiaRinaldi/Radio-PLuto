"""Non si connette alla rete e non scrive sulla scheda."""
import io
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import pluto as p

BASE = dict(serial='0123456789ABCDEF',model='Analog Devices PlutoSDR Rev.C (Z7010/AD9363)',
            firmware='v0.39',active='ad9363a',mode='1r1t',lo='2400000000',
            attr_name=None,attr_val=None,compatible='ad9363a')
EXT = dict(BASE,active='ad9364',**p.TARGET)

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.stream=contextlib.redirect_stdout(io.StringIO())
        self.stream.__enter__()
        self.addCleanup(self.stream.__exit__,None,None,None)
        self.mock=patch.object(p,'ssh')
        self.io=self.mock.start()
        self.addCleanup(self.mock.stop)
        self.io.return_value=['saved']
        p.save_backup(self.root, BASE)
    def test_backup_identico(self):
        before=p.backup_path(self.root,BASE).read_bytes()
        p.save_backup(self.root,dict(BASE,lo='1000000000'))
        self.assertEqual(p.backup_path(self.root,BASE).read_bytes(),before)
    def test_backup_diverso(self):
        with self.assertRaises(p.Stop):
            p.save_backup(self.root,dict(BASE,attr_name='compatible'))
    def test_integrita(self):
        path=p.backup_path(self.root,BASE)
        obj=json.loads(path.read_text())
        obj['initial']['compatible']=None
        path.write_text(json.dumps(obj))
        with self.assertRaises(p.Stop):
            p.read_backup(self.root,BASE)
    def test_altra_scheda(self):
        with self.assertRaises(p.Stop):
            p.read_backup(self.root,dict(BASE,serial='99999999999'))
    def test_firmware_diverso(self):
        with self.assertRaises(p.Stop):
            p.read_backup(self.root,dict(BASE,firmware='v0.38'))
    def test_blocco_profili(self):
        for s in (EXT,dict(BASE,mode='2r2t'),dict(BASE,attr_name='x'),dict(BASE,compatible='ad9361')):
            with self.assertRaises(p.Stop):
                p.original(s)
    def test_annulla(self):
        with self.assertRaises(p.Stop):
            p.change('fake',self.root,BASE,False,lambda _:'')
        self.io.assert_not_called()
    def test_scrittura(self):
        p.change('fake',self.root,BASE,False,lambda _:'ESTENDI ABCDEF')
        data=self.io.call_args.args[1]
        self.assertIn('modify compatible ad9364',data)
        self.assertNotIn('reboot',data)
        self.assertEqual(data.count('modify '),3)
    def test_ripristina_parziale(self):
        state=dict(BASE,attr_name='compatible')
        p.change('fake',self.root,state,True,lambda _:'RIPRISTINA ABCDEF')
        self.assertIn('modify attr_name @absent',self.io.call_args.args[1])
    def test_guardia_transizione(self):
        with self.assertRaises(p.Stop):
            p.change('fake',self.root,dict(BASE,attr_name='compatible'),False)
        self.io.assert_not_called()
    def test_test_rx(self):
        self.io.return_value=[f'{i*1000000} {i*1000000}' for i in p.FREQ]+['restored='+EXT['lo']]
        self.assertEqual(len(p.test_rx('fake',EXT)),10)
        self.io.return_value[-1]='restored=1'
        with self.assertRaises(p.Stop):
            p.test_rx('fake',EXT)
    def test_errori_driver(self):
        self.io.return_value=['325000000 ERR','1000000000 1000000999','2400000000 2400001001',
                              '3800000000 3800000000','restored=2400000000']
        self.assertEqual([x[-1] for x in p.test_rx('fake',BASE)],['KO','OK','KO','OK'])
    def test_report(self):
        self.io.return_value=[f'{k}={v}' for k,v in EXT.items()]
        self.assertEqual(p.execute('verifica','fake',self.root),0)
        self.assertTrue(list((self.root/'risultati').glob('*.html')))
    def test_profilo_non_riavviato(self):
        self.io.return_value=[f'{k}={v}' for k,v in dict(EXT,active='ad9363a').items()]
        self.assertEqual(p.execute('verifica','fake',self.root),1)
    def test_script_senza_tx(self):
        self.assertNotIn('TX_LO',p.AGENT)
        self.assertNotIn('out_voltage',p.AGENT)

@unittest.skipUnless(os.name=='posix' and shutil.which('sh'), 'Test shell POSIX, richiede Linux')
class BancoSimulato(unittest.TestCase):
    """Esegue il vero agente con file temporanei e comandi U-Boot fittizi."""
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.env=self.root/'env'
        self.env.write_text('bootcmd=fake\nmode=1r1t\ncompatible=ad9363a\n')
        (self.root/'ini').write_text('hw_model='+BASE['model']+'\nhw_serial='+BASE['serial']+'\nfw_version=v0.39\n')
        d=self.root/'iio:device7'
        (d/'of_node').mkdir(parents=True)
        (d/'name').write_text('ad9361-phy\n')
        self.active=d/'of_node'/'compatible'
        self.active.write_bytes(b'adi,ad9363a\0')
        self.lo=d/'out_altvoltage0_RX_LO_frequency'
        self.lo.write_text('2400000000\n')
        patcher=patch.object(p,'ssh',self.run_sh)
        patcher.start()
        self.addCleanup(patcher.stop)
    def run_sh(self,host,body):
        mock="""fw_printenv() { cat env; }
fw_setenv() {
    [ ! -f "stop-$1" ] || return 1
    grep -v "^$1=" env > temp
    if [ "$#" = 2 ]; then echo "$1=$2" >> temp; fi
    mv temp env
}
"""
        agent=p.AGENT.replace('ini=/etc/libiio.ini','ini=ini').replace('devices=/sys/bus/iio/devices','devices=.')
        result=subprocess.run(['sh','-s'],cwd=self.root,input=mock+agent+'\n'+body+'\n',
                              capture_output=True,text=True,timeout=10)
        if result.returncode:
            raise p.Stop(result.stderr)
        return [s[4:] for s in result.stdout.splitlines() if s.startswith('P6: ')]
    def test_ciclo_completo(self):
        with contextlib.redirect_stdout(io.StringIO()):
            s=p.read_state('fake')
            self.assertEqual(s,BASE)
            p.save_backup(self.root,s)
            p.change('fake',self.root,s,False,lambda _:'ESTENDI ABCDEF')
            self.active.write_bytes(b'ad9364\0') # simula il riavvio
            self.assertEqual(p.read_state('fake'),EXT)
            self.assertEqual(p.execute('test-rx','fake',self.root),0)
            self.assertEqual(self.lo.read_text().strip(),BASE['lo'])
            self.assertEqual(len(next((self.root/'risultati').glob('*.csv')).read_text().splitlines()),11)
            p.change('fake',self.root,EXT,True,lambda _:'RIPRISTINA ABCDEF')
            self.active.write_bytes(b'adi,ad9363a\0')
            self.assertEqual(p.read_state('fake'),BASE)
    def test_errore_scrittura(self):
        with contextlib.redirect_stdout(io.StringIO()):
            p.save_backup(self.root,BASE)
            (self.root/'stop-attr_val').touch()
            with self.assertRaisesRegex(p.Stop,'errore scrivendo'):
                p.change('fake',self.root,BASE,False,lambda _:'ESTENDI ABCDEF')
            self.assertEqual(p.read_state('fake'),dict(BASE,attr_name='compatible'))
    def test_ambiente_incompleto(self):
        self.env.write_text('broken=1\n')
        with self.assertRaises(p.Stop):
            p.read_state('fake')
    def test_crc(self):
        self.env.write_text('Warning: Bad CRC\n')
        with self.assertRaises(p.Stop):
            p.read_state('fake')
    def test_cambio_seriale(self):
        with self.assertRaises(p.Stop):
            self.run_sh('fake',p.guard(dict(BASE,serial='12345678'))+'modify compatible ad9364')
        self.assertNotIn('ad9364',self.env.read_text())

class Trasporto(unittest.TestCase):
    def test_ssh_simulato(self):
        with patch.object(p.shutil,'which',return_value='ssh'), patch.object(p.subprocess,'run') as sub:
            sub.return_value=subprocess.CompletedProcess([],0,b"banner\r\nP6: model=PlutoSDR\r\n")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(p.ssh('192.168.2.1','show_state'),['model=PlutoSDR'])
            self.assertTrue(sub.call_args.kwargs['input'].endswith(b'show_state\n'))
            self.assertNotIn(b'\r',sub.call_args.kwargs['input'])
            self.assertIn('StrictHostKeyChecking=ask',sub.call_args.args[0])
            self.assertEqual(sub.call_args.args[0][-3:],['root@192.168.2.1','sh','-s'])
    def test_ssh_fallito(self):
        with patch.object(p.shutil,'which',return_value='ssh'), patch.object(p.subprocess,'run') as sub:
            sub.return_value=subprocess.CompletedProcess([],255,b'P6: saved\n')
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(p.Stop):
                p.ssh('192.168.2.1','show_state')

if __name__=='__main__':
    unittest.main()

