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
        self.ask=self.enterContext(patch.object(g,'confirm',return_value=False))
        for key in ('say','notify'):
            self.enterContext(patch.object(g,key))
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
        for args in [['--verifysource','--skippgpcheck','-f','-Cc'],['--nobuild','-f','-C'],['--packagelist'],['-f','--noconfirm','--noextract','--noprepare','--holdver']]:
            g.run(args)
            self.exec.assert_called_with('/usr/bin/makepkg',['makepkg',*args])
        self.ai.assert_called_once()
        self.commit('pkgname=demo\npkgver=2')
        g.run(['verifier'])
        self.assertIn('PKGBUILD',self.ai.call_args.args[0]['changements'])
    def test_high(self):
        self.ai.return_value=('élevé','alerte')
        self.blocked()
    def test_medium(self):
        self.ai.return_value=('modéré','doute')
        self.blocked()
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
