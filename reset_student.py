"""
Kisi student ka password badalne ki script.
Chalane ka tareeka (manage.py wale folder mein):   python reset_student.py
"""
import os
from getpass import getpass

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'OAS.settings')
django.setup()

from django.contrib.auth.hashers import make_password
from myapp.models import tbl_student

email = input("Student ka email: ").strip()
student = tbl_student.objects.filter(emailaddress__iexact=email).first()
if not student:
    print("Is email ka koi student nahi mila. 'python check_logins.py' se list dekho.")
else:
    password = getpass("Naya password (type karte waqt kuch nahi dikhega): ")
    if not password:
        print("Password khali nahi ho sakta.")
    else:
        student.password = make_password(password)
        student.save(update_fields=['password'])
        print(f"{student.name} ka password badal diya gaya.")
