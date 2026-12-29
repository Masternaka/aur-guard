import io
import hashlib, random, struct, zlib
import unittest, tempfile, subprocess, os, contextlib, json
from unittest.mock import patch
from pathlib import Path
import types
g=types.ModuleType('guard')
g.__file__=str(Path('aur-guard').resolve())
exec(compile(Path('aur-guard').read_text(),'aur-guard','exec'),g.__dict__)

class Guard(unittest.TestCase):
    def setUp(self):
        self.oldmask=os.umask(0o077)
        self.addCleanup(os.umask,self.oldmask)
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        g.STATE=root/'state'
        g.LOG=g.STATE/'log'
        repo=root/'demo'
        repo.mkdir()
        self.enterContext(contextlib.chdir(repo))
        self.git('init','-q')
        self.git('remote','add','origin','https://aur.archlinux.org/demo.git')
        Path('.SRCINFO').write_text('pkgbase = demo\npkgname = demo\n')
        self.commit('pkgname=demo\ntouch SHOULD_NEVER_RUN')
        self.ai=self.enterContext(patch.object(g,'analyze',return_value=('faible','ok')))
        self.owner=self.enterContext(patch.object(g,'maintainer',return_value='maintainer'))
        self.exec=self.enterContext(patch.object(os,'execv'))
        self.session=self.enterContext(patch.object(g,'yay_session',return_value=['yay',1]))
        self.ask=self.enterContext(patch.object(g,'confirm',return_value=False))
        self.display=self.enterContext(patch.object(g,'show_summary'))
        self.notification=self.enterContext(patch.object(g,'notify'))
        self.enterContext(patch.object(g,'say'))
    def git(self,*args):
        subprocess.check_call(['git','-c','user.name=Test','-c','user.email=test@example.invalid',*args])
    def commit(self,body):
        Path('PKGBUILD').write_text(body)
        self.git('add','.')
        self.git('commit','-qm','fixture')
    def blocked(self):
        with self.assertRaises(SystemExit):
            g.run(['--nobuild'])
        self.exec.assert_not_called()
        self.assertFalse(Path('SHOULD_NEVER_RUN').exists())
    def test_yay(self):
        self.ask.return_value=True
        for args in [['--verifysource','--skippgpcheck','-f','-Cc'],['--nobuild','-f','-C'],['--packagelist'],['-f','--noconfirm','--noextract','--noprepare','--holdver']]:
            g.run(args)
            self.exec.assert_called_with('/usr/bin/makepkg',['makepkg',*args])
        self.ai.assert_called_once()
        self.ask.assert_called_once_with('faible')
        self.commit('pkgname=demo\npkgver=2')
        g.run(['verifier'])
        self.assertIn('PKGBUILD',self.ai.call_args.args[0]['changements'])
    @staticmethod
    def png(seed=0):
        def chunk(tag, body):
            return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
        rng=random.Random(seed)
        header=struct.pack('>IIBBBBB',160,160,8,6,0,0,0)
        rows=b''.join(b'\0'+rng.randbytes(640) for _ in range(160))
        return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)
                +chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))
    def test_png_summary_and_change(self):
        for seed in (0,1):
            data=self.png(seed)
            self.assertGreater(len(data),80000)
            Path('icon.png').write_bytes(data)
            self.commit('pkgname=demo')
            g.run(['verifier'])
            payload=self.ai.call_args.args[0]
            summary=payload['fichiers']['icon.png']
            self.assertIn(hashlib.sha256(data).hexdigest(),summary)
            self.assertIn('160x160',summary)
            self.assertLess(len(summary),200)
        self.assertEqual(self.ai.call_count,2)
        self.assertIn('icon.png',payload['changements'])
    def test_invalid_assets(self):
        data=self.png()
        for name,body,mode in [('fake.png',b'#!/bin/sh',0o644),
                               ('extra.png',data+b'x',0o644),
                               ('truncated.png',data[:-1],0o644),
                               ('exec.png',data,0o755),
                               ('other.bin',b'binary\0',0o644)]:
            with self.subTest(name=name):
                path=Path(name)
                path.write_bytes(body)
                path.chmod(mode)
                self.commit('pkgname=demo')
                self.blocked()
                path.unlink()
        self.ai.assert_not_called()
    def test_png_budget(self):
        data=self.png()
        for i in range(2*1024*1024//len(data)+1):
            Path(f'{i}.png').write_bytes(data)
        self.commit('pkgname=demo')
        self.blocked()
        self.ai.assert_not_called()
    def test_text_budget(self):
        self.commit('x'*80001)
        self.blocked()
        self.ai.assert_not_called()
    def test_summary_and_cache(self):
        g.run(['verifier'])
        g.run(['verifier'])
        self.assertEqual(self.display.call_count,2)
        self.ask.assert_not_called()
        self.notification.assert_called_once()
        self.assertEqual(self.notification.call_args.args[1],'normal')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            g.run(['dernier'])
        self.assertIn('ANALYSE SEULE',out.getvalue())
        self.assertIn('RISQUE FAIBLE',out.getvalue())
        self.assertIn('ok',out.getvalue())
        self.assertNotIn('Recette identique',out.getvalue())
        self.assertNotIn('\x1b',out.getvalue())
        self.exec.assert_not_called()
    def test_full_report(self):
        self.ai.return_value=('élevé','alerte '*100+'fin\x1b[31m')
        self.blocked()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            g.run(['historique'])
        self.assertIn('BLOQUÉ',out.getvalue())
        self.assertIn('fin',out.getvalue())
        self.assertNotIn('\x1b',out.getvalue())
    def test_cancel_and_retry(self):
        self.blocked()
        self.blocked()
        self.ask.assert_called_once_with('faible')
        self.assertEqual(json.loads(g.LOG.read_text().splitlines()[-1])['decision'],'annulé')
        self.session.return_value=['yay',2]
        self.ask.return_value=True
        g.run(['--noconfirm'])
        self.exec.assert_called_once()
        self.session.return_value=['yay',3]
        self.ask.return_value=False
        self.exec.reset_mock()
        self.blocked()
        self.assertEqual(self.ask.call_count,3)
        self.ai.assert_called_once()
    def test_verify_does_not_authorize(self):
        g.run(['verifier'])
        self.ask.assert_not_called()
        self.blocked()
        self.ask.assert_called_once_with('faible')
    def test_change_at_prompt(self):
        def change(level):
            Path('PKGBUILD').write_text('changed')
            return True
        self.ask.side_effect=change
        self.blocked()
        self.assertFalse((g.STATE/'decisions/demo.json').exists())
    def test_high(self):
        self.ai.return_value=('élevé','alerte')
        self.blocked()
        self.ask.assert_not_called()
    def test_medium(self):
        self.ai.return_value=('modéré','doute')
        self.blocked()
        self.session.return_value=['yay',2]
        self.ask.return_value=True
        g.run(['--nobuild'])
        self.exec.assert_called_once()
    def test_local(self):
        self.commit('cat ~/.ssh/id_rsa')
        self.blocked()
        self.ai.assert_not_called()
    def test_offline(self):
        self.ai.side_effect=TimeoutError('indisponible')
        self.blocked()
    def test_tamper(self):
        Path('PKGBUILD').write_text('changed')
        self.blocked()
        self.ai.assert_not_called()
    def test_change_during_review(self):
        def change(payload):
            Path('PKGBUILD').write_text('changed')
            return 'faible','ok'
        self.ai.side_effect=change
        self.blocked()
    def test_unknown(self):
        self.ai.return_value=('inconnu','erreur')
        self.blocked()
    def test_link(self):
        Path('demo.install').symlink_to('PKGBUILD')
        self.blocked()
    def test_new_owner(self):
        g.run(['verifier'])
        cache=g.STATE/'demo.json'
        cache.write_text(json.dumps(dict(json.loads(cache.read_text()),session=[])))
        self.owner.return_value='other'
        self.blocked()
        self.ask.assert_called_once()

class Prompt(unittest.TestCase):
    def test_answers(self):
        for level,answer,expected in [('faible','o',True),('faible','Oui',True),
                                      ('faible','non',False),('faible','',False),
                                      ('modéré','oui',False),('modéré','AUTORISER',True)]:
            with self.subTest(answer=answer), patch.object(g,'say'), patch('builtins.open',return_value=io.StringIO(answer+'\n')):
                self.assertEqual(g.confirm(level),expected)
    def test_no_terminal(self):
        with patch('builtins.open',side_effect=OSError), self.assertRaises(ValueError):
            g.confirm('faible')
