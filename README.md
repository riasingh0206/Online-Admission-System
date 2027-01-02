# Online Admission System

A web application where students apply for courses online and an admin verifies their documents, built with **Django** and **Bootstrap**.

Students register, fill in their details, upload their documents and track their application. The admin reviews each application, approves or rejects it, and manages sessions, courses and fee status. After approval the student pays the admission fee online.

## Features

### Student
- Self-registration and login
- Application form in two steps: personal details, then marksheets, Aadhaar and photo/signature uploads
- Course and session selection (duration and fees are filled in automatically)
- Dashboard with a progress tracker (details, documents, approval, fees)
- Fee payment through PayU (test mode), or a built-in demo payment when PayU is not configured
- Enrolled course page after a successful payment

### Admin
- Separate admin login
- Dashboard with live counts: sessions, courses, students, pending, approved and paid
- Add, edit and delete sessions and courses
- View, edit and delete students
- Document review page with **Approve** and **Reject** actions
- Lists of pending students, approved students, pending fees and paid fees

### Security
- Passwords are stored hashed (never as plain text)
- Every admin and student page requires login
- Uploaded documents are private: only the admin and the student who owns a file can open it
- Uploads are limited to JPG, PNG and PDF files up to 2 MB
- CSRF protection on all forms; approve and reject work only via POST
- PayU payment responses are verified with a hash before fees are marked as paid
- Secrets (secret key, PayU and email credentials) are read from a `.env` file, not stored in the code

## Tech stack

- Python and Django
- SQLite
- Bootstrap 5
- HTML, CSS and JavaScript
- PayU payment gateway (test mode)

## Project structure

```
OAS/            project settings and main URL configuration
myapp/
  models.py     database tables (Login, Session, tbl_course, tbl_student, tbl_payment)
  views.py      all the application logic
  urls.py       URL routes
  templates/
    admin/      admin panel pages
    student/    student pages
manage.py
make_admin.py   creates or resets an admin login
reset_student.py  resets a student's password
.env.example    template for environment variables
```

## How to run it locally

You need Python 3.12 or newer.

```bash
# 1. Get the code
git clone https://github.com/riasingh0206/Online-Admission-System.git
cd Online-Admission-System

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # macOS / Linux

# 3. Install the packages
pip install -r requirements.txt

# 4. Create the database
python manage.py migrate

# 5. Create an admin login
python make_admin.py

# 6. Start the server
python manage.py runserver
```

Open these pages in your browser:

| Page | Address |
|---|---|
| Home | http://127.0.0.1:8000/ |
| Admin login | http://127.0.0.1:8000/adminlogin |
| Student registration | http://127.0.0.1:8000/student_register |
| Student login | http://127.0.0.1:8000/student_login |

### Try the full flow

1. Log in as admin and create a **Session** (for example `2026-27`) and a **Course** with its fees.
2. Open a private window, register as a student and fill in the application.
3. As admin, open **Pending Students**, open the application and click **Approve**.
4. As the student, open the dashboard and click **Pay fees now**.

## Configuration (optional)

The project runs without any configuration. To use real emails or PayU, copy `.env.example` to `.env` and fill in the values:

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Django secret key (use a long random string) |
| `DJANGO_DEBUG` | `True` for development, `False` for production |
| `DJANGO_ALLOWED_HOSTS` | Comma separated hostnames for production |
| `PAYU_KEY`, `PAYU_SALT` | PayU credentials. If empty, the demo payment page is used and no money is charged |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | Gmail address and app password for sending emails. If empty, emails are printed in the terminal |

Never commit your `.env` file. It is already listed in `.gitignore`.

## Author

**Ria Singh**
GitHub: [@riasingh0206](https://github.com/riasingh0206)
