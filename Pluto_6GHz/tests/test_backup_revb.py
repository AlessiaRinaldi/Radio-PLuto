"""Regressione v1.1: simulazione basata sul cambio di nome Rev.B, seriale fittizio."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pluto as p

BASE = dict(serial='0123456789ABCDEF',model='Analog Devices PlutoSDR Rev.B (Z7010-AD9363A)',
            firmware='v0.37',active='ad9363a',mode='1r1t',lo='2400000000',
            attr_name=None,attr_val=None,compatible=None)
NEW = dict(BASE,model='Analog Devices PlutoSDR Rev.B (Z7010-AD9364)',active='ad9364',**p.TARGET)

class BackupRevB(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        p.save_backup(self.root, BASE)
        self.path=p.backup_path(self.root,BASE)
        self.original=self.path.read_bytes()

    def test_sola_lettura(self):
        lines=[f'{k}={v}' for k,v in NEW.items()]
        with patch.object(p,'ssh',return_value=lines) as remote, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(p.execute('verifica-backup','fake',self.root),0)
            remote.assert_called_once_with('fake','show_state')
        self.assertEqual(self.original,self.path.read_bytes())

    def test_ripristino_simulato(self):
        with patch.object(p,'ssh',return_value=['saved']) as remote, contextlib.redirect_stdout(io.StringIO()):
            p.change('fake',self.root,NEW,True,lambda q:'RIPRISTINA ABCDEF')
            body=remote.call_args.args[1]
            for k in p.KEYS:
                self.assertIn('modify '+k+' @absent',body)
            self.assertIn('confirm_values @absent @absent @absent',body)
        self.assertEqual(self.original,self.path.read_bytes())

    def test_rev_diversa(self):
        with self.assertRaises(p.Stop):
            p.restore_target(self.root,dict(NEW,model=NEW['model'].replace('Rev.B','Rev.C')))

    def test_soc_diverso(self):
        with self.assertRaises(p.Stop):
            p.restore_target(self.root,dict(NEW,model=NEW['model'].replace('Z7010','Z7020')))

    def test_profilo_incoerente(self):
        with self.assertRaises(p.Stop):
            p.restore_target(self.root,dict(NEW,active='ad9363a'))

    def test_variabile_estranea(self):
        with self.assertRaises(p.Stop):
            p.restore_target(self.root,dict(NEW,compatible='ad9363a'))

    def test_backup_altra_pluto(self):
        other=dict(NEW,serial='9999999999999999')
        p.backup_path(self.root,other).write_bytes(self.original)
        with self.assertRaises(p.Stop):
            p.restore_target(self.root,other)

    def test_modalita_diversa(self):
        with self.assertRaises(p.Stop):
            p.restore_target(self.root,dict(NEW,mode='2r2t'))
