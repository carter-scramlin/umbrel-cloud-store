"""Check the Umbrel exports lifecycle before app-specific env is populated."""
import os
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).parents[1]


def test_worker_secret_is_stable_before_app_password_exists():
    # Umbrel loads exports before APP_PASSWORD. A deterministic seed stub models
    # its derivation contract without reading any installation's real seed.
    shell='''set -eu
    derive_entropy() { printf '%s' "${TEST_DERIVATION_SEED}:$1" | sha256sum | cut -d ' ' -f1; }
    source "$1"
    printf '%s' "$APP_AD5X_WORKER_SECRET"
    '''
    def source(seed,password=None):
        env=os.environ.copy();env.pop('APP_PASSWORD',None)
        env['TEST_DERIVATION_SEED']=seed
        if password is not None:env['APP_PASSWORD']=password
        return subprocess.check_output(['bash','-c',shell,'exports-test',str(ROOT/'exports.sh')],env=env,text=True)
    first=source('test-installation-a')
    assert re.fullmatch('[a-f0-9]{64}',first)
    assert source('test-installation-a','later-owner-password')==first
    assert source('test-installation-b')!=first
