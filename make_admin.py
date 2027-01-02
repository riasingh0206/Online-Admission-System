"""
Admin banane ya admin ka password badalne ki script.
Chalane ka tareeka (manage.py wale folder mein):   python make_admin.py
"""
import os
from getpass import getpass

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'OAS.settings')
django.setup()

from django.contrib.auth.hashers import make_password
from myapp.models import Login

username = input("Admin username: ").strip()
password = getpass("Naya password (type karte waqt kuch nahi dikhega): ")
confirm = getpass("Password dobara likho: ")

if not username or not password:
    print("Username aur password khali nahi ho sakte.")
elif password != confirm:
    print("Dono password match nahi hue, dobara try karo.")
else:
    obj = Login.objects.filter(username=username).first()
    created = obj is None
    if created:
        obj = Login(username=username)
    obj.password = make_password(password)
    obj.status = 'active'
    obj.save()
    print("Naya admin ban gaya." if created else "Password badal diya gaya.")
