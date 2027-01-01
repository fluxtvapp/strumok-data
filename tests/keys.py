"""Одноразовый ключ подписи на время тестов."""
import os
import subprocess
import tempfile


def make():
    folder = tempfile.mkdtemp()
    private, public = os.path.join(folder, "key.pem"), os.path.join(folder, "public.pem")
    subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", private], check=True)
    subprocess.run(["openssl", "ec", "-in", private, "-pubout", "-out", public], check=True, stderr=subprocess.DEVNULL)
    return private, public
